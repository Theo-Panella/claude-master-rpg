"""Exames de admissão (U.A. e outras escolas): escrito + prático em fases + pontos de resgate ocultos."""
from . import dice, life, progression, quirks, rules
from .state import GameError, data

MAX_FASES = 5


def _cfg(escola):
    cfg = data("exam")["escolas"]
    if escola not in cfg:
        raise GameError(f"Escola desconhecida. Opções: {', '.join(cfg)}")
    return cfg[escola]


def start(save, escola="ua", forcar=False):
    cfg = _cfg(escola)
    flag = cfg["flag_inscricao"]
    if not save.world.get("flags", {}).get(flag) and not forcar:
        raise GameError(f"O jogador não está inscrito ({flag}). Sem inscrição, sem exame — o mundo não abre exceções. "
                        "(use --forcar só se a narrativa justificar)")
    corte = cfg["corte_base"] + dice.randint(1, 6) - 3
    save.world["exame"] = {"escola": escola, "escrito": None, "fases": 0, "vilao": 0, "resgate": 0, "corte": corte,
                           "log": []}
    return [f"📝 EXAME DE ADMISSÃO — {cfg['nome']}. {cfg['descricao']}",
            f"   🔒(GM) nota de corte deste ano: {corte} pontos (oculta do jogador). Pontos de resgate são secretos "
            f"(atribua com 'exam resgate N' quando o jogador ajudar outros candidatos)."]


def _state(save):
    ex = save.world.get("exame")
    if not ex:
        raise GameError("Nenhum exame em andamento. Use: exam start --escola ua")
    return ex


def written(save):
    ex = _state(save)
    if ex["escrito"] is not None:
        raise GameError("Prova escrita já feita.")
    notas = save.player.get("vida", {}).get("notas", 50)
    b = int((notas - 50) // 10)
    out, r = rules.check(save, "player", skill="investigacao", a="INT", dc=_cfg(ex["escola"])["cd_escrito"], bonus_=b,
                         label=f"Prova escrita (notas {notas:.0f} → {b:+d})")
    ex["escrito"] = r["sucesso"] or r["grau"] == "por_pouco"
    out.append(f"   📄 Escrita: {'APROVADO' if ex['escrito'] else 'REPROVADO'} (resultado só sai junto com o final)")
    return out


def phase(save, skill="luta", a=None, push=0, pu=False, tech=None, abordagem=""):
    ex = _state(save)
    if ex["fases"] >= MAX_FASES:
        raise GameError("O tempo do exame prático acabou.")
    p = save.player
    lines = [f"⏱ Fase {ex['fases'] + 1}/{MAX_FASES} do exame prático{' — ' + abordagem if abordagem else ''}"]
    rank = 0
    if quirks.has_quirk(p):
        ef = "dano" if rules.quirk_rank(p, "dano") else "fortalecimento" if rules.quirk_rank(p, "fortalecimento") else None
        if ef or tech:
            ql, rank, _, _ = quirks.use(save, "player", ef or "dano", push=push, pu=pu, tech=tech)
            lines += ql
    dc = 14 + ex["fases"]  # a concorrência por robôs aumenta a cada fase
    out, r = rules.check(save, "player", skill=skill, a=a, dc=dc, bonus_=rank, label="Destruir robôs-vilão")
    lines += out
    pts = 0
    if r["sucesso"]:
        pts = 2 * (1 + r["margem"] // 3) + rank
        if r["grau"] == "critico":
            pts *= 2
    elif r["grau"] == "por_pouco":
        pts = 1
    ex["vilao"] += pts
    ex["fases"] += 1
    ex["log"].append({"fase": ex["fases"], "pts": pts, "grau": r["grau"]})
    v = life.vida(save)
    v["fadiga"] = min(100, v["fadiga"] + 6)
    lines.append(f"   🤖 +{pts} pontos de vilão (total {ex['vilao']}). Fadiga +6.")
    if ex["fases"] == 4:
        lines.append("   🔒(GM) MOMENTO DO ROBÔ ZERO: o gigante de 0 pontos surge agora. Alguém fica preso nos escombros. "
                     "O que o jogador fizer aqui define os pontos de resgate.")
    return lines


def rescue(save, n, motivo=""):
    ex = _state(save)
    ex["resgate"] = max(0, min(70, ex["resgate"] + n))
    return [f"   🔒(GM) +{n} pontos de resgate{' (' + motivo + ')' if motivo else ''} → {ex['resgate']}"]


def result(save):
    ex = _state(save)
    cfg = _cfg(ex["escola"])
    if ex["escrito"] is None:
        raise GameError("Falta a prova escrita (exam escrito).")
    total = ex["vilao"] + ex["resgate"]
    flags = save.world.setdefault("flags", {})
    lines = [f"📬 RESULTADO — {cfg['nome']}: vilão {ex['vilao']} + resgate {ex['resgate']} = {total} "
             f"(corte {ex['corte']}) · escrita {'ok' if ex['escrito'] else 'reprovada'}"]
    st = save.player.setdefault("stats", {})
    if total >= ex["corte"] and ex["escrito"]:
        flags[cfg["flag_aprovado"]] = True
        rank = max(1, 1 + max(0, 77 - total) // 3)
        lines.append(f"   🎉 APROVADO no {cfg['curso']}! Posição aproximada: #{min(rank, cfg['vagas'])} de {cfg['vagas']}.")
        st["aprovado_exame"] = 1
        lines.append("   (mestre: conclua a missão principal relacionada, ex.: quest done meta_ua)")
        lines += progression.add_xp(save, 150, "heroismo", "aprovação no exame")
    elif ex["escrito"] and cfg.get("flag_alternativa"):
        flags[cfg["flag_alternativa"]] = True
        lines.append(f"   😐 Não alcançou a nota do curso heroico. Oferta: {cfg['alternativa']}.")
        lines += progression.add_xp(save, 60, "estudo", "exame")
    else:
        flags[cfg["flag_reprovado"]] = True
        lines.append("   ❌ REPROVADO. O mundo segue. Outras portas ainda existem — mas nenhuma vai bater na sua.")
        lines += progression.add_xp(save, 40, "heroismo", "exame (experiência amarga)")
    save.world.setdefault("exames_feitos", []).append(dict(ex, total=total))
    save.world.pop("exame")
    return lines
