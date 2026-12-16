"""
Nintendo DS / Atlus Strange Journey (USA) binary codecs:
- LZ10 (0x10) and RLE (0x30) compression/decompression
- TBB1 / MTBL / FBIN archive parser & rebuilder
- GFNT texture decoder & encoder (formats 2=2bpp, 3=4bpp, 4=8bpp, 6=A5I3)
"""

import struct
import ndspy.lz10
from PIL import Image


def decompress_ds(data: bytes) -> tuple[bytes, int]:
    """Decompress DS BIOS LZ10 (0x10) or RLE (0x30). Returns (data, comp_type)."""
    if len(data) < 4:
        return bytes(data), 0
    comp = data[0]
    size = data[1] | (data[2] << 8) | (data[3] << 16)
    if comp == 0x10 and 0 < size < 16 * 1024 * 1024:
        try:
            return bytes(ndspy.lz10.decompress(data)), 0x10
        except Exception:
            return bytes(data), 0
    elif comp == 0x30 and 0 < size < 16 * 1024 * 1024:
        try:
            out = bytearray()
            i = 4
            n = len(data)
            while len(out) < size and i < n:
                flag = data[i]
                i += 1
                if flag & 0x80:
                    length = (flag & 0x7F) + 3
                    b = data[i]
                    i += 1
                    out.extend([b] * length)
                else:
                    length = (flag & 0x7F) + 1
                    out.extend(data[i : i + length])
                    i += length
            if len(out) == size:
                return bytes(out), 0x30
        except Exception:
            return bytes(data), 0
    return bytes(data), 0


def compress_rle(data: bytes) -> bytes:
    """Compress bytes using standard NDS BIOS RLE (SWI 14h, header 0x30)."""
    size = len(data)
    out = bytearray()
    out.append(0x30)
    out.append(size & 0xFF)
    out.append((size >> 8) & 0xFF)
    out.append((size >> 16) & 0xFF)
    i = 0
    n = len(data)
    while i < n:
        # Check run length of data[i]
        run = 1
        b = data[i]
        while i + run < n and data[i + run] == b and run < 130:
            run += 1
        if run >= 3:
            out.append(0x80 | (run - 3))
            out.append(b)
            i += run
        else:
            # Accumulate uncompressed literal bytes until a run of >= 3 or 128 bytes
            lit_start = i
            lit_len = 0
            while i < n and lit_len < 128:
                # Peek for run of >= 3
                if i + 2 < n and data[i] == data[i + 1] == data[i + 2]:
                    break
                i += 1
                lit_len += 1
            out.append(lit_len - 1)
            out.extend(data[lit_start : lit_start + lit_len])
    return bytes(out)


def compress_ds(data: bytes, comp_type: int) -> bytes:
    """Recompress data with the specified DS compression type (0, 0x10, 0x30)."""
    if comp_type == 0:
        return bytes(data)
    elif comp_type == 0x10:
        return bytes(ndspy.lz10.compress(data))
    elif comp_type == 0x30:
        return compress_rle(data)
    raise ValueError(f"Unsupported compression type: 0x{comp_type:02X}")


def align16(n: int) -> int:
    return (n + 15) & ~15


# ---------------------------------------------------------------------------
# MTBL / TBB1 / FBIN parsers & builders
# ---------------------------------------------------------------------------

def parse_mtbl(data: bytes) -> dict:
    """Parse a single MTBL block (starting at offset 0 of `data`)."""
    magic, hdr, body_sz, cnt = struct.unpack_from("<4sIII", data, 0)
    assert magic == b"MTBL" and hdr == 16, f"Bad MTBL header: {magic!r}, hdr={hdr}"
    body = data[hdr : hdr + body_sz]
    base_id = struct.unpack_from("<I", body, 0)[0]
    offs = list(struct.unpack_from(f"<{cnt}I", body, 4))
    nonzero = sorted(set(o for o in offs if o != 0))
    next_map = {}
    for idx, o in enumerate(nonzero):
        next_map[o] = nonzero[idx + 1] if idx + 1 < len(nonzero) else len(body)
    entries = []
    for o in offs:
        if o == 0:
            entries.append(None)
        else:
            entries.append(bytes(body[o : next_map[o]]))
    return {
        "base_id": base_id,
        "count": cnt,
        "offsets": offs,
        "entries": entries,
    }


