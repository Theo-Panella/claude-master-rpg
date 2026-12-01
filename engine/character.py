"""Criação de personagem (com background mecânico), ficha e HUD."""
from . import calendar_ as cal
from . import life, quirks, rules, social
from .state import GameError, data, suggest

ATTR_BUDGET = 7
ATTR_BUDGET_QUIRKLESS = 10
BASE_SKILLS = 3
CATEGORIES = ("origem", "laco", "ferida", "segredo", "ambicao")
CAT_NAMES = {"origem": "Origem", "laco": "Laço", "ferida": "Ferida", "segredo": "Segredo", "ambicao": "Ambição"}


def _bg_entry(cat, spec):
    db = {b["id"]: b for b in data("backgrounds")[cat]}
    bid = spec["id"] if isinstance(spec, dict) else spec
    if bid not in db:
        raise GameError(f"{CAT_NAMES[cat]} desconhecida '{bid}'." + suggest(bid, db) + f" Opções: {', '.join(db)}")
    return db[bid], (spec.get("detalhe", "") if isinstance(spec, dict) else "")


def validate(ficha):
    errs = []
    for k in ("nome", "idade", "aparencia", "personalidade", "atributos", "pericias", "quirk", "background", "codigo_honra"):
        if k not in ficha:
            errs.append(f"campo obrigatório ausente: {k}")
    if errs:
        return errs, []
    quirkless = bool(ficha["quirk"].get("sem_quirk"))
    attrs = ficha["atributos"]
    budget = ATTR_BUDGET_QUIRKLESS if quirkless else ATTR_BUDGET
    try:
        attrs = {rules.norm_attr(k): int(v) for k, v in attrs.items()}
    except GameError as e:
        errs.append(str(e))
        attrs = {}
    for a in rules.ATTRS:
        attrs.setdefault(a, 0)
    if any(v < -1 or v > 3 for v in attrs.values()):
        errs.append("atributos devem ficar entre -1 e +3 na criação")
    if sum(1 for v in attrs.values() if v < 0) > 1:
        errs.append("no máximo um atributo em -1")
    if sum(attrs.values()) != budget:
        errs.append(f"soma dos atributos deve ser {budget} (está {sum(attrs.values())})")
    n_sk = BASE_SKILLS + (2 if quirkless else 0)
    if len(ficha["pericias"]) > n_sk:
        errs.append(f"escolha no máximo {n_sk} perícias (o background dá outras)")
    for s in ficha["pericias"]:
        try:
            rules.norm_skill(s)
        except GameError as e:
            errs.append(str(e))
    qerrs, qsum = quirks.validate_creation(ficha["quirk"])
    errs += qerrs
    for cat in CATEGORIES:
        if cat not in ficha["background"]:
            errs.append(f"background.{cat} ausente")
        else:
            try:
                _bg_entry(cat, ficha["background"][cat])
            except GameError as e:
                errs.append(str(e))
    if not 1 <= len(ficha.get("codigo_honra", [])) <= 3:
        errs.append("codigo_honra: 1 a 3 princípios")
    if not 13 <= int(ficha.get("idade", 14)) <= 16:
        errs.append("idade no Ano Zero deve ser 13–16 (o exame é daqui a 1 ano)")
    return errs, [qsum]


