"""
Export all UI GFNT textures from Data/Tex/ into assets/textures/orig/
and create labeled contact sheets in assets/textures/sheets/ for rapid visual audit.
"""

import json
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
from PIL import Image, ImageDraw
import ds_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"
OUT_DIR = "assets/textures/orig"
SHEET_DIR = "assets/textures/sheets"

SKIP_PREFIXES = (
    "Data/Tex/Font/",
    "Data/Tex/Camp/Status/bust_up/",
    "Data/Tex/Common/CharIcon/",
    "Data/Tex/Enemy/",
    "Data/Tex/Event/2DCH/",
    "Data/Tex/Event/BUST/",
    "Data/Tex/Event/CUT/",
    "Data/Tex/StaffRoll/",
    "Data/Tex/bg/",
    "Data/Tex/Cave/CaveBG/",
)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SHEET_DIR, exist_ok=True)
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)

    all_files = []

    def walk(folder, p=""):
        for name in folder.files:
            all_files.append((p + name, folder.idOf(name)))
        for subname, sub in folder.folders:
            walk(sub, p + subname + "/")

    walk(rom.filenames)

    exported = []
    for path, fid in sorted(all_files):
        if not path.startswith("Data/Tex/"):
            continue
        if any(path.startswith(sp) for sp in SKIP_PREFIXES):
            continue
        if not (path.endswith(".gfnt") or path.endswith(".cmp")):
            continue
        raw = rom.files[fid]
        dec, comp = ds_codec.decompress_ds(raw)
        if dec[:4] != b"GFNT":
            continue
        try:
            img, meta = ds_codec.decode_gfnt(raw)
        except Exception as e:
            print(f"  [SKIP] {path}: {e}")
            continue
        rel = path[len("Data/Tex/"):].replace("/", "__")
        out_png = os.path.join(OUT_DIR, rel + ".png")
        img.save(out_png)
        exported.append({
            "rom_path": path,
            "png": out_png,
            "rel": rel,
            "width": meta["width"],
            "height": meta["height"],
            "tex_fmt": meta["tex_fmt"],
            "comp": meta["comp"],
            "pal_len": len(meta["palette_raw"]),
        })

    with open(os.path.join(OUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump(exported, f, indent=2)

    print(f"Exported {len(exported)} UI GFNT textures to {OUT_DIR}")

    # Build contact sheets (3 columns x 4 rows = 12 per sheet, cell 270x160 on dark checkerboard-like bg)
    PER_SHEET = 12
    COLS = 3
    CW, CH = 276, 168
    for s_idx in range(0, len(exported), PER_SHEET):
        batch = exported[s_idx : s_idx + PER_SHEET]
        rows = (len(batch) + COLS - 1) // COLS
        sheet = Image.new("RGBA", (COLS * CW, rows * CH), (28, 34, 48, 255))
        draw = ImageDraw.Draw(sheet)
        for i, item in enumerate(batch):
            r = i // COLS
            c = i % COLS
            x0 = c * CW + 8
            y0 = r * CH + 22
            # Label
            lbl = f"{item['rel']} ({item['width']}x{item['height']} f{item['tex_fmt']})"
            draw.rectangle([c * CW, r * CH, (c + 1) * CW - 2, r * CH + 20], fill=(15, 18, 28, 255))
            draw.text((c * CW + 4, r * CH + 4), lbl[:44], fill=(255, 220, 120, 255))
            # Draw dark box behind texture
            im = Image.open(item["png"]).convert("RGBA")
            w, h = im.size
            # Scale down only if larger than 256x140
            if w > 256 or h > 140:
                scale = min(256 / w, 140 / h)
                im = im.resize((int(w * scale), int(h * scale)), Image.NEAREST)
            draw.rectangle([x0 - 1, y0 - 1, x0 + im.size[0], y0 + im.size[1]], fill=(45, 50, 65, 255), outline=(90, 100, 120, 255))
            sheet.alpha_composite(im, (x0, y0))
        sp = os.path.join(SHEET_DIR, f"sheet_{s_idx // PER_SHEET:02d}.png")
        sheet.save(sp)
        print(f"  Saved {sp} ({len(batch)} textures)")


if __name__ == "__main__":
    main()
