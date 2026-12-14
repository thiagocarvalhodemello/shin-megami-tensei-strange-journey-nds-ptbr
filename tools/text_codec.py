"""
Lossless MTBL text encoder/decoder for Shin Megami Tensei: Strange Journey (USA)
and exact ARM9 VWF pixel-width calculator.

Encoding format inside MTBL message chunks:
- Message stream is a sequence of 16-bit LE words in command mode.
- 0xFFFF switches to 1-byte text mode (glyph codes 0x01..0xC0 using CHAR_LIST).
- Inside text mode, 0xFE 0xFF (or 0x00 0xFE 0xFF when padded to even offset) returns to command mode.
- Standard opcodes (all 16-bit LE words outside text mode):
    0x8001 -> {NL}    (newline)
    0x8002 -> {WAIT}  (page break / wait for button press)
    0x8003 <arg> -> {COLOR:XXXX}
    0x8004 <arg> -> {WAITF:XXXX}
    0x8005 -> {PAGE}  (clear/next page or choice separator)
    0x8006 -> {OP:8006}
    0x801E <arg> -> {SPK:XXXX} (speaker/portrait tag)
    0x801F -> {OP:801F}
    0x8082 -> StaffRoll special font mode (preserved raw/decoded separately)
    Any other 16-bit word in command mode -> {W:XXXX}
- Any chunk that contains NO 0xFFFF (e.g., unused Japanese 16-bit strings in Gimmic99/Mission001)
  is preserved untouched as raw hex {RAW:...} so 100% lossless round-trip is guaranteed.
"""

import re
import struct

# Exact 192-char mapping for bytes 0x01..0xC0 verified against Font11x13_00.gfnt & Font9x9_00.gfnt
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

assert len(CHAR_LIST) == 0xC0

BYTE_TO_CHAR = {i + 1: ch for i, ch in enumerate(CHAR_LIST)}
CHAR_TO_BYTE = {ch: i + 1 for i, ch in enumerate(CHAR_LIST)}

# Map common typography variants safely to supported glyphs
SAFE_CHAR_FALLBACKS = {
    "—": "-",
    "–": "-",
    "―": "-",
    "\u00a0": " ",
    "\t": " ",
}

# Opcodes that take 1 following 16-bit parameter word
OPCODES_1ARG = {
    0x8003,  # color
    0x8004,  # wait frames
    0x800A,  # effect/sound
    0x801E,  # speaker / nametag ID
    0x8065, 0x8066, 0x806C, 0x806D, 0x8071, 0x8072, 0x8075, 0x8077,
}

# ARM9 VWF trim patches for Font11x13_00 (table base ARM9+0x1449C4, indexed by code-1)
# Fixes slight right-gap on 'Ç' (0x81), 'Í' (0x87), 'ç' (0xA0)
ARM9_VWF_11X13_OFF = 0x1449C4
ARM9_VWF_9X9_OFF = 0x144B44
ARM9_VWF_PATCHES_11X13 = {
    0x81: (3, 3),  # Ç: 4px wide, adv 5px
    0x87: (4, 3),  # Í: 2px wide, adv 4px (matches í)
    0xA0: (3, 3),  # ç: 4px wide, adv 5px
}


def _escape_text(s: str) -> str:
    # Escape braces and backslashes if they ever appear in literal text
    # Wait: check if '{' or '}' appears in original game text!
    s = s.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    return s


def decode_message(chunk: bytes, is_staffroll: bool = False) -> str:
    """Decode an MTBL message chunk into a 100% lossless human-editable tag string."""
    # Strip trailing 0x00 alignment padding (always keep even length for 16-bit words)
    end = len(chunk)
    while end >= 2 and chunk[end - 2] == 0 and chunk[end - 1] == 0:
        end -= 2
    data = chunk[:end]
    if not data:
        return ""

    # If this is StaffRollName (0x8082 font) or has NO 0xFFFF ASCII text segments (e.g., unused JP 16-bit),
    # keep raw lossless representation unless it's standard ASCII/Latin-1 text.
    if is_staffroll or (b"\xff\xff" not in data):
        return "{RAW:" + data.hex() + "}"

    # Also check if data has 0x8082 inside
    out = []
    i = 0
    n = len(data)
    prev_was_text = False
    while i + 1 < n:
        w = struct.unpack_from("<H", data, i)[0]
        if w == 0xFFFF:
            if prev_was_text:
                out.append("{SEP}")
            i += 2
            # Scan 1-byte text mode until 0xFE 0xFF (possibly preceded by 0x00 alignment byte)
            tbuf = []
            while i < n:
                b = data[i]
                if b == 0xFE and i + 1 < n and data[i + 1] == 0xFF:
                    i += 2
                    break
                if b == 0x00 and i + 2 < n and data[i + 1] == 0xFE and data[i + 2] == 0xFF:
                    i += 3
                    break
                if b in BYTE_TO_CHAR:
                    tbuf.append(BYTE_TO_CHAR[b])
                else:
                    tbuf.append(f"{{B:{b:02X}}}")
                i += 1
            parts = []
            for item in tbuf:
                if len(item) == 1:
                    if item in ("\\", "{", "}"):
                        parts.append("\\" + item)
                    else:
                        parts.append(item)
                else:
                    parts.append(item)
            txt = "".join(parts)
            if txt == "":
                out.append("{EMPTY}")
                prev_was_text = False
            else:
                out.append(txt)
                prev_was_text = True
        else:
            prev_was_text = False
            # Command word
            if w == 0x8001:
                out.append("{NL}")
                i += 2
            elif w == 0x8002:
                out.append("{WAIT}")
                i += 2
            elif w == 0x8005:
                out.append("{PAGE}")
                i += 2
            elif w == 0x8003 and i + 3 < n:
                arg = struct.unpack_from("<H", data, i + 2)[0]
                out.append(f"{{COLOR:{arg:04X}}}")
                i += 4
            elif w == 0x801E and i + 3 < n:
                arg = struct.unpack_from("<H", data, i + 2)[0]
                out.append(f"{{SPK:{arg:04X}}}")
                i += 4
            else:
                out.append(f"{{W:{w:04X}}}")
                i += 2
    if i < n:
        out.append(f"{{TAIL:{data[i:].hex()}}}")
    return "".join(out)


