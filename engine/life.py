"""Vida cotidiana: atividades, agenda semanal, finanças, relógios, oportunidades, missões e contratos."""
from datetime import timedelta

from . import calendar_ as cal
from . import dice, progression, quirks, rules
from .state import GameError, data, suggest

# efeitos POR HORA
ACTIVITIES = {
    "sono": {"fadiga": -8, "estresse": -0.3, "pv_pct": 0.04, "est_pct": 0.25, "sob": -1.0, "desc": "dormir"},
    "descanso": {"fadiga": -2, "estresse": -0.5, "pv_pct": 0.01, "est_pct": 0.12, "sob": -0.5, "desc": "descansar"},
    "livre": {"fadiga": 1.5, "est_pct": 0.05, "sob": -0.25, "desc": "tempo livre / deslocamento"},
    "escola": {"fadiga": 2.5, "estresse": 0.3, "notas": 0.08, "est_pct": 0.05, "desc": "aulas"},
    "estudo": {"fadiga": 3, "estresse": 0.4, "notas": 0.4, "xp": ("estudo", 0.3), "desc": "estudar"},
    "trabalho": {"fadiga": 4, "estresse": 0.5, "renda": True, "desc": "trabalhar"},
    "treino": {"fadiga": 6, "estresse": -0.2, "xp": ("treino", 1.0), "maestria": 1.0, "est_pct": -0.05, "desc": "treinar o quirk"},
    "treino_fisico": {"fadiga": 6, "estresse": -0.2, "xp": ("treino", 1.0), "fisico": 1.0, "desc": "treino físico (sem quirk)"},
    "patrulha": {"fadiga": 4, "estresse": 0.4, "xp": ("investigacao", 0.5), "perigo": 2.0, "desc": "patrulhar/vigiar"},
    "social": {"fadiga": 0.5, "estresse": -2, "desc": "socializar"},
}
ENCOUNTER_MULT = {"patrulha": 2.0, "livre": 1.0, "social": 0.8, "trabalho": 0.5, "escola": 0.2, "treino": 0.6,
                  "treino_fisico": 0.6, "estudo": 0.3, "descanso": 0.2, "sono": 0.0}


def vida(save):
    v = save.player.setdefault("vida", {})
    for k, d in (("fadiga", 0), ("estresse", 10), ("notas", 50), ("acordado", 0)):
        v.setdefault(k, d)
    return v


STRESS_PIVOT = 40.0      # estresse em que o alívio rende 100%
WORK_LIMIT_WEEK = 20     # horas semanais pagas para menor de idade


def passive_xp_mult(nivel):
    """Treino/estudo rotineiro rende menos conforme o nível sobe: crescer exige cenas, riscos e escolhas."""
    return max(0.2, 1 - 0.15 * (nivel - 1))


def daily_upkeep(save):
    """Chamado no tick diário: notas tendem a 45 (esquecer é natural)."""
    v = vida(save)
    v["notas"] = max(0.0, v["notas"] - 0.04 * (v["notas"] - 45))


def weekly_upkeep(save):
    v = vida(save)
    v["_horas_trabalho_semana"] = 0
    v.pop("_aviso_limite", None)


