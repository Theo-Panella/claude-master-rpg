"""XP, níveis, pontos, gasto de pontos, talentos, técnicas e conquistas."""
from . import quirks, rules
from .state import GameError, data, suggest

MAX_LEVEL = 20
XP_CATS = ["combate", "resgate", "investigacao", "social", "treino", "heroismo", "submundo", "estudo"]


def xp_for_level(level):
    return 50 * level * (level - 1)


def add_xp(save, amount, cat="heroismo", reason="", who="player"):
    ent = save.get(who)
    if cat not in XP_CATS:
        raise GameError(f"Categoria de XP inválida '{cat}'. Use: {', '.join(XP_CATS)}")
    ent["xp"] = ent.get("xp", 0) + amount
    ent.setdefault("xp_cat", {})
    ent["xp_cat"][cat] = ent["xp_cat"].get(cat, 0) + amount
    old_tier = rules.tier_of(ent)
    ups = []
    while ent["nivel"] < MAX_LEVEL and ent["xp"] >= xp_for_level(ent["nivel"] + 1):
        ups += level_up(save, ent)
    lines = [f"✨ +{amount} XP ({cat}){' — ' + reason if reason else ''} → {ent['xp']}/{xp_for_level(ent['nivel'] + 1)}"] + ups
    if ent.get("id") == "player" and rules.tier_of(ent) != old_tier:
        lines.append(f"   🔺 SALTO DE TIER: agora seu poder é de nível '{rules.TIER_NAMES[rules.tier_of(ent)]}'. "
                     "Inimigos de tier inferior já não são ameaça igual.")
    if who == "player":
        lines += check_achievements(save)
    save.log_roll(f"xp {who} +{amount} {cat} ({reason})")
    return lines


def level_up(save, ent):
    ent["nivel"] += 1
    n = ent["nivel"]
    p = ent.setdefault("pontos", {})
    gains = {"pericia": 2, "quirk": 1}
    if n % 3 == 0:
        gains["atributo"] = 1
    if n % 2 == 0:
        gains["talento"] = 1
    if n in (2, 5, 8, 11, 14, 17, 20):
        gains["tecnica"] = 1
    for k, v in gains.items():
        p[k] = p.get(k, 0) + v
    before = ent["pv"]["max"]
    rules.refresh(ent)
    ent["pv"]["atual"] += ent["pv"]["max"] - before
    if ent.get("id") != "player":
        return [f"   📈 {ent.get('nome')} subiu para o nível {n}."]
    return [f"⬆️  NÍVEL {n}! Ganhos: " + ", ".join(f"+{v} {k}" for k, v in gains.items())
            + f" | PV máx {ent['pv']['max']} | use 'spend' para gastar pontos"]


SKILL_STEPS = [0, 2, 4, 6]


