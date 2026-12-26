# Running the MaxScript in 3ds Max

Unzip the `*_max.zip` file. Keep the MaxScript, the `.bin` scene file, and the image files together in that folder.

Open 3ds Max 2023 and later. Choose **Scripting > Run Script** and pick the `.ms` file.

The script adds the GLB objects to the scene that is already open. Existing objects stay. There is no FBX to import, and no importer plugin to install.

The Listener reports materials, animation clips, and whether Babylon animation groups were added. A skinned GLB also reports the Skin step time.