def apply_activity(save, act, hours, when):
    """Aplica `hours` de uma atividade. Retorna (linhas, interromper?)."""
    if act not in ACTIVITIES:
        raise GameError(f"Atividade inválida '{act}'. Use: {', '.join(ACTIVITIES)}")
    if not save.has_player() or save.player.get("status") == "morto":
        return [], False
    p = save.player
    v = vida(save)
    lines, stop = [], False
    # inconsciente / colapsado / hospitalizado: o corpo só dorme, não segue a agenda
    if p.get("status") in ("inconsciente", "hospitalizado") or v.get("_colapso_h", 0) > 0:
        act = "sono"
        if v.get("_colapso_h", 0) > 0:
            v["_colapso_h"] = max(0.0, v["_colapso_h"] - hours)
    a = ACTIVITIES[act]
    v["fadiga"] = max(0.0, min(100.0, v["fadiga"] + a.get("fadiga", 0) * hours))
    d_est = a.get("estresse", 0) * hours
    if d_est < 0:  # alívio rende mais quando o estresse está alto e quase nada quando já está baixo
        d_est *= v["estresse"] / STRESS_PIVOT
    if v["fadiga"] >= 70 and act not in ("sono", "descanso"):
        d_est += 0.5 * hours
    v["estresse"] = max(0.0, min(100.0, v["estresse"] + d_est))
    if a.get("notas"):
        mult = 1.5 if act == "estudo" and save.world.get("flags", {}).get("cursinho_prep") else 1.0
        v["notas"] = min(100.0, v["notas"] + a["notas"] * hours * mult)
    if act == "escola" or (save.world.get("local") == p.get("escola") and act != "sono"):
        v["_escola_dia"] = v.get("_escola_dia", 0) + hours
    if act == "sono":
        v["acordado"] = max(0.0, v["acordado"] - 4 * hours)
    else:
        v["acordado"] += hours
        if v["acordado"] > 18:
            v["fadiga"] = min(100.0, v["fadiga"] + 3 * hours)
    for key, pool in (("pv_pct", "pv"), ("est_pct", "estamina")):
        if a.get(key):
            r = p[pool]
            r["atual"] = max(0, min(r["max"], r["atual"] + round(a[key] * r["max"] * hours)))
    if (p.get("status") == "inconsciente" and p["pv"]["atual"] > 0 and v.get("_colapso_h", 0) <= 0):
        p["status"] = "ativo"
        lines.append("   👁 Você recobra a consciência.")
    if a.get("sob"):
        p["sobrecarga"]["atual"] = max(0, p["sobrecarga"]["atual"] + a["sob"] * hours)
        p["sobrecarga"]["atual"] = round(p["sobrecarga"]["atual"], 2)
    if a.get("xp"):
        cat, rate = a["xp"]
        mult = (0.5 if v["fadiga"] >= 80 else 1.0) * passive_xp_mult(p.get("nivel", 1))
        if (act in ("treino", "treino_fisico") and save.world.get("flags", {}).get("aluno_okabe")
                and save.world.get("local") == "academia_okabe"):
            mult *= 1.25
        frac = p.setdefault("_xp_frac", {})
        frac[cat] = frac.get(cat, 0) + rate * hours * mult
        if frac[cat] >= 10:
            n = int(frac[cat])
            frac[cat] -= n
            out = progression.add_xp(save, n, cat, f"{a['desc']}")
            lines += [l for l in out if "NÍVEL" in l or "TIER" in l or "CONQUISTA" in l or "Título" in l]
    if a.get("maestria"):
        mult = 0.5 if v["fadiga"] >= 80 else 1.0
        lines += quirks.train(save, "player", a["maestria"] * hours * mult)
    if a.get("fisico"):
        p["_fisico"] = p.get("_fisico", 0) + hours
        if p["_fisico"] >= 80:
            p["_fisico"] -= 80
            lines.append("   🏋 80h de treino físico acumuladas (pendência do mestre registrada).")
            save.world.setdefault("pendencias_mestre", []).append(
                "80h de treino físico: avalie numa cena se o esforço vira +1 ponto de perícia física "
                "(atletismo/acrobacia/luta) — conceda com xp/narrativa, não automaticamente.")
    if a.get("renda"):
        job = save.world.get("financas", {}).get("emprego")
        if job:
            livre = max(0.0, job.get("limite_semana", WORK_LIMIT_WEEK) - v.get("_horas_trabalho_semana", 0))
            pagas = min(hours, livre)
            v["_horas_trabalho_semana"] = v.get("_horas_trabalho_semana", 0) + hours
            ganho = round(job["pagamento_hora"] * pagas)
            p["ienes"] = p.get("ienes", 0) + ganho
            v["_ganho_dia"] = v.get("_ganho_dia", 0) + ganho
            if pagas < hours and not v.get("_aviso_limite"):
                v["_aviso_limite"] = True
                lines.append(f"   ⏱ Limite de {job.get('limite_semana', WORK_LIMIT_WEEK)}h/semana atingido no emprego: "
                             "não há mais turnos para você esta semana (horas extras não são pagas).")
        else:
            lines.append("   (trabalho sem emprego registrado: nenhum ganho — use 'job set')")
    if act in ("treino", "treino_fisico") and v["fadiga"] > 85 and dice.chance(0.08 * hours):
        lines.append(f"   🤕 Lesão por excesso de treino: {rules.add_condition(p, 'dolorido', 2, 'dias')} (2 dias).")
        stop = True
    if v["fadiga"] >= 100 and p.get("status") == "ativo":
        p["status"] = "inconsciente"
        v["_colapso_h"] = 8.0
        v["estresse"] = min(100.0, v["estresse"] + 10)
        lines.append("   💤 COLAPSO DE EXAUSTÃO: o corpo apaga por ~8h (sono forçado; a agenda é ignorada). "
                     "O mestre narra onde/como você desaba — e quem te encontra.")
        stop = True
    return lines, stop


