# Smart names (Grok)

Smart names is off until you switch it on.

Many GLB files arrive with names such as `Object_12` or `Material.003`. When **Smart names (Grok)** is on, GLB to Max asks xAI for clearer object and material names and writes those names into the Max scene.

The request holds a compact text summary for each object and material: the current name, the parent and child path, bounding-box size and centre, vertex count, material base colour, metallic, roughness, alpha mode, and texture file names. Geometry, images, and file paths are not sent.

You need your own xAI API key. The key is stored in Windows Credential Manager, not in `settings.json`. The key field is masked. If a key is already stored, the field shows `********`. Clicking the field or typing clears that placeholder so a new key cannot be mixed with it.

Settings sits above Convert. Leave the Grok model field empty to use xAI's default Grok model.

If the key is missing, the computer is offline, the request times out, or the reply cannot be used, conversion still finishes with the original names. The log says that smart names were not used.

The original object name is kept on the Max object as the user property `glb_original_name`.
