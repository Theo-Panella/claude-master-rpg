# PLUS ULTRA — Ninguém Vai Te Salvar

Um RPG solo no universo de *My Hero Academia* em que o **Claude Code é o mestre**. Você escreve o que seu personagem faz e o Claude interpreta, rola os dados num motor em Python, atualiza as fichas e narra um mundo que **não gira em torno de você**.

A campanha começa **um ano antes do Exame de Admissão da U.A.** Você é só mais um adolescente em Musutafu. Treine, trabalhe, estude e faça escolhas. O exame não é garantido, o canon acontece ao seu redor e as consequências ficam.

## Como jogar

1. Abra o Claude Code nesta pasta.
2. Digite **`/novo-personagem`**. O mestre faz uma entrevista: conceito, background (origem, laço, ferida, segredo, ambição), quirk, atributos e código de honra.
3. Jogue escrevendo normalmente: *"Saio de casa mais cedo e passo na konbini antes da aula."*
4. Para voltar em outra sessão: **`/jogar`**. O recap entra sozinho.

### Comandos

| Comando | O que faz |
|---|---|
| `/novo-personagem` | cria o personagem |
| `/jogar` | retoma a campanha ("Anteriormente em…") |
| `/ficha [npc]` | mostra a sua ficha (ou o que você sabe de um NPC) |
| `/agenda [1w]` | planeja a rotina semanal e avança o tempo em montagem |
| `/noticias` | jornal, ranking de heróis e rumores |
| `/mapa` | onde você está, quem está por perto, para onde dá para ir |
| `/diario` | relê a história até aqui |

Para perguntas fora do jogo, use parênteses: `(OOC quanto custa a inscrição da U.A.?)`.

## O que existe no sistema

- **Testes d20**: d20 + atributo + perícia contra uma CD, com vantagem/desvantagem, críticos, falha por pouco com custo e complicações. A diferença de **tier** (Civil → Estudante → Pro → Elite → Calamidade) mantém a escala do canon: você não vence o All Might.
- **Quirk modular** com orçamento e drawbacks obrigatórios. A **sobrecarga** cobra o corpo, a **maestria** sobe com treino, você nomeia suas **técnicas** e pode passar do limite com **Plus Ultra**.
- **Combate tático**: iniciativa, condições, controle, fuga, resgate de civis e XP por tier.
- **Progressão**: XP por categoria, níveis 1–20, pontos de atributo, perícia, quirk, talento e técnica, conquistas e títulos.
- **Honra** ligada ao seu código pessoal, **fama, infâmia e relevância** (o mundo só repara em você quando você importa), **reputação** com 9 facções e **relações** com NPCs que lembram do que você fez e só sabem o que viram.
- **Mundo vivo**: relógio e calendário, clima, rotinas de NPCs, rivais que evoluem fora de cena, notícias e rumores diários, encontros aleatórios, oportunidades com prazo, relógios de consequência do seu background e dinheiro mensal.
- **Vida cotidiana**: fadiga, estresse, notas, emprego e dívidas. Fazer tudo ao mesmo tempo não dá.
- **Timeline canônica** do Ano Zero e do Ano 1 com **divergências** (efeito borboleta) e o **Exame da U.A.** com pontos de resgate secretos.

## Estrutura

```
CLAUDE.md            livro do mestre (regras de narração e guardrails)
.claude/             comandos /..., permissões e hooks (recap e HUD automáticos)
engine/              motor em Python (só biblioteca padrão)
data/                conteúdo: NPCs, locais, facções, timeline, backgrounds, tabelas
saves/<slot>/        estado da partida (o mestre não pode editar à mão)
fichas/              rascunhos de criação de personagem
tests/               testes do motor: python -m unittest discover -s tests
```

O slot `saves/teste` é de testes de desenvolvimento e pode ser apagado. Para mais de uma campanha, use `python engine/mha.py new-game --slot outra` e `load <slot>`. Com `--hardcore`, a morte é permanente.
