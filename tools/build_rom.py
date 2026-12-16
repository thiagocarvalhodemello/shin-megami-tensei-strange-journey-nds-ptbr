"""
Rebuild Shin Megami Tensei - Strange Journey (USA) -> PT-BR Nintendo DS ROM:
1. Patches ARM9 VWF kerning table for Font11x13_00 (Ç, Í, ç) and saves ARM9 via ndspy.
2. Rebuilds all MTBL / TBB1 / FBIN text archives from tsv/*.tsv with recalculated offsets
   and original compression (uncompressed / LZ10 0x10 / RLE 0x30).
3. Inserts all translated UI textures & titlemenu.gtsh (with 'Traduções: TheNobre' credits).
4. Saves build/SMT_Strange_Journey_PTBR.nds and runs a full post-build integrity verification!
"""

import glob
import hashlib
import json
import os
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
import ds_codec
import text_codec

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"
OUT_ROM_PATH = "build/SMT_Strange_Journey_PTBR.nds"
TSV_DIR = "tsv"
TEX_MANIFEST_PATH = "assets/textures/encoded/manifest.json"
OPENING_MODS_PATH = "build/001_ptbr.mods"


def load_tsv_translations() -> dict[tuple[str, int, int, int], str]:
    """Load (rom_file, fbin_idx, mtbl_idx, msg_idx) -> translation_str from all tsv/*.tsv."""
    mapping = {}
    for tsv_path in sorted(glob.glob(os.path.join(TSV_DIR, "*.tsv"))):
        with open(tsv_path, "r", encoding="utf-8") as f:
            next(f)
            for line in f:
                parts = line.rstrip("\n").split("\t")
                file_path, fbin_idx, mtbl_idx, msg_idx, max_px, orig, trans = parts
                key = (file_path, int(fbin_idx), int(mtbl_idx), int(msg_idx))
                mapping[key] = trans if trans != "" else orig
    return mapping


def rebuild_tbb_or_mtbl(file_path: str, fbin_idx: int, raw_bytes: bytes, trans_map: dict) -> tuple[bytes, int]:
    """Rebuild a single TBB1 or MTBL binary (preserving original DS compression)."""
    dec, comp = ds_codec.decompress_ds(raw_bytes)
    updated_msgs = 0

    def rebuild_one_mtbl(mtbl_idx: int, mdata: bytes) -> bytes:
        nonlocal updated_msgs
        m = ds_codec.parse_mtbl(mdata)
        new_entries = []
        for msg_idx, chunk in enumerate(m["entries"]):
            if chunk is None:
                new_entries.append(None)
                continue
            key = (file_path, fbin_idx, mtbl_idx, msg_idx)
            if key in trans_map:
                encoded = text_codec.encode_message(trans_map[key])
                new_entries.append(encoded)
                updated_msgs += 1
            else:
                new_entries.append(chunk)
        return ds_codec.build_mtbl(m["base_id"], new_entries)

    if dec[:4] == b"TBB1":
        blocks = ds_codec.parse_tbb1(dec)
        new_blocks = []
        for bi, (bm, bdata) in enumerate(blocks):
            if bm == b"MTBL":
                new_blocks.append(rebuild_one_mtbl(bi, bdata))
            else:
                new_blocks.append(bdata)
        rebuilt_dec = ds_codec.build_tbb1(new_blocks)
    elif dec[:4] == b"MTBL":
        rebuilt_dec = rebuild_one_mtbl(0, dec)
    else:
        return raw_bytes, 0

    recomp = ds_codec.compress_ds(rebuilt_dec, comp)
    return recomp, updated_msgs


