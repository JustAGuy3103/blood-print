# blood-print

[![Tests](https://github.com/JustAGuy3103/blood-print/actions/workflows/test.yml/badge.svg)](https://github.com/JustAGuy3103/blood-print/actions/workflows/test.yml)

Print on network printers in [Blood](https://github.com/anomalyco/blood), without a driver and without
other programs. It speaks IPP, the protocol that most printers with network or Wi-Fi understand (look for
AirPrint, Mopria or IPP Everywhere).

- Prints PDF, JPEG and whatever else the printer understands itself
- Copies, both sides, without color, paper size, page range
- Shows state, problems, paper and ink, and follows or stops jobs
- Asks first whether the printer can do it, and never prints in another way than you asked for

## Command line

```sh
mkdir -p build && blood build print_cli.main -o build/printer
```

```sh
build/printer info 192.168.1.20
build/printer print 192.168.1.20 letter.pdf --copies 2 --sides long --gray --paper a4 --wait
build/printer print 192.168.1.20 letter.pdf --check
build/printer status 192.168.1.20 17
build/printer cancel 192.168.1.20 17
```

The address is in the network settings of the printer or in your router. If the printer uses another path
than `/ipp/print`, write the whole address, for example `ipp://192.168.1.20/ipp/printer`. `--check` only
asks and prints nothing.

## Library

```sh
blood pkg add github:JustAGuy3103/blood-print --name print --tag v0.1.0 --path lib --caps Clock,Net
```

```blood
namespace app

pub fn main() needs { std.sys.Fs, std.sys.Net, std.sys.Dns, std.sys.Clock, std.sys.Stdio } {
    try {
        let printer = print.Printer.at("192.168.1.20")?
        let document = std.sys.Fs.read("letter.pdf")?
        let job = printer.print(document, print.Options { name: "letter.pdf", copies: 2, sides: .Some(.LongEdge) })?
        std.sys.Stdio.write_out("job ${job.id}\n")?
    } catch {
        print.Error { message, .. } => std.sys.Stdio.eprintln(message),
        std.sys.IoError { path, .. } => std.sys.Stdio.eprintln("cannot use $path"),
    }
}
```

`Printer.info` tells what the printer can do, `Printer.job` how a job is going, and `Printer.cancel` stops it.
The program needs `caps: [.Clock, .Fs, .Net, .Stdio]`.

## Limits

- Files are sent as they are. A printer that does not understand PDF refuses them, nothing is converted.
- The connection is not encrypted, so others in the same network could read what you print. Printers that
  only accept `ipps://` or want a password are not supported.
- Printers are not searched for in the network, you need the address.
- USB printers are not supported.
- Tested with simulated printers that follow the standard, not yet with real ones.

## Changing it

| Change | File |
| --- | --- |
| Another option for printing | `Options` and `job_request` in `lib/printer.blood`, then `cli/main.blood` |
| What is shown about a printer | `Info` and `read_info` in `lib/printer.blood` |
| Short names for paper | `PAPERS` in `lib/printer.blood` |
| Kinds of files | `format_of` in `lib/printer.blood` |
| Messages and kinds of errors | `lib/error.blood` |
| The format of questions and answers | `lib/ipp.blood` |
| Connections, for example encryption | `lib/http.blood` |
| A new version | `version` in both `package.blood` files and in `cli/main.blood`, `--tag` in this file, and an entry in `CHANGELOG.md` |
| Blood version | `toolchain` in `workspace.blood` |

## Tests

```sh
blood check && blood lint && blood test
scripts/test-cli.py build/printer
```

The script starts simulated printers on this computer, also slow, old and broken ones, and checks every byte
that arrives. No real printer is used.

## Changes

[CHANGELOG.md](CHANGELOG.md) lists what changed in each version and what does not work.

## License

MIT, see [LICENSE](LICENSE).
