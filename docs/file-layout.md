# File layout

```
dev_hdd0/game/SCEEXE000/USRDIR/
  00.99/            base install (9,248 files)
  01.01 … 26.01/    one folder per patch, containing only replaced/added files
  CHUNK, EBOOT.BIN, SAVEDIR_*, version, VER3INSTALL, s357security.bin
```

## Patch resolution (verified)

A game path such as `character/00_goku0_model1_ioram.pak.scz` resolves to the
copy in the **highest-numbered** patch folder that contains it (folder names
compared numerically, `00.99 < 01.01 < … < 26.01`). `io_import_dbzbr/gamefs.py`
builds this merged view once (≈0.1 s): 11,276 effective files, of which 2,793
come from patches. Patches mostly replace costumes (`*_modelN_*`), UI
(`customize/`, `swfui/`, `tips/`), `*_battle_param_ioram.pak` balance data and
`prx/` code modules; one stage (`20.01/map`) is patched.

## Folders of interest

| Folder | Content |
|---|---|
| `character/` | Per-character packs (see below), 50 characters, 923 costumes |
| `map/` | Stages `00`–`10` plus test stages `95`–`99`, `NN_startPointTbl.bin` |
| `effect/` | Per-character effect meshes/textures (`<chara>_ioram/vram.pak`) |
| `param/` | `mapNN.nod` navigation data, team tables |
| `shader/` | `shaderdata.par` (compiled RSX shaders, `PAR` archive) |
| `special/` | attack/shot/special-move tables |
| `menu/`, `swfui/`, `tips/`, `charaui/`, `customize/` | 2D UI (`.spr`/`.vram` sprite sheets, `.swfui`) and `.m2v` movies |
| `sound/` | `.nub` sound banks and streams |

Every asset is compressed: `*.scz` = `STPZ`/`SCD0` stream (see
[compression.md](compression.md)). The decompressed `*.pak` files are `STPK`
archives ([containers.md](containers.md)).

## Character packs

`NN_<key>_<kind>_<pool>.pak.scz`, `NN` = roster number, `key` e.g. `goku0`,
`vegeta1`:

| kind / pool | Content |
|---|---|
| `modelK_ioram` | `NN_<name>_<id>.spr` + `.ioram` (geometry) + `acce_…_ioram.pak/acce_….bin` (accessory attach data, `car\x01` tag) for costume *K* |
| `modelK_vram` | `NN_<name>_<id>.vram` (textures) |
| `battle_ioram` | `mList.par` (battle animations), `NN_<NAME>.nub` (voice bank), `facial.bin`, `se.par`, `stream.par`, `trace_ioram.pak` / `beam_ioram.pak` (trail/beam meshes) |
| `battle_vram` | textures for the trace/beam meshes |
| `battle_param_ioram` | gameplay parameters (patched frequently) |
| `menu_ioram` | menu/selection `.spa` clips (`chara_select`, `provocation1-4`, …) + `menu_config_chara.bin` |

Costume numbers run from 1 up to 35 (Goku). The SPR inside a costume pack
has its own name (e.g. costume 25 of Vegeta is `07_vegeta_1_e04.spr`).

## Pairing rule (verified)

* `X_ioram.pak` always has a matching `X_vram.pak` (replace `_ioram` with
  `_vram`).
* Inside the packs, an SPR names its companions in its header
  (`ioram_name`, `vram_name`, e.g. `00_goku_0_a00.ioram` /
  `00_goku_0_a00.vram`); those names are looked up among the leaves of the
  ioram pack (for `.ioram`) and the vram pack (for `.vram`).
