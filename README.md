# Shin Megami Tensei: Strange Journey (USA) — Tradução PT-BR

Projeto completo de tradução para Português do Brasil (PT-BR) de **Shin Megami Tensei: Strange Journey (USA)** para Nintendo DS.

- **Créditos**: `Traduções: TheNobre` (exibido na tela de título)
- **Versão atual**: `v4`
- **Cobertura**: `100,00%` dos textos traduzíveis extraídos (13.114 / 13.114 entradas em 82 arquivos de texto) + 42 texturas/assets de UI traduzidos + vídeo FMV de abertura (`Snd/001.mods`) traduzido com fonte serifada nítida e áudio original bit a bit + ajustes de kerning VWF no ARM9 (`Ç`, `Í`, `ç`) + correção do contêiner `FBIN` (resolve travamento ao entrar em Antlia/1F e preserva intactos os subarquivos de eventos multi-bloco).

> **Nota legal**: Este repositório **não** contém nenhuma ROM comercial. Apenas scripts, tabelas de tradução (TSV), documentação e assets criados para reconstrução do patch.

## Estrutura do Projeto

- `tsv/` — 13 tabelas TSV editáveis contendo todas as 16.726 entradas extraídas da ROM (história, batalhas, menus, itens, habilidades, negociação com demônios, compêndio, missões e staff roll).
- `tools/` — Scripts Python de extração, análise de fontes/VWF, tradução de texturas GFNT/CMP/GTSH, QA automático e reconstrução completa da ROM (`ndspy`, `Pillow`).
- `assets/` — Fontes renderizadas de verificação e texturas de interface originais, traduzidas e re-codificadas (`assets/textures/encoded/manifest.json`).
- `docs/GLOSSARIO_PTBR.md` — Glossário de termos, convenções e regras de tradução.
- `dist/LEIA-ME.txt` e `dist/RELATORIO.txt` — Instruções de aplicação do patch `.xdelta` e relatório detalhado de QA/cobertura.

## Como Recompilar a ROM e o Patch `.xdelta`

1. Coloque uma cópia limpa da ROM americana na raiz do repositório com o nome:
   ```
   Shin Megami Tensei - Strange Journey (USA).nds
   ```
   - **CRC32**: `B7481FF7`
   - **MD5**: `47CFC1EF624EA3A43F1AA0A49D551D1A`

2. Instale as dependências Python (`ndspy`, `Pillow`) e tenha o `xdelta3` disponível no `PATH`.

3. (Opcional) Se editou arquivos em `tsv/`, recompile a ROM diretamente:
   ```powershell
   python tools/build_rom.py
   ```
   Isso gera `build/SMT_Strange_Journey_PTBR.nds` e executa a verificação completa de integridade (ARM9, 16.726 mensagens e 42 assets de UI).

4. Gere o patch `.xdelta`:
   ```powershell
   xdelta3 -e -9 -f -s "Shin Megami Tensei - Strange Journey (USA).nds" "build/SMT_Strange_Journey_PTBR.nds" "dist/SMT_Strange_Journey_USA_PTBR_v4.xdelta"
   ```

## Detalhes da Tradução

Consulte [dist/RELATORIO.txt](dist/RELATORIO.txt) para o detalhamento completo por tabela TSV, lista dos 42 assets de interface traduzidos e explicação das entradas mantidas no original (nomes próprios pela Regra 4 e slots residuais/JP não utilizados).
