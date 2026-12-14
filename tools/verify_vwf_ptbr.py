"""
Verify ARM9 VWF tables at 0x1449C0 (Font11x13_00) and 0x144B44 (Font9x9_00)
against actual glyph bounding boxes, render a PT-BR VWF visual test PNG,
and check StaffRollName.mbb + FontStaffRoll.
"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
from PIL import Image
import ds_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"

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

PT_CHARS = "áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ"


def verify_font_vwf(arm9, img, cw, ch, tbl_off, label):
    w, h = img.size
    cols = w // cw
    pix = img.load()
    print(f"=== {label} (table @ ARM9+0x{tbl_off:06X}, cell={cw}x{ch}) ===")
    # Check alignment on known chars '!', 'A', 'I', 'M', 'a', 'i', 'l', 'm', '→'
    for ch_s in [" ", "!", "A", "I", "M", "a", "i", "l", "m", "→"]:
        code = CHAR_LIST.index(ch_s) + 1
        lt = arm9[tbl_off + code * 2]
        rt = arm9[tbl_off + code * 2 + 1]
        gx = ((code - 1) % cols) * cw
        gy = ((code - 1) // cols) * ch
        mn, mx = cw, -1
        for y in range(ch):
            for x in range(cw):
                if pix[gx + x, gy + y][3] > 0:
                    mn = min(mn, x); mx = max(mx, x)
        adv = cw - lt - rt
        print(f"  {ch_s!r:4s} (0x{code:02X}): ARM9=({lt},{rt}) adv={adv:2d} | bbox=({mn}..{mx}, w={mx-mn+1 if mx>=0 else 0})")

    print("  PT-BR chars:")
    issues = []
    for ch_s in PT_CHARS:
        code = CHAR_LIST.index(ch_s) + 1
        lt = arm9[tbl_off + code * 2]
        rt = arm9[tbl_off + code * 2 + 1]
        gx = ((code - 1) % cols) * cw
        gy = ((code - 1) // cols) * ch
        mn, mx = cw, -1
        for y in range(ch):
            for x in range(cw):
                if pix[gx + x, gy + y][3] > 0:
                    mn = min(mn, x); mx = max(mx, x)
        adv = cw - lt - rt
        bw = mx - mn + 1 if mx >= 0 else 0
        # Check if glyph clips left (lt > mn) or clips right (mx >= cw - rt) or has huge gap
        flag = ""
        if mx >= 0 and (lt > mn or (cw - rt) <= mx):
            flag = " <-- CLIP!"
            issues.append((ch_s, code, lt, rt, mn, mx))
        elif mx >= 0 and (mn - lt > 1 or (cw - rt) - (mx + 1) > 2):
            flag = " <-- WIDE GAP"
            issues.append((ch_s, code, lt, rt, mn, mx))
        print(f"    {ch_s} (0x{code:02X}): ARM9=({lt},{rt}) adv={adv:2d} | bbox=({mn}..{mx}, w={bw}){flag}")
    return issues


def render_vwf_line(img, cw, ch, arm9, tbl_off, text, canvas, x0, y0):
    w, h = img.size
    cols = w // cw
    pix = img.load()
    out = canvas.load()
    cx = x0
    for ch_s in text:
        if ch_s not in CHAR_LIST:
            continue
        code = CHAR_LIST.index(ch_s) + 1
        lt = arm9[tbl_off + code * 2]
        rt = arm9[tbl_off + code * 2 + 1]
        if ch_s == " ":
            # Space advance
            cx += 4 if cw == 11 else 3
            continue
        gx = ((code - 1) % cols) * cw
        gy = ((code - 1) // cols) * ch
        for y in range(ch):
            for x in range(cw):
                if pix[gx + x, gy + y][3] > 0:
                    dx = cx + (x - lt)
                    dy = y0 + y
                    if 0 <= dx < canvas.size[0] and 0 <= dy < canvas.size[1]:
                        out[dx, dy] = (255, 255, 255, 255)
        cx += max(1, cw - lt - rt)
    return cx - x0


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = rom.loadArm9().save(compress=False)

    # Verify table 2 exact start: in dump 0x144B40 was [2,5, 2,5, 3,3, 3,2 ...]
    # Wait: Table 1 has 0x00..0xC0 = 193 entries = 386 bytes! 0x1449C0 + 386 = 0x144B42!
    # Let's check 0x144B40 vs 0x144B42 vs 0x144B44!
    print("Checking Table 2 alignment around 0x144B40:")
    for cand in [0x144B40, 0x144B42, 0x144B44]:
        # Check '!' (0x02), 'I' (0x2A), 'i' (0x4A), 'm' (0x4E)
        vals = {ch: (arm9[cand + (CHAR_LIST.index(ch)+1)*2], arm9[cand + (CHAR_LIST.index(ch)+1)*2 + 1]) for ch in ["!", "A", "I", "a", "i", "m", "→"]}
        print(f"  0x{cand:06X}: {vals}")

    img11, _ = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf("Data/Tex/Font/Font11x13_00.gfnt")])
    img9, _ = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf("Data/Tex/Font/Font9x9_00.gfnt")])

    # Determine exact table 2 offset: where 'I'=(4,3) and 'm'=(1,1) or (2,1) and '→'=(1,0)
    t2_off = 0x144B40
    for cand in range(0x144B3C, 0x144B48, 2):
        # '→' is 0xB7
        if arm9[cand + 0xB7*2 : cand + 0xB7*2 + 8] == bytes([1, 0, 1, 0, 1, 0, 1, 0]):
            t2_off = cand
            print(f"Exact Table 2 (Font9x9_00) offset found: 0x{t2_off:06X}")
            break

    iss11 = verify_font_vwf(arm9, img11, 11, 13, 0x1449C2, "Font11x13_00")
    iss9 = verify_font_vwf(arm9, img9, 9, 9, t2_off, "Font9x9_00")
    print(f"\nFont11x13 issues: {len(iss11)}, Font9x9 issues: {len(iss9)}")

    # Render PT-BR VWF test image
    canvas = Image.new("RGBA", (420, 140), (16, 24, 40, 255))
    lines = [
        ("Font11x13", img11, 11, 13, 0x1449C2, 10, "Atenção! Você entrou no Schwarzwelt — precisão e ação."),
        ("Font11x13", img11, 11, 13, 0x1449C2, 28, "ÁÀÂÃÉÊÍÓÔÕÚÇ áàâãéêíóôõúç — Missão concluída!"),
        ("Font11x13", img11, 11, 13, 0x1449C2, 46, "Traduções: TheNobre • Fusão Demoníaca • Compêndio"),
        ("Font9x9",   img9,   9,  9, t2_off,   76, "Atenção! Você entrou no Schwarzwelt — precisão e ação."),
        ("Font9x9",   img9,   9,  9, t2_off,   92, "ÁÀÂÃÉÊÍÓÔÕÚÇ áàâãéêíóôõúç — Missão concluída!"),
        ("Font9x9",   img9,   9,  9, t2_off,  108, "Traduções: TheNobre • Fusão Demoníaca • Compêndio"),
    ]
    for lbl, im, cw, ch, toff, y, txt in lines:
        pxw = render_vwf_line(im, cw, ch, arm9, toff, txt, canvas, 10, y)
        print(f"  Rendered {lbl} y={y} w={pxw}px: {txt}")
    canvas.save("assets/fonts/vwf_test_ptbr.png")
    print("Saved assets/fonts/vwf_test_ptbr.png")

    # Also check StaffRollName.mbb
    sr = rom.files[rom.filenames.idOf("Data/StaffRoll/StaffRollName.mbb")]
    blocks = ds_codec.parse_tbb1(sr)
    print(f"\n=== StaffRollName.mbb ({len(blocks)} blocks) ===")
    for bi, (bm, bd) in enumerate(blocks):
        if bm == b"MTBL":
            m = ds_codec.parse_mtbl(bd)
            print(f"  MTBL[{bi}]: {len(m['entries'])} entries, sample[0]={m['entries'][0][:32].hex(' ')}")


if __name__ == "__main__":
    main()