# ---------------------------------------------------------------- agenda
def agenda(save):
    ag = save.world.setdefault("agenda", {})
    if not ag:
        ag.update(data("campanha")["agenda_padrao"])
    return ag


def agenda_activity(save, dt):
    ag = agenda(save)
    act = ag.get(cal.WD_KEYS[dt.weekday()], {}).get(cal.period(dt), "livre")
    if act == "escola" and cal.is_vacation(dt):
        return "livre"
    return act


DEFAULT_ACT_LOC = {"sono": "casa_jogador", "descanso": "casa_jogador", "estudo": "casa_jogador",
                   "treino": "parque_ribeirinho", "treino_fisico": "parque_ribeirinho",
                   "patrulha": "centro_musutafu", "social": "rua_comercial"}


def agenda_location(save, act):
    """Onde o jogador está durante uma atividade da agenda (None = fica onde está)."""
    custom = save.world.get("agenda_locais", {})
    if act in custom:
        return custom[act]
    if act == "escola":
        return save.player.get("escola")
    if act == "trabalho":
        job = finance(save).get("emprego")
        return job.get("local") if job else None
    return DEFAULT_ACT_LOC.get(act)


def agenda_set_location(save, atividade, local):
    from .state import locations
    if atividade not in ACTIVITIES:
        raise GameError(f"Atividade inválida. Use: {', '.join(ACTIVITIES)}")
    if local not in locations():
        raise GameError(f"Local desconhecido '{local}'." + suggest(local, locations()))
    save.world.setdefault("agenda_locais", {})[atividade] = local
    return [f"🗓 Na agenda, '{atividade}' acontece em {locations()[local]['nome']}"]


def agenda_set(save, dias, bloco, atividade):
    if atividade not in ACTIVITIES:
        raise GameError(f"Atividade inválida. Use: {', '.join(ACTIVITIES)}")
    if bloco not in cal.PERIODS:
        raise GameError(f"Bloco inválido. Use: {', '.join(cal.PERIODS)}")
    keys = {"uteis": cal.WD_KEYS[:5], "fds": cal.WD_KEYS[5:], "todos": cal.WD_KEYS}.get(dias, [dias])
    ag = agenda(save)
    for k in keys:
        if k not in cal.WD_KEYS:
            raise GameError(f"Dia inválido '{k}'. Use seg..dom, uteis, fds, todos")
        ag.setdefault(k, {})[bloco] = atividade
    return [f"🗓 Agenda: {dias} / {bloco} → {atividade}"]


