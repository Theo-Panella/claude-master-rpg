"""Timeline canônica com divergências (efeito borboleta).

Regras:
- Evento fora da presença do jogador: acontece na data e aplica efeitos (define, atualiza_npcs, manchete).
- Evento no local do jogador: o avanço para no horário exato; os efeitos ficam PENDENTES até
  `canon resolve <id>` (desfecho canônico) ou `canon resolve <id> --divergiu --flag X` (o jogador mudou o desfecho).
- Evento cujo pré-requisito depende de uma cena pendente espera a resolução (não é cancelado).
"""
from datetime import timedelta

from . import calendar_ as cal
from . import news
from .state import GameError, data


def events():
    return sorted(data("timeline"), key=lambda e: e["inicio"])


def _event(eid):
    for e in events():
        if e["id"] == eid:
            return e
    raise GameError(f"Evento '{eid}' não existe.")


def _done(save):
    return set(save.world.setdefault("eventos_ocorridos", [])) | set(save.world.setdefault("eventos_cancelados", []))


def pending_scene(save):
    return save.world.setdefault("eventos_em_cena", [])


def _pending_flags(save):
    """Flags que serão definidas por eventos em cena ainda não resolvidos."""
    out = set()
    for eid in pending_scene(save):
        out |= set(_event(eid).get("define", []))
    return out


def next_event_time(save, t, limit):
    """Horário do próximo evento pendente em (t, limit], para o avanço parar exatamente nele."""
    done = _done(save)
    best = None
    for e in events():
        if e["id"] in done:
            continue
        dt = cal.parse(e["inicio"])
        if t < dt <= limit and (best is None or dt < best):
            best = dt
    return best


def apply_effects(save, e):
    """Aplica define + atualiza_npcs. Retorna linhas para o mestre."""
    from . import rules
    flags = save.world.setdefault("flags", {})
    lines = []
    for f in e.get("define", []):
        flags[f] = True
    for upd in e.get("atualiza_npcs", []):
        try:
            ent = save.get(upd["npc"])
        except GameError:
            continue
        ent.update(upd.get("set", {}))
        rules.refresh(ent, full=upd.get("full", False))
        lines.append(f"   🔒(GM) ficha de {ent.get('nome')} atualizada pelo canon: {', '.join(upd.get('set', {}))}")
    return lines


def check(save, prev, t):
    """Processa eventos com data <= t ainda não processados. Retorna (linhas, interromper)."""
    lines, stop = [], False
    flags = save.world.setdefault("flags", {})
    done = _done(save)
    waiting = _pending_flags(save)
    for e in events():
        if e["id"] in done:
            continue
        dt = cal.parse(e["inicio"])
        if dt > t:
            continue
        blockers = [f for f in e.get("bloqueado_por", []) if flags.get(f)]
        missing = [f for f in e.get("requer", []) if not flags.get(f)]
        if not blockers and missing and all(f in waiting for f in missing):
            continue  # espera a resolução da cena que define o pré-requisito
        if blockers or missing:
            save.world["eventos_cancelados"].append(e["id"])
            lines.append(f"🦋 (GM) Evento canônico NÃO aconteceu: {e['titulo']} "
                         f"({'divergência: ' + ', '.join(blockers) if blockers else 'pré-requisito ausente: ' + ', '.join(missing)})."
                         + (f" Consequência: {e['se_cancelado']}" if e.get("se_cancelado") else ""))
            continue
        save.world["eventos_ocorridos"].append(e["id"])
        here = e.get("local") and e["local"] == save.world.get("local")
        if here:
            pending_scene(save).append(e["id"])
            lines.append(f"⚡ (GM) Canon acontece AQUI: {e['titulo']} @ {e.get('local')} — {e['descricao']}"
                         + (f" | nota: {e['gm_nota']}" if e.get("gm_nota") else ""))
            lines.append("   ⚡⚡ O JOGADOR ESTÁ NO LOCAL. Pare e narre a cena — o jogador pode interferir. "
                         "Efeitos canônicos (flags, fichas, manchete) estão PENDENTES.")
            lines.append(f"   Ao fim da cena: 'canon resolve {e['id']}' (desfecho canônico) ou "
                         f"'canon resolve {e['id']} --divergiu --flag <flag> --manchete \"...\"' (desfecho mudou)."
                         + (f" Flags que este evento definiria: {', '.join(e['define'])}." if e.get("define") else ""))
            stop = True
            continue
        lines += apply_effects(save, e)
        if e.get("visibilidade", "publica") == "publica" and e.get("manchete"):
            news.add(save, e["manchete"], "canon", dt)
            lines.append(f"📰 {e['manchete']}")
        lines.append(f"🔒 (GM) Canon acontece: {e['titulo']} @ {e.get('local', '?')} — {e['descricao']}"
                     + (f" | nota: {e['gm_nota']}" if e.get("gm_nota") else ""))
    return lines, stop