TOKEN_RE = re.compile(r"\\([\\{}])|\{([A-Z]+(?::[0-9A-Fa-f]+)?)\}|([^{}\\]+)")


def encode_message(text: str) -> bytes:
    """Encode a tag string back into MTBL binary message bytes."""
    if not text:
        return b""
    if text.startswith("{RAW:") and text.endswith("}"):
        return bytes.fromhex(text[5:-1])

    out = bytearray()
    cur_text = bytearray()

    def flush_text():
        if not cur_text:
            return
        out.extend(b"\xff\xff")
        out.extend(cur_text)
        if len(cur_text) % 2 == 1:
            out.append(0x00)
        out.extend(b"\xfe\xff")
        cur_text.clear()

    pos = 0
    n = len(text)
    while pos < n:
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise ValueError(f"Unparseable token at pos {pos} in {text!r}")
        pos = m.end()
        esc, tag, lit = m.groups()
        if esc is not None:
            cur_text.append(CHAR_TO_BYTE[esc])
        elif lit is not None:
            for ch in lit:
                ch2 = SAFE_CHAR_FALLBACKS.get(ch, ch)
                if ch2 not in CHAR_TO_BYTE:
                    raise ValueError(f"Unsupported character {ch!r} (U+{ord(ch):04X}) in {text!r}")
                cur_text.append(CHAR_TO_BYTE[ch2])
        elif tag is not None:
            if tag.startswith("B:"):
                cur_text.append(int(tag[2:], 16))
            elif tag == "SEP":
                flush_text()
            elif tag == "EMPTY":
                flush_text()
                out.extend(b"\xff\xff\xfe\xff")
            elif tag == "NL":
                flush_text()
                out.extend(struct.pack("<H", 0x8001))
            elif tag == "WAIT":
                flush_text()
                out.extend(struct.pack("<H", 0x8002))
            elif tag == "PAGE":
                flush_text()
                out.extend(struct.pack("<H", 0x8005))
            elif tag.startswith("COLOR:"):
                flush_text()
                out.extend(struct.pack("<HH", 0x8003, int(tag[6:], 16)))
            elif tag.startswith("SPK:"):
                flush_text()
                out.extend(struct.pack("<HH", 0x801E, int(tag[4:], 16)))
            elif tag.startswith("W:"):
                flush_text()
                out.extend(struct.pack("<H", int(tag[2:], 16)))
            elif tag.startswith("TAIL:"):
                flush_text()
                out.extend(bytes.fromhex(tag[5:]))
            else:
                raise ValueError(f"Unknown tag {{{tag}}} in {text!r}")

    flush_text()
    return bytes(out)


def extract_tags_signature(text: str) -> list[str]:
    """Extract non-layout control tags (preserving order) for QA verification.
    Layout tags {NL} may shift when re-wrapping, while {WAIT}, {PAGE}, {SPK:...}, {COLOR:...}, {W:...}, {EMPTY}
    must match 100% between original and translation!
    """
    tags = []
    pos = 0
    n = len(text)
    while pos < n:
        m = TOKEN_RE.match(text, pos)
        if not m:
            pos += 1
            continue
        pos = m.end()
        _, tag, _ = m.groups()
        if tag is not None and tag != "NL":
            tags.append(tag)
    return tags


def load_vwf_widths(arm9_bytes: bytes, font: str = "11x13", patched: bool = True) -> dict[str, int]:
    """Return exact char -> pixel advance width dict from ARM9."""
    if font == "11x13":
        base = ARM9_VWF_11X13_OFF
        cw = 11
    elif font == "9x9":
        base = ARM9_VWF_9X9_OFF
        cw = 9
    else:
        raise ValueError(font)

    widths = {}
    for code in range(1, 0xC1):
        ch = BYTE_TO_CHAR[code]
        if font == "11x13" and patched and code in ARM9_VWF_PATCHES_11X13:
            lt, rt = ARM9_VWF_PATCHES_11X13[code]
        else:
            lt = arm9_bytes[base + (code - 1) * 2]
            rt = arm9_bytes[base + (code - 1) * 2 + 1]
        widths[ch] = max(1, cw - lt - rt)
    return widths


def measure_text_px(text: str, widths: dict[str, int]) -> int:
    """Measure pixel width of a plain text line (ignoring tags)."""
    total = 0
    pos = 0
    n = len(text)
    while pos < n:
        m = TOKEN_RE.match(text, pos)
        if not m:
            pos += 1
            continue
        pos = m.end()
        esc, tag, lit = m.groups()
        if esc is not None:
            total += widths.get(esc, 6)
        elif lit is not None:
            for ch in lit:
                ch2 = SAFE_CHAR_FALLBACKS.get(ch, ch)
                total += widths.get(ch2, 6)
    return total