def agenda_show(save):
    ag = agenda(save)
    lines = ["🗓 Agenda semanal (blocos de 6h):", f"   {'':<5}" + "".join(f"{p:<11}" for p in cal.PERIODS)]
    for k in cal.WD_KEYS:
        lines.append(f"   {k:<5}" + "".join(f"{ag.get(k, {}).get(p, 'livre'):<11}" for p in cal.PERIODS))
    est = {act: 0 for act in ACTIVITIES}
    for k in cal.WD_KEYS:
        for p in cal.PERIODS:
            est[ag.get(k, {}).get(p, "livre")] += 6
    fad = sum(ACTIVITIES[a].get("fadiga", 0) * h for a, h in est.items())
    from .state import locations
    locs = {act: agenda_location(save, act) for act in ACTIVITIES if est.get(act)}
    lines.append("   locais: " + ", ".join(f"{act}→{locations().get(l, {}).get('nome', l) if l else '(fica onde está)'}"
                                         for act, l in locs.items()) + "  (mude com: agenda local <atividade> <local>)")
    lines.append(f"   balanço semanal estimado de fadiga: {fad:+.0f} ({'insustentável!' if fad > 40 else 'sustentável'})")
    return lines


# --------------------------------------------------------------- finanças
def finance(save):
    return save.world.setdefault("financas", {"renda_mensal": 0, "custos_mensais": 0, "emprego": None})


def monthly(save, dt):
    f = finance(save)
    p = save.player
    saldo = f["renda_mensal"] - f["custos_mensais"]
    p["ienes"] = p.get("ienes", 0) + saldo
    lines = [f"💴 Virada do mês: renda {f['renda_mensal']}¥ - custos {f['custos_mensais']}¥ = {saldo:+}¥ → saldo {p['ienes']}¥"]
    st = p.setdefault("stats", {})
    if p["ienes"] < 0:
        juros = round(-p["ienes"] * 0.05)
        p["ienes"] -= juros
        st["meses_em_divida"] = st.get("meses_em_divida", 0) + 1
        st["divida_seguida"] = st.get("divida_seguida", 0) + 1
        v = vida(save)
        pressao = min(45, 15 * st["divida_seguida"])
        v["estresse"] = min(100, v["estresse"] + pressao)
        lines.append(f"   ⚠ DÍVIDA ({p['ienes']}¥, juros -{juros}¥). Estresse +{pressao}. "
                     f"Meses seguidos no vermelho: {st['divida_seguida']}.")
        if st["divida_seguida"] >= 2 and not any(c["id"] == "cobranca_divida" for c in save.world.get("relogios", [])):
            lines += clock_add(save, "cobranca_divida", "Credores perdem a paciência", 6, "semana", None,
                               "Corte de luz, ameaça de despejo — ou alguém do submundo oferece 'ajuda' com juros piores.",
                               True)
    else:
        st["divida_seguida"] = 0
    return lines


def money(save, delta, reason):
    p = save.player
    p["ienes"] = p.get("ienes", 0) + delta
    save.log_roll(f"ienes {delta:+} ({reason})")
    return [f"💴 {delta:+}¥ ({reason}) → {p['ienes']}¥"]


# --------------------------------------------------------------- relógios
def clock_add(save, cid, nome, segmentos=6, avanca=None, prazo=None, ao_completar="", visivel=False):
    clocks = save.world.setdefault("relogios", [])
    if any(c["id"] == cid for c in clocks):
        raise GameError(f"Relógio '{cid}' já existe.")
    clocks.append({"id": cid, "nome": nome, "segmentos": segmentos, "preenchidos": 0, "avanca": avanca, "prazo": prazo,
                   "ao_completar": ao_completar, "visivel": visivel, "completo": False})
    return [f"⏳ Relógio criado: {nome} [0/{segmentos}]" + (f" avança por {avanca}" if avanca else "")
            + (f" prazo {prazo}" if prazo else "")]


