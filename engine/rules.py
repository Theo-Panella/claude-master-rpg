"""Regras núcleo: atributos, perícias, derivados, condições, testes e testes resistidos."""
from . import dice
from .state import GameError, data, suggest

ATTRS = {"FOR": "Força", "AGI": "Agilidade", "VIG": "Vigor", "INT": "Intelecto", "INS": "Instinto", "PRE": "Presença"}
ATTR_ALIASES = {
    "forca": "FOR", "força": "FOR", "str": "FOR", "agilidade": "AGI", "dex": "AGI", "vigor": "VIG", "con": "VIG",
    "intelecto": "INT", "inteligencia": "INT", "instinto": "INS", "percepcao_attr": "INS", "wis": "INS",
    "presenca": "PRE", "presença": "PRE", "cha": "PRE", "carisma": "PRE", "vontade": "PRE",
}
PHYSICAL = ("FOR", "AGI", "VIG")
MENTAL = ("INT", "INS", "PRE")

SKILLS = {
    "atletismo": ("Atletismo", "FOR"), "acrobacia": ("Acrobacia", "AGI"), "furtividade": ("Furtividade", "AGI"),
    "luta": ("Luta", "FOR"), "pontaria": ("Pontaria", "INS"), "percepcao": ("Percepção", "INS"),
    "investigacao": ("Investigação", "INT"), "medicina": ("Medicina", "INT"), "tecnologia": ("Tecnologia", "INT"),
    "resgate": ("Resgate", "VIG"), "intimidacao": ("Intimidação", "PRE"), "persuasao": ("Persuasão", "PRE"),
    "enganacao": ("Enganação", "PRE"), "performance": ("Mídia/Performance", "PRE"),
    "conhecimento_quirks": ("Conhecimento de Quirks", "INT"), "lei_heroica": ("Lei Heroica", "INT"),
    "sobrevivencia": ("Sobrevivência", "INS"), "oficio": ("Ofício (Suporte)", "INT"),
}
SKILL_ALIASES = {
    "percepção": "percepcao", "investigação": "investigacao", "intimidação": "intimidacao", "persuasão": "persuasao",
    "enganação": "enganacao", "sobrevivência": "sobrevivencia", "ofício": "oficio", "midia": "performance",
    "quirks": "conhecimento_quirks", "lei": "lei_heroica", "briga": "luta", "mira": "pontaria", "stealth": "furtividade",
}

TIERS = ["civil", "estudante", "pro", "elite", "calamidade"]
TIER_NAMES = {"civil": "Civil", "estudante": "Estudante", "pro": "Profissional", "elite": "Elite (Top 10)",
              "calamidade": "Calamidade"}
TIER_PV = {"civil": 0, "estudante": 10, "pro": 40, "elite": 120, "calamidade": 300}
DMG_MULT = {-4: 0.15, -3: 0.25, -2: 0.5, -1: 0.75, 0: 1.0, 1: 1.5, 2: 2.0, 3: 3.0, 4: 4.0}

DC_LABELS = [(5, "trivial"), (10, "fácil"), (15, "médio"), (20, "difícil"), (25, "heroico"), (30, "Plus Ultra")]


def norm_attr(a):
    if a is None:
        return None
    up = a.upper()
    if up in ATTRS:
        return up
    low = a.lower()
    if low in ATTR_ALIASES:
        return ATTR_ALIASES[low]
    raise GameError(f"Atributo inválido '{a}'. Use: {', '.join(ATTRS)}")


def norm_skill(s):
    if s is None:
        return None
    low = s.lower()
    low = SKILL_ALIASES.get(low, low)
    if low not in SKILLS:
        raise GameError(f"Perícia inválida '{s}'." + suggest(low, SKILLS))
    return low


def dc_label(dc):
    lab = DC_LABELS[0][1]
    for v, n in DC_LABELS:
        if dc >= v:
            lab = n
    return lab


# ------------------------------------------------------------------ tier
def tier_for_level(nivel):
    if nivel <= 3:
        return "civil"
    if nivel <= 8:
        return "estudante"
    if nivel <= 13:
        return "pro"
    if nivel <= 18:
        return "elite"
    return "calamidade"


def tier_of(ent):
    if ent.get("id") == "player" or ent.get("_player"):
        return tier_for_level(ent.get("nivel", 1))
    return ent.get("tier", tier_for_level(ent.get("nivel", 1)))


