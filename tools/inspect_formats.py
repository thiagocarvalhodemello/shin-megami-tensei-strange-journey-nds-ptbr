import ndspy.rom
import ndspy.lz10
import struct
from collections import Counter

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"


def decompress_ds(data):
    if len(data) < 4:
        return data, 0
    t = data[0]
    size = data[1] | (data[2] << 8) | (data[3] << 16)
    if t == 0x10 and 0 < size < 16 * 1024 * 1024:
        try:
            return ndspy.lz10.decompress(data), 0x10
        except Exception:
            return data, 0
    elif t == 0x30 and 0 < size < 16 * 1024 * 1024:
        try:
            out = bytearray()
            i = 4
            while len(out) < size and i < len(data):
                flag = data[i]
                i += 1
                if flag & 0x80:
                    out.extend([data[i]] * ((flag & 0x7F) + 3))
                    i += 1
                else:
                    l = (flag & 0x7F) + 1
                    out.extend(data[i : i + l])
                    i += l
            if len(out) == size:
                return bytes(out), 0x30
        except Exception:
            return data, 0
    return data, 0


def parse_mtbl(data, off):
    magic, hdr, sz, cnt = struct.unpack_from("<4sIII", data, off)
    assert magic == b"MTBL" and hdr == 16
    moffs = struct.unpack_from(f"<{cnt}I", data, off + 16)
    # Check where message 0 starts: moffs[0] might be relative to off+16+cnt*4 or aligned!
    # Let's check actual bytes at off+16+cnt*4 vs aligned
    raw_tbase = off + 16 + cnt * 4
    aligned_tbase = off + 16 + ((cnt * 4 + 15) & ~15)
    return hdr, sz, cnt, moffs, raw_tbase, aligned_tbase


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    all_files = []

    def walk(folder, p=""):
        for name in folder.files:
            all_files.append((p + name, folder.idOf(name)))
        for subname, sub in folder.folders:
            walk(sub, p + subname + "/")

    walk(rom.filenames)

    # 1. Inspect MTBL offset base across sample files
    print("=== MTBL OFFSET BASE CHECK ===")
    for path in [
        "Data/Battle/BattleMess.mbb",
        "Data/Camp/CampStrData.mbb",
        "Data/Event/Common/00_Message.cmp",
        "Data/Item/ItemName.cmp",
        "Data/Skill/SkillStrData.mbb",
        "Data/Enemy/Talk/TalkToneHeehaw.mbb",
    ]:
        raw = rom.files[rom.filenames.idOf(path)]
        dec, comp = decompress_ds(raw)
        _, hdr, cnt, tot = struct.unpack_from("<4sIII", dec, 0)
        offs = struct.unpack_from(f"<{cnt}I", dec, 16)
        print(f"{path} (comp=0x{comp:02x}, len={len(dec)}, tot={tot}, subs={cnt})")
        for si, o in enumerate(offs):
            sm = dec[o : o + 4]
            if sm == b"MTBL":
                _, ss, sc, moffs, raw_tb, al_tb = parse_mtbl(dec, o)
                print(
                    f"  sub[{si}] MTBL @ {hex(o)} sz={ss} cnt={sc} raw_tb={hex(raw_tb)} al_tb={hex(al_tb)} moffs[:3]={[hex(x) for x in moffs[:3]]}"
                )
                # Inspect bytes at o + moffs[0] vs o + 16 + moffs[0] vs raw_tb + moffs[0] vs al_tb + moffs[0]
                for label, base in [
                    ("o", o),
                    ("o+16", o + 16),
                    ("raw_tb", raw_tb),
                    ("al_tb", al_tb),
                ]:
                    if sc > 0:
                        pos = base + moffs[0]
                        print(f"    {label}+moffs[0] ({hex(pos)}): {dec[pos:pos+24].hex(' ')}")
                if sc > 1:
                    for label, base in [("raw_tb", raw_tb), ("al_tb", al_tb), ("o", o)]:
                        pos = base + moffs[1]
                        print(f"    {label}+moffs[1] ({hex(pos)}): {dec[pos:pos+24].hex(' ')}")

    # 2. Check ALL files in ROM for FBIN, TBB1, MTBL, non-MTBL text
    print("\n=== ALL MTBL-CONTAINING FILES & OPCODE SCAN ===")
    containers = []  # (path, sub_idx_or_None, dec_bytes)
    for path, fid in all_files:
        raw = rom.files[fid]
        dec, comp = decompress_ds(raw)
        if dec[:4] == b"FBIN":
            fcnt = struct.unpack_from("<I", dec, 4)[0]
            for i in range(fcnt):
                off, sz = struct.unpack_from("<II", dec, 8 + i * 8)
                if sz > 0 and off + sz <= len(dec):
                    sub, scomp = decompress_ds(dec[off : off + sz])
                    if b"MTBL" in sub:
                        containers.append((path, i, sub))
        elif b"MTBL" in dec:
            containers.append((path, None, dec))

    print(f"Total TBB1/MTBL containers found: {len(containers)}")

    # Inspect how messages are encoded across ALL MTBLs
    # First check if moffs[0] is ALWAYS relative to aligned_tbase or o or raw_tbase
    moff0_vals = Counter()
    all_u16_hi80 = Counter()
    all_bytes_in_text = Counter()
    non_standard_starts = Counter()

    def scan_tbb(data):
        if data[:4] == b"TBB1":
            _, hdr, cnt, tot = struct.unpack_from("<4sIII", data, 0)
            offs = struct.unpack_from(f"<{cnt}I", data, 16)
            mtbls = [o for o in offs if data[o : o + 4] == b"MTBL"]
        elif data[:4] == b"MTBL":
            mtbls = [0]
        else:
            return
        for o in mtbls:
            _, ss, sc, moffs, raw_tb, al_tb = parse_mtbl(data, o)
            if sc > 0:
                moff0_vals[(moffs[0], (sc * 4) % 16)] += 1
            for mi in range(sc):
                start = al_tb + moffs[mi]
                end = al_tb + moffs[mi + 1] if mi + 1 < sc else o + ss
                chunk = data[start:end]
                if len(chunk) >= 2:
                    w0 = struct.unpack_from("<H", chunk, 0)[0]
                    if w0 != 0xFFFF and (w0 & 0xFF00) != 0x8000 and w0 != 0xFFFE:
                        non_standard_starts[w0] += 1

    for path, si, sub in containers:
        scan_tbb(sub)

    print("moffs[0] vs (sc*4)%16:", moff0_vals.most_common(15))
    print("Non-standard msg starts (using al_tb):", [(hex(k), v) for k, v in non_standard_starts.most_common(15)])

    # Check Data/Event/ED/*.bin and Overlays 0/1
    print("\n=== CHECK Data/Event/ED/*.bin & Overlays ===")
    for path, fid in all_files:
        if path.startswith("Data/Event/ED/"):
            d = rom.files[fid]
            dec, comp = decompress_ds(d)
            print(f"  {path}: len={len(d)} dec={len(dec)} comp=0x{comp:02x} head={dec[:16].hex(' ')}")

    ovs = rom.loadArm9Overlays()
    for oid, ov in ovs.items():
        strings = [s.decode("ascii") for s in ov.data.split(b"\x00") if len(s) >= 5 and all(32 <= b < 127 for b in s)]
        print(f"  Overlay {oid}: len={len(ov.data)}, ascii strings ({len(strings)}): {strings[:15]}")


if __name__ == "__main__":
    main()
