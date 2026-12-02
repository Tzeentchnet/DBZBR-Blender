# Archives: STPK and PAR

## STPK (`*.pak`) – big-endian

Implementation: [`formats/stpk.py`](../io_import_dbzbr/formats/stpk.py).

```
0x00 char[4] "STPK"
0x04 u32     1
0x08 u32     entry_count
0x0C u32     16 (header size)
0x10 entry[entry_count], 48 bytes each:
       u32  offset        relative to the start of *this* STPK
       u32  size
       u32  0, 0
       char name[32]
```

* Entries can be STPK archives themselves (`acce_…_ioram.pak`,
  `trace_ioram.pak`, `pebs_00_map.pak`), nested any depth.
* **Zero-sized entries** exist (e.g. `_m_ioram.pak` in
  `effect/burter_ioram.pak`) and their offset points at the *next* entry's
  data, which may begin with `STPK` – only treat an entry as a nested archive
  when `size >= 16`. (verified)
* Data is aligned to 0x20 (ioram packs) or 0x80 (vram packs).

## PAR (`*.par`) – big-endian

Used for `mList.par` (battle animations), `se.par`, `stream.par`,
`shaderdata.par`. Implementation:
[`formats/anim.py`](../io_import_dbzbr/formats/anim.py) (`PAR`).

```
0x00 char[4] "PAR\x02"
0x04 u32     2
0x08 u32     count
0x0C u32     0x03000000 (flags)
0x10 u32     offset[count]                 -> padded to 16 bytes
     char    name[count][32]               (names longer than 31 chars are truncated)
     u32     unknown[count] (always 0)     -> padded to 16 bytes
     u32     size[count]                   -> padded to 16 bytes
     data, each entry aligned to 0x80
```

* Unused slots have `size == 0` and share the offset of the next real entry.
* `mList.par` of a character has ~500 slots (Goku: 539); some are
  placeholders (`<chara>_dummy.spa`, one track, zero frames). The whole cast
  has 19,306 clips across battle and menu packs, 153 of them placeholders.
* Because names are truncated to 31 characters, the same move can appear as
  e.g. `…provocation1.spa` (menu pack) and `…provocation1.sp` (battle pack).
