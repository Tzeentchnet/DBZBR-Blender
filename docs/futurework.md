# Future work: data we can import later

Game data the add-on does not import yet, with what is already known about
each format, where it lives, and how it could map to Blender. Items are
roughly ordered by visual value and how close they are to being importable.

Legend: **Known** = structure confirmed on real files; **Partial** = layout
partly understood; **Unknown** = only located/identified.

| # | Element | Where | Status | Blender target |
|---|---|---|---|---|
| 1 | [Particle emitters (`.peb`)](#1-particle-emitters-peb) | `map/NN_map_ioram.pak/pebs_NN_map.pak`, `effect/*_ioram.pak/_p_ioram.pak` | Partial (container fully parsed) | Particle systems / Geometry Nodes instancing |
| 2 | [Character skill-effect meshes](#2-character-skill-effect-meshes) | `effect/<chara>_ioram.pak/_m_ioram.pak` | Partial | Meshes + object animation |
| 3 | [Eye look driven keys (`DRVN`)](#3-eye-look-driven-keys-drvn) | character SPR `DRVN` resource | Partial | Drivers on a Mapping node |
| 4 | [Facial pose library + `facial.bin`](#4-facial-pose-library--facialbin) | character SPR `ANIM`, `battle_ioram.pak/facial.bin` | Partial | Pose library / pose assets |
| 5 | [Toon shading and outlines (`AcdbMtrl`)](#5-toon-shading-and-outlines) | `MTRL` → `AcdbMtrl`, `shader/shaderdata.par` | Partial | Toon node group + inverted-hull / Line Art |
| 6 | [Destructible stage states](#6-destructible-stage-states) | stage `BREAK_*` layers, `scriptIoRam.bin` | Partial | Collection switcher / timeline |
| 7 | [Trails and ki beams](#7-trails-trcx01-and-ki-beams-bemx01) | `battle_ioram.pak/trace_ioram.pak`, `beam_ioram.pak` | Partial | Curves / Geometry Nodes ribbons |
| 8 | [Accessory slot table](#8-accessory-slot-table-carx01) | `modelK_ioram.pak/acce_*.pak/acce_*.bin` | Partial | Item visibility toggles |
| 9 | [Secondary motion & colliders](#9-secondary-motion-and-collision-volumes) | `BONE` entry floats, `acdbBoneInfo` | Partial | Spring bones / collider empties |
| 10 | [Stage navigation & spawn grid](#10-stage-navigation-nod-and-spawn-grid) | `param/mapNN.nod`, `map/NN_startPointTbl.bin` | Partial | Empties + edge mesh, grid mesh |
| 11 | [Stage vertex colours](#11-stage-vertex-colour-sets) | stage VBUF `colorSet1/2` | **Done** for `colorSet1`; `colorSet2` role unknown | Material modulation |
| 12 | [Texture animation (`TXAN`)](#12-texture-animation-txan) | character SPR `TXAN` | Unknown | Image sequence / driver |
| 13 | [Mip levels](#13-mip-levels) | every `TX2D` | Known | Packed DDS / mip-aware images |
| 14 | [Sound banks](#14-sound) | `NN_<CHARA>.nub`, `se.par`, `stream.par`, `sound/` | Unknown (NUB is a known Namco container) | Speaker objects / VSE strips |
| 15 | [2D UI, movies, gameplay tables](#15-out-of-scope-for-3d-but-documented) | `swfui/`, `menu/`, `special/` | Identified | — |

---

## 1. Particle emitters (`.peb`)

**Where.** Stages: `map/NN_map_ioram.pak` → `pebs_NN_map.pak/*.peb` (stage 00:
19 emitters – `smoke_*`, `splash_w_*`, `bubble_*`, `stn_braek_02`,
`mapeff_in_*`) with textures in `pebs_NN_map_vram.spr` + the vram pack's
`pebs_NN_map_vram.vram` (35 TX2D, e.g. `kka_1_000_m00.tga`). Characters:
`effect/<chara>_ioram.pak` → `_p_ioram.pak/pebs_<chara>.pak/*.peb`
(`burst_*`, `exp_*`, `kidan_*` ki blasts, `kidame_*` charge) with
`pebs_<chara>_vram.spr`. Also `pet/test.peb`, `test.pet`.

**Container (Known).** Big-endian tagged tree, parsed completely by
[`tools/peb_dump.py`](../tools/peb_dump.py) with no unknown chunks:

```
u32 0; u32 size_of_rest
LIST   := "LIST", u32 size (bytes after this field), u32 kind, body
body   := LISTs and/or records
record := u32 id, u32 size, payload[size]     (payload may contain LISTs)
```

The first LIST (kind 1) holds record `#0 = 1010002` (format version).

**Semantics (Partial).** The tree is a serialized Maya particle setup:

| LIST kind | Meaning (inferred) | Example records |
|---|---|---|
| 6 | effect root | `#0 'smoke_01'`, `#2 2.0` (duration/scale) |
| 11 | emitter | `#0 'emit02'` |
| 61 | particle shape | `#0 'p_smk00Shape'`, `#1 'kka_1_000_m00'` (texture name, matches a TX2D without `.tga`), `#15 1` |
| 4 | field | `#0 'acceShape'` (acceleration), `'atteShape'` (attenuation), `#2 -3.0` |
| 8 | **curve key**, 8 values | time, value, in-tangent x/y, out-tangent x/y, in type, out type |

Animated attributes appear as `#30` blocks: a selector (`#0 u32`, e.g. 19, 7
= attribute index) followed by a list of kind-8 keys. Example (`smoke_01`):
attribute 7 keys `(t=0, v=500)` → `(t=0.533, v=3000)`, i.e. Maya-style
animCurve keys with tangent directions stored as unit vectors (cos, sin).
Other names seen: `hahen_smoll` (debris), `particleShape`, `emit02Shape`.

**To do.** Map attribute indices to emitter properties (rate, lifetime,
speed, size, colour/alpha over life, spin) by comparing emitters whose names
describe their look; find how emitters are placed in a stage (likely
`scriptIoRam.bin` events or stage locators) and attached to bones for
characters (likely `battle_param` / `special` tables).

**Blender mapping.** Geometry Nodes point emission with billboard instances
(camera-facing quads using the TX2D as alpha texture), curve keys as Float
Curves or baked attributes; or legacy particle systems with object
instances. Placement as empties named after the emitter.

## 2. Character skill-effect meshes

**Where.** `effect/<chara>_ioram.pak` → `_m_ioram.pak/xmbs_<chara>.pak/
skill_NN_MMm1.pak/` containing `skill_*.spr` + `.ioram` + **`.spa`**, with
textures in the matching `_vram.pak`. 54 ioram/vram pack pairs in `effect/`.

**Status (Partial).** The SPRs and their geometry already parse (they were
part of the 1,640-model validation) and *File › Import* creates the meshes.
What is missing is the per-effect `.spa`: these clips animate scene nodes of
the effect (object transforms, likely scale and UV/alpha via extra tracks),
not character joints.

**To do.** Apply the effect `.spa` tracks to the effect's scene-node objects
(same as the stage camera clips: tracks addressed by node name, probably
absolute keys); decode any non-TRS tracks (the second header table, see
[levels.md](levels.md#intro-cameras)).

## 3. Eye look driven keys (`DRVN`)

**Where.** Every character SPR has `DRVN` (`driven_<model>.mb`, 464 bytes
for Goku).

**Partial.** It contains Maya driven keys whose drivers are the joints
`EYEBALL_L` / `EYEBALL_R` and whose driven attributes are
`<eyeball texture>.textureOffsetU` / `.textureOffsetV`
(`_goku_0_eyeball_1p_1`, `_goku_0_eyeball_1p1`), with small key tables
(±0.1 … ±0.6). **The eyes look around by scrolling the iris texture**, not by
rotating geometry. Header: `u32 0, u32 4 (driven count?), u32 12, …`,
string offsets inside the resource.

**Blender mapping.** A Mapping node in front of the eyeball texture, with
drivers on its Location X/Y reading the `EYEBALL_*` pose-bone rotation, and
an F-curve modifier / keyframes reproducing the driven-key table.

## 4. Facial pose library + `facial.bin`

**Where.** Character SPR `ANIM` resource (`anim_<model>.mb`) and
`battle_ioram.pak/facial.bin`.

**Partial.** The embedded `ANIM` is an SPA clip (decodes with the existing
SPA reader): Goku's is **440 frames, 25 tracks, all facial joints**
(`NULL`, `EYE_up*`, `EYE_down_*`, `MOUTH_*`, …) – a pose library where each
frame (or frame range) is an expression. `facial.bin` starts with `"facial"`,
then `u32 0x65` (101 entries) of 16-byte records with small integers,
probably *expression id → frame / blend settings*. The battle pack also has
`*_facial_eye.spa` / `*_facial_mouth.spa`.

**Blender mapping.** Import the ANIM as an action; split it into pose assets
(one per expression) using `facial.bin`; expose them in the Pose Library.

## 5. Toon shading and outlines

**Where.** `AcdbMtrl` (117 bytes per material, see
[spr-format.md](spr-format.md#mtrl--material-192-bytes--acdbmtrl-child));
RSX shader programs in `shader/shaderdata.par` (PAR archive, ~1.3 MB
decompressed).

**Partial.** The float block holds shadow colour, lit colour, specular
colour/power, rim colour and outline colour + width (labels inferred). The
add-on stores the floats in `dbzbr_params` and only uses the outline colour.

**To do.** Confirm each field by disassembling the matching fragment program
in `shaderdata.par` (RSX FP microcode), then build a toon node group (Shader
to RGB → Color Ramp with the shadow/lit colours and thresholds, rim term) and
an outline (Solidify inverted hull with backface culling, width from the
material, or Line Art).

## 6. Destructible stage states

**Where.** Stage display layers `BREAK_bf_*` (before), `BREAK_mid_*`,
`BREAK_af_*` (after), matching collision layers `BREAK_*_col`, and
`scriptIoRam.bin` (`xsm\x01` script container, built "Mar 2 2012",
sections `M_ScriptData`, `M_BreakScriptData`, objects `BREAK_01_01` …
`BREAK_01_18` …).

**Partial.** The geometry for all states is already imported into per-layer
collections. The script decides which break group swaps when.

**To do.** Decode `xsm` enough to list break groups and their before/after
nodes; add a stage panel to switch states (collection visibility) or key the
transition on the timeline. `.peb` effects such as `stn_braek_02` are the
debris bursts.

## 7. Trails (`trc\x01`) and ki beams (`bem\x01`)

**Where.** `character/NN_<chara>_battle_ioram.pak` → `trace_ioram.pak/
trace.bin` + `trace_vram.spr`, `beam_ioram.pak/beam.bin` + `beam_vram.spr`;
textures in `battle_vram.pak`.

**Partial.**

* `trace.bin` (608 bytes for Goku): `"trc\x01"`, counts at `0x10`
  (`1, 4`), table offsets `0x20, 0x50, 0x250`; strings name trail sources as
  **joint pairs**: `trace0 = WRIST_R / ELBOWROLL_R`, `trace1 = WRIST_L /
  ELBOW_L` – a ribbon spanned between two joints.
* `beam.bin` (864 bytes): `"bem\x01"`, counts `3, 6, 3`, offsets `0x20,
  0x110, 0x290`, float parameters (0.7, 2.8, 10.0 …) and names like `kidan`
  (ki blast).

**Blender mapping.** Trails: Geometry Nodes that sample the two joints'
world positions over previous frames into a ribbon with the trace texture.
Beams: a curve/cylinder rig with the beam texture, parameters from the
table.

## 8. Accessory slot table (`car\x01`)

**Where.** Every costume pack: `acce_<model>_ioram.pak/acce_<model>.bin`
(1,312 bytes for Goku costume 1).

**Partial.** `"car\x01"`, `u32 3` (slot count?), then 16-byte name fields:
`goku_rist0` → `item_B01`, `item_B00`, `item_B02`, `goku_rist1` → …: maps
customisation slots (wrist items etc.) to the alternative `item_*` scene
nodes that the game hides by default (the add-on imports them hidden).

**Blender mapping.** A per-character panel listing slots with an enum to
choose the visible item.

## 9. Secondary motion and collision volumes

**Where.** `BONE` entries (`f32[6]` rotation limits, `f32[9]` volume
orientation, `f32[17]` volume parameters) and `acdbBoneInfo` (40 bytes per
joint: `u16 flags, …, f32 0.785, f32 1.0, …`).

**Partial.** Hair, cloth and tail joints (`HAIR01-17`, `CLOTH*`, `TAIL*`)
are simulated in game; the limits and per-joint parameters drive it.

**Blender mapping.** Rotation limit constraints; collider empties/capsules
from the volume data; spring-bone or Wiggle-style constraints from the
`acdbBoneInfo` parameters.

## 10. Stage navigation (`.nod`) and spawn grid

**Where.** `map/NN_map_ioram.pak/mapNN.nod` (= `param/mapNN.nod`, 20 KB for
stage 00) and `map/NN_startPointTbl.bin`.

**Partial.**

* `.nod`: `u32 2, u32 0xD8 (216 nodes), …`; records hold a position
  (`f32 x, y, z`), a name (`locator32` …) and neighbour indices – an AI
  navigation graph.
* `startPointTbl.bin`: `u32 22, u32 22`, bounds `f32 -110, -110, 110, 110`,
  then 22×22 bytes of 0/1 – the cells where fighters may spawn.

**Blender mapping.** Nav graph as empties plus an edge mesh; spawn grid as a
22×22 grid mesh with a boolean attribute (or face selection).

## 11. Stage vertex colour sets

**Done:** the first colour set now modulates stage materials (×2, alpha
multiplied) – see [levels.md](levels.md#vertex-colours). Remaining: the role
of `colorSet2` (constant 0.5 on stage 00; maybe a second blend/lighting
channel on other stages) and rarer sets (`bace`, `colorSet3/11/111/211`).

## 12. Texture animation (`TXAN`)

`TXAN` resources exist in the SPRP type list (the Raging Blast converter
uses them for eye texture swaps). Not present in Goku's or Vegeta's
costume 1; needs a survey (`tools/validate.py`-style) to find users and
decode the layout.

## 13. Mip levels

Every `TX2D` stores its full mip chain; only level 0 is decoded. Writing the
chain into packed DDS images would keep the game's hand-made mips (some
effect textures differ per level).

## 14. Sound

* `battle_ioram.pak/NN_<CHARA>.nub` (1.8 MB for Goku): header
  `00 02 01 00`, `u32 0x4D` (77 entries) followed by an offset table – the
  Namco NUB container (v2.1), supported by vgmstream; entries are voice clips.
* `se.par`, `stream.par` (PAR archives) – sound-effect and stream tables.
* `sound/` – global banks and streams.

Possible use: import voice clips as Speaker objects / Video Sequencer strips
synchronised with animations (the mapping from moves to clips is probably in
`battle_param` or `special/*.bin`).

## 15. Out of scope for 3D (but documented)

* 2D UI: `swfui/*.swfui` layouts with `.spr` sprite sheets (`TX2D` in SPRP)
  + `.vram`; `charaui/`, `customize/`, `tips/`, `result/`, `title/`. The
  existing SPRP/TX2D readers already decode these textures.
* Movies: `menu/*.m2v` – plain MPEG-2 video (playable with ffmpeg).
* Gameplay data: `*_battle_param_ioram.pak`, `special/attackdata.bin`,
  `shotData.bin`, `specialData.bin/.par`, `mission/`, `param/TwoPlatoons*`.
* Text: `message/message_jp.bin`.
