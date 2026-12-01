"""Combate tático: iniciativa, turnos, ataques, controle, ações, fim de combate."""
import copy
import re

from . import dice, quirks, rules
from .state import GameError, npc_templates, suggest


def _active(save):
    if not save.combat.get("ativo"):
        raise GameError("Nenhum combate ativo. Use: combat start --enemies ...")
    return save.combat


def _spawn(save, spec, side):
    """'capanga*3' ou 'bakugo' -> lista de ids."""
    m = re.match(r"^([\w\-]+)(?:\*(\d+))?$", spec.strip())
    if not m:
        raise GameError(f"Especificação inválida '{spec}'")
    tid, n = m.group(1), int(m.group(2) or 1)
    tpl = npc_templates()
    ids = []
    if tid in tpl and tpl[tid].get("generico"):
        temp = save.combat.setdefault("temp", {})
        for _ in range(n):
            k = 1
            while f"{tid}_{k}" in temp:
                k += 1
            nid = f"{tid}_{k}"
            sheet = copy.deepcopy(tpl[tid])
            sheet["id"] = nid
            sheet["nome"] = f"{sheet['nome']} {k}" if n > 1 or k > 1 else sheet["nome"]
            rules.refresh(sheet, full=True)
            temp[nid] = sheet
            ids.append(nid)
    else:
        if n > 1:
            raise GameError(f"'{tid}' é um personagem único, não dá para multiplicar.")
        ent = save.get(tid)
        if ent.get("status") in ("morto", "preso"):
            raise GameError(f"{ent.get('nome')} está {ent['status']}.")
        ids.append(tid)
    for i in ids:
        save.combat["lados"][i] = side
    return ids


def start(save, enemies, allies=(), surpresa=None):
    if save.combat.get("ativo"):
        raise GameError("Já existe um combate ativo. Use 'combat end' antes.")
    save.combat = {"ativo": True, "rodada": 1, "idx": 0, "ordem": [], "lados": {"player": "aliado"}, "temp": {},
                   "defendendo": [], "log": [], "inicio": save.world.get("data")}
    ids = ["player"]
    for spec in allies:
        ids += _spawn(save, spec, "aliado")
    for spec in enemies:
        ids += _spawn(save, spec, "inimigo")
    lines = ["⚔️  COMBATE INICIADO — iniciativa:"]
    order = []
    for i in ids:
        ent = save.get(i)
        nat, _, _ = dice.d20()
        ini = nat + rules.derived(ent)["iniciativa"]
        if surpresa and save.combat["lados"][i] == surpresa:
            ini -= 10
        order.append({"id": i, "ini": ini})
    order.sort(key=lambda o: -o["ini"])
    save.combat["ordem"] = order
    for o in order:
        ent = save.get(o["id"])
        lines.append(f"   {o['ini']:>3}  {ent.get('nome')} [{save.combat['lados'][o['id']]}] "
                     f"tier {rules.tier_of(ent)} PV {ent['pv']['atual']}/{ent['pv']['max']}")
    if surpresa:
        lines.append(f"   (lado '{surpresa}' foi surpreendido: -10 na iniciativa)")
    save.log_roll("combat start " + ", ".join(f"{o['id']}={o['ini']}" for o in order))
    lines += _announce(save)
    return lines


def current_id(save):
    c = _active(save)
    return c["ordem"][c["idx"]]["id"]


def _announce(save):
    c = save.combat
    eid = c["ordem"][c["idx"]]["id"]
    ent = save.get(eid)
    lines = [f"▶ Rodada {c['rodada']} — turno de {ent.get('nome')} ({c['lados'][eid]})"]
    if eid != "player":
        pers = ent.get("personalidade", {})
        traits = pers.get("tracos") if isinstance(pers, dict) else pers
        lines.append(f"   🧠 NPC: decida a ação pela personalidade/objetivo "
                     f"({', '.join(traits) if isinstance(traits, list) else traits or 'sem notas'}).")
        if ent.get("tecnicas"):
            lines.append("   técnicas: " + ", ".join(t["nome"] for t in ent["tecnicas"]))
    return lines


def _attack_attr(skill):
    return {"luta": "FOR", "pontaria": "INS"}.get(skill, "FOR")


