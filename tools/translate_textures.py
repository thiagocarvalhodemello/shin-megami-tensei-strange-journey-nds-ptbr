"""
Translate all text-bearing UI GFNT textures of Shin Megami Tensei: Strange Journey (USA)
to PT-BR while preserving original palettes, visual styles, and exact GTSH UV rects,
and add 'Traduções: TheNobre' credits on the title screen (title_button.gfnt + titlemenu.gtsh).
"""

import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
from PIL import Image, ImageDraw, ImageFont
import ds_codec
import text_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"
OUT_PNG_DIR = "assets/textures/ptbr"
OUT_BIN_DIR = "assets/textures/encoded"
SHEET_DIR = "assets/textures/sheets"

# Crisp 3x5 micro pixel-art uppercase font with PT-BR accents
FONT_3X5 = {
    "A": ["010", "101", "111", "101", "101"],
    "Á": ["001", "010", "111", "101", "101"],
    "À": ["100", "010", "111", "101", "101"],
    "Â": ["010", "101", "111", "101", "101"],
    "Ã": ["110", "010", "111", "101", "101"],
    "B": ["110", "101", "110", "101", "110"],
    "C": ["011", "100", "100", "100", "011"],
    "Ç": ["011", "100", "100", "011", "010"],
    "D": ["110", "101", "101", "101", "110"],
    "E": ["111", "100", "110", "100", "111"],
    "É": ["001", "111", "110", "100", "111"],
    "Ê": ["010", "111", "110", "100", "111"],
    "F": ["111", "100", "110", "100", "100"],
    "G": ["011", "100", "101", "101", "011"],
    "H": ["101", "101", "111", "101", "101"],
    "I": ["1", "1", "1", "1", "1"],
    "Í": ["01", "10", "10", "10", "10"],
    "J": ["001", "001", "001", "101", "010"],
    "K": ["101", "101", "110", "101", "101"],
    "L": ["100", "100", "100", "100", "111"],
    "M": ["10001", "11011", "10101", "10001", "10001"],
    "N": ["1001", "1101", "1011", "1001", "1001"],
    "O": ["010", "101", "101", "101", "010"],
    "Ó": ["001", "010", "101", "101", "010"],
    "Ô": ["010", "101", "101", "101", "010"],
    "Õ": ["110", "010", "101", "101", "010"],
    "P": ["110", "101", "110", "100", "100"],
    "Q": ["010", "101", "101", "111", "001"],
    "R": ["110", "101", "110", "101", "101"],
    "S": ["011", "100", "010", "001", "110"],
    "T": ["111", "010", "010", "010", "010"],
    "U": ["101", "101", "101", "101", "111"],
    "Ú": ["001", "101", "101", "101", "111"],
    "V": ["101", "101", "101", "101", "010"],
    "W": ["10001", "10001", "10101", "11011", "10001"],
    "X": ["101", "101", "010", "101", "101"],
    "Y": ["101", "101", "010", "010", "010"],
    "Z": ["111", "001", "010", "100", "111"],
    "0": ["111", "101", "101", "101", "111"],
    "1": ["01", "11", "01", "01", "01"],
    "2": ["110", "001", "010", "100", "111"],
    "3": ["110", "001", "010", "001", "110"],
    "4": ["101", "101", "111", "001", "001"],
    "5": ["111", "100", "110", "001", "110"],
    "6": ["011", "100", "111", "101", "111"],
    "7": ["111", "001", "010", "010", "010"],
    "8": ["111", "101", "111", "101", "111"],
    "9": ["111", "101", "111", "001", "110"],
    ".": ["0", "0", "0", "0", "1"],
    ",": ["0", "0", "0", "1", "1"],
    "!": ["1", "1", "1", "0", "1"],
    ":": ["0", "1", "0", "1", "0"],
    "-": ["00", "00", "11", "00", "00"],
    "+": ["000", "010", "111", "010", "000"],
    "/": ["001", "001", "010", "100", "100"],
    " ": ["00", "00", "00", "00", "00"],
}

ACCENT_BAR = {
    "Á": [0, 0, 1],
    "À": [1, 0, 0],
    "Â": [0, 1, 0],
    "Ã": [1, 1, 0],
    "É": [0, 0, 1],
    "Ê": [0, 1, 0],
    "Í": [1],
    "Ó": [0, 0, 1],
    "Ô": [0, 1, 0],
    "Õ": [1, 1, 0],
    "Ú": [0, 0, 1],
}
BASE_CHAR = {
    "Á": "A", "À": "A", "Â": "A", "Ã": "A",
    "É": "E", "Ê": "E",
    "Í": "I",
    "Ó": "O", "Ô": "O", "Õ": "O",
    "Ú": "U",
    "Ç": "C",
}


def measure_3x5(text: str, spacing: int = 1) -> int:
    w = 0
    for i, ch in enumerate(text.upper()):
        g = FONT_3X5.get(ch, FONT_3X5.get(BASE_CHAR.get(ch, " "), FONT_3X5[" "]))
        w += len(g[0]) + (spacing if i + 1 < len(text) else 0)
    return w


