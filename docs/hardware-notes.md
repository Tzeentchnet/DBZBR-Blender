# Hardware notes (Namco System 357)

System 357 is PS3-based arcade hardware (Cell PPU/SPUs + RSX), so the data
follows PS3 conventions:

* **Big-endian** for all game structures (STPK, PAR, SPRP, SPA, vertex data).
  The only little-endian data are the `SCD0` compression headers and the
  Huffman code table, i.e. the tool-chain side (the compressor ran on PC).
* **Two memory pools.** Every pack is split into `*_ioram.pak` and
  `*_vram.pak`:
  * *IORAM* – main (XDR) memory, read by the CPU: SPR resource tables,
    character vertex/index buffers, animations, parameters.
  * *VRAM* – RSX local (GDDR3) memory, read directly by the GPU: textures and,
    for stages, vertex/index buffers too (VBUF `location = 2`).
* **RSX texture rules**: DXT data linear; uncompressed textures Morton
  swizzled; `TX2D +0x1C` (`0xA7280A8x`) looks like a GCM remap/control word.
* Triangle strips with u16 indices and degenerate joins (RSX-friendly).

## RAM dumps (Zenkai-Battle-Ram-Dumper)

The RAM dumper runs the game in RPCS3, swaps a costume into Goku's slot,
and scans process memory for the `STPK` magic:

* IORAM packs were found in the host range `0x24000000-0x24C5F780` (the 8th
  `STPK` hit), VRAM packs in `0x100000000-0x180000000` (first hits).
* It exists because the community lacked a decompressor for Zenkai's `.scz`
  (the Huffman block type). With [compression.md](compression.md) the packs
  can be read directly from disk, which also avoids dump artefacts:
  * in memory, pointer fields hold absolute addresses instead of offsets –
    e.g. BONE offsets, which the importer rebases using
    `entry_offset - 0x24` (as game-assets-converter does);
  * dumps cut at the next `STPK` hit may include trailing garbage.

On disk the data is identical to the loaded data apart from those pointer
fields, so the importer works on disk files only.
