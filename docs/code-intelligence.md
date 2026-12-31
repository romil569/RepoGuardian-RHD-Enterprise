# Code analysis

The source tree is downloaded from GitHub and read. It is never executed.

- **Read:** up to 600 files and 200 KB per file by default. Generated files, dependencies and build output are skipped. A reached limit is reported.
- **Symbols:** Python through its parser. Other common languages through patterns, which can miss unusual code.
- **Imports:** resolved to files in the repository where possible. They are the only source of the connections in the diagram and of "what depends on this change".
- **Maintenance:** long files, `TODO` marks, modules that import each other, dependencies without an upper version limit, missing project files, and strings shaped like credentials, shown by location and never by value.

It does not follow calls at run time, and it is not a security scanner.

`POST /api/platform/code/analyze` reads a local folder instead. It accepts only folders inside `CODE_SCAN_ALLOWED_ROOTS` and is off in public mode.
