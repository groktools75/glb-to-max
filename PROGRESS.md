# Progress

## 25 December 2026

Packed channel maps are split into greyscale PNG files at conversion time, and Max loads those files as plain Bitmaps. The Babylon 3ds Max exporter can then keep metallic-roughness and occlusion on re-export. Original packed images stay in the zip unchanged. If a packed image cannot be decoded, that slot keeps the earlier Color Correction map. Tests cover a shared ORM, separate metallic-roughness and occlusion, and a GLB with no channel maps. Nothing was pushed. The tree is left uncommitted for a manual Max test.

## 24 December 2026

Added optional Grok smart names. The checkbox is off by default. When it is on, a compact object and material summary is sent to xAI with the artist's own key, stored in Windows Credential Manager. Failures keep the original names and conversion still succeeds. Feature off still writes the same sample scene files as before. Tests mock the API. Settings now sits above Convert, the model field says to leave it empty for xAI's default, the key placeholder cannot be saved as part of a new key, and suggested names also drop `# ; :` and brackets. Nothing was pushed. The tree is left uncommitted for a manual exe test.

## 24 December 2026

Prepared the project for a public repo, locally only. Tests passed, session logging writes under `%APPDATA%\GLBtoMaxFBX\logs`, a sample GLB converts, and the repo now has the README, licence, feature notes, and local hooks. Nothing was pushed. Local hooks were added.

Git for Windows is installed, the commit guard blocked a fake key, and the first local commit is `Prepare for public repo`.