def create(save, ficha):
    if save.has_player():
        raise GameError("Já existe personagem neste slot. Crie outro slot com new-game --slot <nome>.")
    errs, notes = validate(ficha)
    if errs:
        raise GameError("Ficha inválida:\n   - " + "\n   - ".join(errs))
    quirkless = bool(ficha["quirk"].get("sem_quirk"))
    attrs = {a: 0 for a in rules.ATTRS}
    attrs.update({rules.norm_attr(k): int(v) for k, v in ficha["atributos"].items()})
    p = {
        "id": "player", "_player": True, "nome": ficha["nome"], "idade": int(ficha["idade"]),
        "aparencia": ficha["aparencia"], "personalidade": ficha["personalidade"],
        "nivel": 1, "xp": 0, "xp_cat": {}, "atributos": attrs, "pericias": {},
        "quirk": None if quirkless else dict(ficha["quirk"], maestria=1, progresso_maestria=0),
        "tecnicas": [], "talentos": [], "titulos": [], "conquistas": [], "inventario": [], "condicoes": [],
        "ferimentos": [], "honra": 0, "fama": 0, "infamia": 0, "relevancia": 0, "reputacao": {},
        "codigo_honra": ficha["codigo_honra"], "caminho": ficha.get("caminho", "aspirante"),
        "escola": ficha.get("escola", data("campanha")["escola_padrao"]), "ienes": 0, "stats": {},
        "pontos": {}, "background": {}, "vida": {"fadiga": 10, "estresse": 15, "notas": 50, "acordado": 0},
        "status": "ativo", "notas_mestre": ficha.get("notas", ""),
    }
    if quirkless:
        p["quirk"] = {"sem_quirk": True}
        p["talentos"].append("determinacao_sem_quirk")
    for s in ficha["pericias"]:
        p["pericias"][rules.norm_skill(s)] = 2
    lines = [f"🆕 Personagem: {p['nome']}, {p['idade']} anos."]
    w = save.world
    fin = life.finance(save)
    for cat in CATEGORIES:
        b, detalhe = _bg_entry(cat, ficha["background"][cat])
        p["background"][cat] = {"id": b["id"], "nome": b["nome"], "detalhe": detalhe}
        ef = b.get("efeitos", {})
        for s in ef.get("pericias", []):
            if p["pericias"].get(s, 0) >= 2:
                p.setdefault("pontos", {})["pericia"] = p["pontos"].get("pericia", 0) + 1
            p["pericias"][s] = 2
        p["ienes"] += ef.get("ienes", 0)
        fin["renda_mensal"] += ef.get("renda_mensal", 0)
        fin["custos_mensais"] += ef.get("custos_mensais", 0)
        p["honra"] += ef.get("honra", 0)
        p["vida"]["estresse"] += ef.get("estresse", 0)
        p["estresse_diario"] = p.get("estresse_diario", 0) + ef.get("estresse_diario", 0)
        p["vida"]["notas"] += ef.get("notas", 0)
        p["relevancia"] += ef.get("relevancia", 0)
        for fid, v in ef.get("reputacao", {}).items():
            p["reputacao"][fid] = p["reputacao"].get(fid, 0) + v
        if ef.get("talento") and ef["talento"] not in p["talentos"]:
            p["talentos"].append(ef["talento"])
        for f in ef.get("flags", []):
            w.setdefault("flags", {})[f] = True
        if ef.get("quirk_nao_registrado") and not quirkless:
            p["quirk"]["registrado"] = False
        for c in ef.get("relogios", []):
            life.clock_add(save, c["id"], c["nome"], c.get("segmentos", 6), c.get("avanca"), c.get("prazo"),
                           c.get("ao_completar", ""), c.get("visivel", False))
        for q in ef.get("missoes", []):
            life.quest_add(save, q["id"], q["titulo"], q.get("tipo", "pessoal"), q.get("prazo"), q.get("objetivos", []),
                           q.get("xp", 0), 0, q.get("falha", ""), f"background:{b['id']}")
        if b.get("misterio"):
            w.setdefault("misterios", []).append({"origem": b["id"], "txt": b["misterio"], "revelado": False})
        lines.append(f"   {CAT_NAMES[cat]}: {b['nome']}{' — ' + detalhe if detalhe else ''}")
        if b.get("npcs_sugeridos"):
            w.setdefault("pendencias_mestre", []).append(
                f"Criar NPCs do background '{b['nome']}': {', '.join(b['npcs_sugeridos'])} (npc create ...)")
    p["vida"]["estresse"] = max(0, min(100, p["vida"]["estresse"]))
    save.player = p
    rules.refresh(p, full=True)
    for o in data("campanha").get("oportunidades_iniciais", []):
        if not any(x["id"] == o["id"] for x in w.get("oportunidades", [])):
            life.opp_add(save, o["id"], o["titulo"], o.get("prazo"), o.get("descricao", ""), o.get("visivel", False),
                         o.get("define"), o.get("custo", 0), o.get("custo_mensal", 0), o.get("abre"))
    lines += notes
    lines.append(f"   PV {p['pv']['max']} · Estamina {p['estamina']['max']} · Sobrecarga {p['sobrecarga']['limite']} · "
                 f"Defesa {rules.derived(p)['defesa']} · PU {p['plus_ultra']['max']} · {p['ienes']}¥")
    if w.get("pendencias_mestre"):
        lines.append("   📌 Pendências do mestre: " + " | ".join(w["pendencias_mestre"]))
    return lines


# ---------------------------------------------------------------- views
def hud(save, who="player"):
    p = save.get(who)
    d = rules.derived(p)
    conds = rules.cond_ids(p) + [x for x in rules.auto_states(p) if x not in rules.cond_ids(p)]
    return (f"❤ {p['pv']['atual']}/{p['pv']['max']} · ⚡ {p['estamina']['atual']}/{p['estamina']['max']} · "
            f"🌡 {p['sobrecarga']['atual']:.0f}/{p['sobrecarga']['limite']} · 🔥PU {p['plus_ultra']['atual']}/{p['plus_ultra']['max']} · "
            f"Nv {p['nivel']} ({p['xp']}xp) · {rules.TIER_NAMES[d['tier']]}"
            + (f" · ⚠ {', '.join(conds)}" if conds else "") + (f" · {p['status'].upper()}" if p.get("status") != "ativo" else ""))


