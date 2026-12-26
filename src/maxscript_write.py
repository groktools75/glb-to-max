"""Write the 3ds Max 2023 script that builds the scene from the GLB."""

SCRIPT = r"""-- Builds this GLB in the current 3ds Max scene.
-- Unzip the folder first, so the pictures sit next to this script.
-- In 3ds Max 2023 and later choose Scripting > Run Script and pick this file.
-- Do not import an FBX. There isn't one.
-- Frame 0 is the start of the first clip. Later clips follow on the same timeline.

struct GlbMeshDef (positions, normals, uvs, faces, matIndex, faceMats)
struct GlbPose (pos, rot, scl)
struct GlbChan (nodeIndex, path, stepFlag, frames, xs, ys, zs, ww)
struct GlbSkinJoint (nodeIndex, bind)
struct GlbSkinMesh (nodeIndex, meshIndex, weights)
struct GlbSkin (joints, meshes)
struct GlbClip (name, start, end, chans)
struct GlbShader (
	normalScale, occlusion, emissiveStrength, unlit,
	clearcoatOn, clearcoat, clearcoatRoughness, clearcoatNormal,
	clearcoatMap, clearcoatRoughMap, clearcoatNormalMap,
	sheenOn, sheenR, sheenG, sheenB, sheenRoughness, sheenColorMap, sheenRoughMap,
	specularOn, specular, specR, specG, specB, specularMap, specularColorMap,
	transmissionOn, transmission, transmissionMap,
	volumeOn, thickness, distance, volR, volG, volB, thicknessMap,
	iorOn, ior
)

global glbUseGltf = false
global glbMaterials = #()
global glbPoses = #()

fn glbMetresToUnits =
(
	local per = 1.0
	if units.SystemType == #inches then per = 0.0254
	else if units.SystemType == #feet then per = 0.3048
	else if units.SystemType == #miles then per = 1609.344
	else if units.SystemType == #millimeters then per = 0.001
	else if units.SystemType == #centimeters then per = 0.01
	else if units.SystemType == #meters then per = 1.0
	else if units.SystemType == #kilometers then per = 1000.0
	local sysScale = 1.0
	try (sysScale = units.SystemScale) catch ()
	if sysScale == undefined or sysScale == 0.0 do sysScale = 1.0
	(1.0 / per) / sysScale
)

fn glbReadString f =
(
	local n = readLong f #unsigned
	local bytes = #()
	local i = 0
	local text = ""
	if n == 0 do return ""
	bytes.count = n
	for i = 1 to n do bytes[i] = readByte f #unsigned
	try
	(
		local netBytes = dotNetObject "System.Byte[]" n
		for i = 1 to n do netBytes.Set (i - 1) bytes[i]
		text = (dotNetClass "System.Text.Encoding").UTF8.GetString netBytes
	)
	catch
	(
		text = ""
		for i = 1 to n do text += bit.intAsChar bytes[i]
	)
	text
)

fn glbFolder =
(
	getFilenamePath (getThisScriptFilename())
)

fn glbBitmap fileName linear =
(
	local full = (glbFolder()) + fileName
	local bt = Bitmaptexture filename:full
	local bmp = undefined
	bt.name = fileName
	if linear do
	(
		try
		(
			bmp = openBitmap full gamma:1.0
			if bmp != undefined do bt.bitmap = bmp
		)
		catch ()
	)
	bt
)

fn glbChannel fileName channel linear =
(
	local letter = "R"
	if channel == 1 do letter = "G"
	if channel == 2 do letter = "B"
	if channel == 3 do letter = "A"
	local greyName = (getFilenameFile fileName) + "_" + letter + ".png"
	local greyPath = (glbFolder()) + greyName
	if doesFileExist greyPath do return glbBitmap greyName linear
	local cc = Color_Correction()
	cc.map = glbBitmap fileName linear
	cc.rewireR = channel
	cc.rewireG = channel
	cc.rewireB = channel
	cc.rewireA = channel
	cc
)

fn glbNewMaterial =
(
	local mat = undefined
	if glbUseGltf do
	(
		try (mat = glTFMaterial()) catch (mat = undefined)
	)
	if mat == undefined do mat = PhysicalMaterial()
	mat
)

fn glbReadShader f =
(
	-- Packed in the same order for every material, even when an extension is off.
	local shader = GlbShader()
	shader.normalScale = readFloat f
	shader.occlusion = readFloat f
	shader.emissiveStrength = readFloat f
	shader.unlit = readByte f #unsigned
	shader.clearcoatOn = readByte f #unsigned
	shader.clearcoat = readFloat f
	shader.clearcoatRoughness = readFloat f
	shader.clearcoatNormal = readFloat f
	shader.clearcoatMap = glbReadString f
	shader.clearcoatRoughMap = glbReadString f
	shader.clearcoatNormalMap = glbReadString f
	shader.sheenOn = readByte f #unsigned
	shader.sheenR = readFloat f
	shader.sheenG = readFloat f
	shader.sheenB = readFloat f
	shader.sheenRoughness = readFloat f
	shader.sheenColorMap = glbReadString f
	shader.sheenRoughMap = glbReadString f
	shader.specularOn = readByte f #unsigned
	shader.specular = readFloat f
	shader.specR = readFloat f
	shader.specG = readFloat f
	shader.specB = readFloat f
	shader.specularMap = glbReadString f
	shader.specularColorMap = glbReadString f
	shader.transmissionOn = readByte f #unsigned
	shader.transmission = readFloat f
	shader.transmissionMap = glbReadString f
	shader.volumeOn = readByte f #unsigned
	shader.thickness = readFloat f
	shader.distance = readFloat f
	shader.volR = readFloat f
	shader.volG = readFloat f
	shader.volB = readFloat f
	shader.thicknessMap = glbReadString f
	shader.iorOn = readByte f #unsigned
	shader.ior = readFloat f
	shader
)

fn glbApplyShader mat gltf shader =
(
	-- Turn the extensions on before the numbers, so Max pushes them onto the
	-- physical material underneath. Maps are assigned before the numbers,
	-- because assigning a map can reset a zero factor to one.
	if gltf then
	(
		mat.normal = shader.normalScale
		mat.ambientOcclusion = shader.occlusion
		if shader.emissiveStrength != 1.0 do
		(
			try (mat.delegate.luminance = 477.7 * shader.emissiveStrength) catch ()
		)
		if shader.clearcoatOn != 0 do
		(
			mat.enableClearcoat = true
			if shader.clearcoatMap != "" do mat.clearcoatMap = glbChannel shader.clearcoatMap 0 true
			mat.clearcoat = shader.clearcoat
			if shader.clearcoatRoughMap != "" do mat.clearcoatRoughnessMap = glbChannel shader.clearcoatRoughMap 1 true
			mat.clearcoatRoughness = shader.clearcoatRoughness
			if shader.clearcoatNormalMap != "" do mat.clearcoatNormalMap = glbBitmap shader.clearcoatNormalMap true
			mat.clearcoatNormal = shader.clearcoatNormal
		)
		if shader.sheenOn != 0 do
		(
			mat.enableSheen = true
			if shader.sheenColorMap != "" do mat.sheenColorMap = glbBitmap shader.sheenColorMap false
			mat.sheenColor = color (shader.sheenR * 255.0) (shader.sheenG * 255.0) (shader.sheenB * 255.0) 255
			if shader.sheenRoughMap != "" do mat.sheenRoughnessMap = glbChannel shader.sheenRoughMap 3 true
			mat.sheenRoughness = shader.sheenRoughness
		)
		if shader.specularOn != 0 do
		(
			mat.enableSpecular = true
			if shader.specularMap != "" do mat.specularMap = glbChannel shader.specularMap 3 true
			mat.specular = shader.specular
			if shader.specularColorMap != "" do mat.specularColorMap = glbBitmap shader.specularColorMap false
			mat.specularColor = color (shader.specR * 255.0) (shader.specG * 255.0) (shader.specB * 255.0) 255
		)
		if shader.transmissionOn != 0 do
		(
			mat.enableTransmission = true
			if shader.transmissionMap != "" do mat.transmissionMap = glbChannel shader.transmissionMap 0 true
			mat.transmission = shader.transmission
		)
		if shader.volumeOn != 0 do
		(
			mat.enableVolume = true
			if shader.thicknessMap != "" do mat.volumeThicknessMap = glbChannel shader.thicknessMap 1 true
			mat.volumeThickness = shader.thickness
			mat.volumeDistance = shader.distance
			mat.volumeColor = color (shader.volR * 255.0) (shader.volG * 255.0) (shader.volB * 255.0) 255
		)
		if shader.iorOn != 0 do
		(
			mat.enableIndexOfRefraction = true
			mat.indexOfRefraction = shader.ior
		)
		if shader.unlit != 0 do mat.unlit = true
	)
	else
	(
		try (mat.bump_map_amt = shader.normalScale) catch ()
		if shader.clearcoatOn != 0 do
		(
			try
			(
				mat.coating = shader.clearcoat
				mat.coat_roughness = shader.clearcoatRoughness
				if shader.clearcoatMap != "" do
				(
					mat.coat_map = glbChannel shader.clearcoatMap 0 true
					mat.coat_map_on = true
				)
				if shader.clearcoatRoughMap != "" do
				(
					mat.coat_rough_map = glbChannel shader.clearcoatRoughMap 1 true
					mat.coat_rough_map_on = true
				)
			) catch ()
		)
		if shader.transmissionOn != 0 do
		(
			try (mat.transparency = shader.transmission) catch ()
		)
		if shader.iorOn != 0 do
		(
			try (mat.trans_ior = shader.ior) catch ()
		)
		if shader.unlit != 0 do
		(
			try
			(
				mat.metalness = 0.0
				mat.roughness = 1.0
				mat.reflectivity = 0.0
			) catch ()
		)
	)
	OK
)

fn glbReadMaterial f =
(
	local name = glbReadString f
	local r = readFloat f
	local g = readFloat f
	local b = readFloat f
	local a = readFloat f
	local metal = readFloat f
	local rough = readFloat f
	local cutoff = readFloat f
	local transparency = readFloat f
	local er = readFloat f
	local eg = readFloat f
	local eb = readFloat f
	local alphaMode = readByte f #unsigned
	local doubleSided = readByte f #unsigned
	local hasAlpha = readByte f #unsigned
	local baseMap = glbReadString f
	local mrMap = glbReadString f
	local normalMap = glbReadString f
	local occMap = glbReadString f
	local emissiveMap = glbReadString f
	local shader = glbReadShader f
	local mat = glbNewMaterial()
	local gltf = false
	mat.name = name
	try (gltf = isKindOf mat glTFMaterial) catch (gltf = false)
	if gltf then
	(
		mat.baseColor = color (r * 255.0) (g * 255.0) (b * 255.0) (a * 255.0)
		mat.metalness = metal
		mat.roughness = rough
		mat.alphaCutoff = cutoff
		mat.alphaMode = alphaMode
		mat.doubleSided = doubleSided != 0
		mat.emissionColor = color (er * 255.0) (eg * 255.0) (eb * 255.0)
		if baseMap != "" do mat.baseColorMap = glbBitmap baseMap false
		if mrMap != "" do
		(
			mat.roughnessMap = glbChannel mrMap 1 true
			mat.metalnessMap = glbChannel mrMap 2 true
		)
		if normalMap != "" do mat.normalMap = glbBitmap normalMap true
		if occMap != "" do mat.ambientOcclusionMap = glbChannel occMap 0 true
		if emissiveMap != "" do mat.emissionMap = glbBitmap emissiveMap false
		if alphaMode == 2 and hasAlpha != 0 and baseMap != "" do mat.alphaMap = glbChannel baseMap 3 false
		if alphaMode == 3 do
		(
			try (mat.delegate.transparency = transparency) catch ()
		)
	)
	else
	(
		mat.base_weight = 1.0
		mat.base_color = color (r * 255.0) (g * 255.0) (b * 255.0)
		mat.metalness = metal
		mat.roughness = rough
		mat.roughness_inv = false
		mat.reflectivity = 1.0
		mat.refl_color = color 255 255 255
		mat.transparency = transparency
		mat.emission = 0.0
		if baseMap != "" do
		(
			mat.base_color_map = glbBitmap baseMap false
			mat.base_color_map_on = true
			if alphaMode == 2 and hasAlpha != 0 do
			(
				mat.cutout_map = glbChannel baseMap 3 false
				mat.cutout_map_on = true
			)
		)
		if mrMap != "" do
		(
			mat.metalness_map = glbChannel mrMap 2 true
			mat.metalness_map_on = true
			mat.roughness_map = glbChannel mrMap 1 true
			mat.roughness_map_on = true
		)
		if normalMap != "" do
		(
			local nb = Gnormal()
			nb.normal_map = glbBitmap normalMap true
			nb.flipgreen = true
			mat.bump_map = nb
			mat.bump_map_amt = 1.0
		)
		if occMap != "" do
		(
			mat.base_weight_map = glbChannel occMap 0 true
			mat.base_weight_map_on = true
		)
	)
	glbApplyShader mat gltf shader
	if alphaMode == 3 do
		print (name + " is blend. Alpha " + (a as string) + " becomes transparency " + (transparency as string) + ".")
	mat
)

fn glbReadMeshes f count units =
(
	local meshes = #()
	local i = 0
	local v = 0
	local face = 0
	local vertCount = 0
	local faceCount = 0
	local matIndex = 0
	local positions = #()
	local normals = #()
	local uvs = #()
	local faces = #()
	local faceMats = undefined
	local a = 0
	local b = 0
	local c = 0
	meshes.count = count
	for i = 1 to count do
	(
		vertCount = readLong f
		faceCount = readLong f
		matIndex = readLong f
		positions = #()
		normals = #()
		uvs = #()
		faces = #()
		positions.count = vertCount
		normals.count = vertCount
		uvs.count = vertCount
		faces.count = faceCount
		for v = 1 to vertCount do
			positions[v] = [readFloat f, readFloat f, readFloat f] * units
		for v = 1 to vertCount do
			normals[v] = [readFloat f, readFloat f, readFloat f]
		for v = 1 to vertCount do
			uvs[v] = [readFloat f, readFloat f, 0]
		for face = 1 to faceCount do
		(
			a = (readLong f #unsigned) + 1
			b = (readLong f #unsigned) + 1
			c = (readLong f #unsigned) + 1
			faces[face] = [a, b, c]
		)
		faceMats = undefined
		if matIndex < 0 and faceCount > 0 do
		(
			faceMats = #()
			faceMats.count = faceCount
			for face = 1 to faceCount do faceMats[face] = readLong f
		)
		meshes[i] = GlbMeshDef positions:positions normals:normals uvs:uvs faces:faces matIndex:matIndex faceMats:faceMats
		if (mod i 10) == 0 or i == count do
			format "Read mesh % of % (% verts)\n" i count vertCount
	)
	meshes
)

fn glbFinishMesh obj def materials =
(
	local v = 0
	local face = 0
	local used = #()
	local slot = 0
	local mm = undefined
	local id = 0
	if def.uvs.count > 0 do
	(
		try
		(
			meshop.setNumMaps obj 2
			meshop.setMapSupport obj 1 true
			meshop.setNumMapVerts obj 1 def.uvs.count
			meshop.setNumMapFaces obj 1 def.faces.count
			for v = 1 to def.uvs.count do meshop.setMapVert obj 1 v def.uvs[v]
			for face = 1 to def.faces.count do meshop.setMapFace obj 1 face def.faces[face]
		)
		catch ()
	)
	for v = 1 to def.normals.count do setNormal obj v def.normals[v]
	for face = 1 to def.faces.count do setFaceSmoothGroup obj face 1
	update obj
	if def.matIndex >= 0 then
	(
		-- Material is assigned by the caller once the material list is in scope.
	)
	else if def.faceMats != undefined do
	(
		for id in def.faceMats do
		(
			if id >= 0 and (findItem used id) == 0 do append used id
		)
		if materials != undefined and used.count > 0 do
		(
			mm = Multimaterial numsubs:used.count
			mm.name = obj.name + "_materials"
			for slot = 1 to used.count do
			(
				if used[slot] >= 0 and used[slot] < materials.count do mm[slot] = materials[used[slot] + 1]
			)
			obj.material = mm
			for face = 1 to def.faceMats.count do
			(
				slot = findItem used def.faceMats[face]
				if slot > 0 do setFaceMatID obj face slot
			)
			update obj
		)
	)
)

fn glbLocalTM posq rotq scl =
(
	-- Max turns a quaternion into the opposite matrix. Passing the opposite
	-- quaternion puts the sunroof frame and the boot light back where the
	-- GLB has them. A half turn is its own opposite, so the doors stay put.
	local turned = quat (-rotq.x) (-rotq.y) (-rotq.z) rotq.w
	(scaleMatrix scl) * (turned as matrix3) * (transMatrix posq)
)

fn glbApplyTM obj tm =
(
	if obj.parent != undefined then obj.transform = tm * obj.parent.transform
	else obj.transform = tm
)

fn glbSetLocal obj parentObj posq rotq scl =
(
	if parentObj != undefined do obj.parent = parentObj
	glbApplyTM obj (glbLocalTM posq rotq scl)
)

fn glbMirrored scl =
(
	scl.x < 0 or scl.y < 0 or scl.z < 0
)

fn glbKey obj pose path frame x y z w pivot =
(
	local mirrored = false
	if path == 0 then pose.pos = pivot
	else if path == 1 then pose.rot = quat x y z w
	else
	(
		-- Scale channels on this kind of file hold one value. Keying them
		-- again rebuilds the turn and can flip a mirrored part.
		if (abs (pose.scl.x - x) < 0.0001) and (abs (pose.scl.y - y) < 0.0001) and (abs (pose.scl.z - z) < 0.0001) do return OK
		pose.scl = [x, y, z]
	)
	mirrored = glbMirrored pose.scl
	-- A mirrored scale has to stay on the matrix. Everything else is keyed
	-- as a quaternion. Max's Euler conversion reverses the door swing.
	-- The position is set after the turn so the pivot does not orbit away.
	if path == 1 and not mirrored then
	(
		if classof obj.rotation.controller != TCB_rotation do
			obj.rotation.controller = TCB_rotation()
		animate on
		(
			at time frame
			(
				in coordsys parent
				(
					obj.rotation = pose.rot * (quat 0 0 0.02 0.9998)
					obj.rotation = pose.rot
					obj.pos = pivot
				)
			)
		)
	)
	else if path == 0 then
	(
		animate on
		(
			at time frame
			(
				in coordsys parent
				(
					obj.pos = pivot + [0.01, 0, 0]
					obj.pos = pivot
				)
			)
		)
	)
	else if path == 2 and not mirrored then
	(
		animate on
		(
			at time frame
			(
				in coordsys parent
				(
					obj.scale = pose.scl + [0.01, 0, 0]
					obj.scale = pose.scl
				)
			)
		)
	)
	else
	(
		animate on
		(
			at time frame
			(
				glbApplyTM obj (glbLocalTM (pivot + [0.01, 0, 0]) pose.rot pose.scl)
				glbApplyTM obj (glbLocalTM pivot pose.rot pose.scl)
			)
		)
	)
	OK
)

fn glbPosAt chan frame rest units =
(
	local i = 0
	local u = 0.0
	local a = [0, 0, 0]
	local b = [0, 0, 0]
	if chan == undefined or chan.frames.count == 0 do return rest
	if frame < chan.frames[1] - 0.001 do return rest
	if frame <= chan.frames[1] + 0.001 do return [chan.xs[1], chan.ys[1], chan.zs[1]] * units
	if frame >= chan.frames[chan.frames.count] - 0.001 do
		return [chan.xs[chan.frames.count], chan.ys[chan.frames.count], chan.zs[chan.frames.count]] * units
	for i = 1 to chan.frames.count - 1 do
	(
		if frame >= chan.frames[i] and frame <= chan.frames[i + 1] + 0.0001 do
		(
			a = [chan.xs[i], chan.ys[i], chan.zs[i]] * units
			b = [chan.xs[i + 1], chan.ys[i + 1], chan.zs[i + 1]] * units
			if chan.stepFlag != 0 or (chan.frames[i + 1] - chan.frames[i]) <= 0.0001 do return a
			u = (frame - chan.frames[i]) / (chan.frames[i + 1] - chan.frames[i])
			return a + (b - a) * u
		)
	)
	rest
)

fn glbStep obj path =
(
	local ctrl = undefined
	try
	(
		if path == 0 then ctrl = obj.position.controller
		else if path == 1 then ctrl = obj.rotation.controller
		else ctrl = obj.scale.controller
		if ctrl != undefined and ctrl.keys != undefined do
		(
			for k in ctrl.keys do
			(
				k.inTangentType = #step
				k.outTangentType = #step
			)
		)
	)
	catch ()
)

fn glbPlayChan nodes poses chan units started trans =
(
	local k = 0
	local obj = undefined
	local pose = undefined
	local pivot = [0, 0, 0]
	local src = undefined
	if chan.nodeIndex < 0 or chan.nodeIndex >= nodes.count do return false
	obj = nodes[chan.nodeIndex + 1]
	pose = poses[chan.nodeIndex + 1]
	if obj == undefined or pose == undefined do return false
	src = trans[chan.nodeIndex + 1]
	for k = 1 to chan.frames.count do
	(
		if chan.path == 0 then pivot = [chan.xs[k], chan.ys[k], chan.zs[k]] * units
		else if src != undefined then pivot = glbPosAt src chan.frames[k] started[chan.nodeIndex + 1] units
		else pivot = pose.pos
		glbKey obj pose chan.path chan.frames[k] chan.xs[k] chan.ys[k] chan.zs[k] chan.ww[k] pivot
	)
	if chan.stepFlag != 0 do glbStep obj chan.path
	true
)

fn glbApplyClip nodes poses chans units =
(
	local i = 0
	local chan = undefined
	local trans = #()
	local started = #()
	trans.count = poses.count
	started.count = poses.count
	for i = 1 to poses.count do started[i] = [poses[i].pos.x, poses[i].pos.y, poses[i].pos.z]
	for chan in chans do
	(
		if chan.path == 0 and chan.nodeIndex >= 0 and chan.nodeIndex < trans.count do
			trans[chan.nodeIndex + 1] = chan
	)
	for chan in chans do if chan.path == 0 do glbPlayChan nodes poses chan units started trans
	for chan in chans do if chan.path == 1 do glbPlayChan nodes poses chan units started trans
	for chan in chans do if chan.path == 2 do glbPlayChan nodes poses chan units started trans
	OK
)

fn glbFillMaterialSlots objs =
(
	-- Same result as the eyedropper: the material on the object goes into a
	-- sample slot, and a material already in a slot is not added again.
	-- A multi/sub object is only a list, so each material inside it gets the slot.
	local picked = #()
	local obj = undefined
	local mat = undefined
	local sub = undefined
	local index = 0
	local slot = 1
	local placed = false
	local leftOut = 0
	for obj in objs where obj != undefined and obj.material != undefined do
	(
		if classof obj.material == Multimaterial then
		(
			for index = 1 to obj.material.numsubs do
			(
				sub = obj.material[index]
				if sub != undefined and (findItem picked sub) == 0 do append picked sub
			)
		)
		else if (findItem picked obj.material) == 0 do append picked obj.material
	)
	for mat in picked do
	(
		if slot > 24 then leftOut += 1
		else
		(
			placed = false
			try
			(
				medit.PutMtlToMtlEditor mat slot
				placed = true
			)
			catch ()
			if placed then slot += 1 else leftOut += 1
		)
	)
	if slot > 1 do
	(
		try
		(
			MatEditor.mode = #basic
			MatEditor.Open()
			activeMeditSlot = 1
			medit.UpdateMtlEditorBrackets()
		)
		catch ()
		if leftOut > 0 then
			format "Compact material editor holds 24 materials. % more did not fit.\n" leftOut
		else
			format "Put % materials into the compact material editor.\n" (slot - 1)
	)
)

fn glbFillBabylonGroups names starts ends nodeLists nodes =
(
	-- The Babylon exporter reads these groups when it writes a glTF.
	-- Setting the frame properties directly does not stick, so the
	-- exporter's own time-range call is used.
	local manager = undefined
	local animGroup = undefined
	local index = 0
	local nodeId = 0
	local obj = undefined
	local startFrame = 0
	local endFrame = 0
	local added = 0
	local safeName = ""
	local storedName = ""
	if names.count == 0 do return OK
	try (manager = dotNetObject "Max2Babylon.MaxScriptManager")
	catch
	(
		try
		(
			dotNet.loadAssembly ((getDir #maxRoot) + "bin\\assemblies\\Max2Babylon.dll")
			manager = dotNetObject "Max2Babylon.MaxScriptManager"
		)
		catch
		(
			print "Babylon animation groups were not added. The Babylon exporter is not available in this 3ds Max."
			return false
		)
	)
	for index = 1 to names.count do
	(
		try
		(
			animGroup = manager.CreateAnimationGroup()
			startFrame = (starts[index] + 0.5) as integer
			endFrame = (ends[index] + 0.5) as integer
			if endFrame <= startFrame do endFrame = startFrame + 1
			-- Time and nodes have to be stored before the rename. A later
			-- save still has the old name and would put that name back.
			manager.SetAnimationGroupTimeRange animGroup startFrame endFrame
			for nodeId in nodeLists[index] do
			(
				if nodeId >= 0 and nodeId < nodes.count do
				(
					obj = nodes[nodeId + 1]
					if obj != undefined do manager.AddNodeInAnimationGroup animGroup obj.handle
				)
			)
			safeName = substituteString names[index] ";" "_"
			safeName = substituteString safeName "=" "_"
			storedName = manager.RenameAnimationGroup animGroup safeName
			added += 1
			format "Babylon animation group % : frames % to %\n" storedName startFrame endFrame
		)
		catch
		(
			format "Could not add Babylon animation group %\n" names[index]
		)
	)
	if added > 0 do format "Added % Babylon animation groups.\n" added
	OK
)

fn glbBindTM bind units =
(
	local c0 = [bind[1], bind[2], bind[3]]
	local c1 = [bind[5], bind[6], bind[7]]
	local c2 = [bind[9], bind[10], bind[11]]
	local t = [bind[13], bind[14], bind[15]] * units
	matrix3 c0 c1 c2 t
)

fn glbReadSkins f =
(
	local skins = #()
	local skinCount = 0
	local skinIndex = 0
	local jointCount = 0
	local meshCount = 0
	local jointIndex = 0
	local meshIndex = 0
	local nodeIndex = 0
	local vertCount = 0
	local influenceCount = 0
	local influence = 0
	local bind = #()
	local joints = #()
	local meshes = #()
	local weights = #()
	local row = #()
	local b = 0
	skinCount = readLong f #unsigned
	skins.count = skinCount
	for skinIndex = 1 to skinCount do
	(
		jointCount = readLong f #unsigned
		joints = #()
		joints.count = jointCount
		for jointIndex = 1 to jointCount do
		(
			nodeIndex = readLong f
			bind = #()
			bind.count = 16
			for b = 1 to 16 do bind[b] = readFloat f
			joints[jointIndex] = GlbSkinJoint nodeIndex:nodeIndex bind:bind
		)
		meshCount = readLong f #unsigned
		meshes = #()
		meshes.count = meshCount
		for meshIndex = 1 to meshCount do
		(
			nodeIndex = readLong f
			local meshSlot = readLong f
			vertCount = readLong f #unsigned
			weights = #()
			weights.count = vertCount
			for vert = 1 to vertCount do
			(
				influenceCount = readByte f #unsigned
				row = #()
				for influence = 1 to influenceCount do
				(
					local jointSlot = readShort f #unsigned
					local weight = readFloat f
					append row #(jointSlot, weight)
				)
				weights[vert] = row
			)
			meshes[meshIndex] = GlbSkinMesh nodeIndex:nodeIndex meshIndex:meshSlot weights:weights
		)
		skins[skinIndex] = GlbSkin joints:joints meshes:meshes
	)
	skins
)

fn glbUniqueMesh nodes nodeIndex =
(
	local obj = nodes[nodeIndex + 1]
	local copies = #()
	local copyObj = undefined
	if obj == undefined do return obj
	InstanceMgr.GetInstances obj &copies
	if copies.count > 1 do
	(
		copyObj = copy obj
		copyObj.name = obj.name
		copyObj.parent = obj.parent
		copyObj.transform = obj.transform
		nodes[nodeIndex + 1] = copyObj
		delete obj
		obj = copyObj
	)
	obj
)

fn glbApplySkins nodes skins units poses =
(
	local skinIndex = 0
	local meshIndex = 0
	local jointIndex = 0
	local skinItem = undefined
	local joint = undefined
	local meshSkin = undefined
	local obj = undefined
	local bone = undefined
	local skinMod = undefined
	local vertCount = 0
	local vert = 0
	local row = #()
	local boneIds = #()
	local boneWeights = #()
	local started = timestamp()
	local skinnedNodes = #()
	if skins == undefined or skins.count == 0 do return skinnedNodes
	for skinIndex = 1 to skins.count do
	(
		skinItem = skins[skinIndex]
		for meshIndex = 1 to skinItem.meshes.count do
		(
			meshSkin = skinItem.meshes[meshIndex]
			if meshSkin.nodeIndex >= 0 and meshSkin.nodeIndex < nodes.count do
			(
				obj = glbUniqueMesh nodes meshSkin.nodeIndex
				if obj != undefined do
				(
					obj.parent = undefined
					obj.transform = matrix3 1
					append skinnedNodes meshSkin.nodeIndex
				)
			)
		)
		for jointIndex = 1 to skinItem.joints.count do
		(
			joint = skinItem.joints[jointIndex]
			if joint.nodeIndex >= 0 and joint.nodeIndex < nodes.count do
			(
				bone = nodes[joint.nodeIndex + 1]
				if bone != undefined do bone.transform = glbBindTM joint.bind units
			)
		)
		for meshIndex = 1 to skinItem.meshes.count do
		(
			meshSkin = skinItem.meshes[meshIndex]
			if meshSkin.nodeIndex < 0 or meshSkin.nodeIndex >= nodes.count do continue
			obj = nodes[meshSkin.nodeIndex + 1]
			if obj == undefined do continue
			skinMod = Skin()
			addModifier obj skinMod
			select obj
			max modify mode
			modPanel.setCurrentObject skinMod
			for jointIndex = 1 to skinItem.joints.count do
			(
				joint = skinItem.joints[jointIndex]
				if joint.nodeIndex >= 0 and joint.nodeIndex < nodes.count do
				(
					bone = nodes[joint.nodeIndex + 1]
					if bone != undefined do
						skinOps.addBone skinMod bone (if jointIndex == skinItem.joints.count then 1 else 0)
				)
			)
			update obj
			vertCount = 0
			try (vertCount = skinOps.GetNumberVertices skinMod) catch (vertCount = 0)
			if vertCount != meshSkin.weights.count do
				format "Skin vertex count is %; expected %.\n" vertCount meshSkin.weights.count
			if vertCount == meshSkin.weights.count do
			(
				for vert = 1 to vertCount do
				(
					row = meshSkin.weights[vert]
					boneIds = #()
					boneWeights = #()
					for influence in row do
					(
						append boneIds (influence[1] + 1)
						append boneWeights influence[2]
					)
					if boneIds.count > 0 do
						skinOps.ReplaceVertexWeights skinMod vert boneIds boneWeights
				)
			)
		)
	)
	for i = 1 to nodes.count do
	(
		if (findItem skinnedNodes (i - 1)) == 0 do
		(
			local parentObj = nodes[i].parent
			glbSetLocal nodes[i] parentObj poses[i].pos poses[i].rot poses[i].scl
		)
	)
	format "Skin step % s\n" (((timestamp()) - started) / 1000.0)
	skinnedNodes
)

fn glbBuild =
(
	local scriptFile = getThisScriptFilename()
	local folder = ""
	local stem = ""
	local binPath = ""
	local f = undefined
	local magic = ""
	local i = 0
	local version = 0
	local nodeCount = 0
	local meshCount = 0
	local materialCount = 0
	local clipCount = 0
	local fps = 30
	local units = 1.0
	local meshes = #()
	local owners = #()
	local nodes = #()
	local name = ""
	local parentIndex = 0
	local meshIndex = 0
	local px = 0.0
	local py = 0.0
	local pz = 0.0
	local qx = 0.0
	local qy = 0.0
	local qz = 0.0
	local qw = 1.0
	local sx = 1.0
	local sy = 1.0
	local sz = 1.0
	local obj = undefined
	local parentObj = undefined
	local def = undefined
	local clipName = ""
	local clipStart = 0.0
	local clipEnd = 0.0
	local channelCount = 0
	local channel = 0
	local nodeIndex = 0
	local path = 0
	local stepFlag = 0
	local keyCount = 0
	local keyIndex = 0
	local frame = 0.0
	local rangeStart = 0.0
	local rangeEnd = 0.0
	local anyClip = false
	local probe = undefined
	local x = 0.0
	local y = 0.0
	local z = 0.0
	local w = 1.0
	local clipChans = #()
	local chan = undefined
	local groupNames = #()
	local groupStarts = #()
	local groupEnds = #()
	local groupNodes = #()
	local groupNode = #()
	local skins = #()
	local skinCount = 0
	local clips = #()
	local clip = undefined
	local skinnedNodes = #()
	local joint = undefined
	local skinItem = undefined

	if scriptFile == undefined or scriptFile == "" then
	(
		print "Save this script next to the .bin file, then run it."
		return false
	)
	folder = getFilenamePath scriptFile
	stem = getFilenameFile scriptFile
	binPath = folder + stem + ".bin"
	f = fopen binPath "rb"
	if f == undefined then
	(
		print ("Could not open the scene file. Keep the .bin next to this script: " + binPath)
		return false
	)

	print "Adding the GLB to the current scene. Existing objects stay."
	glbPoses = #()
	try (probe = glTFMaterial()) catch (probe = undefined)
	glbUseGltf = probe != undefined
	probe = undefined
	if glbUseGltf then
		print "Materials are glTF Materials."
	else
		print "glTF Material is not loaded. Materials were built as Physical Materials."

	units = glbMetresToUnits()
	format "1 metre = % units\n" units
	magic = ""
	for i = 1 to 8 do magic += bit.intAsChar (readByte f #unsigned)
	if magic != "GLBMAX01" then
	(
		print "This is not a GLB Max scene file."
		fclose f
		return false
	)
	version = readLong f #unsigned
	nodeCount = readLong f #unsigned
	meshCount = readLong f #unsigned
	materialCount = readLong f #unsigned
	clipCount = readLong f #unsigned
	fps = readLong f #unsigned
	if version != 2 then
	(
		print "This scene file is from a different version of the converter."
		fclose f
		return false
	)
	frameRate = fps
	glbMaterials = #()
	glbMaterials.count = materialCount
	for i = 1 to materialCount do glbMaterials[i] = glbReadMaterial f
	meshes = glbReadMeshes f meshCount units
	owners = #()
	owners.count = meshCount
	nodes = #()
	nodes.count = nodeCount
	for i = 1 to nodeCount do
	(
		name = glbReadString f
		parentIndex = readLong f
		meshIndex = readLong f
		px = readFloat f
		py = readFloat f
		pz = readFloat f
		qx = readFloat f
		qy = readFloat f
		qz = readFloat f
		qw = readFloat f
		sx = readFloat f
		sy = readFloat f
		sz = readFloat f
		obj = undefined
		def = undefined
		if meshIndex >= 0 and meshIndex < meshes.count do def = meshes[meshIndex + 1]
		if def != undefined and def.faces.count > 0 then
		(
			if owners[meshIndex + 1] == undefined then
			(
				obj = mesh name:name vertices:def.positions faces:def.faces
				glbFinishMesh obj def glbMaterials
				if def.matIndex >= 0 and def.matIndex < glbMaterials.count do
					obj.material = glbMaterials[def.matIndex + 1]
				owners[meshIndex + 1] = obj
			)
			else
			(
				obj = instance owners[meshIndex + 1]
				obj.name = name
			)
		)
		else
		(
			obj = Dummy()
			obj.name = name
			-- Display size only. Half a metre on screen, in the scene's units.
			obj.boxsize = [0.5, 0.5, 0.5] * units
		)
		-- Keep the GLB name even when another object already uses it.
		obj.name = name
		parentObj = undefined
		if parentIndex >= 0 and parentIndex < nodes.count do parentObj = nodes[parentIndex + 1]
		glbSetLocal obj parentObj ([px, py, pz] * units) (quat qx qy qz qw) [sx, sy, sz]
		nodes[i] = obj
		glbPoses[i] = GlbPose pos:([px, py, pz] * units) rot:(quat qx qy qz qw) scl:[sx, sy, sz]
		if (mod i 25) == 0 or i == nodeCount do
			format "Placed object % of %\n" i nodeCount
	)

	rangeStart = 0.0
	rangeEnd = 0.0
	anyClip = false
	clips = #()
	for i = 1 to clipCount do
	(
		clipName = glbReadString f
		clipStart = readFloat f
		clipEnd = readFloat f
		channelCount = readLong f #unsigned
		anyClip = true
		if i == 1 then rangeStart = clipStart else ()
		if clipEnd > rangeEnd do rangeEnd = clipEnd
		format "% : frames % to %\n" clipName clipStart clipEnd
		clipChans = #()
		for channel = 1 to channelCount do
		(
			nodeIndex = readLong f
			path = readByte f #unsigned
			stepFlag = readByte f #unsigned
			keyCount = readLong f #unsigned
			chan = GlbChan nodeIndex:nodeIndex path:path stepFlag:stepFlag frames:#() xs:#() ys:#() zs:#() ww:#()
			for keyIndex = 1 to keyCount do
			(
				frame = readFloat f
				x = readFloat f
				y = readFloat f
				z = readFloat f
				w = 1.0
				if path == 1 do w = readFloat f
				append chan.frames frame
				append chan.xs x
				append chan.ys y
				append chan.zs z
				append chan.ww w
			)
			append clipChans chan
		)
		append clips (GlbClip name:clipName start:clipStart end:clipEnd chans:clipChans)
	)
	skins = #()
	try (skins = glbReadSkins f) catch (skins = #())
	skinnedNodes = glbApplySkins nodes skins units glbPoses
	for clip in clips do
	(
		glbApplyClip nodes glbPoses clip.chans units
		groupNode = #()
		for chan in clip.chans do
		(
			if chan.nodeIndex >= 0 and (findItem groupNode chan.nodeIndex) == 0 do append groupNode chan.nodeIndex
		)
		for skinItem in skins do
		(
			for joint in skinItem.joints do
			(
				if joint.nodeIndex >= 0 and (findItem groupNode joint.nodeIndex) == 0 do append groupNode joint.nodeIndex
			)
		)
		append groupNames clip.name
		append groupStarts clip.start
		append groupEnds clip.end
		append groupNodes groupNode
	)
	if anyClip do animationRange = interval rangeStart rangeEnd
	sliderTime = 0f
	fclose f
	print ("Added " + (nodeCount as string) + " objects from " + stem + ".")
	print "Frame 0 is the start. Later clips follow on this timeline."
	glbFillMaterialSlots nodes
	glbFillBabylonGroups groupNames groupStarts groupEnds groupNodes nodes
	true
)

with redraw off
(
	with undo off
	(
		glbBuild()
	)
)
"""


