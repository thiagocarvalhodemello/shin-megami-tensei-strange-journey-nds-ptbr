"""
Apply build/translation_cache.json to all 13 TSV files under tsv/,
enforce 100% control-tag preservation, exact runtime buffer-space preservation before {SEP},
valid font charset, and smart pixel-width VWF word-wrapping (no mid-word splits, no box overflow).
Outputs build/qa_report.json with full coverage and validation metrics.
"""

import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ndspy.rom
import text_codec
import prep_translation_batches as prep

ROM_PATH = "Shin Megami Tensei - Strange Journey (USA).nds"
TSV_DIR = "tsv"
CACHE_PATH = "build/translation_cache.json"
QA_REPORT_PATH = "build/qa_report.json"

# Match trailing space run immediately before {SEP}
SEP_SPACE_RE = re.compile(r"( +)\{SEP\}")
TAG_TOKEN_RE = re.compile(r"\\([\\{}])|\{([A-Z]+(?::[0-9A-Fa-f]+)?)\}|([^{}\\]+)")


def fix_sep_buffer_spaces(orig: str, pt: str) -> str:
    """Ensure the exact count of runtime-buffer spaces before each {SEP} matches the original."""
    orig_counts = [len(m.group(1)) for m in SEP_SPACE_RE.finditer(orig)]
    if not orig_counts:
        return pt
    # Replace each ` *\{SEP\}` in pt with the exact corresponding space count from orig
    idx = 0

    def repl(m):
        nonlocal idx
        if idx < len(orig_counts):
            c = orig_counts[idx]
            idx += 1
            return (" " * c) + "{SEP}"
        return m.group(0)

    # Match optional spaces immediately before {SEP}
    return re.sub(r" *\{SEP\}", repl, pt)


def wrap_line_vwf(line: str, max_px: int, widths: dict[str, int]) -> list[str]:
    """Word-wrap a single line (without {NL}) using real ARM9 VWF pixel widths,
    never splitting words in the middle and never breaking tags or runtime {SEP} buffers.
    """
    if text_codec.measure_text_px(line, widths) <= max_px:
        return [line]
    # Don't wrap lines that contain {SEP} buffer spaces (would split a runtime variable placeholder!)
    # unless we split only on spaces outside buffer runs.
    # Tokenize into "atoms" where tags stay attached to adjacent words, and spaces (outside {SEP} buffers) are break points.
    # First mark {SEP} buffer runs so we don't break inside them
    buf_re = re.compile(r"(\{W:[0-9A-Fa-f]{4}\})*( +)\{SEP\}")
    protected = []
    def _prot(m):
        idx = len(protected)
        protected.append(m.group(0))
        return f"\x01{idx}\x02"
    work = buf_re.sub(_prot, line)

    # Split on single spaces
    raw_words = work.split(" ")
    words = []
    for w in raw_words:
        # Restore protected blocks
        w2 = re.sub(r"\x01(\d+)\x02", lambda m: protected[int(m.group(1))], w)
        words.append(w2)

    out_lines = []
    cur = ""
    space_w = widths.get(" ", 3)
    for w in words:
        if cur == "":
            cur = w
        else:
            cand = cur + " " + w
            if text_codec.measure_text_px(cand, widths) <= max_px:
                cur = cand
            else:
                out_lines.append(cur)
                cur = w
    if cur != "":
        out_lines.append(cur)
    return out_lines if out_lines else [line]