def spend(save, kind, target, extra=None):
    ent = save.player
    p = ent.setdefault("pontos", {})
    if p.get(kind, 0) < 1:
        raise GameError(f"Sem pontos de '{kind}'. Pontos: {p}")
    lines = []
    if kind == "atributo":
        a = rules.norm_attr(target)
        cap = 4 if ent["nivel"] < 10 else 6
        if ent["atributos"].get(a, 0) >= cap:
            raise GameError(f"{a} já está no limite ({cap}) para o seu nível.")
        ent["atributos"][a] = ent["atributos"].get(a, 0) + 1
        lines.append(f"💪 {rules.ATTRS[a]} → {ent['atributos'][a]:+d}")
    elif kind == "pericia":
        s = rules.norm_skill(target)
        cur = ent["pericias"].get(s, 0)
        if cur >= 6:
            raise GameError("Perícia já é Mestre (+6).")
        nxt = SKILL_STEPS[SKILL_STEPS.index(cur) + 1] if cur in SKILL_STEPS else cur + 2
        req = {2: 1, 4: 3, 6: 8}[nxt]
        if ent["nivel"] < req:
            raise GameError(f"{rules.SKILLS[s][0]} {nxt:+d} exige nível {req}.")
        ent["pericias"][s] = nxt
        lines.append(f"📘 {rules.SKILLS[s][0]} → {nxt:+d} ({['', 'Treinada', 'Expert', 'Mestre'][SKILL_STEPS.index(nxt)]})")
    elif kind == "quirk":
        if not quirks.has_quirk(ent):
            raise GameError("Sem quirk: converta com 'spend quirk FOR' não é permitido; use pontos de atributo/perícia.")
        effs = ent["quirk"]["efeitos"]
        found = [e for e in effs if e["tipo"] == target]
        cap = quirks.rank_cap(ent)
        if found:
            e = found[0]
            if e["rank"] >= cap:
                raise GameError(f"Rank de '{target}' no limite da maestria ({cap}). Treine o quirk (maestria).")
            e["rank"] += 1
            lines.append(f"🧬 Quirk: {target} → rank {e['rank']}")
        else:
            if target not in quirks.EFFECTS:
                raise GameError(f"Efeito inválido. Use: {', '.join(quirks.EFFECTS)}")
            if not extra:
                raise GameError("Novo efeito precisa de --desc justificando como o quirk evoluiu (mestre aprova pela coerência).")
            effs.append({"tipo": target, "rank": 1, "descricao": extra})
            lines.append(f"🧬 Quirk despertou novo efeito: {target} 1 — {extra}")
    elif kind == "talento":
        tal = {t["id"]: t for t in data("talents")}
        if target not in tal:
            raise GameError(f"Talento desconhecido '{target}'." + suggest(target, tal))
        if target in ent["talentos"]:
            raise GameError("Talento já adquirido.")
        req = tal[target].get("requisitos", {})
        if ent["nivel"] < req.get("nivel", 1):
            raise GameError(f"Exige nível {req['nivel']}.")
        for a, v in req.get("atributos", {}).items():
            if ent["atributos"].get(a, 0) < v:
                raise GameError(f"Exige {a} {v:+d}.")
        if req.get("quirk") and not quirks.has_quirk(ent):
            raise GameError("Exige quirk.")
        ent["talentos"].append(target)
        lines.append(f"🎖 Talento: {tal[target]['nome']} — {tal[target]['descricao']}")
    elif kind == "tecnica":
        if not isinstance(extra, dict):
            raise GameError("Técnica precisa de --nome, --efeito, --bonus, --desc.")
        bonus_max = 1 + ent["quirk"].get("maestria", 1) // 3
        if extra.get("bonus", 0) > bonus_max:
            raise GameError(f"Bônus máximo de técnica com sua maestria: {bonus_max}.")
        if rules.quirk_rank(ent, extra["efeito"]) == 0:
            raise GameError(f"Seu quirk não tem o efeito '{extra['efeito']}'.")
        if any(t["nome"].lower() == extra["nome"].lower() for t in ent["tecnicas"]):
            raise GameError("Já existe técnica com esse nome.")
        ent["tecnicas"].append(extra)
        cost = quirks.tech_cost(ent, extra)
        lines.append(f"🌀 Nova técnica: {extra['nome']} ({extra['efeito']} +{extra.get('bonus', 0)}"
                     f"{', área' if extra.get('area') else ''}) — custo {cost} estamina. {extra.get('descricao', '')}")
    else:
        raise GameError("Tipo inválido: atributo | pericia | quirk | talento | tecnica")
    p[kind] -= 1
    rules.refresh(ent)
    return lines


# ----------------------------------------------------------- conquistas
def _stat_value(save, key):
    p = save.player
    if key == "nivel":
        return p.get("nivel", 1)
    if key in ("fama", "infamia", "honra", "relevancia"):
        return p.get(key, 0)
    if key == "maestria":
        return (p.get("quirk") or {}).get("maestria", 0)
    return p.get("stats", {}).get(key, 0)


def check_achievements(save):
    p = save.player
    have = set(p.setdefault("conquistas", []))
    lines = []
    for a in data("achievements"):
        cond = a.get("cond")
        if not cond or a["id"] in have:
            continue
        v = _stat_value(save, cond["stat"])
        ok = v >= cond[">="] if ">=" in cond else v <= cond["<="]
        if ok:
            lines += grant(save, a["id"])
    return lines


def grant(save, aid):
    db = {a["id"]: a for a in data("achievements")}
    if aid not in db:
        raise GameError(f"Conquista desconhecida '{aid}'." + suggest(aid, db))
    p = save.player
    if aid in p.setdefault("conquistas", []):
        return []
    a = db[aid]
    p["conquistas"].append(aid)
    lines = [f"🏆 CONQUISTA: {a['nome']} — {a['descricao']}"]
    if a.get("titulo"):
        p.setdefault("titulos", []).append(a["titulo"])
        lines.append(f"   🎗 Título desbloqueado: «{a['titulo']}»")
    if a.get("bonus"):
        p.setdefault("bonus_extra", []).append({"chave": a["bonus"]["chave"], "valor": a["bonus"]["valor"], "fonte": a["nome"]})
        lines.append(f"   ➕ Bônus permanente: {a['bonus']['chave']} {a['bonus']['valor']:+d}")
        rules.refresh(p)
    if a.get("xp"):
        p["xp"] = p.get("xp", 0) + a["xp"]
        lines.append(f"   ✨ +{a['xp']} XP")
        while p["nivel"] < MAX_LEVEL and p["xp"] >= xp_for_level(p["nivel"] + 1):
            lines += level_up(save, p)
    return lines
