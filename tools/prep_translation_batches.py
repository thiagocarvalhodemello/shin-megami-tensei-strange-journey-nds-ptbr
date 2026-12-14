"""
Prepare unique translatable strings into context-grouped JSON batches for parallel translation,
and pre-fill strings that must remain unchanged per Rule 4 (proper names of skills, demons, sectors,
keyboard keys, RAW non-ASCII blocks, pure punctuation/codes).
"""

import json
import os
import re
import glob
from collections import defaultdict

TSV_DIR = "tsv"
BATCH_DIR = "build/batches"
CACHE_PATH = "build/translation_cache.json"

PROPER_AREA_NAMES = {
    "Antlia", "Bootes", "Carina", "Delphinus", "Eridanus", "Fornax", "Grus", "Horologium",
    "Schwarzwelt", "Red Sprite", "Blue Jet", "Elve", "Gigantic", "Demonica",
}

TAG_STRIP_RE = re.compile(r"\{[A-Z]+(?::[0-9A-Fa-f]+)?\}")


def strip_tags(s: str) -> str:
    return TAG_STRIP_RE.sub("", s)


def has_alpha(s: str) -> bool:
    plain = strip_tags(s)
    return any("A" <= c <= "Z" or "a" <= c <= "z" for c in plain)


def is_floor_code(s: str) -> bool:
    return bool(re.fullmatch(r"B?\d+F", s.strip()))


def should_keep_original(file_path: str, mtbl_idx: int, orig: str) -> bool:
    if orig.startswith("{RAW:"):
        return True
    if not has_alpha(orig):
        return True
    # Skill proper names (Rule 4: manter nomes de golpes no original)
    if file_path == "Data/Skill/SkillStrData.mbb" and mtbl_idx == 0:
        return True
    # Demon proper names (Rule 4: manter nomes próprios de personagens/demônios no original)
    if file_path == "Data/Enemy/NKMBaseData.mbb" and mtbl_idx == 1:
        return True
    # Keyboard character grids (single keys)
    if file_path == "Data/Keyboard/Keyboard.mbb" and mtbl_idx in (1, 2, 3):
        return True
    # Floor codes (1F, B1F, B2F, etc.)
    if file_path == "Data/Dungeon/FloorNameData.mbb" and is_floor_code(orig):
        return True
    # Exact sector proper names
    if orig.strip() in PROPER_AREA_NAMES:
        return True
    return False


