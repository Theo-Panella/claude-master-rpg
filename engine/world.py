"""Mundo vivo: avanço do tempo, ticks diário/semanal/mensal, encontros, clima, rotinas de NPC e deslocamento."""
import heapq
from datetime import timedelta

from . import calendar_ as cal
from . import canon, dice, life, news, progression, quirks, rules, social
from .state import GameError, data, locations, npc_templates, suggest, table


# ------------------------------------------------------------------ tempo
def advance(save, minutes, atividade=None, use_agenda=False, interrupt=True):
    t = cal.now(save)
    end = t + timedelta(minutes=minutes)
    lines = []
    start = t
    while t < end:
        nxt = min(end, (t + timedelta(hours=1)).replace(minute=0))
        ev = canon.next_event_time(save, t, nxt)
        if ev:
            nxt = ev
        hours = (nxt - t).total_seconds() / 3600
        act = atividade or (life.agenda_activity(save, t) if use_agenda else "livre")
        if use_agenda and save.has_player() and save.player.get("status") == "ativo":
            loc = life.agenda_location(save, act)
            if loc:
                save.world["local"] = loc
        save.interrupt = False
        out, stop = life.apply_activity(save, act, hours, t)
        lines += out
        prev = t
        t = nxt
        cal.set_now(save, t)
        out, cstop = canon.check(save, prev, t)
        lines += out
        stop = stop or cstop
        if t.date() != prev.date():
            lines += daily(save, t)
            if t.weekday() == 0:
                lines += weekly(save, t)
            if t.day == 1:
                lines += life.monthly(save, t)
            stop = stop or getattr(save, "interrupt", False)
        if cal.period(t) != cal.period(prev) or (not use_agenda and atividade is None and t.hour % 3 == 0):
            nact = atividade or (life.agenda_activity(save, t) if use_agenda else "livre")
            out, estop = encounter(save, t, nact)
            lines += out
            stop = stop or estop
        if stop and interrupt and t < end:
            lines.append(f"⏸ AVANÇO INTERROMPIDO em {cal.fmt(t, countdown=False)} — o mundo não espera. Narre o que aconteceu.")
            break
    elapsed = t - start
    head = (f"🕒 {_fmt_delta(elapsed)} se passaram"
            f"{' (agenda)' if use_agenda else ' (' + (atividade or 'livre') + ')'} → {cal.fmt(t)}")
    return [head] + lines + _hud_tail(save)


