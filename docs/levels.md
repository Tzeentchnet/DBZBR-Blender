# Stages (levels)

`map/NN_map_ioram.pak` + `map/NN_map_vram.pak`. Stages `00`–`10` are retail,
`95`–`99` are test/debug stages. Stages 95–97 use the older 32-byte VBUF
header with `location = 4` (IORAM) but ship no `.ioram` blob, so their meshes
cannot be recovered from disk; only textures and locators import. (verified)

## Pack contents (stage 00)

| Entry | Content |
|---|---|
| `00_map.spr` | stage geometry: 77 TX2D, 654 MTRL, 1,112 SHAP, 635 VBUF, 2,536 scene nodes |
| `00_map_l.spr` | locators only (`|L|…`): end points, out-of-area markers, with `[TRANSFORM]` and `[MAPNODEDATA]` |
| `00_map_cam.spr` + `00_map_cam.spa` | intro cameras and their clips (see below) |
| `00_map_tex.spr` | one extra texture (`00_map_tex.vram`) |
| `pebs_00_map.pak` + `pebs_00_map_vram.spr` | `.peb` particle emitters (smoke, splashes, debris) and their textures |
| `map00.nod` | navigation nodes (also in `param/`) |
| `scriptIoRam.bin` / `scriptVRam.bin` | stage script data |
| `00_map.vram` (vram pack) | textures **and** vertex/index buffers |

## Geometry in VRAM

Stage SPRs have no `.ioram` (`ioram_size = 0`). Their VBUFs have
`location = 2` and point into `00_map.vram` right after the textures
(`vram_offset = 0x1849000` for the first buffer of stage 00). (verified)

Vertex layout is usually interleaved float3 position, two packed colour sets
(`colorSet1`, `colorSet2` – baked lighting / blend masks), float3 normal,
optional tangent, float2 UVs (`map1`, sometimes `map2`). Stages are not
skinned.

## Vertex colours

Stage materials are modulated by the mesh's first colour set
(`colorSet1`, sometimes `colorSet`): `colour = texture × vertex × 2` and
`alpha = texture alpha × vertex alpha`.

* `colorSet2` is a constant 0.5 grey (alpha 1) on every stage-00 mesh that has
  it, and terrain `colorSet1` averages 0.23–0.5 – consistent with 0.5 being
  neutral, hence the ×2 (inferred).
* Fog cards (`enkei_kiri_*`) use a plain white texture; their dusty tint
  (0.67, 0.55, 0.40) and their fade (vertex alpha 0–0.4) come only from the
  vertex colours. Without modulation they render as opaque grey sheets.
  (verified visually, before/after EEVEE renders)
* Decal meshes (`alpha_*`) fade their edges into the ground with vertex alpha.

The importer adds this to every stage material whose meshes all have a colour
set (option *Vertex Colours*, scale adjustable). The colour set is read from
each mesh's render colour attribute. Solid/Workbench viewport shading
ignores it; use Material Preview or Rendered.

## Scale and structure

Units are metres like the characters: the playable area of stage 00 is about
3 km across (−1.8 km … +1.7 km), the sky dome (`Sky` layer) has a 16 km radius.

The scene graph keeps the Maya hierarchy (`|alpha_01|IN|alpha_01_IN_02`).
Stage transforms carry no `[TRANSFORM]` (geometry is baked in world space);
the importer still accumulates any transforms it finds.

Display layers in `[LAYERS]` drive visibility:

* `Collision`, `BREAK_bf_col`, `BREAK_af_col`, `BREAK_mid_col` – collision hulls
* `BREAK_bf_shape_*` / `BREAK_mid_shp` / `BREAK_af_shape` – destructible
  scenery before / during / after breaking
* `Sky`, `SC_in_kabe`, … – sky dome and scene parts

The importer puts every layer in its own sub-collection and hides layers
whose name contains `collision`/`_col` (option: skip them entirely).

## Locators

`NN_map_l.spr` nodes of type `locator` are imported as arrow empties (world
matrix from `[TRANSFORM]`, which includes a display scale such as ×100) with
`[MAPNODEDATA]` kept as `dbzbr_node_data` (second value looks like a group /
category id: 1 = end points, 8 = out-of-area markers).

## Intro cameras

`NN_map_cam.spr` holds a `|camera` group (uniform scale 0.85, layer
`Camera`) with three `camera` nodes (`stp_camera_01..03`, or `camera01..03` on
stages 08–10), plus three `ANIM` resources `stp_camera_00..02`, one 200-frame
clip per camera. The loose `NN_map_cam.spa` is a copy of the third clip.
(verified on all 16 stages)

The clips use the SPA layout with three differences:

* tracks are addressed by full DAG path (`|camera|stp_camera_03`) and their
  flag word (`+0x04`) is 3 instead of 2;
* keys are **absolute** local transforms – key 0 equals the node's rest
  translation and rotation exactly on every stage except 07, whose shots start
  away from the rest pose (so the keys can't be additive);
* the header's second table (`+0x20` count, `+0x24` offset; 16-byte entries)
  names the camera *shape* (`|camera|stp_camera_03`) but never holds keys –
  the focal length is not animated, and is not stored anywhere in the data.

Camera nodes carry a large Maya display scale (×300–×830) in `[TRANSFORM]`,
which must be stripped. A Maya camera looks down local −Z with +Y up, like a
Blender camera, so only the world side of the matrix is axis-converted.

The importer creates one animated camera per node and, by default, lays the
three shots back to back (frames 0–200, 200–400, 400–600) with
camera-bound timeline markers, so playing the timeline runs the stage intro.
The lens defaults to 35 mm (the Maya default), which is an assumption.
`NN_map_l.spr` also contains static result cameras (`join_cam_2pWin`,
`join_cam_2pLose`, `join_cam_4pWin`, `join_cam_4pLose`), imported unanimated.

## `NN_startPointTbl.bin` (not imported)

```
u32 22; u32 22                 grid size
f32 -110, -110, 110, 110       bounds (x/z min, max)
...                            22x22 bytes 0/1: allowed spawn cells
```
