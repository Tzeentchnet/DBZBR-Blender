# DBZBR-Blender

A Blender 5.2 add-on that imports **Dragon Ball Zenkai Battle Royale**
(Namco System 357) assets straight from the game's compressed packs:

* character models – meshes, skeletons, skin weights, materials and textures,
  all 923 costumes of the 50 characters;
* animations – battle (`mList.par`) and menu clips as Blender actions;
* stages – geometry, display layers (collision, destructible states, sky) and
  locators.

No external tools: `.scz` decompression, texture decoding and geometry
conversion are pure Python + numpy.

* Add-on: [`io_import_dbzbr/`](io_import_dbzbr) – see [docs/addon.md](docs/addon.md)
  for installation and usage.
* Format documentation: [`docs/`](docs/README.md).
* Validation and survey scripts: [`tools/`](tools).

## Screenshots

![Character models imported with the add-on](docs/images/chars3.png)
*A selection of imported character models.*

| Animated | Rest pose |
|---|---|
| ![Goku, costume 1, posed with an SPA clip](docs/images/00_goku0_costume1_anim.png) | ![Statue character, costume 1, rest pose](docs/images/38_stone_costume1_rest.png) |
| `00_goku0`, costume 1, posed by an SPA clip | `38_stone`, costume 1, in the rest pose |

![Overview of stage 10, Kami's Lookout](docs/images/map_10_overview.png)
*Stage 10 (Kami's Lookout): geometry, layers and locators.*

![Stage 00 rendered without and with vertex-colour modulation](docs/images/sheet.png)
*Stage 00 without (left) and with (right) vertex-colour modulation – fog cards
fade out instead of rendering as hard-edged grey sheets
([docs/levels.md](docs/levels.md#vertex-colours)).*

## Quick start

1. Install `io_import_dbzbr` (zip it, *Preferences › Get Extensions › Install
   from Disk*) and enable it.
2. In its preferences set the game folder, e.g.
   `…/dev_hdd0/game/SCEEXE000/USRDIR`.
3. Open *View3D › Sidebar › DBZBR*, click **Scan Game Folder**, pick a
   character and costume, **Import Character**, then **List Animations** and
   import clips onto the new armature.

Later patch folders (`01.01` … `26.01`) automatically override the base
install (`00.99`).