def attack(save, who, target, skill="luta", a=None, efeito=None, tech=None, push=0, pu=False, adv=False, dis=False,
           bonus_=0, dano_extra=None):
    c = save.combat if save.combat.get("ativo") else None
    att, tgt = save.get(who), save.get(target)
    if att.get("status") not in ("ativo", None):
        raise GameError(f"{att.get('nome')} está {att.get('status')} e não pode agir.")
    lines_pre = []
    if c and c["ordem"][c["idx"]]["id"] != who:
        lines_pre.append(f"   ⚠ fora de ordem: o turno atual é de {save.get(c['ordem'][c['idx']]['id']).get('nome')} "
                         "(ok para reações/ataques de oportunidade; senão use 'combat next').")
    skill = rules.norm_skill(skill)
    a = rules.norm_attr(a) or _attack_attr(skill)
    lines = []
    rank = None
    t = None
    if tech or efeito:
        ql, rank, efeito, t = quirks.use(save, who, efeito or "dano", push=push, pu=pu, tech=tech)
        lines += ql
        if efeito not in ("dano", "fortalecimento"):
            raise GameError("Ataque usa efeito 'dano' ou 'fortalecimento'. Para controle use 'combat control'.")
        if t and t.get("pericia"):
            skill = rules.norm_skill(t["pericia"])
            a = rules.norm_attr(t.get("attr")) or _attack_attr(skill)
    mod, parts = rules.skill_mod(att, skill, a)
    mod += bonus_
    pen, cdis, cadv, why = rules.modifiers_for(att, a)
    mod += pen
    td = rules.tier_diff(att, tgt)
    if td >= 2:
        adv = True
        why.append("tier superior")
    elif td <= -2:
        dis = True
        why.append("tier inferior")
    if rules.cond_ids(tgt) and any(x in rules.cond_ids(tgt) for x in ("contido", "caido", "atordoado", "cego_alvo")):
        adv = True
        why.append("alvo vulnerável")
    nat, rolls, mode = dice.d20(adv or cadv, dis or cdis)
    total = nat + mod
    dfs = rules.defense(tgt, c)
    hit = nat == 20 or (nat != 1 and total >= dfs)
    crit = nat == 20
    head = f"{t['nome'] if t else ('ataque com quirk' if rank else 'ataque')}"
    lines.append(f"🗡 {att.get('nome')} → {tgt.get('nome')} ({head}): d20[{'|'.join(map(str, rolls))}]"
                    f"{' (' + mode + ')' if mode else ''} {mod:+d} = {total} vs Defesa {dfs} → "
                    f"{'💥 CRÍTICO!' if crit else '✅ ACERTA' if hit else '❌ ERRA'}")
    if why:
        lines.append(f"   efeitos: {', '.join(why)}")
    if hit:
        if rank is not None:
            dexpr = quirks.DANO_DICE[min(rank, 12)]
        else:
            weapon = _weapon(att)
            dexpr = weapon or "1d4"
        r = dice.roll(dexpr, crit=crit)
        base = r["total"] + max(rules.attr(att, a), 0)
        extra = dice.roll(dano_extra)["total"] if dano_extra else 0
        mult = rules.dmg_mult(td)
        dmg = max(1, round((base + extra) * mult))
        lines.append(f"   dano: {r['texto']} +{max(rules.attr(att, a), 0)}{' +' + str(extra) if extra else ''}"
                     f"{f' ×{mult} (tier)' if mult != 1 else ''} = {dmg}")
        lines += quirks.apply_damage(save, target, dmg, f"golpe de {att.get('nome')}")
        if tgt.get("status") in ("nocauteado", "inconsciente", "morto") and who == "player":
            st = save.player.setdefault("stats", {})
            st["nocautes"] = st.get("nocautes", 0) + 1
    elif nat == 1:
        lines.append(f"   ☠ Complicação: {rules.complication()}")
    lines = lines_pre + lines
    save.log_roll(f"attack {who}->{target} d20{rolls}{mod:+d}={total} vs {dfs} hit={hit} crit={crit}")
    if c:
        c["log"].append(f"R{c['rodada']}: {att.get('nome')} atacou {tgt.get('nome')} ({'acertou' if hit else 'errou'})")
    return lines


def _weapon(ent):
    from .state import data
    items = {i["id"]: i for i in data("items")}
    for inv in ent.get("inventario", []):
        if inv.get("equipado") and items.get(inv["id"], {}).get("dano"):
            return items[inv["id"]]["dano"]
    return ent.get("dano_base")


