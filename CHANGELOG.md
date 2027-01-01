# Changelog

Newest version first. Each version lists what changed and what does not work.

## Unreleased

### Changed

- The project is pinned to Blood 0.0.30, because that version refuses projects with an older pin. The
  library itself is the same as in 0.1.0.

## 0.1.0 (2026-12-30)

The first release: print on network printers that speak IPP.

### Does not work

- Converting files. A printer that does not understand PDF refuses it.
- Encrypted connections (`ipps://`) and printers that want a password.
- Searching for printers in the network. You need the address.
- USB printers.
- Building a checkout of this version with Blood 0.0.30, because of its pin. Use the branch `main`. As a dependency
  (`blood pkg add`) the library works with Blood 0.0.28 and 0.0.30.

### Not tried yet

- Real printers. Simulated ones that follow the standard were used.