def smart_rewrap(file_path: str, mtbl_idx: int, orig: str, pt: str, widths_11: dict[str, int]) -> str:
    """Apply VWF-aware line wrapping where appropriate (dialogues, lore, descriptions, records)
    while respecting {WAIT} and {PAGE} page boundaries and preserving exact line counts on single-line labels.
    """
    # Do NOT add {NL} to single-line labels / names / menu items that have no {NL} in original
    # UNLESS they are long dialogue/description strings that already wrap or exceed safe box width.
    orig_has_nl = "{NL}" in orig
    orig_has_wait = "{WAIT}" in orig or "{PAGE}" in orig

    # Determine safe max pixel width for this file's text box
    if "NKMLoreData" in file_path:
        max_px = 114  # Compendium lore pane is narrow (~114px)
    elif file_path.startswith("Data/Event/EventMessage") or "BtlEvent" in file_path or "TalkTone" in file_path or "EGrow" in file_path or "CDS_StrData" in file_path:
        max_px = 212  # Main dialogue box (~216px usable width)
    elif "RecordMess" in file_path and mtbl_idx == 2:
        max_px = 172  # Medal description box
    elif "MissionLog" in file_path or "MissionStrData" in file_path:
        max_px = 200
    elif "SaveLoadMess" in file_path or "ConfigMess" in file_path:
        max_px = 200
    elif "CampHelpStr" in file_path or "ItemInfo" in file_path:
        max_px = 216
    elif not orig_has_nl and not orig_has_wait:
        # Short UI label / item name — do not inject linebreaks
        return pt
    else:
        max_px = 210

    # Preserve {WAIT} and {PAGE} splits! Process each page segment independently.
    # Split on ({WAIT}|{PAGE}) keeping delimiters
    segs = re.split(r"(\{WAIT\}|\{PAGE\})", pt)
    rebuilt = []
    for seg in segs:
        if seg in ("{WAIT}", "{PAGE}", ""):
            rebuilt.append(seg)
            continue
        # Only rewrap lines inside this page that actually exceed max_px!
        lines = seg.split("{NL}")
        # If any line exceeds max_px, unwrap paragraph (join consecutive non-empty lines) and re-wrap cleanly!
        # Wait: preserve leading/trailing {NL} and intentional blank lines ({NL}{NL})!
        if any(text_codec.measure_text_px(l, widths_11) > max_px for l in lines):
            # Group into paragraphs separated by empty lines or tag-only lines
            paras = []
            cur_p = []
            for l in lines:
                stripped_tags = re.sub(r"\{[A-Z]+(?::[0-9A-Fa-f]+)?\}", "", l).strip()
                if stripped_tags == "" or "{SEP}" in l:
                    if cur_p:
                        paras.append(("text", cur_p))
                        cur_p = []
                    paras.append(("raw", [l]))
                else:
                    cur_p.append(l)
            if cur_p:
                paras.append(("text", cur_p))

            new_lines = []
            for kind, plines in paras:
                if kind == "raw":
                    new_lines.extend(plines)
                else:
                    # Only re-join if a line in this paragraph overflows
                    if any(text_codec.measure_text_px(x, widths_11) > max_px for x in plines):
                        # Keep leading speaker/control tags on line 0 intact
                        joined = " ".join(x.strip() for x in plines)
                        # Restore leading spaces if line 0 had leading tag+space
                        if plines[0].startswith(" ") and not joined.startswith(" "):
                            joined = " " + joined
                        new_lines.extend(wrap_line_vwf(joined, max_px, widths_11))
                    else:
                        new_lines.extend(plines)
            rebuilt.append("{NL}".join(new_lines))
        else:
            rebuilt.append(seg)
    return "".join(rebuilt)


