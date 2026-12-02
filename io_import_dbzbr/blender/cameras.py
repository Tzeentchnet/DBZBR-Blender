"""Stage intro cameras: ``NN_map_cam.spr`` camera nodes + their ANIM clips.

Camera clips use the SPA layout (see formats/anim.py) with one track per
camera, addressed by its DAG path (``|camera|stp_camera_01``). Unlike joint
tracks they are *absolute* local transforms (key 0 equals the node's rest
transform). The parent ``|camera`` group carries a uniform 0.85 scale, and
each camera node a large Maya display scale that is discarded here.
"""

import bpy
import numpy as np
from bpy_extras import anim_utils
from mathutils import Matrix, Quaternion, Vector

from ..formats.anim import SPA
from .animation import _add_curve
from .build import AXIS4, node_world_matrix


def _rot_only(m3):
    """Remove (possibly large) scale from a 3x3 row-vector matrix."""
    return m3 / np.linalg.norm(m3, axis=1, keepdims=True)


def _qmat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _blender_pose(local_row, parent_row, scale):
    """Row-vector local + parent world -> Blender (location, quaternion)."""
    w = local_row @ parent_row
    w[:3, :3] = _rot_only(w[:3, :3])
    # only the world side is converted: a Maya camera's local frame (looks
    # down -Z, +Y up) already matches a Blender camera's
    b = AXIS4 @ w.T
    loc = Vector(b[:3, 3] * scale)
    rot = Matrix([list(r) for r in b[:3, :3]]).to_quaternion()
    return loc, rot


def _interp(times, values, t):
    if len(times) == 1:
        return values[0]
    i = int(np.clip(np.searchsorted(times, t) - 1, 0, len(times) - 2))
    f = (t - times[i]) / max(times[i + 1] - times[i], 1e-9)
    return values[i], values[i + 1], float(np.clip(f, 0.0, 1.0))


def _sample(tr, t, rest_row):
    """Local row-vector matrix of a camera track at time t (absolute keys)."""
    m = rest_row.copy()
    m[:3, :3] = _rot_only(m[:3, :3])
    if len(tr.r_times):
        r = _interp(tr.r_times, tr.r_values, t)
        if isinstance(r, tuple):
            a, b, f = r
            qa = Quaternion((a[3], a[0], a[1], a[2]))
            qb = Quaternion((b[3], b[0], b[1], b[2]))
            q = qa.slerp(qb, f)
            r = np.array([q.x, q.y, q.z, q.w])
        m[:3, :3] = _qmat(r).T
    if len(tr.t_times):
        v = _interp(tr.t_times, tr.t_values, t)
        if isinstance(v, tuple):
            a, b, f = v
            v = a + (b - a) * f
        m[3, :3] = v
    return m


def build_stage_cameras(model, coll, context, scale=1.0, sequence=True, lens=35.0):
    """Create one animated camera per camera node; returns the camera objects."""
    cam_nodes = [n for n in model.nodes if n.kind == "camera"]
    if not cam_nodes:
        return []
    by_path = {n.path: n for n in model.nodes}
    clips = {}
    for r in model.spr.get("ANIM"):
        try:
            spa = SPA(r.data, r.name)
        except Exception:
            continue
        for tr in spa.tracks:
            clips.setdefault(tr.bone, (r.name, spa, tr))

    cc = bpy.data.collections.new(model.name + "_cameras")
    coll.children.link(cc)
    cams = []
    offset = 0.0
    scene = context.scene
    for n in sorted(cam_nodes, key=lambda x: x.path):
        data = bpy.data.cameras.new(n.name)
        data.lens = lens
        data.sensor_width = 36.0
        data.clip_start = 0.1 * scale
        data.clip_end = 50000.0 * scale
        obj = bpy.data.objects.new(n.name, data)
        obj.rotation_mode = "QUATERNION"
        obj["dbzbr_path"] = n.path
        cc.objects.link(obj)
        parent_world = node_world_matrix(by_path[n.parent], by_path) if n.parent in by_path else np.eye(4)
        rest = n.matrix if n.matrix is not None else np.eye(4)
        loc, rot = _blender_pose(_sample_rest(rest), parent_world, scale)
        obj.location = loc
        obj.rotation_quaternion = rot

        clip = clips.get(n.path)
        if clip is not None:
            name, spa, tr = clip
            times = np.unique(np.concatenate([tr.t_times, tr.r_times, [0.0, spa.frame_count]]))
            locs, quats = [], []
            prev = None
            for t in times:
                l, q = _blender_pose(_sample(tr, t, rest), parent_world, scale)
                if prev is not None and prev.dot(q) < 0:
                    q = -q
                prev = q
                locs.append(tuple(l))
                quats.append((q.w, q.x, q.y, q.z))
            locs, quats = np.array(locs), np.array(quats)
            frames = times + (offset if sequence else 0.0)
            action = bpy.data.actions.new("%s_%s" % (model.name, n.name))
            action.use_fake_user = True
            slot = action.slots.new("OBJECT", n.name)
            cb = anim_utils.action_ensure_channelbag_for_slot(action, slot)
            for i in range(3):
                _add_curve(cb, "location", i, "Object Transforms", frames, locs[:, i])
            for i in range(4):
                _add_curve(cb, "rotation_quaternion", i, "Object Transforms", frames, quats[:, i])
            ad = obj.animation_data_create()
            ad.action = action
            ad.action_slot = slot
            obj["dbzbr_clip"] = name
            if sequence:
                mk = scene.timeline_markers.new(n.name, frame=int(round(offset)))
                mk.camera = obj
            offset += spa.frame_count
        cams.append(obj)

    if sequence and offset > 0:
        scene.render.fps = 60          # key times are 60 fps game frames
        scene.render.fps_base = 1.0
        scene.frame_start = 0
        scene.frame_end = int(round(offset))
        scene.camera = cams[0]
    return cams


def _sample_rest(rest_row):
    m = rest_row.copy()
    m[:3, :3] = _rot_only(m[:3, :3])
    return m