def clock_tick(save, cid, n=1, reason=""):
    for c in save.world.get("relogios", []):
        if c["id"] == cid:
            if c["completo"]:
                return [f"⏳ {c['nome']} já está completo."]
            c["preenchidos"] = max(0, min(c["segmentos"], c["preenchidos"] + n))
            lines = [f"⏳ {c['nome']} {n:+d} → [{'■' * c['preenchidos']}{'□' * (c['segmentos'] - c['preenchidos'])}]"
                     + (f" ({reason})" if reason else "")]
            if c["preenchidos"] >= c["segmentos"]:
                c["completo"] = True
                _clock_fired(save)
                lines.append(f"   ⌛ RELÓGIO COMPLETO: {c['nome']} → {c['ao_completar']} (O MESTRE DEVE NARRAR A CONSEQUÊNCIA)")
            return lines
    raise GameError(f"Relógio '{cid}' não existe." + suggest(cid, [c["id"] for c in save.world.get("relogios", [])]))


def clocks_auto(save, unit, dt):
    lines = []
    for c in save.world.get("relogios", []):
        if c["completo"]:
            continue
        if c.get("avanca") == unit:
            out = clock_tick(save, c["id"], 1, f"passagem de {unit}")
            lines += out if (c.get("visivel") or "COMPLETO" in " ".join(out)) else [f"   🔒(GM) {out[0]}"] + out[1:]
        if c.get("prazo") and cal.parse(c["prazo"]) <= dt and not c["completo"]:
            c["preenchidos"] = c["segmentos"]
            c["completo"] = True
            _clock_fired(save)
            lines.append(f"   ⌛ PRAZO ESGOTADO: {c['nome']} → {c['ao_completar']} (O MESTRE DEVE NARRAR)")
    return lines


def _clock_fired(save):
    """Relógio completo: pesa no estresse e interrompe qualquer avanço de tempo em curso."""
    save.interrupt = True
    if save.has_player():
        v = vida(save)
        v["estresse"] = min(100.0, v["estresse"] + 15)


def clock_list(save, gm=True):
    lines = ["⏳ Relógios:"]
    for c in save.world.get("relogios", []):
        if not gm and not c.get("visivel"):
            continue
        lines.append(f"   {'🔒' if not c.get('visivel') else '👁'} {c['id']:<18} {c['nome']:<36} "
                     f"[{'■' * c['preenchidos']}{'□' * (c['segmentos'] - c['preenchidos'])}]"
                     f"{' ✔' if c['completo'] else ''}{' prazo ' + c['prazo'][:10] if c.get('prazo') else ''}"
                     f"{' ↻' + c['avanca'] if c.get('avanca') else ''}")
    return lines


# --------------------------------------------------------- oportunidades
def opp_add(save, oid, titulo, prazo=None, descricao="", visivel=True, define=None, custo=0, custo_mensal=0, abre=None):
    opps = save.world.setdefault("oportunidades", [])
    if any(o["id"] == oid for o in opps):
        raise GameError(f"Oportunidade '{oid}' já existe.")
    opps.append({"id": oid, "titulo": titulo, "prazo": prazo, "descricao": descricao, "visivel": visivel,
                 "status": "aberta", "define": define or [], "custo": custo, "custo_mensal": custo_mensal,
                 "abre": abre})
    return [f"🚪 Oportunidade: {titulo}" + (f" (expira {prazo})" if prazo else "")]


def opp_take(save, oid):
    for o in save.world.get("oportunidades", []):
        if o["id"] == oid:
            if o["status"] != "aberta":
                raise GameError(f"Oportunidade '{o['titulo']}' está {o['status']}.")
            if o.get("abre") and cal.now(save) < cal.parse(o["abre"]):
                raise GameError(f"'{o['titulo']}' ainda não está aberta (abre em {o['abre'][:10]}).")
            lines = []
            if o.get("custo"):
                if save.player.get("ienes", 0) < o["custo"]:
                    raise GameError(f"Custa {o['custo']}¥ e você tem {save.player.get('ienes', 0)}¥.")
                lines += money(save, -o["custo"], o["titulo"])
            o["status"] = "aproveitada"
            for f in o.get("define", []):
                save.world.setdefault("flags", {})[f] = True
            if o.get("custo_mensal"):
                finance(save)["custos_mensais"] += o["custo_mensal"]
                lines.append(f"   💴 +{o['custo_mensal']}¥ nos custos mensais")
            return lines + [f"🚪 Oportunidade aproveitada: {o['titulo']}"
                            + (f" (flags: {', '.join(o['define'])})" if o.get("define") else "")]
    raise GameError(f"Oportunidade '{oid}' não existe.")