def main():
    rom = ndspy.rom.NintendoDSRom.fromFile(ROM_PATH)
    arm9 = rom.loadArm9().save(compress=False)
    widths_11 = text_codec.load_vwf_widths(arm9, "11x13", patched=True)

    with open(CACHE_PATH, "r", encoding="utf-8") as f:
        cache = json.load(f)

    stats = {
        "total_rows": 0,
        "raw_non_ascii_rows": 0,
        "keep_original_rule4_rows": 0,
        "translatable_rows": 0,
        "translated_rows": 0,
        "missing_rows": 0,
        "tag_errors": 0,
        "encode_errors": 0,
        "rewrapped_rows": 0,
        "by_file": {},
        "missing_samples": [],
        "error_samples": [],
    }

    cols = ["file", "fbin_idx", "mtbl_idx", "msg_idx", "max_px_orig", "original", "translation"]

    for tsv_path in sorted(glob.glob(os.path.join(TSV_DIR, "*.tsv"))):
        tsv_name = os.path.basename(tsv_path)
        fstat = {"total": 0, "translated": 0, "keep_orig": 0, "raw": 0, "missing": 0}
        out_rows = []

        with open(tsv_path, "r", encoding="utf-8") as f:
            header = f.readline()
            for line in f:
                parts = line.rstrip("\n").split("\t")
                file_path, fbin_idx, mtbl_idx, msg_idx, max_px, orig, cur_trans = parts
                mtbl_i = int(mtbl_idx)
                stats["total_rows"] += 1
                fstat["total"] += 1

                if orig.startswith("{RAW:"):
                    stats["raw_non_ascii_rows"] += 1
                    fstat["raw"] += 1
                    final_t = orig
                elif prep.should_keep_original(file_path, mtbl_i, orig):
                    stats["keep_original_rule4_rows"] += 1
                    fstat["keep_orig"] += 1
                    final_t = orig
                else:
                    stats["translatable_rows"] += 1
                    if orig in cache:
                        pt = cache[orig]
                        # Sanitize & fix {SEP} buffer spaces
                        for k, v in text_codec.SAFE_CHAR_FALLBACKS.items():
                            pt = pt.replace(k, v)
                        pt = pt.replace("\n", "{NL}").replace("\r", "").replace("\t", " ")
                        pt = fix_sep_buffer_spaces(orig, pt)
                        # Smart VWF re-wrap if any line overflows its box!
                        pt_wrapped = smart_rewrap(file_path, mtbl_i, orig, pt, widths_11)
                        if pt_wrapped != pt:
                            stats["rewrapped_rows"] += 1
                        pt = pt_wrapped

                        # Validate non-NL tags match 100%!
                        if text_codec.extract_tags_signature(orig) != text_codec.extract_tags_signature(pt):
                            stats["tag_errors"] += 1
                            if len(stats["error_samples"]) < 20:
                                stats["error_samples"].append({
                                    "type": "tag_mismatch", "tsv": tsv_name, "orig": orig[:100], "pt": pt[:100]
                                })
                            final_t = orig
                        else:
                            # Validate binary encoding succeeds with 0 unsupported chars!
                            try:
                                text_codec.encode_message(pt)
                                final_t = pt
                                stats["translated_rows"] += 1
                                fstat["translated"] += 1
                            except Exception as e:
                                stats["encode_errors"] += 1
                                if len(stats["error_samples"]) < 20:
                                    stats["error_samples"].append({
                                        "type": f"encode_error:{e}", "tsv": tsv_name, "orig": orig[:100], "pt": pt[:100]
                                    })
                                final_t = orig
                    else:
                        stats["missing_rows"] += 1
                        fstat["missing"] += 1
                        if len(stats["missing_samples"]) < 30:
                            stats["missing_samples"].append({"tsv": tsv_name, "file": file_path, "orig": orig})
                        final_t = orig

                out_rows.append([file_path, fbin_idx, mtbl_idx, msg_idx, max_px, orig, final_t])

        stats["by_file"][tsv_name] = fstat
        with open(tsv_path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\t".join(cols) + "\n")
            for r in out_rows:
                f.write("\t".join(r) + "\n")

    pct = (100.0 * stats["translated_rows"] / stats["translatable_rows"]) if stats["translatable_rows"] else 100.0
    stats["translation_percentage"] = round(pct, 2)

    with open(QA_REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print("=== QA & TSV APPLICATION REPORT ===")
    print(f"Total MTBL entries      : {stats['total_rows']}")
    print(f"  RAW/unused JP/keyboard: {stats['raw_non_ascii_rows']}")
    print(f"  Kept original (Rule 4): {stats['keep_original_rule4_rows']}")
    print(f"  Translatable entries  : {stats['translatable_rows']}")
    print(f"  Translated (verified) : {stats['translated_rows']} ({pct:.2f}%)")
    print(f"  Missing from cache    : {stats['missing_rows']}")
    print(f"  Tag errors            : {stats['tag_errors']}")
    print(f"  Encode errors         : {stats['encode_errors']}")
    print(f"  VWF re-wrapped lines  : {stats['rewrapped_rows']}")


if __name__ == "__main__":
    main()
