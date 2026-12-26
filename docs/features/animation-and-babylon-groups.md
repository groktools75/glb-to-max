# Animation and Babylon groups

If the GLB has animation clips, they are placed one after another on one 30 fps timeline in Max. The convert log lists each clip and its frame range.

A clip that holds a pose is kept. Later clips start on the next frame after the previous clip.

If the Babylon 3ds Max exporter (Max2Babylon) is installed, the MaxScript also creates Babylon animation groups for those clips, with the same names and frame ranges. If the GLB has a skin, every joint is added to each of those groups, including joints that have no weights. If the exporter is not installed, the objects and keys still land in the scene, and the Listener says the groups were not added.