def opp_reveal(save, oid):
    for o in save.world.get("oportunidades", []):
        if o["id"] == oid:
            o["visivel"] = True
            return [f"👁 O jogador agora sabe de: {o['titulo']}" + (f" (prazo {o['prazo'][:10]})" if o.get("prazo") else "")]
    raise GameError(f"Oportunidade '{oid}' não existe.")


def opp_list(save, gm=True):
    lines = ["🚪 Oportunidades:"]
    for o in save.world.get("oportunidades", []):
        if o["status"] != "aberta" and not gm:
            continue
        if not gm and not o.get("visivel"):
            continue
        lines.append(f"   {'👁' if o.get('visivel') else '🔒'} {o['id']:<20} {o['titulo']:<44} {o['status']}"
                     + (f" prazo {o['prazo'][:10]}" if o.get("prazo") else "") + (f" custo {o['custo']}¥" if o.get("custo") else ""))
    return lines


def expire(save, dt):
    lines = []
    for o in save.world.get("oportunidades", []):
        if o["status"] == "aberta" and o.get("prazo") and cal.parse(o["prazo"]) <= dt:
            o["status"] = "expirada"
            if o.get("visivel"):
                lines.append(f"🚪❌ Oportunidade perdida: {o['titulo']} — o mundo seguiu sem você.")
            else:
                lines.append(f"   🔒(GM) oportunidade '{o['titulo']}' expirou sem o jogador saber.")
    for q in save.quests:
        if q["status"] == "oferta" and q.get("prazo") and cal.parse(q["prazo"]) <= dt:
            q["status"] = "expirada"
            continue
        if q["status"] == "ativa" and q.get("prazo") and cal.parse(q["prazo"]) <= dt:
            q["status"] = "expirada"
            lines.append(f"📜❌ Missão expirada: {q['titulo']}" + (f" → {q['falha']}" if q.get("falha") else ""))
            if q.get("tipo") == "contrato":
                save.player.setdefault("stats", {})["streak_contratos"] = 0
    return lines


# ---------------------------------------------------------------- missões
def quest_add(save, qid, titulo, tipo="pessoal", prazo=None, objetivos=(), xp=0, ienes=0, falha="", origem=""):
    if any(q["id"] == qid for q in save.quests):
        raise GameError(f"Missão '{qid}' já existe.")
    save.quests.append({"id": qid, "titulo": titulo, "tipo": tipo, "status": "ativa", "prazo": prazo,
                        "objetivos": [{"txt": o, "feito": False} for o in objetivos],
                        "recompensa": {"xp": xp, "ienes": ienes}, "falha": falha, "origem": origem,
                        "criada": save.world.get("data")})
    return [f"📜 Nova missão [{tipo}]: {titulo}" + (f" (prazo {prazo})" if prazo else "")]


def _quest(save, qid):
    for q in save.quests:
        if q["id"] == qid:
            return q
    raise GameError(f"Missão '{qid}' não existe." + suggest(qid, [q["id"] for q in save.quests]))


def quest_obj(save, qid, idx):
    q = _quest(save, qid)
    q["objetivos"][idx]["feito"] = True
    return [f"📜 {q['titulo']}: ✔ {q['objetivos'][idx]['txt']}"]


