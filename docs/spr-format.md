# SPRP resource files (`*.spr`)

Implementation: [`formats/sprp.py`](../io_import_dbzbr/formats/sprp.py)
(container) and [`formats/model.py`](../io_import_dbzbr/formats/model.py)
(resources). All values big-endian. Zenkai uses `Acdb*` sub-records where the
Raging Blast games used `Dbz*` (e.g. `AcdbMtrl`, `AcdbShape`, `acdbBoneInfo`,
`AcdbTexture`), with different sizes, so the converter's `Dbz*` parsers do not
apply directly.

An SPR describes resources; bulk data lives in two companion blobs:

* **`.ioram`** – vertex and index buffers (CPU/IO memory)
* **`.vram`** – textures, and for stages also vertex/index buffers (RSX local memory)

## Header

```
0x00 char[4] "SPRP"; u16 1; u16 1
0x08 u32 type_count;  u32 0
0x10 u32 name_offset            (string table; e.g. "00_goku_0_a00.xmb")
0x14 u32 type_info_size
0x18 u32 string_table_size
0x1C u32 data_info_size
0x20 u32 data_block_size
0x24 u32 ioram_name_offset; u32 ioram_size
0x2C u32 vram_name_offset;  u32 vram_size
0x34 u32[3] 0
0x40 type_info[type_count]: char[4] tag, u32 0, u32 count
     string table               (0x40 + type_info_size; NUL-separated, offsets relative to its start)
     data_info                  (string table + size)
     data block                 (data_info + size; *all* resource offsets are relative to here)
```

`data_info` holds `count` 32-byte records per type, in type order:

```
char[4] tag; u32 index; u32 name_offset;
u32 offset; u32 size; u32 child_count; u32 child_offset; u32 0
```

Children are 20-byte records at `child_offset`
(`name_offset, offset, size, child_count, child_offset`), recursively.

Resource types seen: `BIN ` (`[ACDBHEADER]`, build info), `TX2D`, `MTRL`,
`SHAP`, `VBUF`, `SCNE`, `BONE`, `ANIM`, `DRVN`, `TXAN`, `VSHD`, `PSHD`.

## TX2D – texture (36 bytes)

See [textures.md](textures.md).

## MTRL – material (192 bytes + `AcdbMtrl` child)

```
0x00 112 bytes, zero in all files seen
0x70 10 x { u32 layer_name_offset, u32 texture_name_offset }
```

Layer names: `colorMap`, `normalMap`, `specularMap`, … The texture name is a
`TX2D` resource name. Texture *names* are unreliable for the role (Goku's
`_goku_0_dougi_1p_N` is actually a colour map) – use the layer name.

`AcdbMtrl` (117 bytes) is 27 floats + flag bytes (inferred meaning):

| offset | value (Goku shirt) | guess |
|---|---|---|
| 0x00 | 0.257 0.257 0.257 1 | shadow colour (toon dark tone) |
| 0x10 | 0.12 0.143 0.15 40.3 | shading thresholds, specular power |
| 0x20 | 0.95 0.95 0.95 1 | diffuse/lit colour |
| 0x30 | 1 1 1 1 | specular colour |
| 0x40 | 0.8 0.8 0.8 1 | rim / ambient colour |
| 0x50 | 0.187 0.23 0.174 0.5 | outline colour + width |
| 0x60 | 1 1 1.5 | misc scales |
| 0x6C | u32 1, then flag bytes | |

The importer stores the raw floats on the Blender material
(`dbzbr_params`) and uses the outline colour as the Line Art colour.

## SHAP – shape (48 bytes + `AcdbShape`)

Three `float4` (w = 1): bounding-sphere centre, AABB min, AABB max (inferred).
`AcdbShape` is a single u32 flags word.

## VBUF – vertex/index buffer (40 bytes)

Named `<shape>:<material>`; one per (mesh, material) pair.

```
0x00 u32 location        2 = VRAM; 4, 0x42, 0x44 = IORAM   (verified)
0x04 u32 vram_offset     used when location == 2
0x08 u32 ioram_offset    used otherwise
0x0C u32 size            bytes of this buffer (vertices + indices)
0x10 u32 vertex_count
0x14 u32 index_count
0x18 u16 6; u16 0
0x1C u16 decl_count; u16 decl_count
0x20 u32 decl_offset     -> decl_count x 20-byte vertex declarations (data block)
0x24 u32 index_offset    relative to the buffer start
```

A 32-byte variant without `index_count`/`index_offset` exists in the test
stages `95`–`97` (Raging Blast layout); vertices are then used as one strip.

