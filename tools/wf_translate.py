import json
import os
import re

BATCH_DIR = "build/batches"
DONE_DIR = "build/batches_done"
CACHE_PATH = "build/translation_cache.json"
GLOSSARY_PATH = "docs/GLOSSARIO_PTBR.md"

os.makedirs(DONE_DIR, exist_ok=True)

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
VALID_CHARS = set(CHAR_LIST)
SAFE_MAP = {
    "—": "-",
    "–": "-",
    "―": "-",
    "\u00a0": " ",
    "\t": " ",
    "\n": "{NL}",
    "\r": "",
}
TOKEN_RE = re.compile(r"\\([\\{}])|\{([A-Z]+(?::[0-9A-Fa-f]+)?)\}|([^{}\\]+)")


def sanitize_pt(s: str) -> str:
    for k, v in SAFE_MAP.items():
        s = s.replace(k, v)
    return s


def extract_non_nl_tags(text: str) -> list[str]:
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


def validate_item(orig: str, pt: str) -> str | None:
    if not isinstance(pt, str) or pt == "":
        return "empty"
    pt = sanitize_pt(pt)
    if extract_non_nl_tags(orig) != extract_non_nl_tags(pt):
        return f"tag_mismatch orig={extract_non_nl_tags(orig)} got={extract_non_nl_tags(pt)}"
    # Validate all literal characters are in VALID_CHARS and balanced tokens
    pos = 0
    n = len(pt)
    while pos < n:
        m = TOKEN_RE.match(pt, pos)
        if not m:
            return f"bad_syntax at {pos}"
        pos = m.end()
        esc, tag, lit = m.groups()
        if lit is not None:
            for ch in lit:
                if ch not in VALID_CHARS:
                    return f"unsupported_char U+{ord(ch):04X} ({ch})"
    return None


with open(GLOSSARY_PATH, "r", encoding="utf-8") as f:
    GLOSSARY = f.read()

with open(os.path.join(BATCH_DIR, "manifest.json"), "r", encoding="utf-8") as f:
    manifest = json.load(f)

cache = {}
if os.path.exists(CACHE_PATH):
    with open(CACHE_PATH, "r", encoding="utf-8") as f:
        cache = json.load(f)

SCHEMA = {
    "type": "object",
    "properties": {
        "translations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "pt": {"type": "string"},
                },
                "required": ["id", "pt"],
            },
        }
    },
    "required": ["translations"],
}


def build_prompt(batch_data: dict, items_subset: list[dict], retry_notes: str = "") -> str:
    lines = [
        f"Traduza para Português do Brasil (PT-BR) o lote '{batch_data['group']}' de Shin Megami Tensei: Strange Journey (NDS).",
        f"Contexto deste lote: {batch_data['context']}",
        "",
        "REGRAS OBRIGATÓRIAS:",
        "1. Português do Brasil natural, fluente e fiel ao sentido e personalidade de cada personagem. NUNCA resuma frases.",
        "2. Use acentuação PT-BR completa (á à â ã é ê í ó ô õ ú ç Á À Â Ã É Ê Í Ó Ô Õ Ú Ç) e capitalização natural (não deixe tudo em caixa alta, exceto siglas como HP, MP, EXP, ONU, EX).",
        "3. MANTENHA NO ORIGINAL nomes próprios de personagens (Gore, Jimenez, Zelenin, Arthur, Jack, Ryan, Louisa Ferre, Irving, Zoe, Mastema, Bugaboo, Mem Aleph, etc.), lugares/setores (Schwarzwelt, Red Sprite, Blue Jet, Elve, Gigantic, Antlia, Bootes, Carina, Delphinus, Eridanus, Fornax, Grus, Horologium), golpes/habilidades (Agi, Bufu, Zio, Garu, Megidolaon, etc.) e nomes de demônios. Traduza títulos (Commander Gore -> Comandante Gore, Captain Jack -> Capitão Jack).",
        "4. PRESERVE 100% INTACTOS E NA MESMA ORDEM TODOS os códigos entre chaves: {WAIT}, {PAGE}, {COLOR:XXXX}, {SPK:XXXX}, {W:XXXX}, {SEP}, {EMPTY}, {B:XX}.",
        "5. CRÍTICO: Quando houver uma sequência de espaços logo antes de {SEP} (ex.: '{W:8065}{W:0003}               {SEP}'), isso é um buffer onde o jogo escreve nomes/números em tempo de execução! MANTENHA EXATAMENTE O MESMO NÚMERO DE ESPAÇOS ANTES DE {SEP}!",
        "6. NUNCA use travessão '—' ou '–' (não existem na fonte); use '-' ou '...'.",
        "7. Mantenha quebras de linha {NL} proporcionais ao tamanho da caixa original (respeitando max_px aproximado; em Compêndio/Lore mantenha linhas curtas; nunca corte palavras no meio). NUNCA use quebra de linha real '\\n' nem TAB '\\t', use sempre {NL}.",
        "8. Retorne TODOS os IDs do lote no JSON final usando a ferramenta finish.",
    ]
    if retry_notes:
        lines.append("")
        lines.append("CORREÇÕES NECESSÁRIAS DESTA TENTATIVA:")
        lines.append(retry_notes)
    lines.append("")
    lines.append("ITENS PARA TRADUZIR (JSON):")
    lines.append(json.dumps(items_subset, ensure_ascii=False))
    return "\n".join(lines)


