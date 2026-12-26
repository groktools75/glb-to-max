# Agent notes for GLB to Max

Standing rules for work in this repo.

## 1. Structured, traceable logging

Keep `src/session_log.py`. Every session writes a log under `%APPDATA%\GLBtoMaxFBX\logs`. Log the module, inputs, results, and errors at the key steps: read GLB, build scene, write MaxScript, and zip. Use file names only. Do not write file contents or personal paths beyond the file name. Do not delete older session logs.

## 2. Feature map

Before changing or testing a feature, read the matching file in `docs/features/`. When the feature changes, update that file.

- Add and convert: `docs/features/add-and-convert.md`
- Run the MaxScript in Max: `docs/features/running-the-maxscript-in-max.md`
- Materials: `docs/features/materials.md`
- Animation and Babylon groups: `docs/features/animation-and-babylon-groups.md`
- Skinning: `docs/features/skinning.md`
- Settings: `docs/features/settings.md`
- Smart names: `docs/features/smart-names.md`
- End-to-end journey: `docs/features/flows.md`

## 3. Shift left

Whenever Jamie corrects a mistake or you find a bug, don't just fix this instance. Find the root cause and add the strongest guard that stops it recurring, in this order: change the structure, data or types so it can't happen; else add an automated test, check or validation that catches it; else record the lesson in the agent notes or a skill. Avoid over-engineering, and report which guard you added.

## 4. Verify before done

A change is done only when `python test_conversion.py` from `src` prints PASS, the exe has been rebuilt from `src`, and that rebuilt exe has been launched and has converted a sample.

## 5. Checked MaxScript rules

Never change the checked MaxScript rules listed in README "How it maps to Max".
