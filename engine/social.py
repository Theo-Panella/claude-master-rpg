"""Honra, fama, infâmia, relevância, reputação de facções e relações com NPCs."""
from . import progression
from .state import GameError, data, npc_templates, suggest

HONOR_LABELS = [(-100, "Desonrado"), (-59, "Questionável"), (-19, "Comum"), (20, "Íntegro"), (60, "Exemplar")]
RELEVANCE_LABELS = [(0, "Anônimo"), (30, "Notado no bairro"), (120, "Conhecido na cidade"), (400, "Conhecido na região"),
                    (1000, "Nome nacional"), (3000, "Ícone")]
REP_LABELS = [(-100, "Hostil"), (-59, "Desconfiado"), (-19, "Neutro"), (20, "Respeitado"), (60, "Aliado de confiança")]
AFF_LABELS = [(-100, "Ódio"), (-59, "Hostil"), (-24, "Antipatia"), (-4, "Indiferente"), (5, "Simpatia"), (25, "Amizade"),
              (60, "Laço forte")]


def label(value, table):
    out = table[0][1]
    for th, name in table:
        if value >= th:
            out = name
    return out


def relevance_tier(save):
    """0..5 — usado pelo mundo para decidir se alguém repara no jogador."""
    v = save.player.get("relevancia", 0)
    return sum(1 for th, _ in RELEVANCE_LABELS[1:] if v >= th)


def honor_add(save, delta, reason, coerente=False):
    p = save.player
    p["honra"] = max(-100, min(100, p.get("honra", 0) + delta))
    lines = [f"⚖ Honra {delta:+d} ({reason}) → {p['honra']} [{label(p['honra'], HONOR_LABELS)}]"]
    pu = p["plus_ultra"]
    if delta >= 5 and coerente and pu["atual"] < pu["max"]:
        pu["atual"] += 1
        lines.append(f"   🔥 Agir conforme seu código reacende a chama: +1 Plus Ultra ({pu['atual']}/{pu['max']})")
    if delta <= -10 and coerente:
        p.setdefault("vida", {})["estresse"] = min(100, p.get("vida", {}).get("estresse", 0) + 10)
        lines.append("   💔 Você traiu o próprio código: +10 estresse. Narre o peso disso.")
    save.log_roll(f"honra {delta:+d} ({reason})")
    lines += progression.check_achievements(save)
    return lines


def fame_add(save, delta, reason, kind="fama"):
    p = save.player
    p[kind] = max(0, p.get(kind, 0) + delta)
    old = relevance_tier(save)
    p["relevancia"] = p.get("relevancia", 0) + abs(delta) * (1.5 if kind == "infamia" else 1)
    lines = [f"{'🌟' if kind == 'fama' else '🕶'} {kind.capitalize()} {delta:+d} ({reason}) → {p[kind]}"]
    new = relevance_tier(save)
    if new > old:
        lines.append(f"   📡 RELEVÂNCIA SOBE: agora você é '{label(p['relevancia'], RELEVANCE_LABELS)}'. "
                     "O mundo começa a reparar em você — para o bem e para o mal.")
    save.log_roll(f"{kind} {delta:+d} ({reason})")
    lines += progression.check_achievements(save)
    return lines


def relevance_add(save, delta, reason):
    p = save.player
    old = relevance_tier(save)
    p["relevancia"] = max(0, p.get("relevancia", 0) + delta)
    lines = [f"📡 Relevância {delta:+d} ({reason}) → {label(p['relevancia'], RELEVANCE_LABELS)} ({p['relevancia']:.0f})"]
    if relevance_tier(save) != old:
        lines.append("   O patamar de atenção do mundo mudou.")
    return lines


def factions():
    return {f["id"]: f for f in data("factions")}


def rep_add(save, fid, delta, reason):
    fs = factions()
    if fid not in fs:
        raise GameError(f"Facção desconhecida '{fid}'." + suggest(fid, fs))
    rep = save.player.setdefault("reputacao", {})
    rep[fid] = max(-100, min(100, rep.get(fid, 0) + delta))
    lines = [f"🏛 {fs[fid]['nome']} {delta:+d} ({reason}) → {rep[fid]} [{label(rep[fid], REP_LABELS)}]"]
    for rival in fs[fid].get("rivais", []):
        if abs(delta) >= 5 and rival in fs:
            d2 = -delta // 3
            if d2:
                rep[rival] = max(-100, min(100, rep.get(rival, 0) + d2))
                lines.append(f"   ↳ efeito colateral: {fs[rival]['nome']} {d2:+d} → {rep[rival]}")
    save.log_roll(f"rep {fid} {delta:+d} ({reason})")
    return lines


