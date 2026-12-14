# Glossário e Guia de Estilo PT-BR — Shin Megami Tensei: Strange Journey (USA)

## Regras Gerais (Prompt_Traducao_PTBR.txt)
1. **Português do Brasil natural e fluente**, fiel ao sentido original e à personalidade de cada personagem. Nunca resumir frases.
2. **Acentuação completa** (`á à â ã é ê í ó ô õ ú ç Á À Â Ã É Ê Í Ó Ô Õ Ú Ç`) suportada nativamente pelas fontes `Font11x13_00` e `Font9x9_00` com VWF proporcional.
3. **Capitalização natural** (não deixar tudo em CAIXA ALTA, exceto siglas como HP, MP, EXP, UN, B1F, 1F, etc. ou rótulos de UI que exijam).
4. **Nomes próprios mantidos no original**:
   - **Personagens**: Gore, Jimenez, Zelenin, Arthur, Jack, Ryan, Louisa Ferre, Irving, Zoe, Anthony, Chen, Kato, Tyler, Dent, Mastema, Bugaboo, Mem Aleph, Morax, Mithras, Horkos, Asura, Ouroboros, Tiamat, Maya, Alex, etc. (Títulos traduzidos: `Commander Gore` → `Comandante Gore`, `Captain Jack` → `Capitão Jack`).
   - **Naves e Lugares/Setores**: Schwarzwelt, Red Sprite, Blue Jet, Elve, Gigantic, Antlia, Bootes, Carina, Delphinus, Eridanus, Fornax, Grus, Horologium, Antártida (Antarctica → Antártida / Polo Sul).
   - **Golpes / Habilidades**: TODOS os nomes de habilidades/golpes mantidos exatamente como no original (`Agi`, `Agilao`, `Bufu`, `Zio`, `Garu`, `Dia`, `Media`, `Megidolaon`, `Fire Breath`, `Luster Candy`, `Debilitate`, `Jihad`, etc.).
   - **Demônios**: Nomes próprios de demônios mantidos como no original (`Pixie`, `Jack Frost`, `Pyro Jack`, `Slime`, `Knocker`, `Oni`, `Angel`, `Metatron`, `Alice`, `Beelzebub`, `Shiva`, `Vishnu`, etc.).
   - **Equipamentos/Conceitos-chave**: Demonica (traje Demonica), Forma, Macca, Sub-App, Compêndio (Compendium), Schwarzwelt, UN (ONU).
5. **Preservação rigorosa de códigos de controle**:
   - Manter 100% intactos: `{WAIT}`, `{PAGE}`, `{COLOR:XXXX}`, `{SPK:XXXX}`, `{W:XXXX}`, `{SEP}`, `{EMPTY}`, `{B:XX}`, `{RAW:...}`, e espaços de buffer logo antes de `{SEP}` (onde o jogo injeta nomes/números em tempo de execução!).
   - **NUNCA** usar travessão `—` ou `–` (não existem na fonte); usar `-`, `...` ou vírgula.
   - `{NL}` controla quebra de linha: manter linhas dentro da largura máxima da caixa (diálogos: até ~216px na `Font11x13_00`; menus/descrições: respeitar `max_px_orig` e nunca cortar palavras no meio).

## Personalidade dos Personagens
- **Comandante Gore**: Firme, solene, liderança militar respeitosa, trata a tripulação com seriedade e senso de dever.
- **Arthur (IA)**: Formal, analítico, preciso, educado, vocabulário técnico/científico ("Afirmativo", "Detectando anomalia", "Recomendo cautela").
- **Zelenin**: Científica, séria, focada, respeitosa, inicialmente racional e cautelosa; gradualmente mais fervorosa sob influência da Ordem (Law).
- **Jimenez**: Informal, impulsivo, pragmático, sarcástico, usa gírias leves naturais do Brasil ("Cara", "Beleza", "Fala sério", "Que droga"); leal a Bugaboo.
- **Demônios (Negociação `TalkTone*`)**:
  - `Heehaw` (Jack Frost / Frosts): "Hi-ho!" / brincalhão e infantil.
  - `Beast`: Feroz, gutural, territorial.
  - `Boy` / `Girl`: Jovens, impulsivos/brincalhões.
  - `Gal`: Descolada, moderna, informal.
  - `Gentle`: Educado, cavalheiro, formal.
  - `Lady`: Elegante, sedutora ou aristocrática.
  - `Oldman`: Sábio, ranzinza ou antiquado.
  - `Ijin` / `Info`: Enigmático, estranho, místico.
  - `Nakigoe`: Sons animalescos / grunhidos.

## Terminologia Consistente de Sistema & Combate
- **Attack / Gun / Skill / Item / Guard / Talk / Summon / Return / Escape / Analyze / Auto**: Atacar / Arma / Habilidade / Item / Defender / Conversar / Invocar / Recuar / Fugir / Analisar / Auto
- **Weak / Resist / Null / Drain / Reflect**: Fraco / Resiste / Anula / Absorve / Reflete
- **Physical / Gun / Fire / Ice / Elec / Wind / Expel / Death / Almighty**: Físico / Tiro / Fogo / Gelo / Eletricidade / Vento / Luz / Trevas / Supremo (ou Expulsão/Morte conforme contexto)
- **Poison / Paralyze / Stone / Sleep / Charm / Mute / Fear / Strain / Bomb / Sick**: Veneno / Paralisia / Pedra / Sono / Encanto / Mudez / Medo / Fadiga / Bomba / Doença
- **Demon Co-op**: Ataque Co-op / Co-op
- **Alignment (Law / Neutral / Chaos)**: Alinhamento (Ordem / Neutro / Caos)
- **Fusion / Special Fusion / Password Fusion**: Fusão / Fusão Especial / Fusão por Senha
- **Demon Source**: Fonte Demoníaca (Demon Source)
- **Ex Mission**: Missão Extra (EX)
- **Main Mission**: Missão Principal
- **Save / Load / Config / Compendium**: Salvar / Carregar / Configurações / Compêndio
- **HP / MP / EXP / LV / ST / MA / VI / AG / LU**: HP / MP / EXP / NV / FO / MA / VI / AG / SO (ou manter ST/MA/VI/AG/LU se a textura usar siglas inglesas — verificar coerência com texturas!)
