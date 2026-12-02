# Textures (TX2D)

Implementation: [`formats/texture.py`](../io_import_dbzbr/formats/texture.py),
[`blender/textures.py`](../io_import_dbzbr/blender/textures.py).

## Header (36 bytes, big-endian)

```
0x00 u32 location        2 (VRAM)
0x04 u32 vram_offset
0x08 u32 0
0x0C u32 size            all mip levels
0x10 u16 width;  u16 height
0x14 u16 depth;  u16 mip_count
0x18 u32 0
0x1C u32 0xA7280A8x      GCM sampler/remap word (low nibble varies 0..4)
0x20 u32 format          code = format >> 27
```

An optional `AcdbTexture` child (28 bytes: two u32 = 1, two floats = 1.0, …)
appears on some textures (UV scale/wrap settings, inferred).

## Format codes

Derived by checking `size` against the mip-chain size for every texture in
all costumes, stages and effects (5,800+ textures), then confirmed visually:

| `format >> 27` | format | evidence |
|---|---|---|
| 0 | A8R8G8B8 (assumed, swizzled) | not present in retail data |
| 1 | DXT1 | size, visual (verified) |
| 3 | DXT5 | size; DXT3 decode is noise, DXT5 decode clean (verified) |
| 4 | DXT5 | size, visual (verified) |
| 5 | R5G6B5, Morton-swizzled | only `36_gohan7` `eye_R`; correct only after unswizzling (verified) |

The bits below the code vary (`0x0F4…`, `0x0F8…`, `0x0FC…`, `0x1F8…`) without
changing the pixel format.

## Layout

* DXT data is stored **linearly** in standard (PC/little-endian) block order –
  no byte swapping, no tiling. (verified)
* Uncompressed formats use RSX swizzling: texel index = Morton interleave of x
  and y bits (x first) while both axes still have bits, then the remaining
  bits of the longer axis.
* The full mip chain follows the top level; the importer decodes level 0.

## Normal maps

Normal maps are DXT5 with **Y replicated into R, G and B and X in alpha**
(grey RGB + alpha), i.e. the "DXT5nm" layout with the colour channels
duplicated. (verified on all character normal maps: R = G = B)

Which channel is X and the sign of Y were chosen from the data rather than
assumed: for a height-derived field `p = -h_u`, `q = -h_v` the derivatives
`dp/du` and `dq/dv` (both parts of the Laplacian) correlate positively. Over
32 character normal maps, *X = A, Y = G, +Y up* gives the highest mean
correlation (0.39; swapped channels 0.16; flipped Y −0.39). Individual maps
disagree, so treat this as **most likely**, not verified.

The importer detects this encoding (R ≈ G ≈ B, alpha varying around 0.5) and
rebuilds an RGB tangent-space normal map (`Z = sqrt(1 - X² - Y²)`), stored as
non-colour data. Some `_N`-suffixed textures are really colour maps; the
material layer (`normalMap`, `normalMap1`, …) decides the role.

## Import path in Blender

Textures are decoded with numpy (vectorised over all 4x4 blocks) straight into
`Image.pixels.foreach_set` and packed into the `.blend` – no DDS/PNG files are
written. A 1024x1024 DXT5 decodes in ~0.1 s.
