# Animation (SPA clips)

Implementation: [`formats/anim.py`](../io_import_dbzbr/formats/anim.py),
[`blender/animation.py`](../io_import_dbzbr/blender/animation.py).

Clips live in a character's `battle_ioram.pak` → `mList.par` (PAR archive)
and `menu_ioram.pak` (loose `.spa`). Stages carry camera clips with
absolute keys (`NN_map_cam.spr` `ANIM` resources, see [levels.md](levels.md)).

## Clip layout (big-endian, offsets relative to the clip start)

```
0x00 u32 0
0x04 u32 string_table_offset   first string: "anim_<name>.mb"
0x08 u32 5                     version
0x0C f32 frame_count
0x10 u32 track_count
0x14 u32 track_table_offset    (0x30)
0x18 u32 0, data_start, 0, data_start, 0, 0
```

Track (48 bytes):

```
0x00 u32 bone_name_offset
0x04 u32 2
0x08 u32 translation_key_count
0x0C u32 rotation_key_count
0x10 u32 scale_key_count
0x14 u32 translation_times     f32[n]   (frame numbers)
0x18 u32 rotation_times        f32[n]
0x1C u32 scale_times           f32[n]
0x20 u32 translation_values    f32x4[n] (x, y, z, 1)
0x24 u32 rotation_values       u64[n]   packed quaternion
0x28 u32 scale_values          f32x4[n]
0x2C u32 0
```

anim-converter only knew the translation and rotation tracks and treated
`0x1C`/`0x28` as unknown; they are the scale track (offsets valid whenever
`scale_key_count > 0`).

## Rotation keys: smallest-three quaternions

```
bits 63..60  i   index (x=0, y=1, z=2, w=3) of the dropped component
bits 59..40  a   \
bits 39..20  b    > 20-bit fields, value = (f - 0x7FFFF) / 0x7FFFF / sqrt(2)
bits 19..0   c   /
```

`a` goes to the highest remaining index, `b` to the middle, `c` to the
lowest; the dropped component is `+sqrt(1 - a² - b² - c²)`.
`0x37FFFF7FFFF7FFFF` (all fields at the midpoint, `i = 3`) is identity.

How this was established (scripts reproduced in `tools/`):

* With this decoding the reconstructed component is the largest-magnitude
  one for **100 %** of ~198,000 keys in Goku's battle pack – the defining
  property of smallest-three packing – and field values never exceed
  ±1/√2·(0x7FFFF) as expected.
* Over the whole game (`tools/anim_validate.py`: 19,306 clips, 1.3 M tracks,
  10.4 M rotation keys) only 4 keys violate that property, all by less than
  float rounding of near-equal components.
* Among the 6⁴ possible field→component assignments, "highest index
  first" gives by far the smoothest key-to-key motion when `i` changes.
* anim-converter's Euler interpretation (`f/0x7FFFF*90-90` degrees) is what
  its README calls "unresolved bugs regarding rotations".

## How keys combine with the skeleton

Keys are **local to the joint's rest frame** (Maya `rotate` on top of the
joint orient), not absolute:

```
local(row vectors) = R(key) · rest_rel        rotation
translation        = rest_translation + key   (in the parent frame)
```

Tested by posing Goku with `chara_select.spa` under six candidate rules:
only this one keeps the toes on the ground at exactly the rest height
(0.111 m) with the head at 1.57 m; the others float, sink or twist the body.

### In Blender

Bones are created from the joint's absolute matrix with a fixed axis change
`B = joint · BONE_AXIS` (rotation of 90° about Z, so the bone's +Y follows the
joint's -X "down the limb" axis). Therefore the pose-bone basis is:

```
rotation  = BONE_AXIS⁻¹ · R(key) · BONE_AXIS   →  (w, y, -x, z)
location  = BONE_AXIS⁻¹ · rest_R⁻¹ · t_key      →  (t_y, -t_x, t_z)
scale     = (s_y, s_x, s_z)
```

Each joint's game `rel` matrix is stored on the Blender bone
(`dbzbr_rel`) so clips can be imported later onto the same armature.

## Timing

Key times are game frames; battle clips sample keys every 2 frames of a
60 fps timeline. The importer defaults to 60 fps (option: 30). Keys use
linear interpolation, with quaternion signs made continuous. Clips with zero
frames and a single key are placeholders (`*_dummy.spa`) and are skipped by
default.

## Bones not in the skeleton

Some tracks target joints that only exist in certain costumes (e.g. extra
`HAIR*` joints for transformed hair, `LIGHT_A`). The importer ignores tracks
whose bone is missing from the target armature.

## Facial animation

`*_facial_eye.spa` / `*_facial_mouth.spa` animate the `EYE_*`, `MOUTH_*`
joints. `facial.bin` (battle pack) maps expressions to frames (not decoded);
swapping eye textures is done by the `TXAN` resource of the model.
