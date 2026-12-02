"""Spike "SCD0" compression (.scz files, STPZ wrapper).

Every compressed asset of Dragon Ball Zenkai Battle Royale is either a bare
``SCD0`` stream or an ``STPZ`` wrapper around one.  The format was reversed
from ``dbrb_compressor.exe`` (LZ part) and from game data (Huffman part); see
``docs/compression.md`` for the full description.

All chunk headers are 16 bytes, little-endian::

    char[4] magic      # stored reversed: b"0DCS" == "SCD0"
    u32     size       # decompressed size of this chunk
    u32     total      # size of this chunk including the 16-byte header
    u32     extra      # SCD0: block size (0x3C00), SCH0: symbol count,
                       # SCLH: size of the nested Huffman chunk

Chunk kinds:

``0DCS``  container; payload is a sequence of block chunks
``0RCS``  raw block
``0LCS``  LZ block (1-byte distance window, see :func:`lz_decode`)
``0HCS``  Huffman block (canonical-less code table + MSB-first bit stream)
``HLCS``  Huffman-coded LZ block: payload is a ``0HCS`` chunk whose output is
          itself a complete ``0LCS`` chunk (header included)
"""

import struct

import numpy as np

__all__ = ["decompress", "is_compressed", "SCZError", "lz_decode", "huffman_decode"]

_HDR = struct.Struct("<4sIII")


class SCZError(Exception):
    pass


def is_compressed(data):
    head = bytes(data[:4])
    return head in (b"STPZ", b"0DCS")


# --------------------------------------------------------------------------
# LZ
# --------------------------------------------------------------------------

def lz_decode(src, out_size):
    """Decode an SCL0 stream.

    Token byte ``t``: ``n = (t >> 3) * 4 + ((t >> 1) & 3)`` bytes.  If
    ``t & 1`` the next byte is a back distance (1..255) into the output and
    ``n`` bytes are copied from there (overlap allowed, byte-wise semantics);
    otherwise ``n`` literal bytes follow.
    """
    src = bytes(src)
    out = bytearray()
    i = 0
    end = len(src)
    while i < end and len(out) < out_size:
        t = src[i]
        i += 1
        n = ((t >> 3) << 2) | ((t >> 1) & 3)
        if t & 1:
            d = src[i]
            i += 1
            if d == 0:
                raise SCZError("LZ distance 0")
            start = len(out) - d
            if start < 0:
                raise SCZError("LZ distance before block start")
            if d >= n:
                out += out[start:start + n]
            else:
                # overlapping copy: repeat the d-byte period
                period = out[start:]
                reps = n // d + 1
                out += (period * reps)[:n]
        else:
            out += src[i:i + n]
            i += n
    if len(out) < out_size:
        raise SCZError("LZ size mismatch %d != %d" % (len(out), out_size))
    # the game's decoder runs to the end of the input and keeps out_size
    # bytes; a final token may overshoot (seen in 08_trunks0_model12)
    return bytes(out[:out_size])


# --------------------------------------------------------------------------
# Huffman
# --------------------------------------------------------------------------