Vertex declaration (20 bytes): `u32 0, u32 set_name_offset, u16 usage, u16
index, u16 format, u16 stride, u32 offset`. Streams are interleaved or
separate (characters use 3 streams: pos/normal/tangent stride 48, skin stride
32, UV stride 8).

| usage | meaning | formats seen |
|---|---|---|
| 0 | position | 10 (float3), 11 (float4, w = 1) |
| 1 | colour (`colorSet1`, `colorSet2`, …) | 7 (4 x u8) |
| 2 | normal | 10, 11 |
| 3 | tangent (named after its UV set) | 10, 11 |
| 5 | texcoord (`map1`, `map2`, `uvSet`, …) | 9 (float2) |
| 6 | blend weight (one decl per influence, 3–4 influences) | 8 (float1) |
| 7 | blend index (one decl per influence) | 2 (u32) |

* Blend indices index the **global** skeleton (`BONE` order); weights sum to 1. (verified)
* Indices are **u16 triangle strips** with degenerate triangles as joins (no
  restart index). Winding alternates; the importer orients faces against the
  stored normals. (verified on all models)
* UVs have a top-left origin: Blender needs `v' = 1 - v`. (verified visually)

## SCNE – scene graph

One `SCNE` resource (e.g. `scene_00_goku_0_a00.mb`) with children
`[LAYERS]` (layer names) and `[NODES]`. Each node (20 bytes) is named by its
full Maya DAG path (`|model|polySurface7084`):

```
u32 flags            bit 1 (value 3) = hidden by default (spare mouths, alternate items)
u32 type_offset      "transform", "shape", "mesh", "locator", "camera", …
u32 target_offset    mesh: VBUF name; shape: SHAP name
u32 layer_offset     display layer (stages: "Collision", "BREAK_*", "Sky", …)
u32 parent_offset    parent node path
```

Node children:

* `[TRANSFORM]` – 4x4 float local matrix, **row-vector** convention
  (translation in the last row).
* `[MATERIAL]` – `u32 material_name, u32 unk, u32 count` then `count` x
  `{u32 layer_name, u32 uv_set_name, u32 0}`: which UV set each texture layer
  of the material uses.
* `[MAPNODEDATA]` – 4 u32 on stage locators (type / group id).

`mesh` nodes hang under the `shape`-typed transform of their geometry; the
importer merges all mesh nodes of one shape into a single Blender object with
one material slot per VBUF.

## BONE – skeleton

```
0x00 u32 0
0x04 u32 joint_count                 (Goku: 137)
0x08 u32 13
0x0C u32 entry_offset (0x24)          all offsets relative to the BONE resource
0x10 u32 rel_matrices_offset          joint_count x 4x4 float
0x14 u32 abs_matrices_offset
0x18 u32 inv_matrices_offset
0x1C u32 hierarchy_offset
0x20 u32 0
0x24 entry[joint_count], 172 bytes:
     u32 index; u32 name_offset; u32 child_count; u32 children_offset (-> u32 entry offsets)
     u32 rel_offset; u32 abs_offset; u32 inv_offset
     u32 group_depth; u32 hierarchy_code; u32 flags; u32 0
     f32[6] rotation limits (-pi/4 .. pi/4 typical)
     f32[9] 3x3 matrix (collision volume orientation, *not* the joint orient)
     f32[17] collision volume parameters
```

Matrix conventions (verified to 1e-7 on every joint):

* row vectors, translation in the last row;
* `abs = rel x parent_abs`;  `inv = abs^-1`;
* Y-up, metres (Goku's head at 1.57 m).

In RAM dumps the stored offsets are absolute addresses; subtracting
`entry_offset - 0x24` from every offset rebases them (handled by the
importer, as in game-assets-converter).

Joint names are shared across the cast (`NULL`, `RESERVE`, `WAIST`,
`SPINE1-3`, `CLAVICLE_L`, …, `HAIR01-17`, `EYE_*`, `MOUTH_*`, `CLOTH*`,
`TAIL1-6`, `EQUIPMENT01-03`); joints point down their local **-X** axis.

`acdbBoneInfo` (40 bytes per joint) holds per-joint physics/secondary motion
parameters (inferred; not used by the importer).

## Other resources

* `ANIM` – an SPA clip embedded in the SPR. In stage camera SPRs these are the
  intro camera shots (decoded, see [levels.md](levels.md)); in character
  SPRs (`anim_<model>.mb`) an embedded default animation (not imported).
* `DRVN` (`driven_<model>.mb`) – Maya driven keys (e.g. corrective joints).
* `TXAN` – texture animation (eye texture swaps).
* `[ACDBHEADER]` (`BIN `) – exporter build string and date.
