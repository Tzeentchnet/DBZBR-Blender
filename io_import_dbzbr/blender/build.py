"""Build Blender objects (armature, meshes, scene hierarchy) from a Model."""

import math

import bpy
import numpy as np
from mathutils import Matrix

from .materials import MaterialBuilder

# Game space is Y-up, Blender is Z-up: (x, y, z) -> (x, -z, y)
AXIS = np.array([[1.0, 0.0, 0.0],
                 [0.0, 0.0, -1.0],
                 [0.0, 1.0, 0.0]])
AXIS4 = np.eye(4)
AXIS4[:3, :3] = AXIS
# Game joints point down their -X axis; Blender bones point down +Y.
# Bone matrix = joint matrix * BONE_AXIS  (rotation of +90 deg about Z)
BONE_AXIS = np.array([[0.0, -1.0, 0.0, 0.0],
                      [1.0, 0.0, 0.0, 0.0],
                      [0.0, 0.0, 1.0, 0.0],
                      [0.0, 0.0, 0.0, 1.0]])


def to_blender_matrix(row_major_game):
    """Row-vector game matrix -> column-vector Blender (Z-up) matrix."""
    return AXIS4 @ row_major_game.T @ AXIS4.T


def np_to_matrix(m):
    return Matrix([list(r) for r in m])


def link(obj, collection):
    collection.objects.link(obj)


# --------------------------------------------------------------------------
# armature
# --------------------------------------------------------------------------

