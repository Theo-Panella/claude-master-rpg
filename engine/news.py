"""Notícias, rumores, feitos do jogador na mídia e Billboard Chart."""
from . import calendar_ as cal
from . import dice, social
from .state import data, table


def _fill(template, extra=None):
    names = table("nomes")
    pool = {
        "heroi": dice.pick([{"v": h} for h in names["herois_menores"]])["v"],
        "heroi_top": dice.pick([{"v": h} for h in names["herois_top"]])["v"],
        "bairro": dice.pick([{"v": b} for b in names["bairros"]])["v"],
        "vilao": dice.pick([{"v": v} for v in names["alcunhas_viloes"]])["v"],
        "sobrenome": dice.pick([{"v": s} for s in names["sobrenomes"]])["v"],
        "n": dice.randint(2, 9),
    }
    pool.update(extra or {})
    try:
        return template.format(**pool)
    except (KeyError, IndexError):
        return template


def add(save, txt, tipo="geral", dt=None):
    lst = save.world.setdefault("noticias", [])
    lst.append({"data": (dt and cal.fmt_iso(dt)) or save.world["data"], "txt": txt, "tipo": tipo})
    del lst[:-80]


def daily(save, dt):
    """Gera manchetes do dia, processa feitos do jogador e rumores. Retorna linhas para o mestre."""
    lines = []
    flags = save.world.get("flags", {})
    pool = [m for m in table("manchetes")
            if all(flags.get(f) for f in m.get("requer", [])) and not any(flags.get(f) for f in m.get("bloqueado_por", []))]
    for _ in range(dice.randint(1, 2)):
        m = dice.pick(pool)
        if m:
            txt = _fill(m["txt"])
            add(save, txt, m.get("tipo", "geral"), dt)
            lines.append(f"📰 {txt}")
    # feitos do jogador
    tier = social.relevance_tier(save)
    nome = save.player.get("nome", "?")
    for feito in save.world.pop("feitos", []):
        imp = feito.get("impacto", 1)
        if tier == 0 and imp < 3:
            if dice.chance(0.3 * imp):
                r = f"Alguém no bairro comenta: '{feito['txt']}' — ninguém sabe quem foi."
                save.world.setdefault("rumores", []).append({"txt": r, "verdade": True, "ouvido": False, "sobre_jogador": True})
                lines.append(f"   🔒(GM) virou rumor anônimo: {r}")
            continue
        if tier == 0:
            txt = f"Testemunhas relatam jovem não identificado: {feito['txt']}"
        elif tier == 1:
            txt = f"Blog do bairro: '{feito['txt']}' — moradores dizem que foi um tal de {nome.split()[0]}"
        else:
            txt = f"{nome}: {feito['txt']}"
        add(save, txt, "jogador", dt)
        lines.append(f"📰⭐ {txt}")
    # rumores
    if dice.chance(0.4):
        rpool = [r for r in table("rumores")
                 if all(flags.get(f) for f in r.get("requer", []))
                 and not any(flags.get(f) for f in r.get("bloqueado_por", [])) and r["txt"] not in
                 {x["txt"] for x in save.world.get("rumores", [])}]
        r = dice.pick(rpool)
        if r:
            save.world.setdefault("rumores", []).append({"txt": r["txt"], "verdade": r.get("verdade", False),
                                                         "ouvido": False, "gancho": r.get("gancho"),
                                                         "bloqueado_por": r.get("bloqueado_por", [])})
    return lines


def deed(save, txt, impacto=1):
    save.world.setdefault("feitos", []).append({"txt": txt, "impacto": impacto, "data": save.world["data"]})
    return [f"🗞 Feito registrado (impacto {impacto}). A mídia decide amanhã se isso importa — "
            f"relevância atual: {social.label(save.player.get('relevancia', 0), social.RELEVANCE_LABELS)}."]


def show(save, n=10, tipo=None):
    lst = [x for x in save.world.get("noticias", []) if not tipo or x["tipo"] == tipo]
    lines = ["📰 Últimas notícias:"]
    for x in lst[-n:]:
        lines.append(f"   [{x['data'][:10]}] {x['txt']}")
    if len(lines) == 1:
        lines.append("   (nada ainda)")
    return lines


def hear_rumor(save):
    flags = save.world.get("flags", {})
    unheard = [r for r in save.world.get("rumores", []) if not r["ouvido"]
               and not any(flags.get(f) for f in r.get("bloqueado_por", []))]
    if not unheard:
        return ["👂 Nenhum rumor novo circulando por aqui."]
    r = dice.pick(unheard)
    r["ouvido"] = True
    out = [f"👂 Rumor: “{r['txt']}”", f"   🔒(GM) verdadeiro: {'SIM' if r.get('verdade') else 'não'}"
           + (f" | gancho: {r['gancho']}" if r.get("gancho") else "")]
    return out


def billboard(save):
    bb = data("billboard")
    lines = [f"🏆 {bb['titulo']}"]
    for i, h in enumerate(bb["ranking"], 1):
        lines.append(f"   #{i:<2} {h}")
    p = save.player
    if p.get("licenca_pro"):
        pos = max(11, 400 - int(p.get("fama", 0) // 5))
        lines.append(f"   ...\n   #{pos} {p.get('nome_heroi') or p.get('nome')} (você)")
    else:
        lines.append("   (você não tem licença profissional — não aparece no ranking)")
    return lines