def control(save, who, target, cond, dur=2, push=0, pu=False, tech=None):
    att, tgt = save.get(who), save.get(target)
    lines, rank, efeito, t = quirks.use(save, who, "controle", push=push, pu=pu, tech=tech)
    if efeito != "controle":
        raise GameError("Use uma técnica de efeito 'controle'.")
    dc = 10 + 2 * rank + (att.get("quirk") or {}).get("maestria", 1)
    best = "FOR" if rules.attr(tgt, "FOR") >= rules.attr(tgt, "AGI") else "AGI"
    out, r = rules.check(save, target, a=best, dc=dc, label=f"Resistir ao controle de {att.get('nome')}", vs=who)
    lines += out
    if not r["sucesso"]:
        lines.append(f"   🔒 {tgt.get('nome')} fica {rules.add_condition(tgt, cond, dur, 'rodadas')} por {dur} rodada(s).")
    else:
        lines.append(f"   {tgt.get('nome')} resiste.")
    return lines


ACTIONS = {
    "defender": "+2 Defesa até o próximo turno",
    "fugir": "Atletismo/Acrobacia vs CD 12 + nº de inimigos ativos; sucesso = sai do combate",
    "levantar": "remove 'caído'",
    "ajudar": "dá vantagem ao próximo teste de um aliado (narrativo)",
    "resgatar": "Resgate CD definida pelo mestre — tira um civil da zona de perigo",
    "recuperar": "recupera 1d6+VIG de estamina",
}


def act(save, who, acao, dc=None):
    c = _active(save)
    ent = save.get(who)
    if acao not in ACTIONS:
        raise GameError(f"Ação inválida. Use: {', '.join(ACTIONS)}")
    lines = [f"🛡 {ent.get('nome')}: {acao} — {ACTIONS[acao]}"]
    if acao == "defender":
        if who not in c["defendendo"]:
            c["defendendo"].append(who)
    elif acao == "levantar":
        rules.remove_condition(ent, "caido")
    elif acao == "recuperar":
        r = dice.roll(f"1d6+{max(rules.attr(ent, 'VIG'), 0)}")
        e = ent["estamina"]
        e["atual"] = min(e["max"], e["atual"] + r["total"])
        lines.append(f"   +{r['total']} estamina → {e['atual']}/{e['max']}")
    elif acao == "fugir":
        side = c["lados"].get(who)
        foes = [o["id"] for o in c["ordem"] if c["lados"][o["id"]] != side and save.get(o["id"]).get("status") == "ativo"]
        skill = "acrobacia" if rules.attr(ent, "AGI") >= rules.attr(ent, "FOR") else "atletismo"
        out, r = rules.check(save, who, skill=skill, dc=dc or 12 + len(foes), label="Fugir")
        lines += out
        if r["sucesso"]:
            ent["_fugiu"] = True
            lines.append(f"   🏃 {ent.get('nome')} escapa do combate.")
    elif acao == "resgatar":
        out, r = rules.check(save, who, skill="resgate", dc=dc or 13, label="Resgate em combate")
        lines += out
        if r["sucesso"] and who == "player":
            st = save.player.setdefault("stats", {})
            st["resgates"] = st.get("resgates", 0) + 1
    return lines


def tick_conditions(save, ent, unidade="rodadas"):
    db = rules.conditions_db()
    lines = []
    keep = []
    for cnd in ent.get("condicoes", []):
        eff = db.get(cnd["id"], {}).get("efeito", {})
        if unidade == "rodadas" and eff.get("dano_turno") and ent.get("status") == "ativo":
            r = dice.roll(eff["dano_turno"])
            lines += quirks.apply_damage(save, ent["id"] if ent.get("id") else "player", r["total"], db[cnd["id"]]["nome"], ignore_rd=True)
        if cnd.get("dur") is not None and cnd.get("unidade", "rodadas") == unidade:
            cnd["dur"] -= 1
            if cnd["dur"] <= 0:
                lines.append(f"   ↳ {ent.get('nome')}: '{db.get(cnd['id'], {}).get('nome', cnd['id'])}' termina.")
                continue
        keep.append(cnd)
    ent["condicoes"] = keep
    return lines