def draw_pixel_text_rgba(
    img: Image.Image,
    rect: tuple[int, int, int, int],
    text: str,
    fg: tuple[int, int, int, int],
    bg: tuple[int, int, int, int] = (0, 0, 0, 0),
    outline: tuple[int, int, int, int] | None = None,
    align: str = "left",
    scale_x: int = 1,
    scale_y: int = 1,
    clear_rect: bool = True,
    pad_x: int = 1,
    y_offset: int | None = None,
    use_accent_row: bool = False,
):
    u, v, rw, rh = rect
    px = img.load()
    if clear_rect:
        for yy in range(v, min(v + rh, img.height)):
            for xx in range(u, min(u + rw, img.width)):
                px[xx, yy] = bg

    text_u = text.upper()
    spacing = 1
    tw = measure_3x5(text_u, spacing) * scale_x
    if tw > rw - pad_x:
        pad_x = 0
    th = (6 if use_accent_row else 5) * scale_y

    if align == "center":
        sx = u + max(0, (rw - tw) // 2)
    elif align == "right":
        sx = u + max(0, rw - tw - pad_x)
    else:
        sx = u + pad_x

    sy = (v + max(0, (rh - th) // 2)) if y_offset is None else (v + y_offset)

    fg_pts = set()
    cx = sx
    for ch in text_u:
        base = BASE_CHAR.get(ch, ch) if use_accent_row else ch
        g = FONT_3X5.get(base, FONT_3X5[" "])
        gw = len(g[0])
        if use_accent_row:
            if ch in ACCENT_BAR:
                pat = ACCENT_BAR[ch]
                for i in range(min(gw, len(pat))):
                    if pat[i]:
                        for dy in range(scale_y):
                            for dx in range(scale_x):
                                fg_pts.add((cx + i * scale_x + dx, sy + dy))
            y_base = sy + scale_y
        else:
            y_base = sy

        for r_idx, row in enumerate(g):
            for c_idx, bit in enumerate(row):
                if bit == "1":
                    for dy in range(scale_y):
                        for dx in range(scale_x):
                            fg_pts.add((cx + c_idx * scale_x + dx, y_base + r_idx * scale_y + dy))
        if use_accent_row and ch == "Ç":
            for dy in range(scale_y):
                for dx in range(scale_x):
                    fg_pts.add((cx + 1 * scale_x + dx, y_base + 5 * scale_y + dy))
        cx += (gw + spacing) * scale_x

    if outline is not None:
        for (x, y) in fg_pts:
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)):
                nx, ny = x + ox, y + oy
                if u <= nx < u + rw and v <= ny < v + rh and (nx, ny) not in fg_pts:
                    px[nx, ny] = outline

    for (x, y) in fg_pts:
        if u <= x < u + rw and v <= y < v + rh:
            px[x, y] = fg


def draw_game_font_text(
    img: Image.Image,
    font_img: Image.Image,
    cw: int,
    ch: int,
    vwf_tbl: bytes,
    rect: tuple[int, int, int, int],
    text: str,
    fg: tuple[int, int, int, int],
    outline: tuple[int, int, int, int] | None = None,
    align: str = "center",
    y_shift: int = 0,
    bold: bool = False,
):
    u, v, rw, rh = rect
    cols = font_img.width // cw
    fpx = font_img.load()
    px = img.load()

    advs = []
    for ch_s in text:
        code = text_codec.CHAR_TO_BYTE.get(ch_s, 1)
        lt = vwf_tbl[(code - 1) * 2]
        rt = vwf_tbl[(code - 1) * 2 + 1]
        advs.append((code, lt, max(1, cw - lt - rt) + (1 if bold and code > 1 else 0)))
    total_w = sum(a[2] for a in advs)

    if align == "center":
        cx = u + max(0, (rw - total_w) // 2)
    elif align == "right":
        cx = u + max(0, rw - total_w)
    else:
        cx = u
    cy = v + max(0, (rh - ch) // 2) + y_shift

    pts = set()
    for code, lt, adv in advs:
        if code > 1:
            gx = ((code - 1) % cols) * cw
            gy = ((code - 1) // cols) * ch
            for y in range(ch):
                for x in range(cw):
                    if fpx[gx + x, gy + y][3] > 0:
                        pts.add((cx + x - lt, cy + y))
                        if bold:
                            pts.add((cx + x - lt + 1, cy + y))
        cx += adv

    if outline is not None:
        for (x, y) in pts:
            for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + ox, y + oy
                if u <= nx < u + rw and v <= ny < v + rh and (nx, ny) not in pts:
                    px[nx, ny] = outline
    for (x, y) in pts:
        if u <= x < u + rw and v <= y < v + rh:
            px[x, y] = fg


def quantize_to_original_gfnt(img: Image.Image, meta: dict) -> bytes:
    tex_fmt = meta["tex_fmt"]
    w, h = meta["width"], meta["height"]
    assert img.size == (w, h)
    px = img.load()
    pal_raw = meta["palette_raw"]

    if tex_fmt in (2, 3, 4):
        max_c = {2: 4, 3: 16, 4: 256}[tex_fmt]
        pal = [ds_codec.rgb555_to_rgba(c, transparent=(i == 0)) for i, c in enumerate(pal_raw[:max_c])]
        if not pal:
            pal = [(0, 0, 0, 0), (255, 255, 255, 255)]
        cache = {}
        indices = bytearray(w * h)
        for y in range(h):
            row_off = y * w
            for x in range(w):
                rgba = px[x, y]
                idx = cache.get(rgba)
                if idx is None:
                    if rgba[3] < 128:
                        idx = 0
                    else:
                        best_i = 1 if len(pal) > 1 else 0
                        best_d = 10**9
                        r, g, b = rgba[0], rgba[1], rgba[2]
                        for pi in range(1, len(pal)):
                            pr, pg, pb, _ = pal[pi]
                            d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
                            if d < best_d:
                                best_d = d
                                best_i = pi
                                if d == 0:
                                    break
                        idx = best_i
                    cache[rgba] = idx
                indices[row_off + x] = idx
        return ds_codec.encode_gfnt_indices(bytes(indices), meta)
    elif tex_fmt == 6:
        pal = [ds_codec.rgb555_to_rgba(c, transparent=False) for c in pal_raw[:8]]
        if not pal:
            pal = [(255, 255, 255, 255)]
        cache = {}
        buf = bytearray(w * h)
        for y in range(h):
            row_off = y * w
            for x in range(w):
                rgba = px[x, y]
                val = cache.get(rgba)
                if val is None:
                    r, g, b, a = rgba
                    a5 = (a * 31 + 127) // 255
                    if a5 == 0:
                        val = 0
                    else:
                        best_i = 0
                        best_d = 10**9
                        for pi, (pr, pg, pb, _) in enumerate(pal):
                            d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
                            if d < best_d:
                                best_d = d
                                best_i = pi
                        val = ((a5 & 0x1F) << 3) | (best_i & 0x07)
                    cache[rgba] = val
                buf[row_off + x] = val
        return ds_codec.encode_gfnt_indices(bytes(buf), meta)
    raise ValueError(f"Unsupported tex_fmt={tex_fmt}")


def load_ttf(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/tahomabd.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def main():
    os.makedirs(OUT_PNG_DIR, exist_ok=True)
    os.makedirs(OUT_BIN_DIR, exist_ok=True)
    os.makedirs(SHEET_DIR, exist_ok=True)

    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = rom.loadArm9().save(compress=False)
    vwf9 = arm9[0x144B44 : 0x144B44 + 384]
    font9_img, _ = ds_codec.decode_gfnt(rom.files[rom.filenames.idOf("Data/Tex/Font/Font9x9_00.gfnt")])

    edited_manifest = {}
    previews = []

    def save_edited(rom_path: str, orig_img: Image.Image, new_img: Image.Image, meta: dict):
        enc = quantize_to_original_gfnt(new_img, meta)
        ver_img, _ = ds_codec.decode_gfnt(enc)
        rel = rom_path.replace("/", "__")
        out_png = os.path.join(OUT_PNG_DIR, rel + ".png")
        out_bin = os.path.join(OUT_BIN_DIR, rel + ".bin")
        ver_img.save(out_png)
        with open(out_bin, "wb") as f:
            f.write(enc)
        edited_manifest[rom_path] = out_bin
        previews.append((rom_path.replace("Data/Tex/", ""), orig_img, ver_img))

    def load_tex(rom_path: str):
        raw = rom.files[rom.filenames.idOf(rom_path)]
        img, meta = ds_codec.decode_gfnt(raw)
        return img, img.copy(), meta

    # -----------------------------------------------------------------------
    # 1. TITLE SCREEN: title_button.gfnt + titlemenu.gtsh
    # -----------------------------------------------------------------------
    orig, img, meta = load_tex("Data/Tex/title_button.gfnt")
    px = img.load()
    btn_specs = [
        (0,  18, "NOVO JOGO", False),
        (18, 18, "CARREGAR",  False),
        (36, 18, "CONFIG.",   False),
        (54, 16, "NOVO JOGO", True),
        (72, 16, "CARREGAR",  True),
        (90, 16, "CONFIG.",   True),
    ]
    for v, h, label, is_sel in btn_specs:
        # Clear only inner text rows cleanly using clean interior background pixel at x=12
        y_top = v + 5 if not is_sel else v + 4
        y_bot = v + h - 4 if not is_sel else v + h - 3
        for y in range(y_top, y_bot):
            bg_c = orig.getpixel((13, y))
            for x in range(14, 82):
                px[x, y] = bg_c
        if not is_sel:
            fg = (98, 214, 255, 255)
            outl = None
            draw_game_font_text(img, font9_img, 9, 9, vwf9, (12, v, 72, h), label, fg=fg, outline=outl, align="center", y_shift=1)
        else:
            # Darkest navy palette color in selected button for crisp high contrast!
            fg = (0, 8, 24, 255)
            draw_game_font_text(img, font9_img, 9, 9, vwf9, (12, v, 72, h), label, fg=fg, outline=None, align="center", y_shift=1, bold=True)

    # Credits + original copyright in v=108..127 (w=124, h=20)
    copy_crop = orig.crop((0, 120, 70, 128))
    for y in range(107, 128):
        for x in range(128):
            px[x, y] = (0, 0, 0, 0)
    draw_game_font_text(
        img, font9_img, 9, 9, vwf9, (0, 108, 124, 10),
        "Traduções: TheNobre",
        fg=(255, 255, 255, 255),
        outline=(0, 16, 48, 255),
        align="center",
    )
    img.paste(copy_crop, ((124 - 70) // 2, 119))
    save_edited("Data/Tex/title_button.gfnt", orig, img, meta)

    # Patch titlemenu.gtsh UV[6] & GTSH[6]
    gtsh_raw = bytearray(rom.files[rom.filenames.idOf("Data/Tex/titlemenu.gtsh")])
    assert struct.unpack_from("<4H", gtsh_raw, 0x7C) == (0, 120, 70, 8)
    assert struct.unpack_from("<4H", gtsh_raw, 0x168) == (0x5E, 0xB6, 70, 8)
    struct.pack_into("<4H", gtsh_raw, 0x7C, 0, 108, 124, 20)
    struct.pack_into("<4H", gtsh_raw, 0x168, 66, 170, 124, 20)
    gtsh_bin = os.path.join(OUT_BIN_DIR, "Data__Tex__titlemenu.gtsh.bin")
    with open(gtsh_bin, "wb") as f:
        f.write(gtsh_raw)
    edited_manifest["Data/Tex/titlemenu.gtsh"] = gtsh_bin

    # -----------------------------------------------------------------------
    # 2. OPENING DISCLAIMERS: op_fiction01, op_fiction02, op_fiction03
    # -----------------------------------------------------------------------
    fnt12 = load_ttf(12, bold=True)
    orig1, img1, meta1 = load_tex("Data/Tex/op_fiction01.gfnt")
    # Cleanly remove ALL text lines (y=36..127) using smooth horizontal blend from margins (x=4 vs x=251)
    p1 = img1.load()
    for y in range(36, 128):
        lc = orig1.getpixel((4, y))
        rc = orig1.getpixel((251, y))
        for x in range(12, 244):
            t = (x - 12) / 232.0
            # Keep original background where it isn't brighter than the horizon/starfield line
            br = int(lc[0] * (1 - t) + rc[0] * t)
            bg_g = int(lc[1] * (1 - t) + rc[1] * t)
            bb = int(lc[2] * (1 - t) + rc[2] * t)
            p1[x, y] = (br, bg_g, bb, 255)
    d1 = ImageDraw.Draw(img1)
    lines1 = [
        (42, "Personagens, artes e histórias"),
        (64, "retratados neste jogo são"),
        (86, "inteiramente obras de ficção."),
        (108, "Qualquer semelhança com pessoas"),
    ]
    for yy, txt in lines1:
        bb = d1.textbbox((0, 0), txt, font=fnt12)
        xx = (256 - (bb[2] - bb[0])) // 2
        d1.text((xx + 1, yy + 1), txt, font=fnt12, fill=(10, 14, 24, 255))
        d1.text((xx, yy), txt, font=fnt12, fill=(248, 248, 248, 255))
    save_edited("Data/Tex/op_fiction01.gfnt", orig1, img1, meta1)

    orig2, img2, meta2 = load_tex("Data/Tex/op_fiction02.gfnt")
    p2 = img2.load()
    for y in range(0, 34):
        lc = orig2.getpixel((4, y))
        rc = orig2.getpixel((251, y))
        for x in range(12, 244):
            t = (x - 12) / 232.0
            p2[x, y] = (int(lc[0]*(1-t)+rc[0]*t), int(lc[1]*(1-t)+rc[1]*t), int(lc[2]*(1-t)+rc[2]*t), 255)
    d2 = ImageDraw.Draw(img2)
    txt2 = "vivas ou mortas é mera coincidência."
    bb = d2.textbbox((0, 0), txt2, font=fnt12)
    xx = (256 - (bb[2] - bb[0])) // 2
    d2.text((xx + 1, 9), txt2, font=fnt12, fill=(10, 14, 24, 255))
    d2.text((xx, 8), txt2, font=fnt12, fill=(248, 248, 248, 255))
    save_edited("Data/Tex/op_fiction02.gfnt", orig2, img2, meta2)

    orig3, img3, meta3 = load_tex("Data/Tex/op_fiction03.gfnt")
    d3 = ImageDraw.Draw(img3)
    d3.rectangle([0, 0, 255, 127], fill=(0, 0, 0, 255))
    lines3 = [
        (24, "As opiniões e pontos de vista"),
        (44, "aqui expressos não refletem"),
        (64, "necessariamente os da Atlus U.S.A."),
        (84, "ou de seus funcionários."),
    ]
    for yy, txt in lines3:
        bb = d3.textbbox((0, 0), txt, font=fnt12)
        xx = (256 - (bb[2] - bb[0])) // 2
        d3.text((xx, yy), txt, font=fnt12, fill=(255, 255, 255, 255))
    save_edited("Data/Tex/op_fiction03.gfnt", orig3, img3, meta3)

    # -----------------------------------------------------------------------
    # 3. BATTLE UI TEXTURES
    # -----------------------------------------------------------------------
    # battle_hit01.gfnt: UVs: (0,0,40,11), (0,11,34,11), (0,22,36,11), (0,33,35,11) — clear full width 64px to avoid leftover L!
    orig, img, meta = load_tex("Data/Tex/Battle/battle_hit01.gfnt")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 63, 45], fill=(0, 0, 0, 0))
    draw_game_font_text(img, font9_img, 9, 9, vwf9, (0, 0, 40, 11), "CRÍTICO", fg=(64, 214, 255, 255), outline=(0, 0, 0, 255), align="left")
    draw_game_font_text(img, font9_img, 9, 9, vwf9, (0, 11, 34, 11), "FRACO", fg=(255, 230, 40, 255), outline=(0, 0, 0, 255), align="left", bold=True)
    draw_game_font_text(img, font9_img, 9, 9, vwf9, (0, 22, 36, 11), "ANULA", fg=(225, 225, 225, 255), outline=(0, 0, 0, 255), align="left", bold=True)
    draw_game_font_text(img, font9_img, 9, 9, vwf9, (0, 33, 35, 11), "ERROU!", fg=(255, 90, 30, 255), outline=(0, 0, 0, 255), align="left", bold=True)
    save_edited("Data/Tex/Battle/battle_hit01.gfnt", orig, img, meta)

    # battle_condition.gfnt: clear each exact label box cleanly (including STRAIN starting at x=9 and POISON width 25!)
    orig, img, meta = load_tex("Data/Tex/Battle/battle_condition.gfnt")
    cond_specs = [
        ((0, 0, 21, 7), "SONO", (140, 200, 255, 255)),
        ((21, 0, 23, 7), "PEDRA", (190, 190, 190, 255)),
        ((0, 7, 28, 7), "VENENO", (220, 110, 255, 255)),
        ((0, 14, 24, 7), "PARAL.", (255, 230, 80, 255)),
        ((24, 14, 20, 7), "BOMBA", (255, 130, 60, 255)),
        ((0, 21, 22, 7), "ENCAN", (255, 130, 210, 255)),
        ((22, 21, 20, 7), "MEDO", (160, 160, 255, 255)),
        ((0, 28, 19, 7), "MUDO", (190, 210, 230, 255)),
        ((19, 28, 18, 7), "FÚRIA", (255, 80, 80, 255)),
        ((9, 35, 31, 7), "FADIGA", (255, 200, 90, 255)),
    ]
    for rect, txt, col in cond_specs:
        draw_pixel_text_rgba(img, rect, txt, fg=col, bg=(0, 0, 0, 0), align="left", pad_x=0)
    save_edited("Data/Tex/Battle/battle_condition.gfnt", orig, img, meta)

    # battle_help01.gfnt (transparent bg behind text!)
    orig, img, meta = load_tex("Data/Tex/Battle/battle_help01.gfnt")
    draw_pixel_text_rgba(img, (0, 11, 45, 7), "CONVERSA", fg=(240, 248, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 25, 39, 7), "CONDIÇÃO", fg=(240, 248, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Battle/battle_help01.gfnt", orig, img, meta)

    # battle_menu01.gfnt
    orig, img, meta = load_tex("Data/Tex/Battle/battle_menu01.gfnt")
    draw_pixel_text_rgba(img, (32, 19, 30, 5), "COMANDO", fg=(100, 220, 255, 255), bg=(0, 16, 40, 255), align="left", pad_x=0)
    save_edited("Data/Tex/Battle/battle_menu01.gfnt", orig, img, meta)

    # battle_money.gfnt
    orig, img, meta = load_tex("Data/Tex/Battle/battle_money.gfnt")
    draw_pixel_text_rgba(img, (0, 0, 27, 7), "MACCA", fg=(120, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Battle/battle_money.gfnt", orig, img, meta)

    # result_01.gfnt: clear exact spans without leaving trailing letters!
    orig, img, meta = load_tex("Data/Tex/Battle/result_01.gfnt")
    draw_pixel_text_rgba(img, (4, 17, 48, 7), "MACCA", fg=(100, 220, 255, 255), bg=(0, 16, 48, 255), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 26, 43, 7), "PRÓX.EXP", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 33, 41, 7), "NOVO ITEM", fg=(255, 230, 80, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (41, 33, 19, 7), "NOVO", fg=(255, 255, 80, 255), bg=(200, 20, 20, 255), align="center", pad_x=0)
    draw_pixel_text_rgba(img, (0, 40, 36, 7), "EXP GANH", fg=(120, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Battle/result_01.gfnt", orig, img, meta)

    # result_03_a5i3.gfnt
    orig, img, meta = load_tex("Data/Tex/Battle/result_03_a5i3.gfnt")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 63, 15], fill=(0, 0, 0, 0))
    f9 = load_ttf(10, bold=True)
    d.text((2, 1), "NÍVEL +1!", font=f9, fill=(255, 64, 48, 255))
    d.text((1, 0), "NÍVEL +1!", font=f9, fill=(255, 255, 255, 255))
    save_edited("Data/Tex/Battle/result_03_a5i3.gfnt", orig, img, meta)

    # -----------------------------------------------------------------------
    # 4. MISSION / RECORD / SAVELOAD / CONFIG / KEYBOARD / CAVE / CAMP / VISOR
    # -----------------------------------------------------------------------
    orig, img, meta = load_tex("Data/Tex/ClearDataSave/endparts_01.cmp")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 255, 15], fill=(0, 0, 0, 0))
    f12b = load_ttf(12, bold=True)
    d.text((3, 1), "MISSÃO CONCLUÍDA", font=f12b, fill=(0, 40, 120, 255))
    d.text((2, 0), "MISSÃO CONCLUÍDA", font=f12b, fill=(80, 230, 255, 255))
    save_edited("Data/Tex/ClearDataSave/endparts_01.cmp", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/MissionLog/ml_complete.gfnt")
    d = ImageDraw.Draw(img)
    inner_bg = orig.getpixel((110, 28))
    d.rectangle([4, 6, 121, 52], fill=inner_bg)
    f18 = load_ttf(17, bold=True)
    f14 = load_ttf(14, bold=True)
    for y_pos, txt, fnt, col in [(10, "MISSÃO", f18, (240, 245, 255, 255)), (30, "CONCLUÍDA", f14, (190, 200, 215, 255))]:
        bb = d.textbbox((0, 0), txt, font=fnt)
        xx = (126 - (bb[2] - bb[0])) // 2
        d.text((xx + 1, y_pos + 1), txt, font=fnt, fill=(30, 35, 45, 255))
        d.text((xx, y_pos), txt, font=fnt, fill=col)
    save_edited("Data/Tex/MissionLog/ml_complete.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/MissionLog/ml_mark01.gfnt")
    for vy in (0, 7, 14, 21):
        bg_c = orig.getpixel((2, vy + 3))
        draw_pixel_text_rgba(img, (1, vy, 18, 7), "NOVO", fg=(255, 255, 255, 255), bg=bg_c, align="center", pad_x=0)
    save_edited("Data/Tex/MissionLog/ml_mark01.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/MissionLog/ml_part01.gfnt")
    draw_pixel_text_rgba(img, (0, 0, 19, 7), "PRIN", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (19, 0, 12, 7), "O.", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 7, 31, 7), "MISSÃO", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 14, 28, 7), "EXTRA", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 21, 31, 7), "DOCUM", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    save_edited("Data/Tex/MissionLog/ml_part01.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Record/record_clear.gfnt")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 63, 15], fill=(0, 0, 0, 0))
    f11 = load_ttf(10, bold=True)
    d.text((1, 2), "FEITO!", font=f11, fill=(0, 80, 160, 255))
    d.text((0, 1), "FEITO!", font=f11, fill=(80, 240, 255, 255))
    save_edited("Data/Tex/Record/record_clear.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/SaveLoad/save_nodata.gfnt")
    draw_pixel_text_rgba(img, (0, 0, 31, 9), "VAZIO", fg=(120, 200, 255, 255), bg=(0, 0, 0, 0), align="center")
    save_edited("Data/Tex/SaveLoad/save_nodata.gfnt", orig, img, meta)

    # SaveLoad/save01.gfnt: exact coords PLACE(0,44,23,9), TIME(24,44,20,9), PARTY MEMBER(0,53,58,9)
    orig, img, meta = load_tex("Data/Tex/SaveLoad/save01.gfnt")
    draw_pixel_text_rgba(img, (0, 44, 23, 9), "LOCAL", fg=(120, 210, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (24, 44, 22, 9), "TEMPO", fg=(120, 210, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 53, 58, 9), "MEMBROS GRUPO", fg=(120, 210, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/SaveLoad/save01.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Config/system02.gfnt")
    for rect, txt in [
        ((0, 0, 41, 9), "MENSAGEM"),
        ((12, 9, 36, 9), "RECORDE"),
        ((0, 18, 47, 9), "SAIR JOGO"),
        ((0, 27, 35, 9), "CURSOR"),
        ((41, 27, 23, 9), "VOLTAR"),
        ((0, 36, 35, 9), "MEMÓRIA"),
    ]:
        draw_pixel_text_rgba(img, rect, txt, fg=(240, 248, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1, use_accent_row=True)
    save_edited("Data/Tex/Config/system02.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Config/system03_a5i3.gfnt")
    for rect, txt in [
        ((0, 0, 24, 11), "LENTO"),
        ((24, 0, 34, 11), "NORMAL"),
        ((0, 11, 23, 11), "MUDO"),
        ((23, 11, 16, 11), "MÍN"),
        ((39, 11, 24, 11), "RÁPIDO"),
        ((0, 22, 31, 11), "MÉDIO"),
        ((31, 22, 19, 11), "MÁX"),
        ((0, 33, 17, 11), "CORT"),
        ((17, 33, 13, 11), "LIG"),
        ((30, 33, 20, 11), "DESL"),
    ]:
        draw_pixel_text_rgba(img, rect, txt, fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1, use_accent_row=True)
    save_edited("Data/Tex/Config/system03_a5i3.gfnt", orig, img, meta)

    # Keyboard/name01.gfnt: FIRST NAME(0,35,38,6), LAST NAME(0,41,38,6), PASSWORD(0,47,38,6)
    orig, img, meta = load_tex("Data/Tex/Keyboard/name01.gfnt")
    draw_pixel_text_rgba(img, (0, 35, 38, 6), "NOME", fg=(120, 200, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 41, 38, 6), "SOBRENOM.", fg=(120, 200, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 47, 38, 6), "SENHA", fg=(120, 200, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Keyboard/name01.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Cave/cave_mark02.gfnt")
    for vy in (0, 7):
        draw_pixel_text_rgba(img, (1, vy, 18, 7), "NOVO", fg=(255, 255, 255, 255), bg=(200, 30, 20, 255), align="center", pad_x=0)
    save_edited("Data/Tex/Cave/cave_mark02.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Cave/cave_moneywindow.gfnt")
    draw_pixel_text_rgba(img, (4, 21, 28, 7), "MACCA", fg=(120, 210, 255, 255), bg=(0, 16, 48, 255), align="center", pad_x=0)
    save_edited("Data/Tex/Cave/cave_moneywindow.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Cave/cave_part04.gfnt")
    draw_pixel_text_rgba(img, (0, 0, 51, 7), "NOVO SETOR", fg=(100, 240, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 7, 31, 7), "ABERTO", fg=(100, 240, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Cave/cave_part04.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Cave/cave_helpwindow.gfnt")
    draw_pixel_text_rgba(img, (22, 0, 42, 7), "AJUDA ITEM", fg=(140, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Cave/cave_helpwindow.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Cave/cave_part01.gfnt")
    c_fg = (120, 175, 255, 255)
    c_bg = (0, 0, 0, 0)
    draw_pixel_text_rgba(img, (19, 0, 45, 5), "ACESSÓRIO", fg=c_fg, bg=c_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 5, 49, 5), "APLICATIVO", fg=c_fg, bg=c_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (49, 5, 15, 5), "ARMA", fg=c_fg, bg=c_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 10, 25, 5), "TRAJE", fg=c_fg, bg=c_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (26, 10, 30, 5), "ARMAM.", fg=c_fg, bg=c_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 15, 25, 5), "ESPADA", fg=c_fg, bg=c_bg, align="left", pad_x=0)
    save_edited("Data/Tex/Cave/cave_part01.gfnt", orig, img, meta)

    # Camp/Status/st_01.gfnt: exact spans SWORD ATTACK(0,12,58,7), GUN ATTACK(0,19,50,7), DEFENSE(0,26,38,7), D-SOURCE(28,33,38,7), ANALYZE(64,25,38,8)
    orig, img, meta = load_tex("Data/Tex/Camp/Status/st_01.gfnt")
    st_fg = (130, 220, 255, 255)
    st_bg = (0, 0, 0, 0)
    draw_pixel_text_rgba(img, (0, 12, 58, 7), "ATQ ESPADA", fg=st_fg, bg=st_bg, align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 19, 50, 7), "ATQ ARMA", fg=st_fg, bg=st_bg, align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 26, 38, 7), "DEFESA", fg=st_fg, bg=st_bg, align="left", pad_x=1)
    draw_pixel_text_rgba(img, (28, 33, 38, 7), "FONTE-D", fg=st_fg, bg=st_bg, align="left", pad_x=1)
    draw_pixel_text_rgba(img, (64, 25, 38, 8), "ANÁLISE", fg=st_fg, bg=st_bg, align="left", pad_x=1)
    save_edited("Data/Tex/Camp/Status/st_01.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Camp/Status/st_select.gfnt")
    draw_pixel_text_rgba(img, (2, 1, 28, 7), "SELEC.", fg=(255, 255, 255, 255), bg=(0, 16, 48, 255), align="center", pad_x=0)
    draw_pixel_text_rgba(img, (2, 10, 28, 7), "SELEC.", fg=(255, 220, 80, 255), bg=(0, 16, 48, 255), align="center", pad_x=0)
    save_edited("Data/Tex/Camp/Status/st_select.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Camp/Unite/ft_menu.gfnt")
    draw_pixel_text_rgba(img, (0, 0, 22, 7), "NOME", fg=(140, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 8, 21, 7), "RAÇA", fg=(140, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 16, 31, 7), "RESULT", fg=(140, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Camp/Unite/ft_menu.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Camp/Unite/fp_part01_a5i3.gfnt")
    draw_pixel_text_rgba(img, (0, 0, 53, 8), "SUCESSO", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 8, 57, 8), "ESCANEANDO", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 16, 27, 8), "ACI", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (0, 24, 31, 8), "DENTE", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Camp/Unite/fp_part01_a5i3.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Camp/Unite/f_helpwin01.gfnt")
    h_fg = (90, 190, 255, 255)
    h_bg = (0, 0, 0, 0)
    draw_pixel_text_rgba(img, (0, 14, 18, 6), "ORDEM", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (18, 14, 24, 6), "NEUTRO", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (42, 14, 22, 6), "CAOS", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 20, 28, 6), "NORMAL", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 26, 30, 6), "SOBE 1", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (30, 26, 34, 6), "SOBE 2", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 32, 42, 6), "CAI NÍVEL", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 44, 34, 6), "ATRIB.+", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (0, 50, 44, 6), "IMPOSSÍVEL", fg=h_fg, bg=h_bg, align="left", pad_x=0)
    save_edited("Data/Tex/Camp/Unite/f_helpwin01.gfnt", orig, img, meta)

    # Camp/camp_01.gfnt: exact 7px-pitch rows!
    # Left col x=64..103: y=0 ANALYZE, y=7 CAPACITY, y=14 SIZE, y=21 ITEM, y=28 PART, y=35 SWORD, y=42 ARMOR(64..90)
    # Right col x=104..127: y=0 ST Lv, y=7 NAME, y=14 RACE, y=21 COST, y=28 HP MP, y=35 GUN, y=42 ACCESSORY(90..128)
    # Bottom MONEY: (64, 55, 36, 7)
    orig, img, meta = load_tex("Data/Tex/Camp/camp_01.gfnt")
    cm_fg = (120, 210, 255, 255)
    cm_bg = (0, 0, 0, 0)
    draw_pixel_text_rgba(img, (64, 0, 39, 7), "ANÁLISE", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (64, 7, 39, 7), "CAPAC.", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (64, 14, 30, 7), "TAM.", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (64, 28, 30, 7), "EQUIPE", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (64, 35, 32, 7), "ESPADA", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (64, 42, 26, 7), "TRAJE", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (104, 7, 24, 7), "NOME", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (104, 14, 24, 7), "RAÇA", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (104, 21, 24, 7), "CUSTO", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (104, 35, 24, 7), "ARMA", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (90, 42, 38, 7), "ACESSÓRIO", fg=cm_fg, bg=cm_bg, align="left", pad_x=0)
    draw_pixel_text_rgba(img, (64, 55, 36, 7), "MACCA", fg=cm_fg, bg=(0, 16, 48, 255), align="left", pad_x=2)
    save_edited("Data/Tex/Camp/camp_01.gfnt", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Scan/scan03.cmp")
    draw_pixel_text_rgba(img, (1, 1, 21, 7), "VER", fg=(255, 210, 40, 255), bg=(0, 16, 48, 255), align="center", pad_x=0)
    save_edited("Data/Tex/Scan/scan03.cmp", orig, img, meta)

    # Visor/p_panel02.gfnt: clear full interior (8..56, 35..46) and (8..56, 51..62)
    orig, img, meta = load_tex("Data/Tex/Visor/p_panel02.gfnt")
    draw_pixel_text_rgba(img, (8, 35, 48, 11), "VAZIO", fg=(140, 150, 165, 255), bg=orig.getpixel((8, 40)), align="center")
    draw_pixel_text_rgba(img, (8, 51, 48, 11), "VAZIO", fg=(255, 190, 90, 255), bg=orig.getpixel((8, 56)), align="center")
    save_edited("Data/Tex/Visor/p_panel02.gfnt", orig, img, meta)

    # Visor/moon01.cmp: FULL(16,32,20,7), NEW(37,32,19,7), HALF(16,39,20,7), MOON(37,39,25,7)
    orig, img, meta = load_tex("Data/Tex/Visor/moon01.cmp")
    draw_pixel_text_rgba(img, (16, 32, 20, 7), "CHEIA", fg=(100, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (37, 32, 19, 7), "NOVA", fg=(100, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (16, 39, 20, 7), "MEIA", fg=(100, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (37, 39, 25, 7), "LUA", fg=(100, 220, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    save_edited("Data/Tex/Visor/moon01.cmp", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Visor/search01.cmp")
    draw_pixel_text_rgba(img, (16, 0, 36, 7), "ANÁLISE", fg=(240, 248, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    draw_pixel_text_rgba(img, (16, 7, 31, 7), "BUSCA", fg=(240, 248, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Visor/search01.cmp", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Visor/search03.cmp")
    for rect, txt in [
        ((0, 0, 49, 7), "BUSCA INIM."),
        ((0, 7, 48, 7), "BUSCA FORMA"),
        ((0, 14, 43, 7), "BUSCA PORT."),
        ((0, 21, 49, 7), "VISUALIZ."),
        ((0, 28, 49, 7), "FASE DESL."),
        ((0, 35, 52, 7), "DESBLOQ."),
    ]:
        draw_pixel_text_rgba(img, rect, txt, fg=(240, 248, 255, 255), bg=(0, 0, 0, 0), align="left", pad_x=1)
    save_edited("Data/Tex/Visor/search03.cmp", orig, img, meta)

    orig, img, meta = load_tex("Data/Tex/Visor/search04_a5i3.cmp")
    draw_pixel_text_rgba(img, (0, 0, 64, 10), "DESCOBERTO", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="center")
    draw_pixel_text_rgba(img, (0, 10, 64, 10), "ESCANEANDO", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="center")
    draw_pixel_text_rgba(img, (0, 20, 64, 10), "CONCLUÍDO", fg=(255, 255, 255, 255), bg=(0, 0, 0, 0), align="center", use_accent_row=True)
    save_edited("Data/Tex/Visor/search04_a5i3.cmp", orig, img, meta)

    # Camp/Unite/f_window01.gfnt: NEW badge at (21, 10, 20, 7)
    orig, img, meta = load_tex("Data/Tex/Camp/Unite/f_window01.gfnt")
    draw_pixel_text_rgba(img, (22, 10, 18, 7), "NOVO", fg=(255, 255, 80, 255), bg=(200, 20, 20, 255), align="center", pad_x=0)
    save_edited("Data/Tex/Camp/Unite/f_window01.gfnt", orig, img, meta)

    # Record/record_parts01.gfnt: NEW badges at (37, 0, 14, 5) green & (32, 8, 20, 7) red
    orig, img, meta = load_tex("Data/Tex/Record/record_parts01.gfnt")
    draw_pixel_text_rgba(img, (37, 0, 14, 5), "NOVO", fg=(80, 255, 100, 255), bg=(0, 0, 0, 0), align="left", pad_x=0)
    draw_pixel_text_rgba(img, (33, 8, 18, 7), "NOVO", fg=(255, 255, 255, 255), bg=(200, 20, 20, 255), align="center", pad_x=0)
    save_edited("Data/Tex/Record/record_parts01.gfnt", orig, img, meta)

    # Camp/Button/buttonhelp.gfnt: translate button labels while keeping DS button icons (9px wide) untouched!
    orig, img, meta = load_tex("Data/Tex/Camp/Button/buttonhelp.gfnt")
    bh_fg = (240, 248, 255, 255)
    bh_bg = (0, 0, 0, 0)
    bh_specs = [
        ((73, 0, 42, 7), "AJUDA ÍC."),
        ((73, 7, 33, 7), "REG.TUDO"),
        ((107, 7, 19, 7), "MAIÚS"),
        ((64, 14, 46, 7), "START:FIM"),
        ((73, 21, 26, 7), "HAB."),
        ((73, 28, 44, 7), "LER MAIS"),
        ((73, 35, 48, 7), "MISSÕES"),
        ((64, 42, 34, 7), "ANÁLISE"),
        ((108, 42, 20, 7), "VOLT"),
        ((9, 49, 33, 7), "PERFIL"),
        ((0, 56, 19, 7), "TRAV"),
        ((20, 56, 54, 7), "SELECT:CONFIG"),
        ((105, 56, 23, 7), "LIMP."),
    ]
    for rect, txt in bh_specs:
        draw_pixel_text_rgba(img, rect, txt, fg=bh_fg, bg=bh_bg, align="left", pad_x=0)
    save_edited("Data/Tex/Camp/Button/buttonhelp.gfnt", orig, img, meta)

    with open(os.path.join(OUT_BIN_DIR, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(edited_manifest, f, indent=2)
    print(f"Encoded {len(edited_manifest)} polished UI asset files to {OUT_BIN_DIR}")

    # Rebuild preview sheets
    PER = 8
    for s_idx in range(0, len(previews), PER):
        batch = previews[s_idx : s_idx + PER]
        W, H = 580, len(batch) * 140
        sheet = Image.new("RGBA", (W, H), (22, 26, 36, 255))
        draw = ImageDraw.Draw(sheet)
        for i, (lbl, im_o, im_n) in enumerate(batch):
            y0 = i * 140
            draw.rectangle([0, y0, W, y0 + 18], fill=(12, 16, 24, 255))
            draw.text((6, y0 + 3), f"{lbl}  (ORIG -> PT-BR)", fill=(255, 220, 120, 255))
            for col, im in enumerate((im_o, im_n)):
                x0 = 10 + col * 280
                im_s = im
                if im.width <= 128 and im.height <= 64:
                    im_s = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
                if im_s.width > 260 or im_s.height > 116:
                    sc = min(260 / im_s.width, 116 / im_s.height)
                    im_s = im_s.resize((int(im_s.width * sc), int(im_s.height * sc)), Image.NEAREST)
                draw.rectangle([x0 - 1, y0 + 20, x0 + im_s.width, y0 + 21 + im_s.height], fill=(40, 46, 60, 255))
                sheet.alpha_composite(im_s, (x0, y0 + 21))
        sp = os.path.join(SHEET_DIR, f"ptbr_preview_{s_idx // PER:02d}.png")
        sheet.save(sp)


if __name__ == "__main__":
    main()
