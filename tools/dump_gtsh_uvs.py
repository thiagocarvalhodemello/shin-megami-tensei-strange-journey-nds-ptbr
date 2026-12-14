"""
Parse all .gtsh files in Data/Tex/ and dump exact GFUV (u, v, w, h) rectangles
for every UI texture we plan to translate.
"""
import json, os, struct, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
import ds_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"

def parse_gtsh_uvs(data: bytes) -> dict[str, list[tuple[int, int, int, int]]]:
    res = defaultdict(list)
    pos = 0
    n = len(data)
    while pos + 12 <= n:
        magic = data[pos : pos + 4]
        if magic == b"GTSF":
            sz = struct.unpack_from("<I", data, pos + 4)[0]
            pos += sz
        elif magic == b"GFUV":
            sz, ver, cnt = struct.unpack_from("<I4sI", data, pos + 4)
            tname = data[pos + 16 : pos + 52].split(b"\x00")[0].decode("ascii", errors="ignore")
            for i in range(cnt):
                if pos + 52 + (i + 1) * 8 <= pos + sz:
                    u, v, w, h = struct.unpack_from("<4H", data, pos + 52 + i * 8)
                    res[tname].append((u, v, w, h))
            pos += sz
        elif magic == b"GTSH":
            sz = struct.unpack_from("<I", data, pos + 4)[0]
            pos += sz
        else:
            break
    return res

def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    all_uvs = defaultdict(list)

    def walk(folder, p=""):
        for name in folder.files:
            fp = p + name
            if fp.startswith("Data/Tex/") and fp.endswith(".gtsh"):
                raw = rom.files[folder.idOf(name)]
                dec, _ = ds_codec.decompress_ds(raw)
                uvs = parse_gtsh_uvs(dec)
                for tname, rects in uvs.items():
                    all_uvs[tname].append({"gtsh": fp, "rects": rects})
        for sn, sub in folder.folders:
            walk(sub, p + sn + "/")

    walk(rom.filenames)
    os.makedirs("build", exist_ok=True)
    with open("build/gtsh_uvs.json", "w", encoding="utf-8") as f:
        json.dump(all_uvs, f, indent=2)

    targets = [
        "title_button", "battle_hit01", "battle_condition", "battle_help01", "battle_menu01",
        "battle_money", "result_01", "result_03_a5i3", "camp_01", "st_01", "st_select",
        "f_helpwin01", "f_window01", "fp_part01_a5i3", "ft_menu", "cave_helpwindow",
        "cave_mark02", "cave_moneywindow", "cave_part01", "cave_part04", "cave_st_windou01",
        "endparts_01", "system02", "system03_a5i3", "name01", "ml_complete", "ml_mark01",
        "ml_part01", "record_clear", "record_parts01", "save01", "save_nodata", "scan03",
        "moon01", "p_panel02", "search01", "search03", "search04_a5i3", "buttonhelp",
    ]
    for t in targets:
        entries = all_uvs.get(t, [])
        if entries:
            rects = entries[0]["rects"]
            print(f"{t:18s} ({len(rects):2d} UVs from {entries[0]['gtsh']}): {rects[:8]}")
        else:
            print(f"{t:18s} (NO GTSH FOUND)")

if __name__ == "__main__":
    main()
