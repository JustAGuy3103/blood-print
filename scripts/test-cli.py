#!/usr/bin/env python3
"""Checks the `printer` program against simulated printers on this computer. Nothing reaches a real one.

Usage: scripts/test-cli.py build/printer
"""
import pathlib
import random
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

PROGRAM = str(pathlib.Path(sys.argv[1]).resolve())
random.seed(1)
passed = failed = 0

INTEGER, BOOLEAN, ENUM, RANGE, TEXT, NAME, KEYWORD, URI, CHARSET, LANGUAGE, MIME = 0x21, 0x22, 0x23, 0x33, 0x41, 0x42, 0x44, 0x45, 0x47, 0x48, 0x49


def check(name, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print(f"FAIL {name} {str(detail)[:900]}")


def encode(status, groups):
    """`groups` is a list of (tag, [(kind, name, [values])])."""
    out = struct.pack(">BBHI", 2, 0, status, 1)
    for tag, attributes in groups:
        out += bytes([tag])
        for kind, name, values in attributes:
            for i, v in enumerate(values):
                data = struct.pack(">i", v) if kind in (INTEGER, ENUM) else bytes([v]) if kind == BOOLEAN else struct.pack(">ii", *v) if kind == RANGE else v.encode()
                key = name.encode() if i == 0 else b""
                out += bytes([kind]) + struct.pack(">H", len(key)) + key + struct.pack(">H", len(data)) + data
    return out + b"\x03"


def decode(data):
    """Returns version, operation, {name: [(group, kind, value)]} and the document. Strict: raises on any mistake."""
    version, operation, number = struct.unpack(">2sHI", data[:8])
    assert number > 0
    at, group, name, out = 8, None, None, {}
    while data[at] != 3:
        tag = data[at]
        at += 1
        if tag < 0x10:
            group = tag
            continue
        assert group is not None and tag in (INTEGER, BOOLEAN, ENUM, RANGE, TEXT, NAME, KEYWORD, URI, CHARSET, LANGUAGE, MIME), tag
        n, = struct.unpack_from(">H", data, at)
        key = data[at + 2:at + 2 + n].decode()
        at += 2 + n
        n, = struct.unpack_from(">H", data, at)
        value = data[at + 2:at + 2 + n]
        assert len(value) == n
        at += 2 + n
        name = key or name
        value = struct.unpack(">i", value)[0] if tag in (INTEGER, ENUM) else value == b"\1" if tag == BOOLEAN else struct.unpack(">ii", value) if tag == RANGE else value.decode()
        out.setdefault(name, []).append((group, tag, value))
    return tuple(version), operation, out, data[at + 1:]


class Printer(threading.Thread):
    """`style` changes how it answers."""

    def __init__(self, style="", family=socket.AF_INET, **attributes):
        super().__init__(daemon=True)
        self.style, self.jobs, self.seen, self.mistakes = style, {}, [], []
        self.attributes = {
            "printer-name": (NAME, ["Test"]), "printer-make-and-model": (TEXT, ["Büro Laser 1"]), "printer-state": (ENUM, [3]), "printer-state-reasons": (KEYWORD, ["toner-low-warning"]),
            "printer-is-accepting-jobs": (BOOLEAN, [1]), "document-format-supported": (MIME, ["application/pdf", "image/jpeg", "application/octet-stream"]),
            "color-supported": (BOOLEAN, [0]), "sides-supported": (KEYWORD, ["one-sided", "two-sided-long-edge"]), "copies-supported": (RANGE, [(1, 99)]),
            "media-supported": (KEYWORD, ["iso_a4_210x297mm", "na_letter_8.5x11in"]), "media-ready": (KEYWORD, ["iso_a4_210x297mm"]), "media-default": (KEYWORD, ["iso_a4_210x297mm"]),
            "marker-names": (NAME, ["Black", "Drum"]), "marker-levels": (INTEGER, [42, -2]), **attributes,
        }
        self.listener = socket.create_server(("::1" if family == socket.AF_INET6 else "127.0.0.1", 0), family=family)
        self.port = self.listener.getsockname()[1]
        self.address = f"127.0.0.1:{self.port}"
        self.start()

    def run(self):
        while True:
            connection, _ = self.listener.accept()
            threading.Thread(target=self.serve, args=(connection,), daemon=True).start()

    def serve(self, c):
        try:
            data = b""
            while b"\r\n\r\n" not in data:
                data += c.recv(65536)
            head, body = data.split(b"\r\n\r\n", 1)
            lines = head.decode().split("\r\n")
            headers = dict((k.lower(), v.strip()) for k, v in (line.split(":", 1) for line in lines[1:]))
            if self.style.startswith("status "):
                c.sendall(f"HTTP/1.1 {self.style[7:]} X\r\nContent-Length: 0\r\n\r\n".encode())
                return c.close()
            if self.style == "continue":
                c.sendall(b"HTTP/1.1 100 Continue\r\n\r\n")
            while len(body) < int(headers["content-length"]):
                if self.style == "slow":
                    time.sleep(0.02)
                piece = c.recv(65536)
                assert piece
                body += piece
            assert lines[0] == "POST /ipp/print HTTP/1.1" and headers["content-type"] == "application/ipp" and headers["host"].endswith(f":{self.port}"), lines
            assert len(body) == int(headers["content-length"])
            answer = self.answer(*decode(body))
        except Exception as e:  # noqa: BLE001 - every mistake of the client must be seen
            self.mistakes.append(repr(e))
            return c.close()
        ok = b"HTTP/1.1 200 OK\r\nContent-Type: application/ipp\r\n"
        if self.style == "chunked":
            pieces = [answer[i:i + 50] for i in range(0, len(answer), 50)]
            c.sendall(ok + b"Transfer-Encoding: chunked\r\n\r\n")
            for p in pieces:
                c.sendall(f"{len(p):x}\r\n".encode() + p + b"\r\n")
            c.sendall(b"0\r\n\r\n")
        elif self.style == "until close":
            c.sendall(ok + b"\r\n" + answer)
        elif self.style == "garbage":
            c.sendall(ok + b"Content-Length: 5\r\n\r\nhello")
        elif self.style == "hang up":
            pass
        elif self.style == "silent":
            time.sleep(20)
        else:
            for piece in (ok + f"Content-Length: {len(answer)}\r\n\r\n".encode(), answer[:20], answer[20:]):
                c.sendall(piece)
                time.sleep(0.005)
            if self.style == "keep open":
                time.sleep(20)
        c.close()

    def answer(self, version, operation, attributes, document):
        self.seen.append((version, operation, attributes, document))
        first = [(1, [(CHARSET, "attributes-charset", ["utf-8"]), (LANGUAGE, "attributes-natural-language", ["en"])])]
        assert [list(attributes)[i] for i in (0, 1, 2)] == ["attributes-charset", "attributes-natural-language", "printer-uri"]
        assert attributes["printer-uri"][0][2].startswith("ipp://") and attributes["printer-uri"][0][2].endswith(f":{self.port}/ipp/print")
        if self.style == "old" and version != (1, 1):
            return encode(0x0503, first)
        if operation == 0x0B:
            return encode(0, first + [(4, [(kind, name, values) for name, (kind, values) in self.attributes.items()])])
        if operation in (2, 4):
            unknown = [n for n, g in (("media", "media-supported"), ("sides", "sides-supported")) if n in attributes and attributes[n][0][2] not in self.attributes[g][1]]
            if unknown:
                return encode(0x040B, first + [(5, [(KEYWORD, n, [attributes[n][0][2]]) for n in unknown])])
            if operation == 4:
                return encode(0, first)
            number = len(self.jobs) + 1
            self.jobs[number] = [3, 5, 5, 9]
            return encode(0, first + [(2, [(INTEGER, "job-id", [number]), (ENUM, "job-state", [3]), (KEYWORD, "job-state-reasons", ["none"])])])
        number = attributes["job-id"][0][2]
        if number not in self.jobs:
            return encode(0x0406, first)
        states = self.jobs[number]
        if operation == 8:
            if states == [9]:
                return encode(0x0404, first)
            self.jobs[number] = [7]
            return encode(0, first)
        state = states.pop(0) if len(states) > 1 else states[0]
        return encode(0, first + [(2, [(INTEGER, "job-id", [number]), (ENUM, "job-state", [state]), (KEYWORD, "job-state-reasons", ["job-printing" if state == 5 else "none"])])])


def run(*args):
    return subprocess.run([PROGRAM, *map(str, args)], capture_output=True, text=True, timeout=60)


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    pdf = tmp / "Bericht ä.pdf"
    pdf.write_bytes(b"%PDF-1.7\n" + random.randbytes(3_000_000))

    p = Printer()
    r = run("info", p.address)
    for part in ("Name: Test\n", "Model: Büro Laser 1\n", "State: ready\n", "Reasons: toner-low-warning\n", "Color: no\n", "Two-sided: yes\n", "Loaded paper: iso_a4_210x297mm\n", "Black: 42 %\n", "Drum: unknown\n",
                 "All papers: iso_a4_210x297mm, na_letter_8.5x11in\n"):
        check("info", part in r.stdout, r.stdout + r.stderr)

    r = run("print", f"ipp://localhost:{p.port}/ipp/print", pdf, "--copies", 3, "--sides", "long", "--gray", "--paper", "a4", "--pages", "2-5")
    check("print", r.returncode == 0 and r.stdout == "job 1: waiting\n", r.stdout + r.stderr)
    version, operation, a, document = p.seen[-1]
    check("version and operation", version == (2, 0) and operation == 2)
    check("the document arrives unchanged", document == pdf.read_bytes(), len(document))
    check("options", {k: v[0] for k, v in a.items() if v[0][0] == 2} == {"copies": (2, INTEGER, 3), "sides": (2, KEYWORD, "two-sided-long-edge"), "print-color-mode": (2, KEYWORD, "monochrome"),
                                                                       "media": (2, KEYWORD, "iso_a4_210x297mm"), "page-ranges": (2, RANGE, (2, 5))}, a)
    check("name and format", a["job-name"] == [(1, NAME, pdf.name)] and a["document-format"] == [(1, MIME, "application/pdf")] and a["ipp-attribute-fidelity"] == [(1, BOOLEAN, True)], a)

    r = run("print", p.address, pdf, "--wait")
    check("wait", r.returncode == 0 and r.stdout == "job 2: waiting\njob 2: printing (job-printing)\njob 2: done\n", r.stdout + r.stderr)
    check("no options, no option group values", not [k for k, v in p.seen[-5][2].items() if v[0][0] == 2], p.seen[-5][2])
    count = len(p.jobs)
    r = run("print", p.address, pdf, "--check")
    check("check does not print", r.returncode == 0 and "would accept" in r.stdout and len(p.jobs) == count and p.seen[-1][1] == 4 and p.seen[-1][3] == b"", r.stderr)
    check("status", run("status", p.address, 1).stdout == "job 1: waiting\n")
    check("cancel", run("cancel", p.address, 1).returncode == 0 and run("status", p.address, 1).stdout == "job 1: canceled\n")

    text = tmp / "a.txt"
    text.write_text("hello")
    for name, args, expected in [
        ("unknown job", ["status", p.address, 99], "already gone"), ("finished job", ["cancel", p.address, 2], "already finished"),
        ("wrong kind of file", ["print", p.address, text], "cannot print text/plain itself, only application/pdf, image/jpeg"),
        ("unknown paper", ["print", p.address, pdf, "--paper", "a3"], "does not support: media"), ("two unknown options", ["print", p.address, pdf, "--paper", "a3", "--sides", "short"], "media, sides"),
        ("missing file", ["print", p.address, tmp / "x.pdf"], "x.pdf"), ("bad pages", ["print", p.address, pdf, "--pages", "3-1"], "no pages 3 to 1"),
        ("bad address", ["info", "ftp://x"], "no address of a printer"), ("encrypted", ["info", "ipps://x"], "encrypted"),
        ("wrong path", ["info", f"{Printer('status 404').address}"], "there is no printer at /ipp/print"), ("password", ["info", Printer("status 401").address], "password"),
        ("must be encrypted", ["info", Printer("status 426").address], "encrypted"), ("refused early", ["print", Printer("status 503").address, pdf], "does not accept jobs now"),
        ("no printer", ["info", Printer("garbage").address], "damaged or does not come from a printer"), ("hangs up", ["info", Printer("hang up").address], "does not answer"),
        ("nobody there", ["info", "127.0.0.1:1"], "no connection"), ("unknown name", ["info", "printer.invalid"], "no device with this name"),
    ]:
        r = run(*args)
        check(name, r.returncode == 2 and expected in r.stderr and not r.stdout, r.stdout + r.stderr)
    check("nothing was printed by mistake", len(p.jobs) == count, p.jobs)

    for style in ("chunked", "until close", "continue", "keep open", "slow", "old"):
        q = Printer(style)
        start = time.monotonic()
        r = run("print", q.address, pdf)
        check(style, r.returncode == 0 and r.stdout == "job 1: waiting\n" and q.seen[-1][3] == pdf.read_bytes() and time.monotonic() - start < 10, r.stdout + r.stderr)
        check(f"{style}: no mistakes", not q.mistakes, q.mistakes)
    start = time.monotonic()
    r = run("info", Printer("silent").address, "--patience", 1)
    check("a printer that never answers", r.returncode == 2 and "does not answer" in r.stderr and 1 <= time.monotonic() - start < 5, r.stderr)
    q = Printer(family=socket.AF_INET6)
    r = run("info", f"[::1]:{q.port}")
    check("IPv6", r.returncode == 0 and "Name: Test" in r.stdout, r.stderr)
    q = Printer(**{"printer-name": (NAME, ["\x1b[31mred\x07"]), "printer-state": (ENUM, [5]), "printer-is-accepting-jobs": (BOOLEAN, [0])})
    r = run("info", q.address)
    check("no control characters", "\x1b" not in r.stdout and "Name: [31mred\n" in r.stdout and "State: stopped, does not accept jobs" in r.stdout, repr(r.stdout))
    check("no mistakes", not p.mistakes, p.mistakes)

print(f"{passed} checks passed, {failed} failed")
sys.exit(1 if failed else 0)
