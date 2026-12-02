"""Apply SPA clips to an imported armature as Blender actions.

Keys are local to each joint's rest frame (see formats/anim.py): the game
evaluates ``local = R(key) * rest`` (row vectors) and ``t = rest_t + key``.
With bones built as ``joint * BONE_AXIS`` the pose-bone basis becomes::

    rotation    = BONE_AXIS^-1 * R(key) * BONE_AXIS
    location    = BONE_AXIS^-1 * rest_R^-1 * t_key
    scale       = BONE_AXIS^-1 * S * BONE_AXIS   (x/y swapped)
"""

import bpy
import numpy as np
from bpy_extras import anim_utils


def _rest_rot_inv(pbone):
    rel = pbone.bone.get("dbzbr_rel")
    if rel is None:
        return np.eye(3)
    m = np.array(rel, dtype=np.float64).reshape(4, 4)[:3, :3]  # row-vector
    # translation row is in the parent frame; column form rotation is m.T
    try:
        return np.linalg.inv(m.T)
    except np.linalg.LinAlgError:
        return np.eye(3)


def _continuous(q):
    """Flip quaternion signs so consecutive keys take the short path."""
    if len(q) < 2:
        return q
    q = q.copy()
    dots = np.einsum("ij,ij->i", q[1:], q[:-1])
    flips = np.cumprod(np.where(dots < 0, -1.0, 1.0))
    q[1:] *= flips[:, None]
    return q


def _add_curve(channelbag, path, index, group, frames, values):
    fc = channelbag.fcurves.new(path, index=index, group_name=group)
    n = len(frames)
    fc.keyframe_points.add(n)
    co = np.empty(n * 2, np.float32)
    co[0::2] = frames
    co[1::2] = values
    fc.keyframe_points.foreach_set("co", co)
    fc.keyframe_points.foreach_set("interpolation", np.full(n, 1, np.int32))  # LINEAR
    fc.update()
    return fc


def apply_spa(arm_obj, spa, name=None, frame_scale=1.0, frame_offset=0.0,
              key_unanimated=True, use_translation=True, use_scale=True):
    """Create an action from an SPA clip on ``arm_obj``; returns the action."""
    name = name or spa.name.rsplit(".", 1)[0]
    scale = float(arm_obj.get("dbzbr_scale", 1.0))
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    slot = action.slots.new(arm_obj.id_type, "Rig")
    cb = anim_utils.action_ensure_channelbag_for_slot(action, slot)

    pbones = arm_obj.pose.bones
    animated = set()
    end = 0.0
    for tr in spa.tracks:
        pb = pbones.get(tr.bone)
        if pb is None:
            continue
        animated.add(tr.bone)
        base = 'pose.bones["%s"].' % bpy.utils.escape_identifier(tr.bone)
        if len(tr.r_times):
            q = tr.r_values  # x y z w in joint frame
            # BONE_AXIS^-1 * q * BONE_AXIS == (w, y, -x, z) in Blender wxyz order
            qb = np.stack([q[:, 3], q[:, 1], -q[:, 0], q[:, 2]], 1)
            qb = _continuous(qb)
            f = tr.r_times * frame_scale + frame_offset
            end = max(end, f.max())
            for i in range(4):
                _add_curve(cb, base + "rotation_quaternion", i, tr.bone, f, qb[:, i])
        if use_translation and len(tr.t_times):
            t = tr.t_values @ _rest_rot_inv(pb).T * scale
            tb = np.stack([t[:, 1], -t[:, 0], t[:, 2]], 1)
            f = tr.t_times * frame_scale + frame_offset
            end = max(end, f.max())
            for i in range(3):
                _add_curve(cb, base + "location", i, tr.bone, f, tb[:, i])
        if use_scale and len(tr.s_times):
            s = tr.s_values
            if not np.allclose(s, 1.0):
                sb = np.stack([s[:, 1], s[:, 0], s[:, 2]], 1)
                f = tr.s_times * frame_scale + frame_offset
                for i in range(3):
                    _add_curve(cb, base + "scale", i, tr.bone, f, sb[:, i])

    if key_unanimated:
        zero = np.array([frame_offset], np.float32)
        for pb in pbones:
            if pb.name in animated:
                continue
            base = 'pose.bones["%s"].' % bpy.utils.escape_identifier(pb.name)
            for i, v in enumerate((1.0, 0.0, 0.0, 0.0)):
                _add_curve(cb, base + "rotation_quaternion", i, pb.name, zero, np.array([v]))

    length = max(end, spa.frame_count * frame_scale + frame_offset)
    action.frame_range = (frame_offset, max(frame_offset + 1, length))
    action.use_frame_range = True
    action["dbzbr_frames"] = float(spa.frame_count)
    return action


def assign_action(arm_obj, action):
    ad = arm_obj.animation_data or arm_obj.animation_data_create()
    ad.action = action
    if action.slots:
        ad.action_slot = action.slots[0]