def next_turn(save):
    c = _active(save)
    lines = []
    for _ in range(len(c["ordem"]) + 1):
        c["idx"] += 1
        if c["idx"] >= len(c["ordem"]):
            c["idx"] = 0
            c["rodada"] += 1
            for o in c["ordem"]:
                e = save.get(o["id"])
                if e.get("status") == "ativo":
                    e["estamina"]["atual"] = min(e["estamina"]["max"], e["estamina"]["atual"] + 1)
        eid = c["ordem"][c["idx"]]["id"]
        ent = save.get(eid)
        if eid in c["defendendo"]:
            c["defendendo"].remove(eid)
        if ent.get("status") != "ativo" or ent.get("_fugiu"):
            continue
        ent.setdefault("id", eid)
        lines += tick_conditions(save, ent)
        if ent.get("status") != "ativo":
            continue
        if any(rules.conditions_db().get(x, {}).get("efeito", {}).get("perde_turno") for x in rules.cond_ids(ent)):
            lines.append(f"   ⏸ {ent.get('nome')} perde o turno ({', '.join(rules.cond_ids(ent))}).")
            continue
        break
    sides = {}
    for o in c["ordem"]:
        e = save.get(o["id"])
        if e.get("status") == "ativo" and not e.get("_fugiu"):
            sides.setdefault(c["lados"][o["id"]], 0)
            sides[c["lados"][o["id"]]] += 1
    if len(sides) <= 1:
        lines.append(f"🏁 Só resta o lado '{next(iter(sides), 'nenhum')}' de pé. Encerre com 'combat end --resultado ...'.")
    lines += _announce(save)
    return lines


def status(save):
    c = _active(save)
    lines = [f"⚔️  Combate — rodada {c['rodada']}"]
    for i, o in enumerate(c["ordem"]):
        e = save.get(o["id"])
        mark = "▶" if i == c["idx"] else " "
        conds = ",".join(rules.cond_ids(e))
        lines.append(f" {mark} {e.get('nome'):<24} [{c['lados'][o['id']][:3]}] PV {e['pv']['atual']:>4}/{e['pv']['max']:<4} "
                     f"{rules.bar(max(e['pv']['atual'], 0), e['pv']['max'])} EST {e['estamina']['atual']}/{e['estamina']['max']} "
                     f"SOB {e['sobrecarga']['atual']}/{e['sobrecarga']['limite']} {e.get('status')}"
                     + (f" | {conds}" if conds else "") + (" | fugiu" if e.get("_fugiu") else ""))
    return lines


def xp_reward(e):
    """XP de recompensa: campo explícito dos moldes ou fórmula por nível/tier (nunca a XP acumulada do NPC)."""
    if e.get("xp_recompensa") is not None:
        return e["xp_recompensa"]
    return 10 * e.get("nivel", 1) * (rules.TIERS.index(rules.tier_of(e)) + 1)


def end(save, resultado, xp=None):
    from . import progression
    c = _active(save)
    lines = [f"🏁 Combate encerrado: {resultado.upper()} (rodada {c['rodada']})"]
    player = save.player
    st = player.setdefault("stats", {})
    beaten = st.setdefault("npcs_derrotados", {})
    defeated_xp = 0
    for o in c["ordem"]:
        if c["lados"][o["id"]] == "inimigo":
            e = save.get(o["id"])
            if e.get("status") in ("nocauteado", "morto", "preso", "inconsciente"):
                base = xp_reward(e)
                td = rules.tier_diff(e, player)
                gain = base * max(0.25, 1 + 0.5 * td)
                if o["id"] in save.npcs:  # NPC persistente: cada nova vitória sobre ele vale menos
                    n = beaten.get(o["id"], 0)
                    gain /= (1 + n)
                    beaten[o["id"]] = n + 1
                defeated_xp += round(gain)
    for o in c["ordem"]:
        e = save.get(o["id"])
        e.pop("_fugiu", None)
        if o["id"] in save.npcs and e.get("status") == "nocauteado":
            e["status"] = "ativo"
            e["pv"]["atual"] = 1
    if resultado == "vitoria":
        st["combates_vencidos"] = st.get("combates_vencidos", 0) + 1
    elif resultado == "derrota":
        st["derrotas"] = st.get("derrotas", 0) + 1
    if xp is not None:
        gained = xp
    elif resultado in ("vitoria", "fuga"):
        gained = defeated_xp
    elif resultado == "derrota":
        gained = defeated_xp // 2
    else:  # interrompido
        gained = 0
    save.combat = {}
    if gained:
        lines += progression.add_xp(save, gained, "combate", f"combate ({resultado})")
    else:
        lines += progression.check_achievements(save)
    return lines
