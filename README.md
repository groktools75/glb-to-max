# GLB to Max

GLB to Max turns a glTF Binary file (`.glb`) into a 3ds Max 2023 and later scene. It writes a zip that holds a MaxScript, a scene file, and the images. You unzip that folder, open 3ds Max, and run the MaxScript. The objects are added to the scene that is already open. You do not need an importer plugin, and there is no FBX to import.

## Who it is for

This is for 3D artists who have a GLB and want it in 3ds Max 2023 and later, with the meshes, materials, and animation clips in the open scene.

## Requirements

- Windows
- 3ds Max 2023 and later, with its glTF Material, to run the MaxScript
- The Babylon 3ds Max exporter (Max2Babylon) if you want the animation groups to show up in Babylon's animation-group window

To build from source you also need Python 3.12, including the tkinter that ships with it, and PyInstaller.

## Install

Download `GLB to Max.exe` from Releases and run it. No installer is required.

## Build from source

1. Install Python 3.12 and `pip install pyinstaller keyring pillow`.
2. From the project folder, package the window:

```
pyinstaller --noconfirm --windowed --onefile --name "GLB to Max" --hidden-import keyring.backends.Windows --hidden-import PIL.Image --distpath dist --workpath build --specpath build src\app.py
```

3. The exe is written to `dist\GLB to Max.exe`.

From `src`, `python test_conversion.py` should print `PASS`.

## Usage

1. Drop GLB files on the window, or click **Add GLB**.
2. Choose an output folder, then click **Convert**.
3. Unzip the result, open 3ds Max 2023 and later, and run the MaxScript.

A Finished window stays up until you click OK.

## Smart names (optional, uses Grok)

Smart names is off by default. Switch on **Smart names (Grok)** in Settings and paste your own xAI API key. The key is stored in Windows Credential Manager. The field is masked.

When the box is on, the app sends a compact text summary of each object and material to xAI and uses the suggested names in the Max scene. The summary holds the current name, the parent and child path, bounding-box size and centre, vertex count, material base colour, metallic, roughness, alpha mode, and texture file names. Geometry, images, and file paths are not sent.

Uses your own xAI API key; xAI charges per request; object names and sizes are sent to xAI.

If the key is missing or the request fails, conversion still finishes with the original names. The original object name is kept on the Max object as `glb_original_name`.

## What's supported

- Meshes and named objects, including parent and child links
- PBR / glTF materials, including image maps
- Packed maps are split into greyscale files so the Babylon exporter can read them
- Glass (blend) materials
- Animation clips, laid one after another on one 30 fps timeline
- Skinned meshes, with a Skin modifier that follows the GLB joints
- Babylon animation groups, if Max2Babylon is installed

## Known limits

- Shader extensions that Max cannot store are named in the log and skipped
- The compact material editor holds 24 materials

## How it maps to Max

These rules were checked in 3ds Max 2023 and later. They are part of the product.

- glTF Y-up becomes Max Z-up as `(x, -z, y)`. Scale is `(sx, sz, sy)`.
- Scale is not baked into the vertices. Winding is not reversed. Values are not multiplied by 100.
- Metres become the scene's system units when the script runs.
- The rest rotation given to Max as a matrix uses the opposite quaternion. Keyed rotation on a positive scale uses TCB and the original quaternion, then the position. Negative scale stays on the matrix. A constant scale is not keyed. A negative scale is not set with TCB.
- Two objects may share a name. A Babylon `" (2)"` suffix is stripped only when the plain name also exists.
- Glass blend alpha 0.1 becomes Max transparency 0.9. Mask stays solid. Opaque is transparency 0.
- Shader extensions Max can store are written. Others are named in the log and left off.
- Clips sit one after another on one 30 fps timeline.
- Unique materials go into the compact material editor, 24 slots at most.
- Babylon animation groups: set the frame range and the node handles, then rename.

## Screenshots

![GLB to Max window](docs/screenshots/window.jpg)

![Finished window after converting the Fox](docs/screenshots/finished.jpg)

![The Fox in 3ds Max with its Skin modifier and Babylon animation groups](docs/screenshots/max-scene.jpg)

![The Damaged Helmet in 3ds Max with its glTF Material, packed maps split into greyscale Bitmaps](docs/screenshots/materials.jpg)

Sample models from the [Khronos glTF Sample Assets](https://github.com/KhronosGroup/glTF-Sample-Assets):

- [Fox](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/Fox): model CC0 (Public); rigging and animation (c) 2014 tomkranis, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); glTF conversion (c) 2017 @AsoboStudio and @scurest, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- [Damaged Helmet](https://github.com/KhronosGroup/glTF-Sample-Assets/tree/main/Models/DamagedHelmet): rebuild and glTF conversion (c) 2018 ctxwing, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); earlier version (c) 2016 theblueturtle_, [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).

The sample models are not part of this repo and are not covered by its MIT licence.

## Built with

Built in Cursor, mainly with xAI's Grok models.

## Licence

MIT. See [LICENSE](LICENSE).
