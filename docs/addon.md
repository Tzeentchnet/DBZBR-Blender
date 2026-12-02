# The Blender add-on

Target: **Blender 5.2** (tested on 5.2.2 LTS). Pure Python + numpy (bundled
with Blender); no external tools, no temporary files.

## Install

* Zip the `io_import_dbzbr` folder and use *Edit › Preferences › Get
  Extensions › Install from Disk* (it ships a `blender_manifest.toml`), or
* copy/symlink `io_import_dbzbr` into your extensions/add-ons directory and
  enable *DBZ Zenkai Battle Royale Importer*.

In the add-on preferences set **Game Folder (USRDIR)** – the folder that
contains `00.99`, `01.01`, … (a game root or a patch folder also works).

## Using it

### Sidebar browser (View3D › Sidebar › DBZBR)

1. **Scan Game Folder** – indexes all patch folders (latest patch wins):
   50 characters / 923 costumes, 16 stages.
2. **Characters** – pick a character, a costume, **Import Character**:
   armature + skinned meshes + materials + packed textures in a new
   collection. The armature becomes active.
3. **Animations** – **List Animations** reads the character's battle and
   menu packs; filter by name, tick clips (or *Check Filtered*), then
   *Import Checked* / *Import Highlighted*. Each clip becomes an Action
   (fake user, frame range set) on the active armature; the first one is
   assigned.
4. **Stages** – pick a stage, **Import Stage**: geometry per display layer
   collection, collision layers hidden, locators as empties, and the
   animated intro cameras sequenced on the timeline (camera-switching
   markers, 60 fps, frames 0–600) plus the static win/lose cameras.

### File › Import

* **DBZ Battle Royale Model / Level** – a `*_ioram.pak.scz` (its
  `*_vram.pak.scz` is found automatically), a decompressed `.pak`, or an
  extracted `.spr` with its `.ioram`/`.vram` next to it. Multi-select works.
* **DBZ Battle Royale Animation** – a `battle_ioram`/`menu_ioram` pack,
  `mList.par` or a single `.spa`, applied to the active armature; optional
  name filter.

### Options

| Option | Default | Effect |
|---|---|---|
| Scale | 1.0 | game units are metres |
| Armature | on | build the skeleton and skin weights |
| Pack Textures | on | store decoded images in the .blend |
| Hide Alternate Parts | on | hide nodes the game hides (spare mouths, swappable items) |
| Flip V | on | convert UV origin |
| Skip / Hide Collision | off / on | stage collision layers |
| Vertex Colours | on | modulate stage materials by vertex colour (fog, decal fades) |
| Vertex Colour Scale | 2.0 | 0.5 is neutral in the game |
| Intro Cameras | on | create the stage's animated cameras |
| Sequence Cameras | on | shots back to back with camera-bound markers |
| Camera Lens | 35 mm | focal length (not in the game data) |
| Game FPS | 60 | key times are 60 fps game frames |
| Translation | on | import translation tracks (root motion) |
| Skip Empty Clips | on | skip `*_dummy.spa` placeholders |

## What gets created

* **Meshes** – one object per Maya shape; its VBUFs (one per material)
  become material slots. Custom split normals from the game normals, all UV
  sets (`map1`, `map2`, …), all colour sets as byte-colour attributes, skin
  weights as vertex groups, Armature modifier.
* **Armature** – joints become bones with their exact rest matrices (bone +Y
  along the joint's -X axis); each bone keeps the game `rel` matrix in
  `dbzbr_rel` for later animation import.
* **Materials** – Principled BSDF: `colorMap` → Base Color (+ Alpha when the
  texture has alpha, dithered render method), `normalMap` → Normal Map node
  (DXT5nm rebuilt to RGB), `specularMap` → Specular IOR Level, other layers
  as unconnected labelled image nodes; per-layer UV maps from the scene
  graph. `AcdbMtrl` floats are kept in `dbzbr_params`.
* **Actions** – slotted actions (Blender 4.4+ API) filled with
  `keyframe_points.foreach_set`, linear interpolation.

## Blender 5.x features used

* numpy everywhere: `foreach_set` for vertices, loops, polygons, UVs, colour
  attributes, image pixels and keyframes.
* Direct texture import: DXT/RGB565 decoded in numpy into
  `Image.pixels`, then `Image.pack()`.
* Slotted actions / channelbags (`bpy_extras.anim_utils.action_ensure_channelbag_for_slot`).
* `normals_split_custom_set_from_vertices` (no auto-smooth needed since 4.1).
* `Material.surface_render_method` (EEVEE Next), colour attributes API,
  extension manifest.

## Code layout

```
io_import_dbzbr/
  __init__.py            registration (also importable without bpy)
  blender_manifest.toml
  gamefs.py              merged patch-folder file system
  assets.py              pack pairing, catalogue of characters/stages/clips
  formats/               pure Python + numpy, no bpy
    scz.py               STPZ/SCD0 decompression (LZ + Huffman)
    stpk.py              STPK archives
    sprp.py              SPRP resource container
    model.py             VBUF/MTRL/SCNE/BONE -> Model
    texture.py           TX2D + DXT1/DXT5/RGB565 decoding
    anim.py              PAR archives, SPA clips, quaternion unpacking
  blender/
    build.py             armature, meshes, weights, hierarchy, locators
    materials.py         node materials
    textures.py          in-memory images, normal-map rebuild
    animation.py         SPA -> Action
    cameras.py           stage intro / result cameras
  operators.py           import operators + browser operators
  ui.py                  preferences, scene state, sidebar panels
```

## Test tools (`tools/`)

Run with Blender's Python (`<blender>/5.2/python/bin/python.exe`) or
headless Blender:

| Script | Purpose |
|---|---|
| `survey.py USRDIR [filter]` | decompress every `.scz`, count chunk kinds and entry types |
| `ls.py USRDIR rel…` | list the STPK tree of a pack |
| `tex_survey.py USRDIR [filters]` | TX2D format words vs. sizes |
| `vdecl_survey.py USRDIR [filters]` | every vertex declaration in the game |
| `validate.py USRDIR [filters]` | parse every model + decode every texture |
| `anim_validate.py USRDIR` | parse every clip, check quaternion invariants and bone names |
| `blender_smoke_test.py -- USRDIR OUT …` | headless import + Workbench renders |
| `blender_ui_test.py -- USRDIR` | drives all operators headlessly |
| `export_samples.py -- USRDIR OUT char/map …` | saves a sample import as .blend + preview renders |
| `peb_dump.py file.peb` | dumps a particle-emitter tree (see futurework.md) |

## Known limitations

See [futurework.md](futurework.md) for details on each.


* Toon shading (`AcdbMtrl`), outlines (`DbzEdgeInfo`-style), `TXAN` eye
  texture animation, `DRVN` driven keys and the embedded `ANIM` are not
  converted; `.peb` particle emitters and `.nod`/`startPointTbl` data are not
  imported.
* Only mip level 0 of textures is decoded.
* Facial expression mapping (`facial.bin`) is not decoded; facial clips
  import like any other clip.