def rep_show(save):
    rep = save.player.get("reputacao", {})
    lines = ["🏛 Reputação por facção:"]
    for fid, f in factions().items():
        v = rep.get(fid, f.get("inicial", 0))
        known = save.player.get("relevancia", 0) >= f.get("relevancia_minima", 0)
        lines.append(f"   {f['nome']:<34} {v:>4}  {label(v, REP_LABELS) if known else 'Não sabem que você existe'}")
    return lines


# ---------------------------------------------------------------- relações
def rel(save, npc_id):
    if npc_id not in save.relations:
        tpl = npc_templates().get(npc_id) or save.npcs.get(npc_id)
        if not tpl:
            raise GameError(f"NPC desconhecido '{npc_id}'." + suggest(npc_id, list(npc_templates()) + list(save.npcs)))
        save.relations[npc_id] = {"afinidade": tpl.get("afinidade_inicial", 0), "estado": tpl.get("relacao_inicial", "desconhecido"),
                                  "conhece": tpl.get("conhece_jogador", False), "memorias": [], "sabe": []}
    return save.relations[npc_id]


def rel_add(save, npc_id, delta, memory=None):
    r = rel(save, npc_id)
    name = save.get(npc_id).get("nome")
    r["afinidade"] = max(-100, min(100, r["afinidade"] + delta))
    if memory:
        if not r["conhece"]:
            memory = f"(sobre um estranho, sem saber quem é) {memory}"
        r["memorias"].append({"data": save.world.get("data"), "txt": memory, "delta": delta})
    save.log_roll(f"rel {npc_id} {delta:+d} ({memory})")
    return [f"💬 {name}: afinidade {delta:+d} → {r['afinidade']} [{label(r['afinidade'], AFF_LABELS)}]"
            + (f" | lembra: “{memory}”" if memory else "")]


def rel_know(save, npc_id, fact):
    r = rel(save, npc_id)
    r["sabe"].append({"data": save.world.get("data"), "txt": fact})
    return [f"🧠 {save.get(npc_id).get('nome')} agora sabe: {fact}"]


def rel_meet(save, npc_id, how=None):
    r = rel(save, npc_id)
    first = not r["conhece"]
    r["conhece"] = True
    if r["estado"] == "desconhecido":
        r["estado"] = "conhecido"
    if not first:
        return [f"🤝 {save.get(npc_id).get('nome')} já conhece você."]
    if how:
        r["memorias"].append({"data": save.world.get("data"), "txt": f"Primeiro encontro: {how}", "delta": 0})
    st = save.player.setdefault("stats", {})
    st["npcs_conhecidos"] = st.get("npcs_conhecidos", 0) + 1
    return [f"🤝 {save.get(npc_id).get('nome')} agora conhece você{' — ' + how if how else ''}."] + progression.check_achievements(save)


def rel_state(save, npc_id, state):
    r = rel(save, npc_id)
    r["estado"] = state
    return [f"🔗 Relação com {save.get(npc_id).get('nome')}: {state}"]


def rel_show(save, npc_id):
    r = rel(save, npc_id)
    ent = save.get(npc_id)
    lines = [f"👤 {ent.get('nome')} — {r['estado']} | afinidade {r['afinidade']} [{label(r['afinidade'], AFF_LABELS)}]"
             f" | {'conhece você' if r['conhece'] else 'NÃO sabe quem você é'}"]
    for m in r["memorias"][-8:]:
        lines.append(f"   💭 [{m['data'][:10]}] {m['txt']} ({m['delta']:+d})")
    for s in r["sabe"][-8:]:
        lines.append(f"   🧠 sabe: {s['txt']}")
    return lines


def rel_list(save):
    lines = ["🤝 Relações:"]
    for nid, r in sorted(save.relations.items(), key=lambda kv: -abs(kv[1]["afinidade"])):
        try:
            name = save.get(nid, materialize=False).get("nome")
        except GameError:
            name = nid
        lines.append(f"   {name:<28} {r['estado']:<14} {r['afinidade']:>4} [{label(r['afinidade'], AFF_LABELS)}]"
                     f"{'' if r['conhece'] else ' (não te conhece)'}")
    return lines
