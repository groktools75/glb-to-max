# Release-readiness check

Report only. This is not a legal opinion.

Checked against the Windows one-file build of GLB to Max (Python 3.12.10, PyInstaller 6.22.3, Pillow 12.3.0). The archive listing was read with `pyi-archive_viewer`.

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
| keyring 25.7.0 and its Windows backend (`keyring`, `keyring.backends.Windows`, `win32ctypes`) | Stores the optional xAI API key in Windows Credential Manager | MIT (keyring). pywin32-ctypes is BSD-3-Clause |
| jaraco.classes, jaraco.context, jaraco.functools, more-itertools | Pulled in by keyring | MIT |
| Pillow 12.3.0 (`PIL`, `PIL.Image`, `PIL\_imaging.cp312-win_amd64.pyd`, `PIL\_imagingcms.cp312-win_amd64.pyd`, `PIL\_imagingmath.cp312-win_amd64.pyd`, `PIL\_imagingtk.cp312-win_amd64.pyd`, `PIL\_webp.cp312-win_amd64.pyd`, `PIL\_avif.cp312-win_amd64.pyd`) | Decodes packed maps and writes the greyscale channel PNGs | MIT-CMU. The Windows wheel also carries libjpeg-turbo (IJG / BSD-3-Clause), zlib, libwebp (BSD-3-Clause), OpenJPEG (BSD-2-Clause), libtiff, Little CMS 2 (MIT), and libavif (BSD-2-Clause) inside those extension modules |

Build-only tools that are **not** copied into the exe as importable app code: PyInstaller itself (beyond the bootloader and hooks above), ruff, and the test script.

## Babylon exporter and Autodesk files

The archive listing of the current one-file exe contains no `Max2Babylon` file, no Babylon DLL, and no Autodesk file. The MaxScript looks for `Max2Babylon.dll` on the artist's 3ds Max install if it is already there. That DLL is not shipped with this app.

3ds Max itself is a requirement for running the script. It is not bundled.

## What the app stores or sends

Stored on the artist's computer:

- `%APPDATA%\GLBtoMaxFBX\settings.json` — last output folder, last GLB folder, Smart names checkbox, and Grok model name. The xAI API key is not stored here.
- Windows Credential Manager — the optional xAI API key, under the service name `GLBtoMaxFBX`
- `%APPDATA%\GLBtoMaxFBX\logs\session-*.log` — session logs with module, step, file names, counts, and errors. File contents are not written. The API key is not written. Older session logs are kept.
- The zip files the artist asked it to write in the chosen output folder

The app reads local GLB files and local image files next to a GLB. If a GLB points at an `http://` or `https://` image, conversion stops with an error.

Network send happens only when the artist switches on **Smart names (Grok)** and a key is stored. The app then calls `https://api.x.ai/v1/models` and `https://api.x.ai/v1/chat/completions`. It sends a compact text summary: current object and material names, parent and child path, bounding-box size and centre, vertex count, base colour, metallic, roughness, alpha mode, and texture file names. Geometry, images, file paths, and the GLB itself are not sent. The artist supplies their own xAI API key. xAI charges that account per request.

When Smart names is off, the source has no upload, update check, or other network send.

Tcl/Tk ships its own HTTP helper scripts inside the exe because they are part of Tcl. The GLB to Max window does not call them.

## UK GDPR notes

- The app does not create an account.
- Folder paths can be personal data if they contain a person's name. Settings store those folder paths on the same computer. Session logs keep file names, not full personal paths. Smart names does not send folder paths.
- A GLB the artist converts may itself contain names or other personal data. That file stays on the artist's machine unless they copy the zip elsewhere.
- If Smart names is switched on, object names, sizes, and material summaries are sent to xAI, a third party, using the artist's own API key. That send is opt-in. The artist should leave Smart names off if those names must not leave the computer.
- The xAI API key is a credential. It is stored in Windows Credential Manager and is not written to settings, logs, the zip, or the repo.
- If a public release page or download host logs IP addresses, that is the host's processing, not this app.
- There is no telemetry in the source.

## Other release notes

- The project `.gitignore` keeps `*.exe` and `*.zip` out of git. A public release would attach the exe on Releases, as the README says.
- Screenshot files named in the README are placeholders and are not in the repo yet.
