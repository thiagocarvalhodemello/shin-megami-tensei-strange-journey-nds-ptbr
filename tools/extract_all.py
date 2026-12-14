"""
Extract ALL MTBL text from Shin Megami Tensei - Strange Journey (USA).nds
into categorized TSV files under tsv/, verifying 100% lossless round-trip encoding!
"""

import csv
import os
import sys
import struct
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
import ds_codec
import text_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"
TSV_DIR = "tsv"


def categorize_file(path: str) -> str:
    if path.startswith("Data/Battle/"):
        return "01_battle.tsv"
    if path.startswith("Data/Camp/Unite/"):
        return "02_camp_unite.tsv"
    if path.startswith("Data/Camp/"):
        return "02_camp_system.tsv"
    if path.startswith("Data/Cave/") or path.startswith("Data/Dungeon/") or path.startswith("Data/ClearDataSave/") or path.startswith("Data/Keyboard/") or path.startswith("Data/Record/") or path.startswith("Data/SaveLoad/"):
        return "03_menus_dungeon_save.tsv"
    if path.startswith("Data/Item/"):
        return "04_items.tsv"
    if path.startswith("Data/Skill/"):
        return "05_skills.tsv"
    if path.startswith("Data/Enemy/Talk/"):
        return "06_demon_talk.tsv"
    if path.startswith("Data/Enemy/"):
        return "07_demons_lore.tsv"
    if path.startswith("Data/Event/Common/") or path.startswith("Data/Event/Mission/"):
        return "08_event_common_mission.tsv"
    if path.startswith("Data/Event/EventMessageControlRoom") or path.startswith("Data/Event/EventMessageDeck") or path.startswith("Data/Event/EventMessageHospital") or path.startswith("Data/Event/EventMessageLabo") or path.startswith("Data/Event/EventMessageLobby") or path.startswith("Data/Event/EventMessageOpening") or path.startswith("Data/Event/EventMessageEnding"):
        return "09_story_ship_main.tsv"
    if path.startswith("Data/Event/EventMessageDungeonGimmic"):
        return "10_story_dungeons.tsv"
    if path.startswith("Data/Event/EventMessageMission"):
        return "11_story_missions.tsv"
    if path.startswith("Data/StaffRoll/"):
        return "12_staffroll.tsv"
    return "13_misc.tsv"


def strip_trailing_u16_zeros(b: bytes) -> bytes:
    end = len(b)
    while end >= 2 and b[end - 2] == 0 and b[end - 1] == 0:
        end -= 2
    return b[:end]


def main():
    os.makedirs(TSV_DIR, exist_ok=True)
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = rom.loadArm9().save(compress=False)
    widths_11 = text_codec.load_vwf_widths(arm9, "11x13", patched=True)

    all_files = []

    def walk(folder, p=""):
        for name in folder.files:
            all_files.append((p + name, folder.idOf(name)))
        for subname, sub in folder.folders:
            walk(sub, p + subname + "/")

    walk(rom.filenames)

    rows_by_cat = defaultdict(list)
    rt_checked = 0
    rt_mismatches = 0
    raw_count = 0
    translatable_count = 0
    unique_translatable = set()

    def process_tbb_or_mtbl(file_path: str, fbin_idx: int, raw_bytes: bytes):
        nonlocal rt_checked, rt_mismatches, raw_count, translatable_count
        dec, comp = ds_codec.decompress_ds(raw_bytes)
        is_staffroll = file_path.endswith("StaffRollName.mbb")
        cat = categorize_file(file_path)

        mtbl_list = []
        if dec[:4] == b"TBB1":
            blocks = ds_codec.parse_tbb1(dec)
            for bi, (bm, bdata) in enumerate(blocks):
                if bm == b"MTBL":
                    mtbl_list.append((bi, bdata))
        elif dec[:4] == b"MTBL":
            mtbl_list.append((0, dec))

        for mtbl_idx, mdata in mtbl_list:
            m = ds_codec.parse_mtbl(mdata)
            for msg_idx, chunk in enumerate(m["entries"]):
                if chunk is None:
                    continue
                decoded = text_codec.decode_message(chunk, is_staffroll=is_staffroll)
                # Verify 100% lossless round-trip!
                reenc = text_codec.encode_message(decoded)
                orig_trimmed = strip_trailing_u16_zeros(chunk)
                rt_checked += 1
                if reenc != orig_trimmed:
                    rt_mismatches += 1
                    if rt_mismatches <= 10:
                        print(f"  [MISMATCH] {file_path}#{fbin_idx} m{mtbl_idx}[{msg_idx}]:")
                        print(f"    orig : {orig_trimmed[:48].hex(' ')}")
                        print(f"    reenc: {reenc[:48].hex(' ')}")
                        print(f"    text : {decoded[:80]!r}")

                # Compute max line width in original (helpful reference for wrapping!)
                max_px = 0
                if not decoded.startswith("{RAW:"):
                    for line in decoded.split("{NL}"):
                        w = text_codec.measure_text_px(line, widths_11)
                        if w > max_px:
                            max_px = w
                    translatable_count += 1
                    unique_translatable.add(decoded)
                else:
                    raw_count += 1

                rows_by_cat[cat].append({
                    "file": file_path,
                    "fbin_idx": fbin_idx,
                    "mtbl_idx": mtbl_idx,
                    "msg_idx": msg_idx,
                    "max_px_orig": max_px,
                    "original": decoded,
                    "translation": decoded if decoded.startswith("{RAW:") else "",
                })

    for path, fid in sorted(all_files):
        raw = rom.files[fid]
        dec, _ = ds_codec.decompress_ds(raw)
        if dec[:4] == b"FBIN":
            sfs = ds_codec.parse_fbin(dec)
            for i, sf in enumerate(sfs):
                sdec, _ = ds_codec.decompress_ds(sf)
                if b"MTBL" in sdec:
                    process_tbb_or_mtbl(path, i, sf)
        elif b"MTBL" in dec:
            process_tbb_or_mtbl(path, -1, raw)

    print(f"=== EXTRACTION COMPLETE ===")
    print(f"Round-trip verified: {rt_checked} entries, mismatches: {rt_mismatches}")
    assert rt_mismatches == 0, f"Found {rt_mismatches} round-trip mismatches!"
    print(f"Total extracted rows : {rt_checked}")
    print(f"  RAW/non-ASCII rows : {raw_count}")
    print(f"  Translatable rows  : {translatable_count}")
    print(f"  Unique translatable: {len(unique_translatable)}")
    print("\nBreakdown by TSV file:")
    for cat in sorted(rows_by_cat.keys()):
        rows = rows_by_cat[cat]
        out_path = os.path.join(TSV_DIR, cat)
        cols = ["file", "fbin_idx", "mtbl_idx", "msg_idx", "max_px_orig", "original", "translation"]
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(cols) + "\n")
            for r in rows:
                vals = [str(r[c]) for c in cols]
                for v in vals:
                    assert "\t" not in v and "\n" not in v and "\r" not in v
                f.write("\t".join(vals) + "\n")
        tr = [r["original"] for r in rows if not r["original"].startswith("{RAW:")]
        uniq = len(set(tr))
        print(f"  {cat:28s}: {len(rows):5d} total | {len(tr):5d} text | {uniq:5d} unique")


if __name__ == "__main__":
    main()
