# Progress

## 2026-12-26 — Pushed to private GitHub repo, draft release v1.0.0

The repo is on GitHub as private `groktools75/glb-to-max`. Release v1.0.0 is a draft with `GLB-to-Max-v1.0.0.exe` and `samples/sample.glb`. Nothing was made public.

## 26 December 2026

Skinned GLBs now arrive in Max with a Skin modifier. Bind pose comes from the inverse bind matrices, with the same axis change and unit scale as the rest of the scene. Weights include later joint sets when present, are normalised per vertex, and drop zeros. The skinned mesh sits unparented at identity. Every joint stays in each Babylon animation group. Tests cover a two-bone GLB and fail if a skinned file writes no Skin data. Non-skinned sample scene hashes were bumped for the version field and the shared MaxScript. Nothing was pushed. The tree is left uncommitted for a manual Max test.

## 25 December 2026

Packed channel maps are split into greyscale PNG files at conversion time, and Max loads those files as plain Bitmaps. The Babylon 3ds Max exporter can then keep metallic-roughness and occlusion on re-export. Original packed images stay in the zip unchanged. If a packed image cannot be decoded, that slot keeps the earlier Color Correction map. Tests cover a shared ORM, separate metallic-roughness and occlusion, and a GLB with no channel maps. Nothing was pushed. The tree is left uncommitted for a manual Max test.

## 24 December 2026

Added optional Grok smart names. The checkbox is off by default. When it is on, a compact object and material summary is sent to xAI with the artist's own key, stored in Windows Credential Manager. Failures keep the original names and conversion still succeeds. Feature off still writes the same sample scene files as before. Tests mock the API. Settings now sits above Convert, the model field says to leave it empty for xAI's default, the key placeholder cannot be saved as part of a new key, and suggested names also drop `# ; :` and brackets. Nothing was pushed. The tree is left uncommitted for a manual exe test.

## 24 December 2026

Prepared the project for a public repo, locally only. Tests passed, session logging writes under `%APPDATA%\GLBtoMaxFBX\logs`, a sample GLB converts, and the repo now has the README, licence, feature notes, and local hooks. Nothing was pushed. Local hooks were added.

Git for Windows is installed, the commit guard blocked a fake key, and the first local commit is `Prepare for public repo`.
