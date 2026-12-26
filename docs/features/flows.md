# End-to-end journey

1. Open **GLB to Max**.
2. Drop GLB files on the window, or click **Add GLB**.
3. Leave **Smart names (Grok)** off, or switch it on and paste your own xAI API key in Settings.
4. Choose an output folder and click **Convert**.
5. When the **Finished** window appears, click **OK**.
6. Unzip the `*_max.zip` from the output folder.
7. Open 3ds Max 2023 and later and run the MaxScript from the unzipped folder.
8. The objects, materials, and animation from the GLB are added to the open scene. A skinned mesh gets a Skin modifier and follows its joints.

If a file is not a GLB, or a GLB cannot be read, the log names the problem and the other files still convert.
