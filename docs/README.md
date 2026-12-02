# DBZ Zenkai Battle Royale – format notes

Reverse-engineering notes for *Dragon Ball Zenkai Battle Royale* (Namco
System 357 / PS3 hardware, build 3.26.01, 2017-12-25), written while building
the Blender importer in [`io_import_dbzbr/`](../io_import_dbzbr).

Everything here was checked against the retail data; statements marked
**(verified)** were tested over the whole data set with the scripts in
[`tools/`](../tools), statements marked **(inferred)** are best guesses.

## Examples

All renders below are retail data imported with the add-on and rendered in
Blender.

![Character models imported with the add-on](images/chars3.png)
*A selection of imported character models.*

| Animated | Rest pose |
|---|---|
| ![Goku, costume 1, posed with an SPA clip](images/00_goku0_costume1_anim.png) | ![Statue character, costume 1, rest pose](images/38_stone_costume1_rest.png) |
| `00_goku0`, costume 1, posed by an SPA clip ([animation.md](animation.md)) | `38_stone`, costume 1, in the rest pose |

![Overview of stage 10, Kami's Lookout](images/map_10_overview.png)
*Stage 10 (Kami's Lookout) imported as a whole: geometry, layers and locators
([levels.md](levels.md)).*

![Stage 00 rendered without and with vertex-colour modulation](images/sheet.png)
*Stage 00 rendered without (left) and with (right) vertex-colour modulation.
Without it the fog cards show as hard-edged grey sheets
([levels.md – Vertex colours](levels.md#vertex-colours)).*

| Document | Contents |
|---|---|
| [file-layout.md](file-layout.md) | `USRDIR` layout, patch folders, file naming, pack pairing |
| [compression.md](compression.md) | `.scz` files: `STPZ` wrapper, `SCD0` streams, LZ and Huffman blocks |
| [containers.md](containers.md) | `STPK` archives and `PAR` archives |
| [spr-format.md](spr-format.md) | `SPRP` resource files: textures, materials, vertex buffers, scene graph, skeleton |
| [textures.md](textures.md) | `TX2D` formats, swizzling, normal-map encoding |
| [animation.md](animation.md) | `SPA` clips, quaternion packing, how keys combine with the skeleton |
| [levels.md](levels.md) | Stage packs, VRAM-resident geometry, layers, locators, spawn tables |
| [hardware-notes.md](hardware-notes.md) | IORAM vs VRAM, endianness, RAM-dump differences (System 357 / RSX) |
| [addon.md](addon.md) | Using the Blender add-on, its architecture, and the test tools |
| [futurework.md](futurework.md) | Data not imported yet (particles, effects, eye drivers, toon shading, …) and what is known about it |

## Credits / references

* [ascomods/game-assets-converter](https://github.com/ascomods/game-assets-converter)
  – SPRP/STPK/VBUF/BONE/MTRL layouts for the Raging Blast family (same engine).
* [ascomods/anim-converter](https://github.com/ascomods/anim-converter) – SPA
  layout (its rotation decoding is Euler-based and documented as buggy; the
  correct quaternion decoding is described in [animation.md](animation.md)).
* [316austin316/Zenkai-Battle-Ram-Dumper](https://github.com/316austin316/Zenkai-Battle-Ram-Dumper)
  – shows which packs live in which memory pool on hardware/RPCS3.

## Summary of what is new relative to the references

* The `SCD0` Huffman block type (`0HCS`/`HLCS`), which the community
  compressor (`dbrb_compressor.exe`) does not implement, is fully documented –
  `.scz` files no longer need RAM dumps or external tools.
* SPA rotations are *smallest-three quaternions*, not Euler angles, and keys
  are relative to the joint's rest orientation.
* `TX2D` format codes for Zenkai (`fmt >> 27`), including Morton-swizzled
  RGB565.
* VBUF location flags (geometry may live in VRAM), triangle-strip index
  buffers, stage locators and layers.
