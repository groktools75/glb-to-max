# Skinning

If a GLB has a skin, the MaxScript adds a Skin modifier so the mesh follows its joints. Joints stay the same Dummy nodes as before, with the same names, hierarchy, and keys.

Bind pose comes from each joint's inverse bind matrix. That matrix gets the same Y-up to Z-up change and the same metre-to-scene-unit scale as the rest of the scene. The skinned mesh node is unparented and set to identity, because glTF ignores that node's own transform. After the Skin modifier is on, joints return to their rest pose and the clips play as usual.

Per-vertex influences are read from `JOINTS_0` / `WEIGHTS_0` and from later sets such as `JOINTS_1` / `WEIGHTS_1` when they are present. Weights are normalised on each vertex. Zero weights are dropped. Joints are matched by node index, so smart names cannot break the skin.

The Skin modifier is evaluated before weights are written. On Fox that vertex count is 1728. Weights are written with `skinOps.ReplaceVertexWeights` on the same modify-panel path in the GUI and in batch.

Every skin joint is added to each Babylon animation group, including joints that have no weights. The Babylon skin export needs those nodes in the group.

## How to test

1. Convert a skinned GLB, for example the Khronos Fox sample.
2. Unzip the result and run the MaxScript in 3ds Max.
3. Select the mesh. The modify panel should show a Skin modifier, and the mesh should follow the joints on Survey, Walk, and Run.
4. `python test_conversion.py` from `src` builds a two-bone GLB, checks that weights and joints round-trip through the scene file, and fails if a skinned GLB writes no Skin data.

A GLB with no skin still writes the same scene payload as before, apart from the scene-file version field.
