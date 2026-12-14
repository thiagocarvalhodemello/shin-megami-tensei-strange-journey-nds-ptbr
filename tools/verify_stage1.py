import sys, os, struct
sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
import ds_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    all_files = []

    def walk(folder, p=""):
        for name in folder.files:
            all_files.append((p + name, folder.idOf(name)))
        for subname, sub in folder.folders:
            walk(sub, p + subname + "/")

    walk(rom.filenames)

    # 1. Round-trip test on all MTBL / TBB1 / FBIN files + RLE/LZ10
    rt_ok = 0
    rt_fail = 0
    weird_samples = []
    high_byte_samples = []

    def check_tbb_or_mtbl(label, raw_bytes):
        nonlocal rt_ok, rt_fail
        dec, comp = ds_codec.decompress_ds(raw_bytes)
        # Verify compression round-trip
        if comp in (0x10, 0x30):
            recomp = ds_codec.compress_ds(dec, comp)
            redec, _ = ds_codec.decompress_ds(recomp)
            assert redec == dec, f"Comp round-trip mismatch on {label}"

        if dec[:4] == b"TBB1":
            blocks = ds_codec.parse_tbb1(dec)
            rebuilt_blocks = []
            for bm, bdata in blocks:
                if bm == b"MTBL":
                    m = ds_codec.parse_mtbl(bdata)
                    inspect_entries(label, m["entries"])
                    rb = ds_codec.build_mtbl(m["base_id"], m["entries"])
                    # Verify re-parsed entries match 100%
                    m2 = ds_codec.parse_mtbl(rb)
                    assert m2["base_id"] == m["base_id"] and len(m2["entries"]) == len(m["entries"])
                    for e1, e2 in zip(m["entries"], m2["entries"]):
                        if e1 is None:
                            assert e2 is None
                        else:
                            # Strip trailing zero padding (16-byte alignment) for comparison
                            assert e1.rstrip(b"\x00") == e2.rstrip(b"\x00"), f"Entry mismatch in {label}"
                    rebuilt_blocks.append(rb)
                else:
                    rebuilt_blocks.append(bdata)
            rebuilt = ds_codec.build_tbb1(rebuilt_blocks)
            blocks2 = ds_codec.parse_tbb1(rebuilt)
            assert len(blocks2) == len(blocks)
            rt_ok += 1
        elif dec[:4] == b"MTBL":
            m = ds_codec.parse_mtbl(dec)
            inspect_entries(label, m["entries"])
            rb = ds_codec.build_mtbl(m["base_id"], m["entries"])
            m2 = ds_codec.parse_mtbl(rb)
            assert len(m2["entries"]) == len(m["entries"])
            rt_ok += 1

    def inspect_entries(label, entries):
        for mi, chunk in enumerate(entries):
            if not chunk:
                continue
            w0 = struct.unpack_from("<H", chunk, 0)[0]
            if w0 != 0xFFFF and (w0 & 0xFF00) != 0x8000 and w0 != 0xFFFE:
                if len(weird_samples) < 8:
                    weird_samples.append((label, mi, chunk[:48].hex(" ")))
            # Scan text mode for high bytes
            i = 0
            in_text = False
            while i + 1 < len(chunk):
                if in_text:
                    b = chunk[i]
                    if b == 0xFE and chunk[i + 1] == 0xFF:
                        in_text = False
                        i += 2
                    elif b == 0x00 and i + 2 < len(chunk) and chunk[i + 1] == 0xFE and chunk[i + 2] == 0xFF:
                        in_text = False
                        i += 3
                    else:
                        if b >= 0x60:
                            high_byte_samples.append((label, mi, hex(b), chunk[max(0, i - 8) : i + 12].hex(" ")))
                        i += 1
                else:
                    w = struct.unpack_from("<H", chunk, i)[0]
                    if w == 0xFFFF:
                        in_text = True
                    i += 2

    for path, fid in all_files:
        raw = rom.files[fid]
        dec, comp = ds_codec.decompress_ds(raw)
        if dec[:4] == b"FBIN":
            sfs = ds_codec.parse_fbin(dec)
            rebuilt_sfs = []
            has_mtbl = False
            for i, sf in enumerate(sfs):
                sdec, _ = ds_codec.decompress_ds(sf)
                if b"MTBL" in sdec:
                    has_mtbl = True
                    check_tbb_or_mtbl(f"{path}#{i}", sf)
                rebuilt_sfs.append(sf)
            if has_mtbl:
                rfbin = ds_codec.build_fbin(rebuilt_sfs)
                sfs2 = ds_codec.parse_fbin(rfbin)
                assert sfs2 == sfs
        elif b"MTBL" in dec:
            check_tbb_or_mtbl(path, raw)

    print(f"=== ROUND-TRIP TEST: {rt_ok} containers OK, {rt_fail} failed ===")
    print("\n=== WEIRD STARTS SAMPLES ===")
    for s in weird_samples:
        print(" ", s)
    print(f"\n=== HIGH BYTES IN TEXT MODE ({len(high_byte_samples)} total) ===")
    for s in high_byte_samples:
        print(" ", s)

    # 2. Export all 4 font GFNT files to PNG and inspect glyph grid!
    print("\n=== EXPORTING 4 FONTS TO assets/fonts/ ===")
    os.makedirs("assets/fonts", exist_ok=True)
    for fname in ["Font11x13_00.gfnt", "Font9x9_00.gfnt", "Font6x7_00.gfnt", "FontStaffRoll.gfnt"]:
        path = f"Data/Tex/Font/{fname}"
        raw = rom.files[rom.filenames.idOf(path)]
        img, meta = ds_codec.decode_gfnt(raw)
        out_png = f"assets/fonts/{fname}.png"
        img.save(out_png)
        print(
            f"  {fname:20s}: {meta['width']}x{meta['height']} fmt={meta['tex_fmt']} comp=0x{meta['comp']:02x} pal_raw={[hex(x) for x in meta['palette_raw']]} tail_len={len(meta['tail_raw'])}"
        )
        # Analyze bounding boxes of non-empty rows/cols to discover exact cell pitch!
        pix = img.load()
        w, h = img.size
        row_counts = [sum(1 for x in range(w) if pix[x, y][3] > 0) for y in range(h)]
        col_counts = [sum(1 for y in range(h) if pix[x, y][3] > 0) for x in range(w)]
        non_empty_rows = [y for y, c in enumerate(row_counts) if c > 0]
        print(f"    non-empty Y span: {min(non_empty_rows)}..{max(non_empty_rows)} (total {len(non_empty_rows)} rows)")
        # Show empty horizontal gaps (rows with 0 pixels)
        gaps = []
        in_gap = False
        g0 = 0
        for y in range(h):
            if row_counts[y] == 0 and not in_gap:
                in_gap = True; g0 = y
            elif row_counts[y] > 0 and in_gap:
                in_gap = False; gaps.append((g0, y - 1))
        if in_gap:
            gaps.append((g0, h - 1))
        print(f"    empty Y bands: {gaps[:15]}")


if __name__ == "__main__":
    main()
