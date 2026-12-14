"""
Verify glyph indices in Font11x13_00.gfnt and Font9x9_00.gfnt,
and locate the exact VWF width tables in ARM9.
"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
import ds_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"

# Exact table for 0x01 .. 0xC0 (192 glyphs)
CHAR_LIST = (
    " !\"#$%&'()*+,-./0123456789:;<=>?"
    "@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_"
    "`abcdefghijklmnopqrstuvwxyz{|}~"
    "€‚„…ˆŒ‘’“”•˜™›œ¡¢£¨©"
    "®°±´·¿ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÐ"
    "ÑÒÓÔÕÖ×ØÙÚÛÜÝßàáâãäåæçè"
    "éêëìíîïðñòóôõö÷øùúûüý→←"
    "↑↓«»ªºᵉʳ"
)


def measure_glyphs(img, cw, ch, count):
    w, h = img.size
    cols = w // cw
    pix = img.load()
    widths = []
    for idx in range(count):
        gx = (idx % cols) * cw
        gy = (idx // cols) * ch
        max_x = -1
        for y in range(ch):
            for x in range(cw):
                if pix[gx + x, gy + y][3] > 0:
                    if x > max_x:
                        max_x = x
        widths.append(max_x + 1 if max_x >= 0 else 0)
    return widths


def main():
    print(f"CHAR_LIST len = {len(CHAR_LIST)} (expected 192 = 0xC0)")
    assert len(CHAR_LIST) == 0xC0
    # Verify known bytes from ROM scan
    for b, expected in [(0x01, " "), (0x22, "A"), (0x42, "a"), (0x67, "’"), (0x77, "´"), (0x78, "·"), (0x91, "×"), (0xB0, "÷")]:
        got = CHAR_LIST[b - 1]
        print(f"  0x{b:02X}: got={got!r} expected={expected!r}")
        assert got == expected

    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    for fname, cw, ch in [("Font11x13_00.gfnt", 11, 13), ("Font9x9_00.gfnt", 9, 9)]:
        img, meta = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf(f"Data/Tex/Font/{fname}")])
        ws = measure_glyphs(img, cw, ch, 192)
        print(f"\n=== {fname} ({cw}x{ch}, cols={img.size[0]//cw}) ===")
        print("  Measured pixel widths for A..Z:", ws[0x21 : 0x21 + 26])
        print("  Measured pixel widths for a..z:", ws[0x41 : 0x41 + 26])
        print("  Measured pixel widths for PT-BR accents:")
        for ch_pt in "áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ":
            ci = CHAR_LIST.index(ch_pt)
            print(f"    {ch_pt} (0x{ci+1:02X}): measured_w={ws[ci]}")

    # Search ARM9 for the VWF width tables of Font11x13 and Font9x9!
    arm9 = rom.loadArm9().save(compress=False)
    print("\n=== SEARCHING ARM9 FOR VWF WIDTH TABLES ===")
    # In Font11x13, check measured widths of A..Z and search with small tolerance (+/- 2)
    img11, _ = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf("Data/Tex/Font/Font11x13_00.gfnt")])
    img9, _ = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf("Data/Tex/Font/Font9x9_00.gfnt")])
    w11 = measure_glyphs(img11, 11, 13, 192)
    w9 = measure_glyphs(img9, 9, 9, 192)

    for name, wmeas in [("Font11x13", w11), ("Font9x9", w9)]:
        # Try matching A..Z (indices 33..58) with constant offset d in [-1, 0, 1, 2]
        az = wmeas[33:59]
        hits = []
        for off in range(0, len(arm9) - 192):
            seg = arm9[off : off + 26]
            # Check if seg[i] - az[i] is mostly constant (0..2)
            diffs = [seg[i] - az[i] for i in range(26)]
            if min(diffs) >= -1 and max(diffs) <= 3 and (max(diffs) - min(diffs)) <= 2:
                # Also check a..z right after (off + 32 : off + 58)
                az_low = wmeas[65:91]
                seg_low = arm9[off + 32 : off + 58]
                diffs_low = [seg_low[i] - az_low[i] for i in range(26)]
                if min(diffs_low) >= -1 and max(diffs_low) <= 3 and (max(diffs_low) - min(diffs_low)) <= 2:
                    hits.append((off - 33, diffs[:10], list(arm9[off - 33 : off - 33 + 192])))
        print(f"  {name}: {len(hits)} exact VWF table hit(s)!")
        for tbl_off, dsample, tbl in hits[:5]:
            print(f"    ARM9+0x{tbl_off:06X} (RAM 0x{0x2000000+tbl_off:08X}):")
            print(f"      0x01..0x10: {tbl[0:16]}")
            print(f"      A..Z      : {tbl[33:59]}")
            print(f"      a..z      : {tbl[65:91]}")
            pt_vals = {c: tbl[CHAR_LIST.index(c)] for c in "áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ"}
            print(f"      PT-BR     : {pt_vals}")
            # Also check offset -1 (maybe index 0 is dummy 0x00 and 0x01 is space!)
            print(f"      byte before table (idx -1): {arm9[tbl_off-1]}")

    # Also check if there are any user-visible strings in ARM9
    print("\n=== CHECKING ARM9 FOR USER-VISIBLE ERROR / SYSTEM STRINGS ===")
    for kw in [b"save", b"Save", b"SAVE", b"card", b"Card", b"Nintendo", b"data", b"Data", b"error", b"Error", b"corrupt", b"turn off"]:
        pos = 0
        found = []
        while True:
            idx = arm9.find(kw, pos)
            if idx < 0:
                break
            # Extract null-terminated printable string around idx
            s0 = idx
            while s0 > 0 and 32 <= arm9[s0 - 1] < 127:
                s0 -= 1
            s1 = idx
            while s1 < len(arm9) and 32 <= arm9[s1] < 127:
                s1 += 1
            st = arm9[s0:s1].decode("ascii", errors="ignore")
            if " " in st and len(st) >= 8:
                found.append((hex(s0), st))
            pos = idx + len(kw)
        if found:
            print(f"  kw={kw!r}: {len(found)} strings with spaces -> {found[:6]}")


if __name__ == "__main__":
    main()
