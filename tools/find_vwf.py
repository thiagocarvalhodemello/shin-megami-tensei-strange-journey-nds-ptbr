"""
Check true bounding-box widths (min_x..max_x) in Font11x13_00 & Font9x9_00,
and find the exact font/VWF width table in ARM9 by checking xrefs to Font11x13 and Font9x9.
"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
import ds_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"


def true_widths(img, cw, ch, count):
    w, h = img.size
    cols = w // cw
    pix = img.load()
    res = []
    for idx in range(count):
        gx = (idx % cols) * cw
        gy = (idx // cols) * ch
        mn, mx = cw, -1
        for y in range(ch):
            for x in range(cw):
                if pix[gx + x, gy + y][3] > 0:
                    if x < mn: mn = x
                    if x > mx: mx = x
        res.append((mn, mx, mx - mn + 1) if mx >= 0 else (0, -1, 0))
    return res


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = rom.loadArm9().save(compress=False)

    for fname, cw, ch in [("Font11x13_00.gfnt", 11, 13), ("Font9x9_00.gfnt", 9, 9)]:
        img, _ = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf(f"Data/Tex/Font/{fname}")])
        ws = true_widths(img, cw, ch, 192)
        print(f"=== {fname} true bbox widths ===")
        print("  A..Z:", [x[2] for x in ws[33:59]])
        print("  a..z:", [x[2] for x in ws[65:91]])
        print("  A..Z min_x:", [x[0] for x in ws[33:59]])
        print("  a..z min_x:", [x[0] for x in ws[65:91]])

        # Search ARM9 for byte sequence matching true widths (with +0..+2 kerning)
        # Try specifically 'i'(73), 'j'(74), 'k'(75), 'l'(76), 'm'(77), 'n'(78)
        # Or search for any 192-byte table where all bytes are 1..12 and table[76] < table[77]
        w_az = [x[2] for x in ws[65:91]]
        hits = []
        for off in range(0, len(arm9) - 192):
            seg = arm9[off : off + 26]
            diffs = [seg[i] - w_az[i] for i in range(26)]
            if min(diffs) >= 0 and max(diffs) <= 3 and (max(diffs) - min(diffs)) <= 2:
                # Check A..Z at off - 32
                if off >= 32:
                    seg_u = arm9[off - 32 : off - 6]
                    w_u = [x[2] for x in ws[33:59]]
                    du = [seg_u[i] - w_u[i] for i in range(26)]
                    if min(du) >= 0 and max(du) <= 3 and (max(du) - min(du)) <= 2:
                        hits.append((off - 65, list(arm9[off - 65 : off - 65 + 192])))
        print(f"  Byte table hits: {len(hits)}")
        for toff, tbl in hits[:5]:
            print(f"    ARM9+0x{toff:06X}: 0..15={tbl[:16]} a..z={tbl[65:91]} accents(àáâã..éêí..óôõ..ú)={[tbl[i] for i in [0x98,0x99,0x9a,0x9b,0x9f,0xa1,0xa2,0xa5,0xab,0xac,0xad,0xb2]]}")

    # Also check 2-byte (uint16) or struct tables (e.g., x_offset + width pairs!)
    # Search for any table where stride is 2 or 4 bytes matching true widths!
    for fname, cw, ch in [("Font11x13_00.gfnt", 11, 13), ("Font9x9_00.gfnt", 9, 9)]:
        img, _ = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf(f"Data/Tex/Font/{fname}")])
        ws = true_widths(img, cw, ch, 192)
        w_az = [x[2] for x in ws[65:91]]
        for stride in (2, 4):
            hits = []
            for off in range(0, len(arm9) - 100 * stride, stride):
                seg = [arm9[off + i * stride] for i in range(26)]
                diffs = [seg[i] - w_az[i] for i in range(26)]
                if min(diffs) >= 0 and max(diffs) <= 3 and (max(diffs) - min(diffs)) <= 2:
                    # verify A..Z
                    if off >= 32 * stride:
                        seg_u = [arm9[off - 32 * stride + i * stride] for i in range(26)]
                        w_u = [x[2] for x in ws[33:59]]
                        du = [seg_u[i] - w_u[i] for i in range(26)]
                        if min(du) >= 0 and max(du) <= 3 and (max(du) - min(du)) <= 2:
                            hits.append(off - 65 * stride)
            if hits:
                print(f"  {fname} stride-{stride} hits: {[hex(x) for x in hits[:5]]}")

    # Also check exact ARM9 code referencing 'Font/Font11x13_00'
    for s in [b"Font/Font11x13_00", b"Font/Font9x9_00"]:
        idx = arm9.find(s)
        ram = 0x02000000 + idx
        packed = struct.pack("<I", ram)
        refs = []
        p = 0
        while True:
            r = arm9.find(packed, p)
            if r < 0: break
            refs.append(hex(r))
            p = r + 4
        print(f"  Refs to {s.decode()} (RAM {hex(ram)}): {refs}")


if __name__ == "__main__":
    main()
