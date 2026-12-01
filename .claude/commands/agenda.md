---
description: Planejar a rotina semanal e rodar uma montagem de treino/vida (avanço de dias)
argument-hint: "[duração, ex.: 1w, 3d]"
---

1. Mostre a agenda atual (`python engine/mha.py agenda show`) e explique o balanço de fadiga.
2. Pergunte ao jogador o que mudar (atividades: escola, estudo, trabalho, treino, treino_fisico, patrulha, social, descanso, sono, livre). Aplique com `agenda set <dias> <bloco> <atividade>`. Avise sobre trocas: treinar demais = exaustão/lesão; faltar aula = notas e problemas; não trabalhar = dívidas.
3. Rode `time advance <duração> --agenda` (use "$ARGUMENTS" como duração se informado; senão `1w`).
4. Narre a montagem em 1–2 parágrafos (cenas rápidas, progresso, cansaço) e então **trate o que interrompeu o avanço** (encontro, canon, relógio, colapso) como uma cena jogável. Registre `journal add` ao final.