def get_group_context(tsv_name: str, file_path: str, mtbl_idx: int) -> tuple[str, str]:
    """Return (group_id, human_context_description) for translator prompt."""
    if tsv_name == "01_battle.tsv":
        return ("01_battle", "Interface de batalha, mensagens de combate e eventos de batalha. Manter placeholders de espaços antes de {SEP} intactos.")
    if tsv_name == "02_camp_system.tsv":
        return ("02_camp_system", "Menus de acampamento (Camp), status, ajuda, senhas de demônios e interface do traje Demonica.")
    if tsv_name == "02_camp_unite.tsv":
        return ("02_camp_unite", "Nomes de Fontes Demoníacas (Demon Sources: '<Demônio> Source' -> 'Fonte <Demônio>', mantendo o nome do demônio intacto e curto, <=15 chars).")
    if tsv_name == "03_menus_dungeon_save.tsv":
        return ("03_menus", "Menus da nave Red Sprite (Command Room, Sickbay, Lab, Deck), exploração de masmorras, salvar/carregar, configurações, recordes/medalhas e teclado.")
    if tsv_name == "04_items.tsv":
        if "ItemName" in file_path:
            return ("04_item_names", "Nomes de itens, armas, armaduras, acessórios, Sub-Apps e Formas. Traduzir nomes comuns para PT-BR natural (ex.: Medicine -> Remédio, Life Stone -> Pedra da Vida), mantendo nomes próprios/termos Demonica/Forma quando apropriado e mantendo nomes curtos para caber no menu.")
        return ("04_item_desc", "Descrições de itens, equipamentos, Sub-Apps e Formas no menu. Tradução clara e concisa em PT-BR, respeitando largura da caixa.")
    if tsv_name == "05_skills.tsv":
        return ("05_skills_desc", "Descrições de habilidades (mtbl 1) e mensagens de efeito em combate (mtbl 2). ATENÇÃO: preservar 100% dos tags {W:807E}, {W:807F}, {W:8080} e os espaços antes de {SEP}!")
    if tsv_name == "06_demon_talk.tsv":
        base = os.path.basename(file_path).replace(".mbb", "")
        tone_notes = {
            "TalkSystem": "Mensagens de sistema de negociação demoníaca (pedidos, respostas, recrutamento). Preservar espaços antes de {SEP}.",
            "TalkToneHeehaw": "Diálogos de negociação de demônios estilo Jack Frost (Hee-ho -> Hi-ho!, infantil, alegre, brincalhão).",
            "TalkToneBeast": "Diálogos de negociação de demônios feras/bestas (feroz, gutural, agressivo, instintivo).",
            "TalkToneBoy": "Diálogos de negociação de demônios garotos/jovens (informal, energético, moleque).",
            "TalkToneGal": "Diálogos de negociação de demônios garotas descoladas (gírias leves, moderna, confiante).",
            "TalkToneGentle": "Diálogos de negociação de demônios cavalheiros (educado, formal, cortês).",
            "TalkToneGirl": "Diálogos de negociação de demônios meninas (doce, brincalhona ou travessa).",
            "TalkToneIjin": "Diálogos de negociação de demônios estranhos/enigmáticos (místico, bizarro, arcaico).",
            "TalkToneInfo": "Diálogos de negociação de demônios informantes/sábios (analítico, observador).",
            "TalkToneLady": "Diálogos de negociação de demônios damas (elegante, sedutora ou aristocrática).",
            "TalkToneNakigoe": "Diálogos de negociação de demônios que rugem/grunhem (sons animalescos, poucas palavras).",
            "TalkToneOldman": "Diálogos de negociação de demônios velhos (sábio, ranzinza ou caipira/antiquado).",
        }
        return (f"06_{base}", tone_notes.get(base, f"Diálogos de negociação demoníaca ({base})."))
    if tsv_name == "07_demons_lore.tsv":
        if "NKMLoreData" in file_path:
            return ("07_demon_lore", "Textos do Compêndio Demoníaco (mitologia/história de cada demônio). ATENÇÃO: a caixa do Compêndio é ESTREITA (~105-115px por linha)! Manter linhas curtas com {NL} como no original.")
        return ("07_demon_growth", "Raças de demônios (mtbl 0), falas de subida de nível (EGrowLevelUp) e falas de invocação/fusão (EGrowUnite). Preservar personalidade distinta de cada demônio.")
    if tsv_name == "08_event_common_mission.tsv":
        return ("08_event_mission", "Mensagens comuns de eventos, tags de nomes de personagens (manter nomes próprios, traduzir títulos/cargos), títulos e descrições do Registro de Missões (Main/EX Missions).")
    if tsv_name == "09_story_ship_main.tsv":
        base = os.path.basename(file_path).replace(".bin", "")
        return (f"09_{base}", f"Diálogos principais da história na nave Red Sprite ({base}): Comandante Gore (firme/militar), Arthur (IA formal), Zelenin (científica/séria), Jimenez (informal/impulsivo), tripulação. Tradução fiel sem resumir.")
    if tsv_name == "10_story_dungeons.tsv":
        base = os.path.basename(file_path).replace(".bin", "")
        return (f"10_{base}", f"Diálogos e eventos dentro dos setores do Schwarzwelt ({base}). Manter nomes próprios de personagens, setores e demônios. Tradução natural e fiel sem resumir.")
    if tsv_name == "11_story_missions.tsv":
        return ("11_missions", "Diálogos de eventos de Missões Extras (EX Missions).")
    return ("13_misc", "Textos diversos do jogo.")