def _fmt_delta(d):
    mins = int(d.total_seconds() // 60)
    dd, rem = divmod(mins, 1440)
    h, m = divmod(rem, 60)
    return " ".join(x for x in (f"{dd}d" if dd else "", f"{h}h" if h else "", f"{m}min" if m else "") if x) or "0min"


def _hud_tail(save):
    if not save.has_player():
        return []
    p = save.player
    v = p.get("vida", {})
    return [f"   ↳ fadiga {v.get('fadiga', 0):.0f} · estresse {v.get('estresse', 0):.0f} · notas {v.get('notas', 0):.0f} · "
            f"PV {p['pv']['atual']}/{p['pv']['max']} · EST {p['estamina']['atual']}/{p['estamina']['max']} · "
            f"SOB {p['sobrecarga']['atual']:.0f}/{p['sobrecarga']['limite']} · {p.get('ienes', 0)}¥"]


# ------------------------------------------------------------------ ticks
def daily(save, dt):
    lines = [f"── 📅 {cal.fmt(dt)} ──"]
    w = save.world
    w["clima"] = weather(dt)
    lines.append(f"   🌦 {w['clima']}")
    if save.has_player():
        p = save.player
        v = life.vida(save)
        yesterday = dt - timedelta(days=1)
        if (p.get("escola") and yesterday.weekday() < 5 and not cal.is_vacation(yesterday)
                and dt <= cal.exam_date() + timedelta(days=40) and v.get("_escola_dia", 0) < 3):
            v["notas"] = max(0, v["notas"] - 2)
            st = p.setdefault("stats", {})
            st["faltas"] = st.get("faltas", 0) + 1
            lines.append(f"   📚 Faltou à escola ontem (faltas: {st['faltas']}). Notas -2."
                         + (" A escola vai ligar para casa." if st["faltas"] % 5 == 0 else ""))
        v["_escola_dia"] = 0
        life.daily_upkeep(save)
        if p.get("estresse_diario"):
            v["estresse"] = max(0, min(100, v["estresse"] + p["estresse_diario"]))
        v.pop("_ganho_dia", None)
        p.setdefault("stats", {})["dias"] = p["stats"].get("dias", 0) + 1
        for c in list(p.get("condicoes", [])):
            if c.get("unidade") == "dias" and c.get("dur") is not None:
                c["dur"] -= 1
                if c["dur"] <= 0:
                    p["condicoes"].remove(c)
                    lines.append(f"   ↳ condição '{c['id']}' passou.")
        days_left = (cal.exam_date().date() - dt.date()).days
        if days_left in (300, 200, 100, 60, 30, 14, 7, 3, 1):
            lines.append(f"   ⏰ FALTAM {days_left} DIAS PARA O EXAME DA U.A.")
        lines += progression.check_achievements(save)
    for nid, npc in save.npcs.items():
        if npc.get("status") in ("nocauteado", "ativo") and npc.get("pv"):
            npc["pv"]["atual"] = min(npc["pv"]["max"], npc["pv"]["atual"] + max(1, npc["pv"]["max"] // 2))
            if npc["pv"]["atual"] > 0 and npc.get("status") == "nocauteado":
                npc["status"] = "ativo"
            npc["estamina"]["atual"] = npc["estamina"]["max"]
            npc["sobrecarga"]["atual"] = 0
        keep = []
        for c in npc.get("condicoes", []):
            if c.get("dur") is None:
                keep.append(c)
            elif c.get("unidade") == "dias":
                c["dur"] -= 1
                if c["dur"] > 0:
                    keep.append(c)
        npc["condicoes"] = keep
        lo = npc.get("local_override")
        if lo and lo.get("ate") and cal.parse(lo["ate"]) <= dt:
            npc.pop("local_override")
    lines += life.clocks_auto(save, "dia", dt)
    lines += life.expire(save, dt)
    lines += news.daily(save, dt)
    lines += city_event(save, dt)
    return lines


def weekly(save, dt):
    lines = ["── 🗓 Nova semana ──"]
    if save.has_player():
        life.weekly_upkeep(save)
    lines += life.clocks_auto(save, "semana", dt)
    # rivais e NPCs que crescem fora de cena
    for nid, tpl in npc_templates().items():
        if tpl.get("cresce") and not tpl.get("generico"):
            ent = save.get(nid)
            if ent.get("status") in ("morto", "preso"):
                continue
            frm = tpl["cresce"].get("de")
            if frm and cal.parse(frm) > dt:
                continue
            if not canon.flags_ok(save, tpl["cresce"]):
                continue
            ent["xp"] = max(ent.get("xp", 0), progression.xp_for_level(ent.get("nivel", 1))) + tpl["cresce"]["xp_semana"]
            while ent["nivel"] < tpl["cresce"].get("max_nivel", 20) and ent["xp"] >= progression.xp_for_level(ent["nivel"] + 1):
                ent["nivel"] += 1
                rules.refresh(ent)
                if tpl["cresce"].get("auto_atributo") and ent["nivel"] % 3 == 0:
                    a = tpl["cresce"]["auto_atributo"]
                    ent["atributos"][a] = ent["atributos"].get(a, 0) + 1
                if ent.get("quirk") and ent["nivel"] % 2 == 0:
                    q = ent["quirk"]
                    q["maestria"] = min(10, q.get("maestria", 1) + 1)
                    for e in q.get("efeitos", [])[:1]:
                        e["rank"] = max(e["rank"], min(q["maestria"] + 2, e["rank"] + 1))
                    rules.refresh(ent)
                lines.append(f"   📈🔒(GM) {ent['nome']} evoluiu fora de cena → nível {ent['nivel']}.")
    return lines


def weather(dt):
    t = table("clima")[cal.season(dt)]
    c = dice.pick(t)
    return c["txt"]


# ------------------------------------------------------------ encontros
def encounter(save, dt, act):
    if not save.has_player() or act == "sono" or save.player.get("status") != "ativo":
        return [], False
    loc = locations().get(save.world.get("local"), {})
    p = loc.get("perigo", 0.05) * life.ENCOUNTER_MULT.get(act, 1.0)
    if not dice.chance(p):
        return [], False
    tags = set(loc.get("tags", [])) | {"qualquer"}
    rt = social.relevance_tier(save)
    per = cal.period(dt)
    flags = save.world.get("flags", {})
    pool = [e for e in table("encontros")
            if tags & set(e.get("tags", ["qualquer"])) and rt >= e.get("relevancia_min", 0)
            and per in e.get("periodos", cal.PERIODS) and all(flags.get(f) for f in e.get("requer", []))
            and not any(flags.get(f) for f in e.get("bloqueado_por", []))]
    e = dice.pick(pool)
    if not e:
        return [], False
    out = [f"⚠️ ENCONTRO @ {loc.get('nome', '?')} ({cal.PERIOD_NAMES[per]}): {news._fill(e['txt'])}"]
    if e.get("gm"):
        out.append(f"   🔒(GM) {e['gm']}")
    save.log_roll(f"encounter {e['id']} @ {save.world.get('local')}")
    return out, e.get("interrompe", False)


def city_event(save, dt):
    if not dice.chance(0.35):
        return []
    e = dice.pick(table("eventos_cidade"))
    if not e:
        return []
    txt = news._fill(e["txt"])
    news.add(save, txt, "incidente", dt)
    return [f"🚨 {txt}"]


# --------------------------------------------------- rotinas e locais
def where(save, nid, dt=None):
    dt = dt or cal.now(save)
    try:
        ent = save.get(nid, materialize=False)
    except GameError:
        return None
    if ent.get("status") in ("morto", "preso", "desaparecido"):
        return ent["status"]
    lo = ent.get("local_override")
    if lo:
        return lo["local"]
    per = cal.period(dt)
    wd = dt.weekday()
    for r in ent.get("rotina", []):
        if r.get("de") and cal.parse(r["de"]) > dt:
            continue
        if r.get("ate") and cal.parse(r["ate"]) < dt:
            continue
        dias = r.get("dias", "todos")
        if (dias == "uteis" and wd > 4) or (dias == "fds" and wd < 5):
            continue
        if isinstance(dias, list) and cal.WD_KEYS[wd] not in dias:
            continue
        if cal.is_vacation(dt) and r.get("fora_ferias"):
            continue
        if not canon.flags_ok(save, r):
            continue
        if per in r.get("blocos", {}):
            return r["blocos"][per]
    return None


def here(save):
    w = save.world
    lid = w.get("local")
    loc = locations().get(lid, {"nome": lid, "descricao": "(local não catalogado)"})
    dt = cal.now(save)
    lines = [f"📍 {loc['nome']} — {cal.fmt(dt, countdown=False)}", f"   {loc.get('descricao', '')}",
             f"   🌦 {w.get('clima', '?')} | perigo {loc.get('perigo', 0):.2f} | {', '.join(loc.get('tags', []))}"]
    if loc.get("frequentadores"):
        lines.append(f"   👥 {loc['frequentadores'].get(cal.period(dt), loc['frequentadores'].get('padrao', ''))}")
    present = []
    ids = set(npc_templates()) | set(save.npcs)
    for nid in sorted(ids):
        tpl = npc_templates().get(nid, {})
        if tpl.get("generico"):
            continue
        if where(save, nid, dt) == lid:
            r = save.relations.get(nid, {})
            ent = save.get(nid, materialize=False)
            present.append(f"{ent.get('nome')} ({nid}){' — te conhece' if r.get('conhece') else ''}")
    lines.append("   🧍 NPCs aqui agora: " + (", ".join(present) if present else "nenhum NPC nomeado"))
    con = loc.get("conexoes", {})
    if con:
        lines.append("   🚶 saídas: " + ", ".join(f"{k} ({v}min)" for k, v in con.items()))
    return lines


def route(src, dst):
    locs = locations()
    if dst not in locs:
        raise GameError(f"Local desconhecido '{dst}'." + suggest(dst, locs))
    dist = {src: 0}
    heap = [(0, src)]
    while heap:
        d, u = heapq.heappop(heap)
        if u == dst:
            return d
        if d > dist.get(u, 1e9):
            continue
        for v, w in locs.get(u, {}).get("conexoes", {}).items():
            nd = d + w
            if nd < dist.get(v, 1e9):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    raise GameError(f"Sem rota conhecida de {src} para {dst}.")


def go(save, dst, minutos=None):
    src = save.world.get("local")
    if src == dst:
        return ["Você já está aí."] + here(save)
    mins = minutos or route(src, dst)
    p = save.player
    custo = 0
    if mins >= 40:
        custo = 200 if mins < 120 else 1500
    out = advance(save, mins, atividade="livre")
    stopped = any("AVANÇO INTERROMPIDO" in l for l in out)
    if stopped:
        return out + ["   (a viagem foi interrompida no caminho — o jogador ainda não chegou)"]
    save.world["local"] = dst
    if custo:
        p["ienes"] -= custo
        out.append(f"   🚆 transporte: -{custo}¥")
    return out + here(save)