def build_armature(model, collection, name, scale=1.0):
    bones = model.bones
    arm = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, arm)
    link(obj, collection)
    arm.display_type = "STICK"
    obj.show_in_front = True

    view_layer = bpy.context.view_layer
    prev_active = view_layer.objects.active
    view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = []
    world = []
    for b in bones:
        m = AXIS4 @ b.abs.T @ BONE_AXIS
        m[:3, 3] *= scale
        world.append(m)
    for b, m in zip(bones, world):
        eb = arm.edit_bones.new(b.name)
        # length: distance to the nearest child, else a short default
        lengths = [np.linalg.norm(world[c][:3, 3] - m[:3, 3]) for c in b.children]
        lengths = [l for l in lengths if l > 1e-4]
        length = min(lengths) if lengths else 0.03 * scale
        length = max(length, 0.005 * scale)
        eb.head = (0.0, 0.0, 0.0)
        eb.tail = (0.0, length, 0.0)
        eb.matrix = np_to_matrix(m)
        ebones.append(eb)
    for b, eb in zip(bones, ebones):
        if b.parent >= 0:
            eb.parent = ebones[b.parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    view_layer.objects.active = prev_active

    # keep the game rest data for animation import
    for b in bones:
        pb = arm.bones[b.name]
        pb["dbzbr_rel"] = [float(x) for x in b.rel.ravel()]
    obj["dbzbr_scale"] = scale
    obj["dbzbr_model"] = model.name
    for pb in obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
    return obj


# --------------------------------------------------------------------------
# meshes
# --------------------------------------------------------------------------

def _scene_parent_map(model):
    by_path = {n.path: n for n in model.nodes}
    return by_path


def node_world_matrix(node, by_path):
    """Accumulated row-vector matrix of a scene node."""
    m = np.eye(4)
    seen = set()
    while node is not None and node.path not in seen:
        seen.add(node.path)
        if node.matrix is not None:
            m = m @ node.matrix
        node = by_path.get(node.parent)
    return m


def group_parts(model):
    """[(object_name, shape_node_or_None, [(part_name, mesh_node)])]."""
    by_path = _scene_parent_map(model)
    groups = {}
    order = []
    used = set()
    for n in model.nodes:
        if n.kind != "mesh" or not model.has_part(n.target):
            continue
        key = n.parent or n.path
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((n.target, n))
        used.add(n.target)
    out = [(k.rsplit("|", 1)[-1] or k, by_path.get(k), groups[k]) for k in order]
    # parts not referenced by the scene graph
    for pn in model.part_names:
        if pn not in used:
            out.append((pn.split(":", 1)[0], None, [(pn, None)]))
    return out


def build_mesh(model, obj_name, parts, matb, scale=1.0, flip_v=True, bone_names=None):
    """Merge several VBUF parts into one Blender mesh with material slots."""
    datas = [model.part(pn) for pn, _ in parts]
    datas_nodes = [(d, n) for d, (_pn, n) in zip(datas, parts) if d.vertex_count and len(d.triangles)]
    if not datas_nodes:
        return None
    me = bpy.data.meshes.new(obj_name)

    pos, nrm, tris, mat_idx = [], [], [], []
    offset = 0
    uv_sets = []
    for d, _n in datas_nodes:
        for name, _uv in d.uvs:
            if name not in uv_sets:
                uv_sets.append(name)
    col_sets = []
    for d, _n in datas_nodes:
        for name, _c in d.colors:
            if name not in col_sets:
                col_sets.append(name)

    for slot, (d, n) in enumerate(datas_nodes):
        pos.append(d.positions)
        nrm.append(d.normals if d.normals is not None else np.zeros_like(d.positions))
        tris.append(d.triangles + offset)
        mat_idx.append(np.full(len(d.triangles), slot, np.int32))
        offset += d.vertex_count
        mname = d.material
        links = None
        if n is not None and n.material is not None:
            mname = n.material[0] or mname
            links = n.material[1]
        me.materials.append(matb.get(mname, links))

    P = np.concatenate(pos) @ AXIS.T * scale
    N = np.concatenate(nrm) @ AXIS.T
    T = np.concatenate(tris)
    M = np.concatenate(mat_idx)
    nv, nt = len(P), len(T)

    me.vertices.add(nv)
    me.vertices.foreach_set("co", P.astype(np.float32).ravel())
    me.loops.add(nt * 3)
    me.loops.foreach_set("vertex_index", T.astype(np.int32).ravel())
    me.polygons.add(nt)
    me.polygons.foreach_set("loop_start", (np.arange(nt, dtype=np.int32) * 3))
    me.polygons.foreach_set("material_index", M)
    me.polygons.foreach_set("use_smooth", np.ones(nt, dtype=bool))
    loop_v = T.ravel()

    for name in uv_sets:
        uv = np.zeros((nv, 2), np.float32)
        start = 0
        for d, _n in datas_nodes:
            for sn, arr in d.uvs:
                if sn == name:
                    uv[start:start + d.vertex_count] = arr
            start += d.vertex_count
        if flip_v:
            uv[:, 1] = 1.0 - uv[:, 1]
        layer = me.uv_layers.new(name=name)
        layer.data.foreach_set("uv", uv[loop_v].ravel())

    for name in col_sets:
        col = np.ones((nv, 4), np.float32)
        start = 0
        for d, _n in datas_nodes:
            for sn, arr in d.colors:
                if sn == name:
                    col[start:start + d.vertex_count] = arr.astype(np.float32) / 255.0
            start += d.vertex_count
        attr = me.color_attributes.new(name=name, type="BYTE_COLOR", domain="POINT")
        attr.data.foreach_set("color", col.ravel())

    me.update()
    me.validate(clean_customdata=False)
    if len(me.vertices) == nv and np.any(N):
        lens = np.linalg.norm(N, axis=1, keepdims=True)
        N = np.where(lens > 1e-8, N / np.maximum(lens, 1e-8), 0.0)
        me.normals_split_custom_set_from_vertices(N.astype(np.float32))

    obj = bpy.data.objects.new(obj_name, me)

    # skin weights
    if bone_names:
        _assign_weights(obj, datas_nodes, bone_names)
    return obj


def _assign_weights(obj, datas_nodes, bone_names):
    J, W, idx = [], [], []
    start = 0
    for d, _n in datas_nodes:
        if d.joints is not None and d.weights is not None:
            k = min(d.joints.shape[1], d.weights.shape[1])
            J.append(d.joints[:, :k])
            W.append(d.weights[:, :k])
            idx.append(np.arange(start, start + d.vertex_count))
        start += d.vertex_count
    if not J:
        return
    k = min(j.shape[1] for j in J)
    J = np.concatenate([j[:, :k] for j in J]).astype(np.int64)
    W = np.concatenate([w[:, :k] for w in W]).astype(np.float64)
    V = np.repeat(np.concatenate(idx)[:, None], k, 1)
    keep = W > 1e-6
    J, W, V = J[keep], np.round(W[keep], 5), V[keep]
    groups = {}
    for b in np.unique(J):
        if 0 <= b < len(bone_names):
            groups[b] = obj.vertex_groups.new(name=bone_names[b])
    # one add() call per (bone, weight) pair
    order = np.lexsort((W, J))
    J, W, V = J[order], W[order], V[order]
    brk = np.flatnonzero((np.diff(J) != 0) | (np.diff(W) != 0)) + 1
    for s, e in zip(np.r_[0, brk], np.r_[brk, len(J)]):
        g = groups.get(int(J[s]))
        if g is not None:
            g.add(V[s:e].tolist(), float(W[s]), "REPLACE")


# --------------------------------------------------------------------------
# full model
# --------------------------------------------------------------------------

def import_model(model, context, options):
    """Create a collection with armature + meshes for a Model."""
    scale = options.get("scale", 1.0)
    root_coll = options.get("collection") or context.scene.collection
    coll = bpy.data.collections.new(model.name)
    root_coll.children.link(coll)
    if options.get("hide_collection"):
        coll.hide_viewport = True
        coll.hide_render = True

    arm_obj = None
    bone_names = None
    if model.bones and options.get("armature", True):
        arm_obj = build_armature(model, coll, model.name + "_rig", scale)
        bone_names = [b.name for b in model.bones]

    matb = MaterialBuilder(model, pack_images=options.get("pack_images", True))
    by_path = _scene_parent_map(model)
    hide_hidden = options.get("hide_hidden", True)
    skip_layers = [s.lower() for s in options.get("skip_layers", ())]
    hide_layers = [s.lower() for s in options.get("hide_layers", ())]
    layer_colls = {}

    created = []
    for obj_name, shape_node, parts in group_parts(model):
        first_node = parts[0][1]
        layer = (first_node.layer if first_node is not None else "") or \
                (shape_node.layer if shape_node is not None else "")
        if layer and any(s in layer.lower() for s in skip_layers):
            continue
        obj = build_mesh(model, obj_name, parts, matb, scale,
                         flip_v=options.get("flip_v", True), bone_names=bone_names)
        if obj is None:
            continue
        target = coll
        if layer and options.get("layer_collections", True):
            if layer not in layer_colls:
                lc = bpy.data.collections.new(layer)
                coll.children.link(lc)
                layer_colls[layer] = lc
                if any(s in layer.lower() for s in hide_layers):
                    lc.hide_viewport = True
                    lc.hide_render = True
            target = layer_colls[layer]
        link(obj, target)
        node = shape_node or first_node
        if node is not None:
            wm = node_world_matrix(node, by_path)
            if not np.allclose(wm, np.eye(4)):
                bm = to_blender_matrix(wm)
                bm[:3, 3] *= scale
                obj.matrix_world = np_to_matrix(bm)
            obj["dbzbr_path"] = node.path
            hidden = any(n is not None and n.hidden for _pn, n in parts) or \
                (shape_node is not None and _hidden_chain(shape_node, by_path))
            if hidden and hide_hidden:
                obj.hide_set(True) if obj.name in context.view_layer.objects else None
                obj.hide_viewport = False
                obj.hide_render = True
                obj["dbzbr_hidden"] = True
        if arm_obj is not None and len(obj.vertex_groups):
            mw = obj.matrix_world.copy()
            obj.parent = arm_obj
            obj.matrix_world = mw
            mod = obj.modifiers.new("Armature", "ARMATURE")
            mod.object = arm_obj
        created.append(obj)

    if options.get("vertex_colors", True):
        apply_vertex_colors(created, options.get("vertex_color_scale", 2.0))

    if options.get("locators", True):
        created += build_locators(model, coll, by_path, scale)
    if options.get("cameras", True):
        from .cameras import build_stage_cameras
        created += build_stage_cameras(model, coll, context, scale,
                                       sequence=options.get("camera_sequence", True),
                                       lens=options.get("camera_lens", 35.0))

    if not created and arm_obj is None:
        root_coll.children.unlink(coll)
        bpy.data.collections.remove(coll)
        return None, None, []

    for obj in created:
        if obj.get("dbzbr_hidden"):
            try:
                obj.hide_set(True)
            except RuntimeError:
                pass
    return coll, arm_obj, created


def apply_vertex_colors(objects, scale=2.0):
    """Modulate materials by the mesh's first vertex colour set.

    Stage shaders multiply the texture by vertex colour where 0.5 is neutral
    (hence ``scale`` = 2) and multiply texture alpha by vertex alpha; fog
    cards, decal edges and baked lighting depend on it. Only materials whose
    every user has a colour set are changed; meshes get their first set as
    the render colour attribute, which the node reads by an empty name.
    """
    users = {}
    for obj in objects:
        if obj.type != "MESH":
            continue
        me = obj.data
        for slot in obj.material_slots:
            if slot.material is not None:
                users.setdefault(slot.material, []).append(me)
    for mat, meshes in users.items():
        if mat.get("dbzbr_vcol") or not all(len(me.color_attributes) for me in meshes):
            continue
        alpha_used = False
        for me in meshes:
            me.color_attributes.render_color_index = 0
            me.color_attributes.active_color_index = 0
            a = me.color_attributes[0]
            c = np.empty(len(a.data) * 4, np.float32)
            a.data.foreach_get("color", c)
            alpha_used |= bool((c[3::4] < 0.999).any())
        _modulate_material(mat, scale, alpha_used)
        mat["dbzbr_vcol"] = True


def _modulate_material(mat, scale, use_alpha):
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        return
    vc = nt.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = ""  # render colour attribute of each mesh
    vc.location = (-750, -250)
    vc.label = "Vertex Colour (0.5 = neutral)"
    sc = nt.nodes.new("ShaderNodeVectorMath")
    sc.operation = "SCALE"
    sc.inputs["Scale"].default_value = scale
    sc.location = (-500, -250)
    nt.links.new(vc.outputs["Color"], sc.inputs[0])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.location = (0, 300)
    base = bsdf.inputs["Base Color"]
    if base.is_linked:
        nt.links.new(base.links[0].from_socket, mix.inputs["A"])
    else:
        mix.inputs["A"].default_value = base.default_value
    nt.links.new(sc.outputs["Vector"], mix.inputs["B"])
    nt.links.new(mix.outputs["Result"], base)
    if use_alpha:
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        mul.location = (0, 0)
        alpha = bsdf.inputs["Alpha"]
        if alpha.is_linked:
            nt.links.new(alpha.links[0].from_socket, mul.inputs[0])
        else:
            mul.inputs[0].default_value = alpha.default_value
        nt.links.new(vc.outputs["Alpha"], mul.inputs[1])
        nt.links.new(mul.outputs["Value"], alpha)
        mat.surface_render_method = "DITHERED"
        mat.use_transparent_shadow = True


def build_locators(model, coll, by_path, scale):
    """Stage locators (spawn/end points, area markers) as empties."""
    locs = [n for n in model.nodes if n.kind == "locator"]
    if not locs:
        return []
    lc = bpy.data.collections.new(model.name + "_locators")
    coll.children.link(lc)
    out = []
    for n in locs:
        e = bpy.data.objects.new(n.name, None)
        e.empty_display_type = "ARROWS"
        bm = to_blender_matrix(node_world_matrix(n, by_path))
        bm[:3, 3] *= scale
        e.matrix_world = np_to_matrix(bm)
        e["dbzbr_path"] = n.path
        if n.node_data is not None:
            e["dbzbr_node_data"] = [int(x) for x in n.node_data]
        lc.objects.link(e)
        out.append(e)
    return out


def _hidden_chain(node, by_path):
    seen = set()
    while node is not None and node.path not in seen:
        seen.add(node.path)
        if node.hidden:
            return True
        node = by_path.get(node.parent)
    return False
