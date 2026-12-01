"""Quirks: efeitos modulares, orçamento de criação, custo de uso, sobrecarga, Plus Ultra e técnicas."""
from . import dice, rules
from .state import GameError

EFFECTS = {
    "dano": "Ataque do quirk (explosões, raios, golpes ampliados). Define os dados de dano.",
    "fortalecimento": "Reforço corporal (força, endurecimento ofensivo). Dano corpo a corpo com o quirk.",
    "defesa": "Proteção passiva: +rank na Defesa e redução de dano (RD).",
    "mobilidade": "Deslocamento (voo, velocidade, teleporte curto). +rank em iniciativa/Acrobacia/Atletismo de movimento.",
    "sensorial": "Sentidos ampliados. +2×rank em Percepção/Investigação ligadas ao sentido.",
    "controle": "Impor condições (contido, atordoado, cego...). Alvo resiste vs CD 10+2×rank+maestria.",
    "cura": "Recuperar PV de si ou de outros (rank d6 por uso).",
    "utilidade": "Efeito criativo não-combativo (criar objetos, mudar forma, etc). +2×rank em testes onde se aplica.",
}
DANO_DICE = {0: "1d4", 1: "1d6", 2: "1d8", 3: "2d6", 4: "2d8", 5: "3d8", 6: "4d8", 7: "5d10", 8: "6d10",
             9: "8d10", 10: "10d10", 11: "12d10", 12: "15d10"}
DRAWBACKS = {
    "sobrecarga": "Cada uso gera sobrecarga = rank do drawback (ossos, calor, dor...).",
    "estamina": "Cada uso custa +rank de estamina extra.",
    "condicao": "Após o uso, teste VIG CD 10+2×rank ou sofre uma condição (definida em 'condicao').",
    "limite_uso": "Usos por cena limitados a (5 - rank).",
    "gatilho": "Exige gatilho/recurso (água, açúcar, contato, luz...). Sem ele, o quirk não funciona.",
    "fisico": "Traço físico permanente / estigma social: desvantagem social com estranhos em grau = rank.",
}
CREATION_BUDGET = 6
CREATION_MAX_RANK = 3
MAX_DRAWBACK_REFUND = 4


def has_quirk(ent):
    q = ent.get("quirk")
    return bool(q) and not q.get("sem_quirk")


def rank_cap(ent):
    q = ent.get("quirk") or {}
    return q.get("maestria", 1) + 2


def validate_creation(q):
    """Valida quirk na criação de personagem. Retorna (erros, resumo)."""
    if q.get("sem_quirk"):
        return [], "Sem quirk (+3 pontos de atributo, +2 perícias, talento 'Determinação dos Sem-Quirk')."
    errs = []
    for k in ("nome", "tipo", "descricao", "efeitos"):
        if not q.get(k):
            errs.append(f"quirk.{k} é obrigatório")
    if q.get("tipo") not in (None, "emissor", "transformacao", "mutante"):
        errs.append("quirk.tipo deve ser emissor | transformacao | mutante")
    cost = 0
    for e in q.get("efeitos", []):
        if e.get("tipo") not in EFFECTS:
            errs.append(f"efeito inválido '{e.get('tipo')}'. Use: {', '.join(EFFECTS)}")
        r = int(e.get("rank", 0))
        if not 1 <= r <= CREATION_MAX_RANK:
            errs.append(f"efeito {e.get('tipo')}: rank {r} fora de 1..{CREATION_MAX_RANK} na criação")
        cost += r
    refund = 0
    for d in q.get("drawbacks", []):
        if d.get("tipo") not in DRAWBACKS:
            errs.append(f"drawback inválido '{d.get('tipo')}'. Use: {', '.join(DRAWBACKS)}")
        if d.get("tipo") == "condicao" and not d.get("condicao"):
            errs.append("drawback 'condicao' precisa do campo 'condicao' (ex.: dolorido)")
        refund += int(d.get("rank", 0))
    refund = min(refund, MAX_DRAWBACK_REFUND)
    budget = CREATION_BUDGET + refund
    if cost > budget:
        errs.append(f"orçamento estourado: efeitos custam {cost}, disponível {budget} (6 + drawbacks {refund})")
    if not q.get("drawbacks"):
        errs.append("todo quirk precisa de pelo menos 1 drawback (o mundo de MHA cobra um preço)")
    return errs, f"Quirk custa {cost}/{budget} pontos (drawbacks devolveram {refund})."


