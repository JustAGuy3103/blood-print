This is a Blood workspace: `lib` (package `print`) and `cli` (package `print_cli`, the program `printer`).

- Everything is in English: code, comments, messages and docs.
- Run `blood guide` for syntax and `blood guide std` for the standard library.
- Run `blood check`, `blood lint`, `blood test` and `scripts/test-cli.py build/printer` after edits.
- "Changing it" in `README.md` says which file to edit for which change.
- Never print on a real printer in a test. `scripts/test-cli.py` simulates printers on this computer.
- No answer of a printer may make a program trap or change the terminal.
- Options that a printer does not have are an error. Never print in another way than asked.