def quest_done(save, qid, cat="heroismo"):
    q = _quest(save, qid)
    if q["status"] != "ativa":
        raise GameError(f"Missão está {q['status']}.")
    q["status"] = "concluida"
    lines = [f"📜✅ Missão concluída: {q['titulo']}"]
    r = q.get("recompensa", {})
    st = save.player.setdefault("stats", {})
    st["missoes_concluidas"] = st.get("missoes_concluidas", 0) + 1
    if q.get("tipo") == "contrato":
        st["streak_contratos"] = st.get("streak_contratos", 0) + 1
        st["contratos"] = st.get("contratos", 0) + 1
        bonus = min(50, st["streak_contratos"] * 10)
        if bonus and r.get("xp"):
            r["xp"] = round(r["xp"] * (1 + bonus / 100))
            lines.append(f"   🔥 streak de contratos {st['streak_contratos']} → +{bonus}% XP")
    if r.get("ienes"):
        lines += money(save, r["ienes"], q["titulo"])
    if r.get("xp"):
        lines += progression.add_xp(save, r["xp"], cat, q["titulo"])
    else:
        lines += progression.check_achievements(save)
    return lines


def quest_fail(save, qid, reason=""):
    q = _quest(save, qid)
    q["status"] = "falhou"
    if q.get("tipo") == "contrato":
        save.player.setdefault("stats", {})["streak_contratos"] = 0
    return [f"📜❌ Missão falhou: {q['titulo']}" + (f" ({reason})" if reason else "") + (f" → {q['falha']}" if q.get("falha") else "")]


def quest_list(save, all_=False):
    lines = ["📜 Missões:"]
    for q in save.quests:
        if q["status"] != "ativa" and not all_:
            continue
        lines.append(f"   [{q['tipo']}] {q['id']}: {q['titulo']} — {q['status']}" + (f" (prazo {q['prazo'][:16]})" if q.get("prazo") else ""))
        for i, o in enumerate(q["objetivos"]):
            lines.append(f"      {i}. {'✔' if o['feito'] else '·'} {o['txt']}")
    if len(lines) == 1:
        lines.append("   (nenhuma ativa)")
    return lines


def contract_gen(save, caminho=None, n=3):
    """Gera contratos/bicos do dia conforme o caminho do jogador e a relevância."""
    from . import social
    caminho = caminho or save.player.get("caminho", "civil")
    pool = [c for c in data("tables/contratos") if caminho in c["caminhos"]
            and social.relevance_tier(save) >= c.get("relevancia_min", 0)]
    if not pool:
        return [f"Nenhum contrato disponível para o caminho '{caminho}' com sua relevância atual."]
    dt = cal.now(save)
    lines = [f"📋 Contratos/bicos disponíveis ({caminho}) — expiram em 24h:"]
    pool = list(pool)
    for _ in range(min(n, len(pool))):
        c = dice.pick(pool)
        pool.remove(c)
        k = 1
        while any(q["id"] == f"{c['id']}_{dt:%m%d}_{k}" for q in save.quests):
            k += 1
        qid = f"{c['id']}_{dt:%m%d}_{k}"
        prazo = cal.fmt_iso(dt + timedelta(hours=24))
        save.quests.append({"id": qid, "titulo": c["titulo"], "tipo": "contrato", "status": "oferta", "prazo": prazo,
                            "objetivos": [{"txt": c["objetivo"], "feito": False}],
                            "recompensa": {"xp": c.get("xp", 0), "ienes": c.get("ienes", 0)}, "falha": c.get("risco", ""),
                            "origem": c.get("fonte", ""), "criada": save.world.get("data"), "cd": c.get("cd")})
        lines.append(f"   • {qid}: {c['titulo']} — {c['objetivo']} | CD~{c.get('cd', '?')} | {c.get('xp', 0)} XP, "
                     f"{c.get('ienes', 0)}¥ | risco: {c.get('risco', '—')}")
    lines.append("   aceitar: quest accept <id>")
    return lines


def quest_accept(save, qid):
    q = _quest(save, qid)
    if q["status"] != "oferta":
        raise GameError("Só ofertas podem ser aceitas.")
    q["status"] = "ativa"
    return [f"📋 Contrato aceito: {q['titulo']} (prazo {q['prazo'][:16]})"]