def find_tech(ent, name):
    for t in ent.get("tecnicas", []):
        if t["nome"].lower() == name.lower() or t.get("id") == name.lower():
            return t
    names = [t["nome"] for t in ent.get("tecnicas", [])]
    raise GameError(f"{ent.get('nome')} não conhece a técnica '{name}'. Conhecidas: {', '.join(names) or 'nenhuma'}")


def tech_cost(ent, tech):
    base = rules.quirk_rank(ent, tech["efeito"])
    return base + 2 * tech.get("bonus", 0) + (2 if tech.get("area") else 0)


def use(save, who, efeito, push=0, pu=False, tech=None):
    """Paga os custos de usar o quirk. Retorna (linhas, rank_efetivo, efeito)."""
    ent = save.get(who)
    if not has_quirk(ent):
        raise GameError(f"{ent.get('nome')} não tem quirk.")
    if "anulado" in rules.cond_ids(ent):
        raise GameError(f"O quirk de {ent.get('nome')} está ANULADO (condição 'anulado').")
    lines = []
    t = None
    if tech:
        t = find_tech(ent, tech)
        efeito = t["efeito"]
    base = rules.quirk_rank(ent, efeito)
    if base == 0:
        raise GameError(f"O quirk de {ent.get('nome')} não tem o efeito '{efeito}'. Efeitos: "
                        + ", ".join(f"{e['tipo']} {e['rank']}" for e in ent['quirk'].get('efeitos', [])))
    rank = base + (t.get("bonus", 0) if t else 0)
    cost = tech_cost(ent, t) if t else base
    sob_gain = 0
    for d in ent["quirk"].get("drawbacks", []):
        scope = d.get("efeitos")
        if scope and efeito not in scope:
            continue
        if d["tipo"] == "estamina":
            cost += d["rank"]
        elif d["tipo"] == "sobrecarga":
            sob_gain += d["rank"] + (t.get("bonus", 0) if t else 0)
    if push:
        if push > 3:
            raise GameError("Push máximo é 3 níveis além do limite.")
        rank += push
        if pu:
            if ent["plus_ultra"]["atual"] < 1:
                raise GameError("Sem Pontos Plus Ultra.")
            ent["plus_ultra"]["atual"] -= 1
            sob_gain += push
            lines.append(f"🔥 PLUS ULTRA! {ent.get('nome')} gasta 1 PU e força o quirk +{push} além do limite.")
        else:
            sob_gain += 2 * push
            lines.append(f"🔥 {ent.get('nome')} força o quirk +{push} além do limite (sem PU: arriscado).")
            out, r = rules.check(save, who, a="VIG", dc=10 + 3 * push, label="Aguentar o próprio quirk")
            lines += out
            if not r["sucesso"]:
                dmg = dice.roll(f"{push}d6")
                lines += apply_damage(save, who, dmg["total"], f"recuo do próprio quirk {dmg['texto']}", ignore_rd=True)
                lines.append(f"   🩸 {rules.add_condition(ent, 'ferido', 3, 'dias')} — o corpo cobra o preço.")
    est = ent["estamina"]
    if est["atual"] >= cost:
        est["atual"] -= cost
        lines.append(f"   ⚡ custo: -{cost} estamina ({est['atual']}/{est['max']})")
    else:
        falta = cost - est["atual"]
        est["atual"] = 0
        sob_gain += falta
        lines.append(f"   ⚡ estamina esgotada! faltaram {falta} → convertidos em sobrecarga")
    if sob_gain:
        lines += add_overload(save, who, sob_gain)
    for d in ent["quirk"].get("drawbacks", []):
        if d["tipo"] == "condicao" and (not d.get("efeitos") or efeito in d["efeitos"]):
            out, r = rules.check(save, who, a="VIG", dc=10 + 2 * d["rank"], label=f"Resistir ao drawback ({d['condicao']})")
            lines += out
            if not r["sucesso"]:
                lines.append(f"   ↳ sofre: {rules.add_condition(ent, d['condicao'], 2, 'rodadas')}")
    return lines, rank, efeito, t


def add_overload(save, who, n):
    ent = save.get(who)
    sob = ent["sobrecarga"]
    sob["atual"] += n
    lines = [f"   🌡 sobrecarga +{n} → {sob['atual']}/{sob['limite']}"]
    if sob["atual"] > sob["limite"]:
        lines.append("   ⚠ SOBRECARREGADO: desvantagem em tudo e -2 Defesa até reduzir a sobrecarga.")
    if sob["atual"] >= 2 * sob["limite"]:
        lines.append("   ☠ COLAPSO DO QUIRK: o corpo não aguenta.")
        ent["status"] = "inconsciente" if ent.get("id") == "player" else "nocauteado"
        ent.setdefault("ferimentos", []).append({"desc": f"Colapso por sobrecarga do quirk", "grave": True,
                                                 "data": save.world.get("data")})
        save.log_roll(f"overload collapse {who}")
    return lines