def resolve(save, eid, manchete=None, divergiu=False, flags=()):
    pend = pending_scene(save)
    if eid not in pend:
        raise GameError(f"Evento '{eid}' não está pendente de resolução. Pendentes: {', '.join(pend) or 'nenhum'}")
    pend.remove(eid)
    e = _event(eid)
    lines = []
    if divergiu:
        lines.append(f"🦋 Desfecho divergente de '{e['titulo']}': efeitos canônicos NÃO aplicados"
                     + (f" (não definidas: {', '.join(e['define'])})" if e.get("define") else "") + ".")
        for f in flags or ():
            lines += diverge(save, f, f"divergência em {eid}")
        if manchete:
            news.add(save, manchete, "jogador")
            lines.append(f"📰 {manchete}")
        if not flags:
            lines.append("   (dica: use --flag para bloquear eventos futuros que dependiam deste desfecho; "
                         "eventos que exigiam as flags acima serão cancelados no próximo avanço)")
    else:
        lines += apply_effects(save, e)
        txt = manchete or e.get("manchete")
        if txt and e.get("visibilidade", "publica") == "publica":
            news.add(save, txt, "canon")
            lines.append(f"📰 {txt}")
        lines.append(f"✔ '{e['titulo']}' resolvido com desfecho canônico.")
    return lines


def upcoming(save, days=14):
    now = cal.now(save)
    lim = now + timedelta(days=days)
    done = _done(save)
    lines = [f"🔮 (GM) Próximos eventos canônicos ({days} dias):"]
    for e in events():
        dt = cal.parse(e["inicio"])
        if e["id"] not in done and dt <= lim:
            blk = [f for f in e.get("bloqueado_por", []) if save.world.get("flags", {}).get(f)]
            late = " (AGUARDANDO cena pendente)" if dt <= now else ""
            lines.append(f"   {cal.fmt(dt, countdown=False)} — {e['titulo']} @ {e.get('local', '?')}"
                         f" [{e.get('visibilidade', 'publica')}]{' (BLOQUEADO por ' + ','.join(blk) + ')' if blk else ''}{late}")
    if len(lines) == 1:
        lines.append("   (nenhum)")
    return lines


def diverge(save, flag, desc):
    save.world.setdefault("flags", {})[flag] = True
    save.world.setdefault("divergencias", []).append({"data": save.world["data"], "flag": flag, "desc": desc})
    affected = [e["titulo"] for e in events() if flag in e.get("bloqueado_por", []) and e["id"] not in _done(save)]
    out = [f"🦋 DIVERGÊNCIA registrada: {flag} — {desc}"]
    if affected:
        out.append(f"   eventos futuros afetados: {', '.join(affected)}")
    return out


def flag(save, name, value=True):
    save.world.setdefault("flags", {})[name] = value
    return [f"🚩 flag {name} = {value}"]


def show_event(eid):
    return [f"{k}: {v}" for k, v in _event(eid).items()]


def flags_ok(save, spec):
    """Checa requer/bloqueado_por de qualquer dado (rotina, crescimento, rumor)."""
    flags = save.world.get("flags", {})
    return (all(flags.get(f) for f in spec.get("requer", []))
            and not any(flags.get(f) for f in spec.get("bloqueado_por", [])))