def build_mtbl(base_id: int, entries: list[bytes | None]) -> bytes:
    """Rebuild an MTBL block with recalculated 16-byte-aligned offsets."""
    cnt = len(entries)
    table_raw_len = 4 + cnt * 4
    data_start = align16(table_raw_len)
    offsets = []
    chunks = bytearray()
    # Deduplicate? No, keep 1:1 offset per entry unless None (0) so every entry can be edited independently.
    # Actually check if original had shared offsets: if two entries are identical we don't need to share,
    # separate entries are safer and still tiny.
    cur = data_start
    for e in entries:
        if e is None:
            offsets.append(0)
        else:
            offsets.append(cur)
            padded_len = align16(len(e)) if len(e) > 0 else 16
            chunks.extend(e)
            chunks.extend(b"\x00" * (padded_len - len(e)))
            cur += padded_len

    body = bytearray()
    body.extend(struct.pack("<I", base_id))
    if cnt > 0:
        body.extend(struct.pack(f"<{cnt}I", *offsets))
    body.extend(b"\x00" * (data_start - len(body)))
    body.extend(chunks)

    header = struct.pack("<4sIII", b"MTBL", 16, len(body), cnt)
    return header + bytes(body)


def parse_tbb1(data: bytes) -> list[tuple[bytes, bytes]]:
    """Parse a TBB1 container into a list of (sub_magic, raw_sub_block) slices."""
    magic, hdr, cnt, total_sz = struct.unpack_from("<4sIII", data, 0)
    assert magic == b"TBB1" and hdr == 16, f"Bad TBB1 header: {magic!r}"
    offs = list(struct.unpack_from(f"<{cnt}I", data, 16))
    blocks = []
    for i, o in enumerate(offs):
        end = offs[i + 1] if i + 1 < cnt else total_sz
        block = bytes(data[o:end])
        blocks.append((block[:4], block))
    return blocks


def build_tbb1(blocks: list[bytes]) -> bytes:
    """Rebuild a TBB1 container with recalculated 16-byte-aligned sub-table offsets."""
    cnt = len(blocks)
    hdr_total = align16(16 + cnt * 4)
    offsets = []
    body = bytearray()
    cur = hdr_total
    for b in blocks:
        offsets.append(cur)
        padded_len = align16(len(b))
        body.extend(b)
        body.extend(b"\x00" * (padded_len - len(b)))
        cur += padded_len
    total_sz = hdr_total + len(body)
    header = bytearray(struct.pack("<4sIII", b"TBB1", 16, cnt, total_sz))
    if cnt > 0:
        header.extend(struct.pack(f"<{cnt}I", *offsets))
    header.extend(b"\x00" * (hdr_total - len(header)))
    return bytes(header) + bytes(body)


def parse_fbin(data: bytes) -> list[bytes]:
    """Parse an FBIN archive into a list of raw subfile bytes."""
    magic, cnt, hdr_sz = struct.unpack_from("<4sII", data, 0)
    assert magic == b"FBIN", f"Bad FBIN header: {magic!r}"
    expected_hdr = align16(12 + cnt * 4)
    assert hdr_sz == expected_hdr, f"Unexpected FBIN hdr_sz={hdr_sz} (expected {expected_hdr}) for cnt={cnt}"
    sizes = list(struct.unpack_from(f"<{cnt}I", data, 12))
    assert hdr_sz + sum(sizes) == len(data), f"FBIN size mismatch: {hdr_sz + sum(sizes)} != {len(data)}"
    subfiles = []
    cur = hdr_sz
    for sz in sizes:
        subfiles.append(bytes(data[cur : cur + sz]))
        cur += sz
    return subfiles


def build_fbin(subfiles: list[bytes]) -> bytes:
    """Rebuild an FBIN archive (header 16-byte aligned, subfiles contiguous)."""
    cnt = len(subfiles)
    hdr_sz = align16(12 + cnt * 4)
    header = bytearray(struct.pack("<4sII", b"FBIN", cnt, hdr_sz))
    for sf in subfiles:
        header.extend(struct.pack("<I", len(sf)))
    header.extend(b"\x00" * (hdr_sz - len(header)))
    return bytes(header) + b"".join(subfiles)


# ---------------------------------------------------------------------------
# GFNT texture decoder & encoder
# ---------------------------------------------------------------------------

def rgb555_to_rgba(val: int, transparent: bool = False) -> tuple[int, int, int, int]:
    r = (val & 0x1F) * 255 // 31
    g = ((val >> 5) & 0x1F) * 255 // 31
    b = ((val >> 10) & 0x1F) * 255 // 31
    a = 0 if transparent else 255
    return (r, g, b, a)


def rgba_to_rgb555(r: int, g: int, b: int) -> int:
    r5 = (r * 31 + 127) // 255
    g5 = (g * 31 + 127) // 255
    b5 = (b * 31 + 127) // 255
    return (r5 & 0x1F) | ((g5 & 0x1F) << 5) | ((b5 & 0x1F) << 10)