def main():
    print("Loading original ROM...")
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)

    # -----------------------------------------------------------------------
    # 1. Patch ARM9 VWF kerning for Font11x13_00 (Ç=0x81, Í=0x87, ç=0xA0)
    # -----------------------------------------------------------------------
    print("Patching ARM9 VWF kerning table...")
    arm9_obj = rom.loadArm9()
    # Apply patch inside the appropriate ARM9 section!
    # Main section 0 starts at ramAddress (0x02000000); verify offset in section 0
    sec0 = arm9_obj.sections[0]
    sec0_data = bytearray(sec0.data)
    base = text_codec.ARM9_VWF_11X13_OFF
    for code, (new_lt, new_rt) in text_codec.ARM9_VWF_PATCHES_11X13.items():
        off = base + (code - 1) * 2
        old_lt, old_rt = sec0_data[off], sec0_data[off + 1]
        assert (old_lt, old_rt) == (3, 2), f"Unexpected VWF bytes at 0x{off:X}: {(old_lt, old_rt)}"
        sec0_data[off] = new_lt
        sec0_data[off + 1] = new_rt
        print(f"  ARM9+0x{off:06X} (0x{code:02X} '{text_codec.BYTE_TO_CHAR[code]}'): ({old_lt},{old_rt}) -> ({new_lt},{new_rt})")
    sec0.data = bytes(sec0_data)
    rom.arm9 = arm9_obj.save(compress=True)
    print(f"  ARM9 re-compressed cleanly ({len(rom.arm9)} bytes)")

    # -----------------------------------------------------------------------
    # 2. Rebuild all MTBL / TBB1 / FBIN text files from tsv/*.tsv
    # -----------------------------------------------------------------------
    print("Loading translations from tsv/*.tsv...")
    trans_map = load_tsv_translations()
    print(f"  Loaded {len(trans_map)} message entries")

    files_touched = sorted(set(k[0] for k in trans_map.keys()))
    touched_fbin_subs = set((k[0], k[1]) for k in trans_map.keys() if k[1] >= 0)
    orig_untouched_subs = {}
    total_rebuilt_msgs = 0
    for rom_file in files_touched:
        fid = rom.filenames.idOf(rom_file)
        assert fid is not None, f"ROM file not found: {rom_file}"
        raw = bytes(rom.files[fid])
        dec, comp = ds_codec.decompress_ds(raw)
        if dec[:4] == b"FBIN":
            sfs = ds_codec.parse_fbin(dec)
            new_sfs = []
            for i, sf in enumerate(sfs):
                if (rom_file, i) in touched_fbin_subs:
                    sdec, _ = ds_codec.decompress_ds(sf)
                    assert b"MTBL" in sdec, f"Expected MTBL in {rom_file}[{i}]"
                    nsf, cnt = rebuild_tbb_or_mtbl(rom_file, i, sf, trans_map)
                    total_rebuilt_msgs += cnt
                    new_sfs.append(nsf)
                else:
                    orig_untouched_subs[(rom_file, i)] = sf
                    new_sfs.append(sf)
            rebuilt_fbin = ds_codec.build_fbin(new_sfs)
            rom.files[fid] = ds_codec.compress_ds(rebuilt_fbin, comp)
        else:
            nraw, cnt = rebuild_tbb_or_mtbl(rom_file, -1, raw, trans_map)
            total_rebuilt_msgs += cnt
            rom.files[fid] = nraw

    print(f"Rebuilt {len(files_touched)} text files ({total_rebuilt_msgs} messages)")

    # -----------------------------------------------------------------------
    # 3. Insert translated UI textures & titlemenu.gtsh
    # -----------------------------------------------------------------------
    with open(TEX_MANIFEST_PATH, "r", encoding="utf-8") as f:
        tex_manifest = json.load(f)
    for rom_path, bin_path in sorted(tex_manifest.items()):
        fid = rom.filenames.idOf(rom_path)
        assert fid is not None, f"Texture ROM path not found: {rom_path}"
        with open(bin_path, "rb") as bf:
            rom.files[fid] = bf.read()
    print(f"Inserted {len(tex_manifest)} translated UI asset files (textures + titlemenu.gtsh)")

    # -----------------------------------------------------------------------
    # 3b. Insert translated opening FMV (Snd/001.mods) if present
    # -----------------------------------------------------------------------
    inserted_mods = False
    if os.path.exists(OPENING_MODS_PATH):
        mfid = rom.filenames.idOf("Snd/001.mods")
        assert mfid is not None, "ROM file not found: Snd/001.mods"
        with open(OPENING_MODS_PATH, "rb") as mf:
            mbytes = mf.read()
        rom.files[mfid] = mbytes
        inserted_mods = True
        print(f"Inserted translated opening FMV Snd/001.mods ({len(mbytes)} bytes)")

    # -----------------------------------------------------------------------
    # 4. Save translated ROM and run full integrity verification!
    # -----------------------------------------------------------------------
    os.makedirs(os.path.dirname(OUT_ROM_PATH), exist_ok=True)
    rom.saveToFile(OUT_ROM_PATH)
    with open(OUT_ROM_PATH, "rb") as f:
        out_bytes = f.read()
    sha256 = hashlib.sha256(out_bytes).hexdigest()
    print(f"Saved {OUT_ROM_PATH} ({len(out_bytes)} bytes, SHA256={sha256})")

    # Verify by re-opening and re-parsing 100% of modified files!
    print("Running full post-build ROM integrity verification...")
    vrom = ndspy.rom.NintendoDSRom.fromFile(OUT_ROM_PATH)
    # 4a. Verify ARM9 decompresses and has exact patched VWF bytes
    varm9 = vrom.loadArm9().save(compress=False)
    for code, (new_lt, new_rt) in text_codec.ARM9_VWF_PATCHES_11X13.items():
        off = text_codec.ARM9_VWF_11X13_OFF + (code - 1) * 2
        assert (varm9[off], varm9[off + 1]) == (new_lt, new_rt), f"ARM9 VWF verify failed for 0x{code:02X}"
    # 4b. Verify all modified text files decompress & parse cleanly with exact message counts
    verified_msgs = 0
    verified_untouched_subs = 0
    for rom_file in files_touched:
        raw = bytes(vrom.files[vrom.filenames.idOf(rom_file)])
        dec, _ = ds_codec.decompress_ds(raw)
        if dec[:4] == b"FBIN":
            for i, sf in enumerate(ds_codec.parse_fbin(dec)):
                sdec, _ = ds_codec.decompress_ds(sf)
                sub_msgs = 0
                if sdec[:4] == b"TBB1":
                    for bm, bd in ds_codec.parse_tbb1(sdec):
                        if bm == b"MTBL":
                            sub_msgs += sum(1 for e in ds_codec.parse_mtbl(bd)["entries"] if e is not None)
                elif sdec[:4] == b"MTBL":
                    sub_msgs += sum(1 for e in ds_codec.parse_mtbl(sdec)["entries"] if e is not None)
                if (rom_file, i) in touched_fbin_subs:
                    verified_msgs += sub_msgs
                else:
                    assert sf == orig_untouched_subs[(rom_file, i)], f"Untouched FBIN subfile modified: {rom_file}[{i}]"
                    verified_untouched_subs += 1
        elif dec[:4] == b"TBB1":
            for bm, bd in ds_codec.parse_tbb1(dec):
                if bm == b"MTBL":
                    verified_msgs += sum(1 for e in ds_codec.parse_mtbl(bd)["entries"] if e is not None)
        elif dec[:4] == b"MTBL":
            verified_msgs += sum(1 for e in ds_codec.parse_mtbl(dec)["entries"] if e is not None)
    assert verified_msgs == total_rebuilt_msgs, f"Verified {verified_msgs} != rebuilt {total_rebuilt_msgs}"
    assert verified_untouched_subs == len(orig_untouched_subs), f"Untouched FBIN subfiles mismatch: {verified_untouched_subs} != {len(orig_untouched_subs)}"

    # 4c. Verify all modified GFNT textures decode cleanly
    verified_tex = 0
    for rom_path in tex_manifest:
        raw = bytes(vrom.files[vrom.filenames.idOf(rom_path)])
        if rom_path.endswith(".gtsh"):
            assert raw[:4] == b"GTSF"
        else:
            img, meta = ds_codec.decode_gfnt(raw)
            assert img.width == meta["width"] and img.height == meta["height"]
        verified_tex += 1

    # 4d. Verify opening FMV Snd/001.mods if inserted
    mods_status = ""
    if inserted_mods:
        mraw = bytes(vrom.files[vrom.filenames.idOf("Snd/001.mods")])
        assert mraw[:4] == b"MODS", f"Invalid MODS magic: {mraw[:4]!r}"
        mframes = struct.unpack_from("<I", mraw, 8)[0]
        assert mframes == 3060, f"Unexpected MODS frame count: {mframes}"
        mods_status = f" | Snd/001.mods OK ({mframes} frames)"

    print(f"VERIFICATION PASSED 100%! ARM9 OK | {verified_msgs} messages OK | {verified_tex} UI textures OK{mods_status}!")


if __name__ == "__main__":
    main()
