# Licensing scope and third-party notices

## Original 1st Nesting work

The root [MIT licence](LICENSE) covers original 1st Nesting workbench code, documentation and original assets. Copyright (c) 2026 Inguss (ingussp) and 1st Nesting contributors.

Separately sourced software retains its own terms. The root licence does not replace dependency licences or assign a licence to a separately sourced executable.

## Separately installed CLI-nesting executable

| Item | Identification |
| --- | --- |
| Source repository | [ingussp/CLI-nesting](https://github.com/ingussp/CLI-nesting) |
| Windows release | [CLI-nesting releases](https://github.com/ingussp/CLI-nesting/releases/latest) |
| Installer destination | `1stNesting/clinesting/windows-x86_64/clinesting.exe` |
| Protocol | `workbench-job-v1`; see [engine source documentation](https://github.com/ingussp/CLI-nesting) |

The engine is downloaded separately. Refer to its release and source repository for the applicable terms and dependency notices. The MIT licence for this add-in covers its original work only.

## Engine dependencies

These notices cover the original dependency versions. Current engine releases may use different versions. Their existing complete licence texts are retained unchanged in this repository.

| Component | Version | Licence | Included full text |
| --- | --- | --- | --- |
| [clipper-lib](https://www.npmjs.com/package/clipper-lib) for the Match texture editor | 6.4.2 | Boost Software License 1.0 | [License](1stNesting/clinesting/windows-x86_64/licenses/Clipper2.txt), [source and credits](1stNesting/ui/vendor/clipper.js) |
| [Clipper2](https://github.com/AngusJohnson/Clipper2) | 1.5.4 | Boost Software License 1.0 | [Clipper2.txt](1stNesting/clinesting/windows-x86_64/licenses/Clipper2.txt) |
| [nlohmann/json](https://github.com/nlohmann/json) | 3.11.3 | MIT | [nlohmann-json.MIT](1stNesting/clinesting/windows-x86_64/licenses/nlohmann-json.MIT) |
| [OpenCL-Headers](https://github.com/KhronosGroup/OpenCL-Headers) | v2024.10.24 | Apache License 2.0 | [OpenCL.txt](1stNesting/clinesting/windows-x86_64/licenses/OpenCL.txt) |

Retain applicable copyright, attribution and licence notices when redistributing these components. Refer to the full texts for their terms.

## Separately installed software

Autodesk Fusion, its Python/API components, FreeCAD and system GPU/OpenCL drivers are installed separately and retain their respective licences. This repository does not relicense them under MIT.

## User designs and generated files

The workbench licence does not claim ownership of user-provided FCStd, STEP, DXF or SVG designs, or grant rights in designs contained in generated layouts and reports. Rights in those designs remain with their respective owners.
