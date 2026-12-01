---
description: Entrevista de criação de personagem (background mecânico + quirk com orçamento) e criação no motor
argument-hint: "[slot opcional, padrão main] [--hardcore]"
---

Conduza a criação de personagem do RPG PLUS ULTRA como mestre, em português, **uma etapa por mensagem** (não despeje tudo de uma vez). Argumentos: $ARGUMENTS

0. Se não existir mundo no slot (`python engine/mha.py status` falha), rode `python engine/mha.py new-game --slot <slot>` (acrescente `--hardcore` se pedido). Se já houver personagem, avise e ofereça outro slot.

1. **Conceito**: nome, idade (13–16), aparência, personalidade em 2–3 traços.

2. **Background** (mostre as opções de `data/backgrounds.json` com 1 linha cada, e peça um detalhe pessoal para cada escolha):
   - Origem · Laço · Ferida · Segredo · Ambição.
   - Explique que cada escolha tem **peso mecânico** (dinheiro, custos mensais, relógios, estresse diário, mistérios) e que o mundo vai cobrar.

3. **Quirk** — o jogador descreve o conceito livremente; você traduz para efeitos modulares:
   - Efeitos: dano, fortalecimento, defesa, mobilidade, sensorial, controle, cura, utilidade (rank 1–3 na criação).
   - Orçamento: **6 pontos** (rank = custo) + drawbacks devolvem até 4 (sobrecarga, estamina, condicao, limite_uso, gatilho, fisico). **Todo quirk precisa de pelo menos 1 drawback.**
   - Tipo: emissor | transformacao | mutante. Opção "sem quirk" (`{"sem_quirk": true}`): +3 pontos de atributo, +2 perícias e talento próprio.
   - Seja um mestre coerente: quirks absurdamente versáteis devem ser estreitados.

4. **Atributos** (FOR, AGI, VIG, INT, INS, PRE): soma exata **7** (10 sem quirk), cada um entre -1 e +3, no máximo um -1. Sugira uma distribuição coerente com o conceito.

5. **Perícias**: escolha 3 (5 sem quirk) entre: atletismo, acrobacia, furtividade, luta, pontaria, percepcao, investigacao, medicina, tecnologia, resgate, intimidacao, persuasao, enganacao, performance, conhecimento_quirks, lei_heroica, sobrevivencia, oficio. O background dá outras automaticamente.

6. **Código de honra**: 1 a 3 princípios curtos que o personagem não quer trair (são mecânicos: honrá-los devolve Plus Ultra, traí-los causa estresse).

7. Escreva o rascunho em `fichas/<nome>.json` neste formato e rode `python engine/mha.py char validate --from fichas/<nome>.json`; corrija até ficar válido; mostre um resumo ao jogador e peça confirmação; então `char create --from ...`:

```json
{
  "nome": "", "idade": 14, "aparencia": "", "personalidade": "",
  "atributos": {"FOR": 1, "AGI": 2, "VIG": 2, "INT": 1, "INS": 1, "PRE": 0},
  "pericias": ["luta", "acrobacia", "resgate"],
  "quirk": {"nome": "", "tipo": "emissor", "descricao": "",
            "efeitos": [{"tipo": "dano", "rank": 3, "descricao": ""}],
            "drawbacks": [{"tipo": "sobrecarga", "rank": 2, "descricao": ""}]},
  "background": {"origem": {"id": "", "detalhe": ""}, "laco": {"id": "", "detalhe": ""},
                 "ferida": {"id": "", "detalhe": ""}, "segredo": {"id": "", "detalhe": ""},
                 "ambicao": {"id": "", "detalhe": ""}},
  "codigo_honra": [""], "caminho": "aspirante", "escola": "escola_hinode", "resumo": "uma frase sobre quem é"
}
```

   (Escola: `escola_hinode` (padrão, com Mio e Shun) ou `aldera` (a escola de Midoriya e Bakugo).)

8. Depois de criar: resolva as **pendências** (`pendencia list`) criando os NPCs da família com `npc create` (nomes e detalhes vindos da entrevista) e `rel meet`; então inicie a **cena de abertura** descrita no CLAUDE.md, seção 11.
