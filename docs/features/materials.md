# Materials

GLB to Max reads the materials stored in the GLB and writes them as 3ds Max glTF Materials when that material type is available.

Supported looks include ordinary PBR materials, textured materials, cut-out (mask) materials, and glass (blend) materials. Glass with a low alpha becomes a transparent glTF Material in Max.

Packed maps are split into greyscale files so the Babylon exporter can read them. Each used channel is written as a lossless 8-bit PNG named after the original image stem plus `_R`, `_G`, `_B`, or `_A`. Max loads those files as plain Bitmap maps. The original packed images stay in the zip unchanged. If a packed image cannot be decoded, that slot keeps the earlier Color Correction map and the log names the file.

A Babylon re-export from 3ds Max then keeps base colour, normal, emissive, metallic-roughness, and occlusion. Cut-out alpha and the packed shader channels Max can store (clearcoat, sheen roughness, specular, transmission, thickness) use the same greyscale files.

Shader extras that Max can store, such as clearcoat, are written. Shader extras Max cannot store are named in the log and left off.

The compact material editor holds 24 materials. If the GLB has more unique materials, the extra ones are still on the objects, but they are not all placed in those 24 slots.
