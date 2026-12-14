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


def parse_mtbl_entries(data, off):
    magic, hdr, body_sz, cnt = struct.unpack_from("<4sIII", data, off)
    assert magic == b"MTBL" and hdr == 16
    body = data[off + hdr : off + hdr + body_sz]
    base_id = struct.unpack_from("<I", body, 0)[0]
    offs = struct.unpack_from(f"<{cnt}I", body, 4)
    # Build end boundary for each non-zero offset
    nonzero = sorted(set(o for o in offs if o != 0))
    next_map = {}
    for i, o in enumerate(nonzero):
        next_map[o] = nonzero[i + 1] if i + 1 < len(nonzero) else len(body)
    msgs = []
    for o in offs:
        if o == 0:
            msgs.append(None)
        else:
            msgs.append(body[o : next_map[o]])
    return base_id, offs, msgs


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    all_files = []

    def walk(folder, p=""):
        for name in folder.files:
            all_files.append((p + name, folder.idOf(name)))
        for subname, sub in folder.folders:
            walk(sub, p + subname + "/")

    walk(rom.filenames)

    total_mtbls = 0
    total_entries = 0
    non_null_entries = 0
    weird_starts = Counter()
    opcodes = Counter()
    text_bytes = Counter()
    # Track opcodes and their parameter lengths!
    # Wait: let's parse each message carefully:
    # A message consists of:
    # - control tokens (16-bit LE words where (w & 0xFF00) == 0x8000, or 0xFFFF = enter text mode, 0xFFFE = end?!)
    # Wait: inside text mode (after 0xFFFF), it's 1-byte chars until 0xFE 0xFF (0xFFFE) or 0x00 0xFE 0xFF (padding 0x00 to even offset before 0xFFFE)!
    # Let's test that exact hypothesis!
    parse_errors = 0
    samples_by_opcode = {}
    text_mode_high_bytes = Counter()
    end_after_fffe = Counter()

    def iter_mtbls(data):
        if data[:4] == b"TBB1":
            _, hdr, cnt, tot = struct.unpack_from("<4sIII", data, 0)
            offs = struct.unpack_from(f"<{cnt}I", data, 16)
            for o in offs:
                if data[o : o + 4] == b"MTBL":
                    yield o
        elif data[:4] == b"MTBL":
            yield 0

    all_containers = []
    for path, fid in all_files:
        raw = rom.files[fid]
        dec, comp = decompress_ds(raw)
        if dec[:4] == b"FBIN":
            fcnt = struct.unpack_from("<I", dec, 4)[0]
            for i in range(fcnt):
                off, sz = struct.unpack_from("<II", dec, 8 + i * 8)
                if sz > 0 and off + sz <= len(dec):
                    sub, _ = decompress_ds(dec[off : off + sz])
                    if b"MTBL" in sub:
                        all_containers.append((f"{path}#{i}", sub))
        elif b"MTBL" in dec:
            all_containers.append((path, dec))

    for cname, data in all_containers:
        for o in iter_mtbls(data):
            total_mtbls += 1
            base_id, offs, msgs = parse_mtbl_entries(data, o)
            total_entries += len(msgs)
            for mi, chunk in enumerate(msgs):
                if chunk is None:
                    continue
                non_null_entries += 1
                # Strip trailing 0x00 padding (chunks are 16-byte aligned)
                # Wait: let's find last non-zero byte
                # Check first 2 bytes
                if len(chunk) >= 2:
                    w0 = struct.unpack_from("<H", chunk, 0)[0]
                    if w0 != 0xFFFF and (w0 & 0xFF00) != 0x8000 and w0 != 0xFFFE:
                        weird_starts[(hex(w0), cname, mi)] += 1

                # Parse tokens:
                # Hypothesis: stream of 16-bit LE words in command mode.
                # When word == 0xFFFF -> enter text mode (bytes until 0xFFFE at 2-byte? or byte scan for \xfe\xff).
                # Wait: can 0x00 appear before \xfe\xff as 2-byte alignment padding? YES! Look at earlier hex:
                #   ff ff 25 56 4e 4e 5a 00 fe ff  ('Dummy' = 5 bytes + 0x00 pad -> even! then fe ff!)
                #   ff ff 2e 46 45 4a 44 4a 4f 46 fe ff ('Medicine' = 8 bytes -> even! then fe ff!)
                #   ff ff 29 46 46 0e 49 50 0f ...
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
                            text_bytes[b] += 1
                            if b >= 0x60 or b == 0x00:
                                text_mode_high_bytes[b] += 1
                            i += 1
                    else:
                        w = struct.unpack_from("<H", chunk, i)[0]
                        if w == 0x0000:
                            # check if rest is all zeros (padding)
                            if all(x == 0 for x in chunk[i:]):
                                break
                            # else it's a 0x0000 arg to previous opcode!
                            opcodes[w] += 1
                            i += 2
                        elif w == 0xFFFF:
                            in_text = True
                            i += 2
                        elif w == 0xFFFE:
                            opcodes[w] += 1
                            i += 2
                        else:
                            opcodes[w] += 1
                            if (w & 0xFF00) == 0x8000 and w not in samples_by_opcode:
                                samples_by_opcode[w] = (cname, mi, chunk[max(0, i - 4) : i + 20].hex(" "))
                            i += 2
                if in_text:
                    parse_errors += 1

    print(f"Total MTBL tables: {total_mtbls}")
    print(f"Total entries: {total_entries}, non-null: {non_null_entries}")
    print(f"Weird starts: {len(weird_starts)} -> {weird_starts.most_common(10)}")
    print(f"Parse errors (unclosed text mode): {parse_errors}")
    print(f"High/zero bytes in text mode (>=0x60 or 0x00): {[(hex(k), v) for k, v in sorted(text_mode_high_bytes.items())]}")
    print(f"Min/Max normal text byte: {hex(min(text_bytes))} .. {hex(max(text_bytes))}")
    print("\n0x80xx opcodes found:")
    for op in sorted(k for k in opcodes if (k & 0xFF00) == 0x8000):
        print(f"  0x{op:04X}: count={opcodes[op]:6d}  sample={samples_by_opcode[op]}")


if __name__ == "__main__":
    main()
