# `.scz` compression (STPZ / SCD0)

Implementation: [`io_import_dbzbr/formats/scz.py`](../io_import_dbzbr/formats/scz.py).
Verified by decompressing every `.scz` in the game: each block's output size
matches its header and every stream's total matches the `SCD0` size.

The LZ part was taken from the disassembly of `dbrb_compressor.exe` (the
closed tool `game-assets-converter` shells out to; read with `objdump`, not
executed). That tool only knows `SCD0`/`SCL0`; the Huffman part used by
Zenkai was reversed from the data.

## STPZ wrapper (big-endian)

```
0x00 char[4] "STPZ"
0x04 u32     1
0x08 u32     number of top-level entries of the STPK inside
0x0C u32     alignment of the original pack (0x20 ioram, 0x80 vram)
0x10         SCD0 stream
```

Small files (`mapid.bin.scz`, `shaderdata.par.scz`, …) are bare `SCD0`
streams without the wrapper.

## Chunk header (little-endian!)

Every chunk starts with 16 bytes:

```
char[4] magic   stored byte-reversed: "0DCS" in the file means "SCD0"
u32     size    decompressed size of the chunk
u32     total   size of the chunk *including* this header
u32     extra   meaning depends on the chunk type
```

| file magic | name | extra | payload |
|---|---|---|---|
| `0DCS` | SCD0 container | block size (`0x3C00`) | sequence of block chunks |
| `0RCS` | raw block | 0 | `size` stored bytes |
| `0LCS` | LZ block | 0 | LZ stream |
| `0HCS` | Huffman block | symbol count | code table + bit stream |
| `HLCS` | Huffman-coded LZ block | size of inner LZ chunk | a `0HCS` chunk whose output is a complete `0LCS` chunk (header included) |

Each block decodes to at most `0x3C00` bytes, independently of the others (LZ
distances never cross block boundaries). Block usage in the retail data:
`HLCS` 5,957 · `0LCS` 6,116 · `0HCS` 198 · `0RCS` 45 (character packs of
Goku alone).

## LZ (`SCL0`)

Byte-oriented, 255-byte window:

```
loop until output is full:
    t = next byte
    n = (t >> 3) * 4 + ((t >> 1) & 3)        # 0..127 bytes
    if t & 1:                                # back-reference
        d = next byte                        # distance 1..255
        copy n bytes from output[-d] (byte by byte, overlap allowed)
    else:                                    # literal run
        copy n bytes from input
```

The final token of a block may run past the block size (seen once, in
`08_trunks0_model12_ioram`: 15,403 bytes for a 15,360-byte block). The
original decoder loops until the input is consumed and keeps `size` bytes, so
the excess is discarded. (verified: the pack then parses and validates)

## Huffman (`SCH0`)

```
0x00 header (0HCS, size, total, count)
0x10 count x { u16 code (LE), u8 length << 3, u8 symbol }   sorted by length, longest first
     bit stream
```

* Codes are prefix-free but *not* canonical – use the stored code values.
* The bit stream is read **MSB-first** per byte; a symbol is the table entry
  whose `length` leading bits equal `code`.
* Maximum code length seen: 12 bits.

The importer decodes it without a per-bit Python loop: the symbol/length at
every bit position is looked up at once with numpy, and the chain of symbol
start positions is followed by pointer doubling (`O(n log n)` vectorised).
Overall throughput is ~11 MB/s of output in Blender's Python, so a costume
(~5 MB) loads in under half a second.