def write_maxscript(path, original_names=None):
    source = SCRIPT if not original_names else _script_with_original_names(original_names)
    text = source.replace("\n", "\r\n")
    if not text.endswith("\r\n"):
        text += "\r\n"
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        handle.write(text)


def _script_with_original_names(original_names):
    """Keep the checked build rules. Only add the original GLB name as a user property."""
    listed = ", ".join(_ms_string(name) for name in original_names)
    needle = "\tnodes = #()\n\tnodes.count = nodeCount\n"
    insert = needle + "\tlocal glbOriginalNames = #(" + listed + ")\n"
    if needle not in SCRIPT:
        return SCRIPT
    text = SCRIPT.replace(needle, insert, 1)
    mark = "\t\tobj.name = name\n\t\tparentObj = undefined\n"
    prop = (
        "\t\tobj.name = name\n"
        "\t\tif glbOriginalNames != undefined and i <= glbOriginalNames.count do\n"
        "\t\t\ttry (setUserProp obj \"glb_original_name\" glbOriginalNames[i]) catch ()\n"
        "\t\tparentObj = undefined\n"
    )
    if mark not in text:
        return SCRIPT
    return text.replace(mark, prop, 1)


def _ms_string(value):
    text = str(value).replace("\\", "\\\\").replace("\"", "\\\"").replace("\r", " ").replace("\n", " ")
    return "\"" + text + "\""


def ms_float(value):
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    if "." not in text:
        text += ".0"
    return text