def tier_diff(a, b):
    return TIERS.index(tier_of(a)) - TIERS.index(tier_of(b))


def dmg_mult(delta):
    return DMG_MULT[max(-4, min(4, delta))]


# ------------------------------------------------------------- bonuses
def bonus(ent, key):
    """Soma bônus de talentos, itens equipados e títulos para uma chave ('defesa', 'pericia:luta'...)."""
    total = 0
    talents = {t["id"]: t for t in data("talents")}
    for tid in ent.get("talentos", []):
        total += talents.get(tid, {}).get("bonus", {}).get(key, 0)
    items = {i["id"]: i for i in data("items")}
    for inv in ent.get("inventario", []):
        if inv.get("equipado"):
            total += items.get(inv["id"], {}).get("bonus", {}).get(key, 0)
    for b in ent.get("bonus_extra", []):  # conquistas / sequelas / bençãos narrativas
        if b.get("chave") == key:
            total += b.get("valor", 0)
    return total


def quirk_rank(ent, tipo):
    q = ent.get("quirk") or {}
    ranks = [e.get("rank", 0) for e in q.get("efeitos", []) if e.get("tipo") == tipo]
    return max(ranks) if ranks else 0


def attr(ent, a):
    return ent.get("atributos", {}).get(a, 0)


# ------------------------------------------------------------- derived
def derived(ent):
    a = lambda k: attr(ent, k)  # noqa: E731
    nivel = ent.get("nivel", 1)
    tier = tier_of(ent)
    maestria = (ent.get("quirk") or {}).get("maestria", 1)
    pv = ent.get("pv_max_base") or (10 + 3 * a("VIG") + (nivel - 1) * (4 + max(a("VIG"), 0)) + TIER_PV[tier])
    return {
        "pv_max": pv + bonus(ent, "pv_max"),
        "estamina_max": ent.get("estamina_max_base") or (10 + 2 * a("VIG") + max(a("AGI"), 0) + 2 * (nivel - 1)) + bonus(ent, "estamina_max"),
        "sobrecarga_limite": 4 + max(a("VIG"), 0) + maestria + bonus(ent, "sobrecarga_limite"),
        "defesa": ent.get("defesa_base", 10 + a("AGI")) + quirk_rank(ent, "defesa") + bonus(ent, "defesa"),
        "iniciativa": a("AGI") + quirk_rank(ent, "mobilidade") + bonus(ent, "iniciativa"),
        "rd": quirk_rank(ent, "defesa") + bonus(ent, "rd") + ent.get("rd_base", 0),
        "pu_max": min(5, 1 + max(a("PRE"), 0) // 2 + nivel // 5 + bonus(ent, "pu_max")),
        "tier": tier,
    }


def refresh(ent, full=False):
    """Recalcula máximos e corrige valores atuais. full=True enche tudo."""
    d = derived(ent)
    for key, mx in (("pv", d["pv_max"]), ("estamina", d["estamina_max"])):
        cur = ent.get(key)
        if not isinstance(cur, dict):
            cur = {"atual": mx, "max": mx}
        if full:
            cur["atual"] = mx
        cur["max"] = mx
        cur["atual"] = min(cur["atual"], mx)
        ent[key] = cur
    sob = ent.get("sobrecarga") if isinstance(ent.get("sobrecarga"), dict) else {"atual": 0}
    sob["limite"] = d["sobrecarga_limite"]
    if full:
        sob["atual"] = 0
    ent["sobrecarga"] = sob
    pu = ent.get("plus_ultra") if isinstance(ent.get("plus_ultra"), dict) else {"atual": d["pu_max"]}
    pu["max"] = d["pu_max"]
    if full:
        pu["atual"] = d["pu_max"]
    pu["atual"] = min(pu["atual"], pu["max"])
    ent["plus_ultra"] = pu
    ent.setdefault("condicoes", [])
    ent.setdefault("status", "ativo")
    ent.setdefault("pericias", {})
    ent.setdefault("talentos", [])
    ent.setdefault("tecnicas", [])
    ent.setdefault("inventario", [])
    ent.setdefault("nivel", 1)
    ent.setdefault("xp", 0)
    return ent


# ---------------------------------------------------------- conditions
def conditions_db():
    return {c["id"]: c for c in data("conditions")}


def cond_ids(ent):
    return [c["id"] for c in ent.get("condicoes", [])]


def add_condition(ent, cid, dur=None, unidade="rodadas"):
    db = conditions_db()
    if cid not in db:
        raise GameError(f"Condição desconhecida '{cid}'." + suggest(cid, db))
    for c in ent.setdefault("condicoes", []):
        if c["id"] == cid:
            if dur is not None and (c.get("dur") is None or dur > c["dur"]):
                c["dur"], c["unidade"] = dur, unidade
            return f"{db[cid]['nome']} (renovada)"
    ent["condicoes"].append({"id": cid, "dur": dur, "unidade": unidade})
    return db[cid]["nome"]


def remove_condition(ent, cid):
    before = len(ent.get("condicoes", []))
    ent["condicoes"] = [c for c in ent.get("condicoes", []) if c["id"] != cid]
    return len(ent["condicoes"]) < before


def auto_states(ent):
    """Condições implícitas vindas de fadiga, estresse e sobrecarga."""
    out = []
    vida = ent.get("vida") or {}
    if vida.get("fadiga", 0) >= 80:
        out.append("exausto")
    if vida.get("estresse", 0) >= 80:
        out.append("abalado")
    sob = ent.get("sobrecarga", {})
    if sob.get("atual", 0) > sob.get("limite", 99):
        out.append("sobrecarregado")
    return out


def modifiers_for(ent, a):
    """(penalidade, desvantagem?, vantagem?, [motivos]) para um atributo."""
    db = conditions_db()
    pen, dis, adv, why = 0, False, False, []
    ids = cond_ids(ent) + [x for x in auto_states(ent) if x not in cond_ids(ent)]
    for cid in ids:
        eff = db.get(cid, {}).get("efeito", {})
        hit = lambda key: eff.get(key) == "todos" or (isinstance(eff.get(key), list) and a in eff[key])  # noqa: E731
        if hit("dis"):
            dis = True
            why.append(db[cid]["nome"])
        if hit("adv"):
            adv = True
            why.append(db[cid]["nome"])
        if eff.get("pen") and hit("pen_attrs"):
            pen += eff["pen"]
            why.append(f"{db[cid]['nome']} {eff['pen']}")
    return pen, dis, adv, why


def defense(ent, combat=None):
    d = derived(ent)["defesa"]
    db = conditions_db()
    for cid in cond_ids(ent) + auto_states(ent):
        d += db.get(cid, {}).get("efeito", {}).get("defesa", 0)
    if combat and ent.get("id") in combat.get("defendendo", []):
        d += 2
    return d


# ---------------------------------------------------------------- checks
def degree(nat, total, dc):
    margin = total - dc
    if nat == 1:
        return "desastre", margin
    if nat == 20 or margin >= 10:
        return "critico", margin
    if margin >= 0:
        return "sucesso", margin
    if margin >= -2:
        return "por_pouco", margin
    return "falha", margin


DEGREE_TXT = {
    "critico": "💥 SUCESSO CRÍTICO", "sucesso": "✅ SUCESSO", "por_pouco": "⚠️ FALHA POR POUCO (mestre pode oferecer sucesso com custo)",
    "falha": "❌ FALHA", "desastre": "💀 FALHA CRÍTICA",
}


def complication():
    c = dice.pick(data("tables/complicacoes"))
    return c["texto"] if c else "Algo dá muito errado."


def skill_mod(ent, skill, a, efeito=None):
    mod = attr(ent, a)
    parts = [f"{a}{attr(ent, a):+d}"]
    if skill:
        sv = ent.get("pericias", {}).get(skill, 0) + bonus(ent, f"pericia:{skill}")
        if sv:
            mod += sv
            parts.append(f"{SKILLS[skill][0]}{sv:+d}")
    if efeito:
        r = quirk_rank(ent, efeito)
        if r == 0:
            raise GameError(f"{ent.get('nome')} não tem efeito de quirk '{efeito}'.")
        qb = r * 2 if efeito in ("sensorial", "utilidade") else r
        mod += qb
        parts.append(f"quirk:{efeito}{qb:+d}")
    return mod, parts


def check(save, who, skill=None, a=None, dc=15, adv=False, dis=False, bonus_=0, label=None, vs=None, efeito=None):
    ent = save.get(who)
    skill = norm_skill(skill)
    a = norm_attr(a) or (SKILLS[skill][1] if skill else None)
    if not a:
        raise GameError("Informe --attr ou --skill.")
    mod, parts = skill_mod(ent, skill, a, efeito)
    if bonus_:
        mod += bonus_
        parts.append(f"bônus{bonus_:+d}")
    pen, cdis, cadv, why = modifiers_for(ent, a)
    mod += pen
    dis = dis or cdis
    adv = adv or cadv
    if vs:
        other = save.get(vs)
        td = tier_diff(ent, other)
        if td >= 2:
            adv = True
            why.append(f"tier superior a {other.get('nome')}")
        elif td <= -2:
            dis = True
            why.append(f"tier inferior a {other.get('nome')}")
    nat, rolls, mode = dice.d20(adv, dis)
    total = nat + mod
    deg, margin = degree(nat, total, dc)
    name = label or (SKILLS[skill][0] if skill else ATTRS[a])
    rolls_txt = "|".join(map(str, rolls))
    line = (f"🎲 {ent.get('nome')} — {name} ({a}): d20[{rolls_txt}{'→' + str(nat) if len(rolls) > 1 else ''}]"
            f"{' (' + mode + ')' if mode else ''} {mod:+d} = {total} vs CD {dc} ({dc_label(dc)}) → {DEGREE_TXT[deg]} ({margin:+d})")
    out = [line, f"   mods: {', '.join(parts)}" + (f" | efeitos: {', '.join(why)}" if why else "")]
    if deg == "desastre":
        out.append(f"   ☠ Complicação sugerida: {complication()}")
    save.log_roll(f"check {who} {name} d20{rolls} {mod:+d}={total} vs {dc} -> {deg}")
    return out, {"total": total, "nat": nat, "grau": deg, "margem": margin, "sucesso": deg in ("sucesso", "critico")}


def contest(save, a_spec, b_spec, adv_a=False, dis_a=False, adv_b=False, dis_b=False):
    """a_spec/b_spec: 'id:ATTR[:pericia]'."""
    res = []
    parsed = []
    for spec in (a_spec, b_spec):
        bits = spec.split(":")
        if len(bits) < 2:
            raise GameError(f"Formato inválido '{spec}'. Use id:ATTR[:pericia], ex.: player:FOR:atletismo")
        ent = save.get(bits[0])
        a = norm_attr(bits[1]) if bits[1].upper() in ATTRS or bits[1].lower() in ATTR_ALIASES else None
        skill = norm_skill(bits[2]) if len(bits) > 2 else (None if a else norm_skill(bits[1]))
        a = a or SKILLS[skill][1]
        parsed.append((bits[0], ent, a, skill))
    td = tier_diff(parsed[0][1], parsed[1][1])
    flags = [[adv_a or td >= 2, dis_a or td <= -2], [adv_b or td <= -2, dis_b or td >= 2]]
    for i, (eid, ent, a, skill) in enumerate(parsed):
        mod, parts = skill_mod(ent, skill, a)
        pen, cdis, cadv, why = modifiers_for(ent, a)
        mod += pen
        nat, rolls, mode = dice.d20(flags[i][0] or cadv, flags[i][1] or cdis)
        total = nat + mod
        res.append({"id": eid, "nome": ent.get("nome"), "total": total, "mod": mod, "nat": nat, "rolls": rolls, "mode": mode,
                    "label": f"{SKILLS[skill][0] if skill else ATTRS[a]} ({a})", "why": why})
    a, b = res
    if a["total"] != b["total"]:
        winner = a if a["total"] > b["total"] else b
    else:
        winner = a if a["mod"] > b["mod"] else b  # empate: maior modificador; persistindo, o defensor (b)
    out = []
    for r in res:
        out.append(f"🎲 {r['nome']} — {r['label']}: d20[{'|'.join(map(str, r['rolls']))}]{' (' + r['mode'] + ')' if r['mode'] else ''}"
                   f" {r['mod']:+d} = {r['total']}" + (f"  [{', '.join(r['why'])}]" if r["why"] else ""))
    if abs(td) >= 2:
        out.append(f"   ⚖ diferença de tier ({tier_of(parsed[0][1])} vs {tier_of(parsed[1][1])}) aplicada")
    out.append(f"   → 🏆 {winner['nome']} vence (diferença {abs(a['total'] - b['total'])})")
    save.log_roll(f"contest {a['id']}={a['total']} vs {b['id']}={b['total']} -> {winner['id']}")
    return out, {"vencedor": winner["id"], "a": a["total"], "b": b["total"]}


def bar(cur, mx, width=10):
    mx = max(mx, 1)
    filled = max(0, min(width, round(width * cur / mx)))
    return "█" * filled + "░" * (width - filled)