def apply_damage(save, who, amount, source="", ignore_rd=False):
    ent = save.get(who)
    rd = 0 if ignore_rd else rules.derived(ent)["rd"]
    dmg = max(1, amount - rd) if amount > 0 else 0
    pv = ent["pv"]
    pv["atual"] -= dmg
    lines = [f"   💢 {ent.get('nome')} sofre {dmg} de dano{' (RD ' + str(rd) + ')' if rd else ''}"
             f"{' — ' + source if source else ''} → PV {max(pv['atual'], 0)}/{pv['max']} {rules.bar(max(pv['atual'], 0), pv['max'])}"]
    if pv["atual"] <= 0 and ent.get("status") in ("ativo", None):
        is_player = ent.get("id") == "player"
        if pv["atual"] <= -pv["max"]:
            if is_player and save.world.get("hardcore"):
                ent["status"] = "morto"
                lines.append("   ⚰ MORTE. (modo hardcore)")
            else:
                ent["status"] = "inconsciente" if is_player else "nocauteado"
                ent.setdefault("ferimentos", []).append({"desc": f"Ferimento grave ({source or 'dano massivo'})", "grave": True,
                                                         "data": save.world.get("data")})
                lines.append("   🩸 FERIMENTO GRAVE (sequela permanente — registre em 'ferimentos'). Fora de combate.")
        else:
            ent["status"] = "inconsciente" if is_player else "nocauteado"
            lines.append(f"   😵 {ent.get('nome')} está {'INCONSCIENTE' if is_player else 'NOCAUTEADO'}.")
    save.log_roll(f"damage {who} -{dmg} ({source})")
    return lines


def heal(save, who, amount, source=""):
    ent = save.get(who)
    pv = ent["pv"]
    before = pv["atual"]
    pv["atual"] = min(pv["max"], pv["atual"] + amount)
    lines = [f"   💚 {ent.get('nome')} recupera {pv['atual'] - before} PV{' — ' + source if source else ''} → {pv['atual']}/{pv['max']}"]
    if pv["atual"] > 0 and ent.get("status") in ("inconsciente", "nocauteado"):
        ent["status"] = "ativo"
        lines.append(f"   ↳ {ent.get('nome')} recobra a consciência.")
    return lines


def describe(ent):
    q = ent.get("quirk") or {}
    if not q or q.get("sem_quirk"):
        return "Sem quirk."
    effs = ", ".join(f"{e['tipo']} {e['rank']}" + (f" ({e['descricao']})" if e.get("descricao") else "") for e in q.get("efeitos", []))
    dbs = ", ".join(f"{d['tipo']} {d['rank']}" + (f" ({d['descricao']})" if d.get("descricao") else "") for d in q.get("drawbacks", []))
    prog = q.get("progresso_maestria", 0)
    return (f"{q.get('nome')} [{q.get('tipo')}] — maestria {q.get('maestria', 1)} (progresso {prog:.0f}/{maestria_threshold(q.get('maestria', 1))}h)\n"
            f"   {q.get('descricao', '')}\n   Efeitos: {effs}\n   Drawbacks: {dbs or '—'}"
            + (f"\n   Registrado: {'sim' if q.get('registrado', True) else 'NÃO (ilegal se descoberto)'}"))


def maestria_threshold(m):
    return 15 * m * m


def train(save, who, hours):
    """Progresso de maestria por horas de treino. Retorna linhas."""
    ent = save.get(who)
    if not has_quirk(ent):
        return []
    q = ent["quirk"]
    q.setdefault("maestria", 1)
    q["progresso_maestria"] = q.get("progresso_maestria", 0) + hours
    lines = []
    cap = 2 + ent.get("nivel", 1) // 2
    while q["progresso_maestria"] >= maestria_threshold(q["maestria"]):
        if q["maestria"] >= min(10, cap):
            q["progresso_maestria"] = maestria_threshold(q["maestria"])
            if not q.get("_travada"):
                q["_travada"] = True
                lines.append(f"   ⛔ Maestria travada em {q['maestria']} — suba de nível para destravar (limite 2 + nível/2).")
            break
        q.pop("_travada", None)
        q["progresso_maestria"] -= maestria_threshold(q["maestria"])
        q["maestria"] += 1
        rules.refresh(ent)
        lines.append(f"   🌟 MAESTRIA DO QUIRK → {q['maestria']}! (limite de rank agora {q['maestria'] + 2}; sobrecarga suporta mais)")
    return lines