def main():
    os.makedirs(BATCH_DIR, exist_ok=True)
    cache = {}
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            cache = json.load(f)

    # Collect unique translatable strings grouped by context
    # Key for deduplication: (orig_str) — wait: for MaterialData or ItemName vs general text,
    # deduplicating by exact `orig` string is safe because identical English strings in SMT:SJ have identical meaning
    # (except maybe a tiny handful of short words, which are consistent across menus).
    # Keep track of keep-original strings too!
    keep_rows = 0
    trans_rows = 0
    grouped = defaultdict(list)  # group_id -> list of (orig, max_px_orig)
    seen_orig = set()
    group_ctx = {}

    for tsv_path in sorted(glob.glob(os.path.join(TSV_DIR, "*.tsv"))):
        tsv_name = os.path.basename(tsv_path)
        with open(tsv_path, "r", encoding="utf-8") as f:
            next(f)
            for line in f:
                parts = line.rstrip("\n").split("\t")
                file_path, fbin_idx, mtbl_idx, msg_idx, max_px, orig, trans = parts
                mtbl_i = int(mtbl_idx)
                if should_keep_original(file_path, mtbl_i, orig):
                    keep_rows += 1
                    continue
                trans_rows += 1
                if orig in seen_orig:
                    continue
                seen_orig.add(orig)
                # Fast deterministic rule for "<Demon> Source" in MaterialData.mbb
                if file_path == "Data/Camp/Unite/MaterialData.mbb" and orig.endswith(" Source"):
                    demon_part = orig[:-7]
                    cache[orig] = f"Fonte {demon_part}"
                    continue
                gid, ctx = get_group_context(tsv_name, file_path, mtbl_i)
                group_ctx[gid] = ctx
                if orig not in cache:
                    grouped[gid].append({"orig": orig, "max_px": int(max_px)})

    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)

    # Clean old batch files
    for old in glob.glob(os.path.join(BATCH_DIR, "*.json")):
        os.remove(old)

    # Create batches: smaller batch size for long story/lore strings, larger for short item/menu strings
    batch_idx = 0
    total_to_translate = 0
    manifest = []

    for gid in sorted(grouped.keys()):
        items = grouped[gid]
        total_to_translate += len(items)
        # Estimate average length to pick safe batch size (so agent output stays compact & 100% accurate!)
        avg_len = sum(len(x["orig"]) for x in items) / max(1, len(items))
        if avg_len > 150:
            bsize = 55
        elif avg_len > 75:
            bsize = 80
        else:
            bsize = 115
        for start in range(0, len(items), bsize):
            chunk = items[start : start + bsize]
            bfname = f"batch_{batch_idx:03d}_{gid}.json"
            bpath = os.path.join(BATCH_DIR, bfname)
            payload = {
                "batch_id": batch_idx,
                "group": gid,
                "context": group_ctx[gid],
                "items": [{"id": i, "orig": x["orig"], "max_px": x["max_px"]} for i, x in enumerate(chunk)],
            }
            with open(bpath, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            manifest.append({"batch_id": batch_idx, "file": bfname, "group": gid, "count": len(chunk)})
            batch_idx += 1

    with open(os.path.join(BATCH_DIR, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"Keep-original rows   : {keep_rows}")
    print(f"Translatable rows    : {trans_rows}")
    print(f"Already in cache     : {len(cache)}")
    print(f"Unique to translate  : {total_to_translate}")
    print(f"Total JSON batches   : {len(manifest)}")
    for m in manifest[:25]:
        print(f"  {m['file']:40s} ({m['count']} strings)")
    if len(manifest) > 25:
        print(f"  ... and {len(manifest) - 25} more batches")


if __name__ == "__main__":
    main()