def huffman_decode(table_bytes, count, bitstream, out_size):
    """Decode an SCH0 bit stream with numpy.

    The table is ``count`` entries of ``<u16 code, u8 len<<3, u8 symbol>``.
    Codes are read MSB-first from the byte stream.  Instead of walking bits
    one by one, every bit position's symbol/length is resolved at once with a
    lookup table, then the chain of symbol start positions is followed with
    vectorised pointer doubling.
    """
    tab = np.frombuffer(table_bytes, dtype=np.uint8, count=count * 4).reshape(count, 4)
    codes = tab[:, 0].astype(np.uint32) | (tab[:, 1].astype(np.uint32) << 8)
    lens = (tab[:, 2] >> 3).astype(np.uint32)
    syms = tab[:, 3]
    if count == 0 or out_size == 0:
        return b""
    L = int(lens.max())
    if L == 0:
        # single symbol stream
        return bytes([int(syms[0])]) * out_size
    if L > 24:
        raise SCZError("Huffman code too long: %d" % L)

    lut_sym = np.zeros(1 << L, dtype=np.uint8)
    lut_len = np.zeros(1 << L, dtype=np.int32)
    for c, n, s in zip(codes.tolist(), lens.tolist(), syms.tolist()):
        if n == 0:
            continue
        lo = c << (L - n)
        hi = (c + 1) << (L - n)
        lut_sym[lo:hi] = s
        lut_len[lo:hi] = n

    b = np.frombuffer(bytes(bitstream), dtype=np.uint8)
    nbits = b.size * 8
    padded = np.zeros(b.size + 4, dtype=np.uint32)
    padded[:b.size] = b
    # 32-bit big-endian word starting at every byte
    words = (padded[:-3] << 24) | (padded[1:-2] << 16) | (padded[2:-1] << 8) | padded[3:]
    pos = np.arange(nbits, dtype=np.int64)
    shift = (32 - L - (pos & 7)).astype(np.uint32)
    win = (words[pos >> 3] >> shift) & ((1 << L) - 1)
    sym_at = lut_sym[win]
    len_at = lut_len[win]
    if not len_at[0]:
        raise SCZError("Huffman stream starts with an invalid code")

    # next-symbol pointer; invalid / overflowing positions go to the sentinel
    sentinel = nbits
    nxt = np.empty(nbits + 1, dtype=np.int64)
    nxt[:nbits] = pos + len_at
    nxt[:nbits][len_at == 0] = sentinel
    nxt[nxt > sentinel] = sentinel
    nxt[sentinel] = sentinel

    # positions of symbols 0..out_size-1 via binary lifting
    idx = np.arange(out_size, dtype=np.int64)
    cur = np.zeros(out_size, dtype=np.int64)
    jump = nxt
    bit = 0
    while (1 << bit) < out_size:
        sel = ((idx >> bit) & 1).astype(bool)
        cur[sel] = jump[cur[sel]]
        jump = jump[jump]
        bit += 1
    if cur[-1] >= sentinel:
        raise SCZError("Huffman stream ended early")
    return sym_at[cur].tobytes()


# --------------------------------------------------------------------------
# Chunk walker
# --------------------------------------------------------------------------

def _decode_block(data, off):
    """Decode the block chunk at ``off``; returns (bytes, total_size)."""
    magic, size, total, extra = _HDR.unpack_from(data, off)
    payload = data[off + 16:off + total]
    if magic == b"0RCS":
        return bytes(payload[:size]), total
    if magic == b"0LCS":
        return lz_decode(payload, size), total
    if magic == b"0HCS":
        table = payload[:extra * 4]
        return huffman_decode(table, extra, payload[extra * 4:], size), total
    if magic[0:1] == b"H":
        # Huffman-wrapped chunk of kind "0" + magic[1:]
        inner, _ = _decode_block(data, off + 16)
        if inner[:4] != b"0" + magic[1:]:
            raise SCZError("unexpected inner chunk %r in %r" % (inner[:4], magic))
        out, _ = _decode_block(inner, 0)
        if len(out) != size:
            raise SCZError("size mismatch in %r" % magic)
        return out, total
    raise SCZError("unknown chunk %r at 0x%X" % (magic, off))


def decompress_scd0(data, off=0):
    magic, size, total, block = _HDR.unpack_from(data, off)
    if magic != b"0DCS":
        raise SCZError("not an SCD0 stream (%r)" % magic)
    out = bytearray()
    p = off + 16
    end = off + total
    while p < end and len(out) < size:
        blk, n = _decode_block(data, p)
        out += blk
        p += n
    if len(out) != size:
        raise SCZError("SCD0 size mismatch %d != %d" % (len(out), size))
    return bytes(out)


def decompress(data):
    """Decompress a ``.scz`` file (STPZ-wrapped or bare SCD0).

    Data that is not compressed is returned unchanged.
    """
    data = memoryview(data).tobytes() if not isinstance(data, bytes) else data
    if data[:4] == b"STPZ":
        return decompress_scd0(data, 16)
    if data[:4] == b"0DCS":
        return decompress_scd0(data, 0)
    return data