async def process_batch(m: dict) -> dict:
    bfname = m["file"]
    done_path = os.path.join(DONE_DIR, bfname)
    if os.path.exists(done_path):
        with open(done_path, "r", encoding="utf-8") as f:
            saved = json.load(f)
        return {"file": bfname, "ok": len(saved), "failed": 0, "skipped": True, "map": saved}

    bpath = os.path.join(BATCH_DIR, bfname)
    with open(bpath, "r", encoding="utf-8") as f:
        bdata = json.load(f)

    items = bdata["items"]
    id_to_orig = {it["id"]: it["orig"] for it in items}
    result_map = {}

    # Attempt 1
    try:
        resp = await agent(
            build_prompt(bdata, items),
            schema=SCHEMA,
            role=f"PT-BR {m['batch_id']:03d} {m['group']}",
            model="flash",
        )
        for entry in resp.get("translations", []):
            iid = entry.get("id")
            pt = sanitize_pt(entry.get("pt", ""))
            if iid in id_to_orig and validate_item(id_to_orig[iid], pt) is None:
                result_map[id_to_orig[iid]] = pt
    except Exception as e:
        log(f"[WARN] {bfname} attempt 1 error: {e}")

    # Check missing or invalid items and retry once!
    missing = [it for it in items if it["orig"] not in result_map]
    if missing:
        try:
            resp2 = await agent(
                build_prompt(
                    bdata,
                    missing,
                    retry_notes="Estes itens faltaram ou tiveram divergência de tags {COLOR}/{W}/{WAIT}/{SEP} ou caractere inválido. Verifique com extremo cuidado cada tag e caractere.",
                ),
                schema=SCHEMA,
                role=f"Retry {m['batch_id']:03d} {m['group']}",
                model="flash",
            )
            for entry in resp2.get("translations", []):
                iid = entry.get("id")
                pt = sanitize_pt(entry.get("pt", ""))
                if iid in id_to_orig and validate_item(id_to_orig[iid], pt) is None:
                    result_map[id_to_orig[iid]] = pt
        except Exception as e:
            log(f"[WARN] {bfname} retry error: {e}")

    still_missing = len(items) - len(result_map)
    if still_missing == 0:
        with open(done_path, "w", encoding="utf-8") as f:
            json.dump(result_map, f, ensure_ascii=False, indent=2)
    else:
        # Save partial progress in cache; leave done_path unwritten so we can finish stragglers cleanly
        pass

    return {"file": bfname, "ok": len(result_map), "failed": still_missing, "skipped": False, "map": result_map}


WAVE_SIZE = 16
total_ok = 0
total_fail = 0
failed_batches = []

for w_idx in range(0, len(manifest), WAVE_SIZE):
    wave = manifest[w_idx : w_idx + WAVE_SIZE]
    phase(f"Wave {w_idx // WAVE_SIZE + 1}/{(len(manifest) + WAVE_SIZE - 1) // WAVE_SIZE} (batches {w_idx}..{w_idx + len(wave) - 1})")
    results = await parallel(wave, process_batch)
    wave_ok = 0
    wave_fail = 0
    for r in results:
        cache.update(r["map"])
        wave_ok += r["ok"]
        wave_fail += r["failed"]
        if r["failed"] > 0:
            failed_batches.append((r["file"], r["failed"]))
    total_ok += wave_ok
    total_fail += wave_fail
    # Persist global cache after every wave!
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    log(f"Wave done: +{wave_ok} ok, {wave_fail} missing | Total cached: {len(cache)}")

log(f"ALL WAVES FINISHED: ok={total_ok}, missing={total_fail}, total_cached={len(cache)}")
if failed_batches:
    log(f"Batches with remaining missing items ({len(failed_batches)}): {failed_batches[:20]}")
print(json.dumps({"total_ok": total_ok, "total_fail": total_fail, "total_cached": len(cache), "failed_batches": failed_batches}))
