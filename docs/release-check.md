# Release-readiness check

Report only. This is not a legal opinion.

Checked against the Windows one-file build of GLB to Max (Python 3.12.10, PyInstaller 6.22.3). The archive listing was read with `pyi-archive_viewer`.

## Third-party pieces bundled in the exe

| Piece | What it is in the build | Licence |
| --- | --- | --- |
| Python 3.12 (`python312.dll`, `base_library.zip`, extension modules such as `_ctypes.pyd`, `_hashlib.pyd`, `_socket.pyd`, `unicodedata.pyd`) | CPython runtime | Python Software Foundation License Version 2 |
| Tcl/Tk 8.6 (`tcl86t.dll`, `tk86t.dll`, `_tkinter.pyd`, `_tcl_data`, `_tk_data`) | Window toolkit used by tkinter | Tcl/Tk licence (BSD-style; University of California, Sun, Scriptics, ActiveState, and others) |
| PyInstaller bootloader and runtime hooks (`pyiboot01_bootstrap`, `pyi_rth_inspect`, `pyi_rth__tkinter`, `pyimod*`) | One-file launcher | Bootloader: GPL-2.0-or-later with the PyInstaller bootloader exception. Runtime hooks: Apache License 2.0 |
| OpenSSL 3 (`libcrypto-3.dll`) | Pulled in with Python's `_hashlib` | Apache License 2.0 |
| zlib (`zlib1.dll`) | Compression library used by Python | zlib licence |
| libffi (`libffi-8.dll`) | Used by `_ctypes` | MIT |
| Microsoft Visual C++ runtime (`VCRUNTIME140.dll`) | Runtime used by the Python Windows build | Microsoft redistributable terms |

Build-only tools that are **not** copied into the exe as importable app code: PyInstaller itself (beyond the bootloader and hooks above), ruff, and the test script.

## Babylon exporter and Autodesk files

The archive listing of the current one-file exe contains no `Max2Babylon` file, no Babylon DLL, and no Autodesk file. The MaxScript looks for `Max2Babylon.dll` on the artist's 3ds Max install if it is already there. That DLL is not shipped with this app.

3ds Max itself is a requirement for running the script. It is not bundled.

## What the app stores or sends

Stored on the artist's computer:

- `%APPDATA%\GLBtoMaxFBX\settings.json` — last output folder and last GLB folder
- `%APPDATA%\GLBtoMaxFBX\logs\session-*.log` — session logs with module, step, file names, counts, and errors. File contents are not written. Older session logs are kept.
- The zip files the artist asked it to write in the chosen output folder

The app reads local GLB files and local image files next to a GLB. If a GLB points at an `http://` or `https://` image, conversion stops with an error. The source has no upload, update check, or other network send.

Tcl/Tk ships its own HTTP helper scripts inside the exe because they are part of Tcl. The GLB to Max window does not call them.

## UK GDPR notes

- The app does not create an account and does not send personal data to a server.
- Folder paths can be personal data if they contain a person's name. Settings store those folder paths on the same computer. Session logs keep file names, not full personal paths.
- A GLB the artist converts may itself contain names or other personal data. That file stays on the artist's machine unless they copy the zip elsewhere.
- If a public release page or download host logs IP addresses, that is the host's processing, not this app.
- There is no telemetry in the source.

## Other release notes

- The project `.gitignore` keeps `*.exe` and `*.zip` out of git. A public release would attach the exe on Releases, as the README says.
- Screenshot files named in the README are placeholders and are not in the repo yet.
