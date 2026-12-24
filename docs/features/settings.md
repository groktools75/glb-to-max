# Settings

GLB to Max remembers the last output folder and the last folder you opened a GLB from.

Those choices are stored in `%APPDATA%\GLBtoMaxFBX\settings.json` on this computer. You do not need to edit that file. Browse to a new output folder, or add a GLB from another folder, and the next session starts with those folders.

The Settings area sits above Convert. It holds **Smart names (Grok)**, the Grok model name, and a masked xAI API key field. Leave the model field empty to use xAI's default Grok model. The checkbox and model name are stored in `settings.json`. The API key is stored in Windows Credential Manager. `settings.json` only records whether a key has been stored, not the key itself. See `docs/features/smart-names.md`.