def decode_gfnt(raw_data: bytes) -> tuple[Image.Image, dict]:
    """Decode a (possibly RLE/LZ10 compressed) GFNT file into an RGBA PIL Image + metadata."""
    dec, comp = decompress_ds(raw_data)
    assert dec[:4] == b"GFNT", f"Not GFNT: {dec[:12]!r}"
    tex_fmt, w_shift, h_shift, pal_flag = struct.unpack_from("<4I", dec, 0x0C)
    width = 8 << w_shift
    height = 8 << h_shift
    n_pixels = width * height

    if tex_fmt == 2:
        pix_bytes = n_pixels // 4
    elif tex_fmt == 3:
        pix_bytes = n_pixels // 2
    elif tex_fmt in (4, 6):
        pix_bytes = n_pixels
    else:
        raise ValueError(f"Unsupported GFNT tex_fmt={tex_fmt}")

    pix = dec[0x1C : 0x1C + pix_bytes]
    tail = dec[0x1C + pix_bytes :]
    # Parse RGB555 palette from tail
    n_pal = len(tail) // 2
    palette_raw = list(struct.unpack_from(f"<{n_pal}H", tail, 0)) if n_pal else []
    extra_tail = tail[n_pal * 2 :]

    img = Image.new("RGBA", (width, height))
    out = img.load()

    if tex_fmt == 2:
        # 2bpp, 4 colors; palette may have 2-4 colors; fallback grayscale if palette short
        pal = [rgb555_to_rgba(c, transparent=(i == 0)) for i, c in enumerate(palette_raw)]
        while len(pal) < 4:
            # For 2bpp font sheets with 2-color or 4-color palettes
            v = [0, 85, 170, 255][len(pal)]
            pal.append((v, v, v, 0 if len(pal) == 0 else 255))
        for idx in range(n_pixels):
            ci = (pix[idx >> 2] >> ((idx & 3) * 2)) & 0x03
            out[idx % width, idx // width] = pal[ci]
    elif tex_fmt == 3:
        pal = [rgb555_to_rgba(c, transparent=(i == 0)) for i, c in enumerate(palette_raw)]
        while len(pal) < 16:
            pal.append((0, 0, 0, 0))
        for idx in range(n_pixels):
            ci = (pix[idx >> 1] >> ((idx & 1) * 4)) & 0x0F
            out[idx % width, idx // width] = pal[ci]
    elif tex_fmt == 4:
        pal = [rgb555_to_rgba(c, transparent=(i == 0)) for i, c in enumerate(palette_raw)]
        while len(pal) < 256:
            pal.append((0, 0, 0, 0))
        for idx in range(n_pixels):
            out[idx % width, idx // width] = pal[pix[idx]]
    elif tex_fmt == 6:
        # A5I3: low 3 bits = color index (0..7), high 5 bits = alpha (0..31)
        pal = [rgb555_to_rgba(c, transparent=False) for c in palette_raw]
        while len(pal) < 8:
            pal.append((255, 255, 255, 255))
        for idx in range(n_pixels):
            b = pix[idx]
            ci = b & 0x07
            a5 = (b >> 3) & 0x1F
            r, g, bl, _ = pal[ci]
            out[idx % width, idx // width] = (r, g, bl, a5 * 255 // 31)

    meta = {
        "comp": comp,
        "header_prefix": dec[:0x0C],
        "tex_fmt": tex_fmt,
        "w_shift": w_shift,
        "h_shift": h_shift,
        "pal_flag": pal_flag,
        "width": width,
        "height": height,
        "palette_raw": palette_raw,
        "tail_raw": tail,
        "extra_tail": extra_tail,
    }
    return img, meta


def encode_gfnt_indices(indices: bytes, meta: dict, tail_override: bytes | None = None) -> bytes:
    """Encode raw index/A5I3 pixel buffer back into GFNT using original metadata and compression."""
    tex_fmt = meta["tex_fmt"]
    w, h = meta["width"], meta["height"]
    n_pixels = w * h
    if tex_fmt == 2:
        pix = bytearray(n_pixels // 4)
        for idx in range(n_pixels):
            pix[idx >> 2] |= (indices[idx] & 0x03) << ((idx & 3) * 2)
    elif tex_fmt == 3:
        pix = bytearray(n_pixels // 2)
        for idx in range(n_pixels):
            pix[idx >> 1] |= (indices[idx] & 0x0F) << ((idx & 1) * 4)
    elif tex_fmt in (4, 6):
        assert len(indices) == n_pixels
        pix = bytes(indices)
    else:
        raise ValueError(f"Unsupported tex_fmt={tex_fmt}")

    header = meta["header_prefix"] + struct.pack(
        "<4I", tex_fmt, meta["w_shift"], meta["h_shift"], meta["pal_flag"]
    )
    tail = tail_override if tail_override is not None else meta["tail_raw"]
    raw_gfnt = header + bytes(pix) + tail
    return compress_ds(raw_gfnt, meta["comp"])
