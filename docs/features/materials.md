# Materials

GLB to Max reads the materials stored in the GLB and writes them as 3ds Max 2023 glTF Materials when that material type is available.

Supported looks include ordinary PBR materials, textured materials, cut-out (mask) materials, and glass (blend) materials. Glass with a low alpha becomes a transparent glTF Material in Max.

Shader extras that Max can store, such as clearcoat, are written. Shader extras Max cannot store are named in the log and left off.

The compact material editor holds 24 materials. If the GLB has more unique materials, the extra ones are still on the objects, but they are not all placed in those 24 slots.