def sheet(save, who="player", gm=False):
    from . import progression
    p = save.get(who)
    d = rules.derived(p)
    L = [f"══════ {p.get('nome')}{' «' + p['alias'] + '»' if p.get('alias') else ''} ══════"]
    if p.get("idade"):
        L.append(f"Idade {p['idade']} · Nível {p.get('nivel', 1)} · Tier {rules.TIER_NAMES[d['tier']]} · "
                 f"XP {p.get('xp', 0)}/{progression.xp_for_level(p.get('nivel', 1) + 1)}")
    L.append(hud(save, who))
    L.append("Atributos: " + "  ".join(f"{a} {p['atributos'].get(a, 0):+d}" for a in rules.ATTRS))
    L.append(f"Defesa {rules.defense(p)} · Iniciativa {d['iniciativa']:+d} · RD {d['rd']}")
    sk = sorted(p.get("pericias", {}).items(), key=lambda kv: -kv[1])
    L.append("Perícias: " + (", ".join(f"{rules.SKILLS[s][0]} {v:+d}" for s, v in sk if s in rules.SKILLS) or "nenhuma"))
    L.append("Quirk: " + quirks.describe(p))
    if p.get("tecnicas"):
        L.append("Técnicas: " + "; ".join(f"{t['nome']} ({t['efeito']}+{t.get('bonus', 0)}, custo {quirks.tech_cost(p, t)})"
                                          for t in p["tecnicas"]))
    if p.get("talentos"):
        tal = {t["id"]: t for t in data("talents")}
        L.append("Talentos: " + ", ".join(tal.get(t, {}).get("nome", t) for t in p["talentos"]))
    if who == "player" or p.get("_player"):
        v = p.get("vida", {})
        L.append(f"Vida: fadiga {v.get('fadiga', 0):.0f} · estresse {v.get('estresse', 0):.0f} · notas {v.get('notas', 0):.0f} · "
                 f"{p.get('ienes', 0)}¥ · caminho: {p.get('caminho')}")
        L.append(f"Honra {p.get('honra', 0)} [{social.label(p.get('honra', 0), social.HONOR_LABELS)}] · Fama {p.get('fama', 0)} · "
                 f"Infâmia {p.get('infamia', 0)} · Relevância: {social.label(p.get('relevancia', 0), social.RELEVANCE_LABELS)}"
                 + (f" ({p.get('relevancia', 0):.0f})" if gm else ""))
        L.append("Código de honra: " + " | ".join(p.get("codigo_honra", [])))
        bg = p.get("background", {})
        L.append("Background: " + " · ".join(f"{CAT_NAMES[c]}: {bg[c]['nome']}" for c in CATEGORIES if c in bg))
        if p.get("titulos"):
            L.append("Títulos: " + ", ".join(p["titulos"]))
        if p.get("pontos") and any(p["pontos"].values()):
            L.append("Pontos a gastar: " + ", ".join(f"{k} {v}" for k, v in p["pontos"].items() if v))
        if p.get("inventario"):
            items = {i["id"]: i for i in data("items")}
            L.append("Inventário: " + ", ".join(f"{items.get(i['id'], {}).get('nome', i['id'])}×{i.get('qtd', 1)}"
                                                 f"{' (eq)' if i.get('equipado') else ''}" for i in p["inventario"]))
    if p.get("ferimentos"):
        L.append("Ferimentos/sequelas: " + "; ".join(f["desc"] for f in p["ferimentos"]))
    if gm and who != "player":
        for k in ("personalidade", "objetivos", "segredos", "fala", "notas"):
            if p.get(k):
                L.append(f"🔒 {k}: {p[k]}")
    return L


def status(save):
    w = save.world
    from .state import locations
    loc = locations().get(w.get("local"), {}).get("nome", w.get("local"))
    L = [f"🕒 {cal.fmt(cal.now(save))}", f"📍 {loc} · 🌦 {w.get('clima', '?')}"]
    if save.has_player():
        p = save.player
        v = p.get("vida", {})
        L.append(f"👤 {p['nome']} — {hud(save)}")
        L.append(f"   fadiga {v.get('fadiga', 0):.0f} · estresse {v.get('estresse', 0):.0f} · notas {v.get('notas', 0):.0f} · "
                 f"{p.get('ienes', 0)}¥ · honra {p.get('honra', 0)} · relevância "
                 f"{social.label(p.get('relevancia', 0), social.RELEVANCE_LABELS)}")
    if save.combat.get("ativo"):
        L.append("⚔️ COMBATE ATIVO — use 'combat status'")
    return L
