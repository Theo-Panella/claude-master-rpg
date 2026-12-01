#!/usr/bin/env python
"""PLUS ULTRA — motor de RPG de My Hero Academia para ser mestrado pelo Claude Code.

Uso: python engine/mha.py <comando> [subcomando] [opções]   (python engine/mha.py -h)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import calendar_ as cal  # noqa: E402
from engine import (canon, character, combat, exam, life, news, npcs, progression, quirks, rules,  # noqa: E402
                    social, world)
from engine.state import SAVES, GameError, Save, data, load_json, locations, set_current_slot, write_json  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass


# ======================================================================= handlers
def h_new_game(a):
    slot = a.slot_new or a.slot or "main"
    d = SAVES / slot
    if (d / "world.json").exists() and not a.overwrite:
        raise GameError(f"Slot '{slot}' já existe. Use --overwrite para apagar (um backup será feito) ou outro --slot.")
    if (d / "world.json").exists():
        Save(slot).backup("antes-de-sobrescrever")
        for f in d.glob("*.json"):
            f.unlink()
        for f in ("journal.md", "rolls.log"):
            if (d / f).exists():
                (d / f).unlink()
    c = data("campanha")
    s = Save(slot, must_exist=False)
    s.world = {"data": c["inicio"], "local": c["local_inicial"], "clima": "", "flags": {}, "divergencias": [],
               "eventos_ocorridos": [], "eventos_cancelados": [], "noticias": [], "rumores": [], "relogios": [],
               "oportunidades": [], "agenda": json.loads(json.dumps(c["agenda_padrao"])),
               "financas": {"renda_mensal": 0, "custos_mensais": 0, "emprego": None}, "hardcore": bool(a.hardcore),
               "misterios": [], "pendencias_mestre": []}
    s.world["clima"] = world.weather(cal.now(s))
    s.player, s.npcs, s.quests, s.combat, s.relations = {}, {}, [], {}, {}
    d.mkdir(parents=True, exist_ok=True)
    s.save()
    (d / "journal.md").write_text(f"# Diário da campanha — slot {slot}\n\n", encoding="utf-8")
    set_current_slot(slot)
    return [f"🌍 Novo mundo criado no slot '{slot}'{' (HARDCORE: morte permanente)' if a.hardcore else ''}.",
            f"   {cal.fmt(cal.now(s))}", "   Próximo passo: /novo-personagem (char create --from ficha.json)"]


def h_load(a):
    Save(a.slot)
    set_current_slot(a.slot)
    return [f"💾 Slot ativo: {a.slot}"]


def h_slots(a):
    out = ["💾 Slots:"]
    for d in sorted(p for p in SAVES.iterdir() if p.is_dir()) if SAVES.exists() else []:
        if (d / "world.json").exists():
            pl = load_json(d / "player.json", {})
            w = load_json(d / "world.json", {})
            out.append(f"   {d.name:<12} {pl.get('nome', '(sem personagem)'):<24} nv {pl.get('nivel', '-')} · {w.get('data', '')}")
    return out


def h_backup(a, s):
    return [f"💾 Backup salvo em {s.backup()}"]


def h_char(a, s):
    ficha = load_json(a.from_)
    if a.sub == "validate":
        errs, notes = character.validate(ficha)
        return (["✅ Ficha válida."] + notes) if not errs else ["❌ Problemas:"] + [f"   - {e}" for e in errs]
    out = character.create(s, ficha)
    journal_add(s, f"Personagem criado: {s.player['nome']}. {ficha.get('resumo', '')}")
    return out


def h_sheet(a, s):
    return character.sheet(s, a.who, gm=a.gm)


def h_status(a, s):
    return character.status(s)


def h_hud(a, s):
    if not s.has_player():
        return ["[MHA] Jogo sem personagem — conduza /novo-personagem."]
    dt = cal.now(s)
    loc = locations().get(s.world.get("local"), {}).get("nome", s.world.get("local"))
    out = [f"[MHA·estado atual] {cal.fmt(dt)} | 📍 {loc} | {s.world.get('clima', '')}",
           f"[MHA·{s.player['nome']}] {character.hud(s)} | fadiga {s.player['vida'].get('fadiga', 0):.0f} "
           f"estresse {s.player['vida'].get('estresse', 0):.0f} | {s.player.get('ienes', 0)}¥"]
    if a.gm:
        alerts = []
        if s.combat.get("ativo"):
            alerts.append(f"COMBATE ATIVO (turno de {s.get(combat.current_id(s)).get('nome')})")
        if s.world.get("exame"):
            alerts.append("EXAME EM ANDAMENTO")
        if s.world.get("eventos_em_cena"):
            alerts.append("CENA CANÔNICA PENDENTE: " + ", ".join(s.world["eventos_em_cena"]) + " → canon resolve")
        if s.player.get("status") != "ativo":
            alerts.append(f"jogador {s.player.get('status')} (avance com --atividade sono até acordar)")
        for c in s.world.get("relogios", []):
            if not c["completo"] and c["preenchidos"] >= c["segmentos"] - 1:
                alerts.append(f"relógio quase cheio: {c['nome']}")
        up = canon.upcoming(s, 1)[1:]
        if up and "(nenhum)" not in up[0]:
            alerts.append("canon <24h: " + "; ".join(x.strip() for x in up))
        if s.world.get("pendencias_mestre"):
            alerts.append("pendências: " + " | ".join(s.world["pendencias_mestre"]))
        if alerts:
            out.append("[MHA·alertas do mestre] " + " || ".join(alerts))
    return out


def h_recap(a, s):
    if not s.has_player():
        return ["🎲 PLUS ULTRA — mundo criado, mas sem personagem. Conduza /novo-personagem."]
    out = ["════════ RECAP — PLUS ULTRA ════════"] + character.status(s)
    out += life.quest_list(s)
    out += life.clock_list(s, gm=a.gm)
    out += [l for l in life.opp_list(s, gm=a.gm)]
    jp = s.journal_path()
    if jp.exists():
        entries = jp.read_text(encoding="utf-8").split("\n### ")[1:]
        out.append("📓 Últimas cenas:")
        for e in entries[-a.n:]:
            out.append("   ### " + e.strip().replace("\n", "\n   "))
    out += news.show(s, 5)
    if a.gm:
        out += canon.upcoming(s, 7)
        if s.world.get("misterios"):
            out.append("🔒 Mistérios plantados: " + " | ".join(m["txt"] for m in s.world["misterios"] if not m.get("revelado")))
        if s.world.get("pendencias_mestre"):
            out.append("📌 Pendências do mestre: " + " | ".join(s.world["pendencias_mestre"]))
        if s.combat.get("ativo"):
            out += combat.status(s)
    return out


def h_roll(a, s):
    r = __import__("engine.dice", fromlist=["roll"]).roll(a.expr)
    s.log_roll(f"roll {a.expr} = {r['total']} ({a.label or ''})")
    return [f"🎲 {a.label + ': ' if a.label else ''}{r['texto']} = {r['total']}"]


def h_check(a, s):
    out, _ = rules.check(s, a.who, a.skill, a.attr, a.dc, a.adv, a.dis, a.bonus, a.label, a.vs, a.efeito)
    return out


def h_contest(a, s):
    out, _ = rules.contest(s, a.a, a.b, a.adv_a, a.dis_a, a.adv_b, a.dis_b)
    return out


def h_quirk(a, s):
    if a.sub == "info":
        return [quirks.describe(s.get(a.who))] + [f"   efeitos possíveis: {k} — {v}" for k, v in quirks.EFFECTS.items()]
    if a.sub == "use":
        out, rank, ef, t = quirks.use(s, a.who, a.efeito, a.push, a.pu, a.tech)
        return [f"🧬 {s.get(a.who).get('nome')} usa o quirk ({ef}{' / ' + t['nome'] if t else ''}) — rank efetivo {rank}"] + out
    if a.sub == "overload":
        return quirks.add_overload(s, a.who, a.n)


def h_combat(a, s):
    sub = a.sub
    if sub == "start":
        return combat.start(s, a.enemies, a.allies or [], a.surpresa)
    if sub == "attack":
        return combat.attack(s, a.who, a.target, a.skill, a.attr, a.efeito, a.tech, a.push, a.pu, a.adv, a.dis, a.bonus, a.extra)
    if sub == "control":
        return combat.control(s, a.who, a.target, a.cond, a.dur, a.push, a.pu, a.tech)
    if sub == "act":
        return combat.act(s, a.who, a.acao, a.dc)
    if sub == "next":
        return combat.next_turn(s)
    if sub == "status":
        return combat.status(s)
    if sub == "end":
        return combat.end(s, a.resultado, a.xp)


def h_damage(a, s):
    from engine import dice
    r = dice.roll(a.expr)
    return [f"🎲 {r['texto']} = {r['total']}"] + quirks.apply_damage(s, a.target, r["total"], a.source or "", a.ignore_rd)


def h_heal(a, s):
    from engine import dice
    r = dice.roll(a.expr)
    return [f"🎲 {r['texto']} = {r['total']}"] + quirks.heal(s, a.target, r["total"], a.source or "")


def h_cond(a, s):
    ent = s.get(a.target)
    if a.sub == "add":
        return [f"🔖 {ent.get('nome')}: {rules.add_condition(ent, a.cond, a.dur, a.unidade)}"
                + (f" por {a.dur} {a.unidade}" if a.dur else " (até ser removida)")]
    if a.sub == "list":
        db = rules.conditions_db()
        return [f"   {k:<16} {v['nome']:<18} {v['descricao']}" for k, v in db.items()]
    return [f"🔖 {ent.get('nome')}: {'removida' if rules.remove_condition(ent, a.cond) else 'não tinha'} '{a.cond}'"]


def h_pu(a, s):
    ent = s.get(a.who)
    pu = ent["plus_ultra"]
    if a.sub == "gain":
        pu["atual"] = min(pu["max"], pu["atual"] + a.n)
        return [f"🔥 +{a.n} Plus Ultra ({a.reason}) → {pu['atual']}/{pu['max']}"]
    if pu["atual"] < a.n:
        raise GameError("Pontos Plus Ultra insuficientes.")
    pu["atual"] -= a.n
    s.log_roll(f"PU use {a.n} ({a.reason})")
    return [f"🔥 PLUS ULTRA! -{a.n} PU ({a.reason}) → {pu['atual']}/{pu['max']} "
            "(reroll, vantagem, ou ignorar uma penalidade/condição neste teste)"]


def h_xp(a, s):
    return progression.add_xp(s, a.n, a.cat, a.reason or "", a.who)


def h_spend(a, s):
    extra = a.desc
    if a.kind == "tecnica":
        extra = {"nome": a.nome, "efeito": a.efeito, "bonus": a.bonus, "area": a.area, "descricao": a.desc or "",
                 "pericia": a.pericia}
        if not a.nome or not a.efeito:
            raise GameError("tecnica exige --nome e --efeito")
    return progression.spend(s, a.kind, a.target or (a.nome or ""), extra)


def h_maestria(a, s):
    return [f"🧬 +{a.horas}h de progresso de maestria ({a.reason})"] + quirks.train(s, "player", a.horas)


def h_achieve(a, s):
    if a.sub == "grant":
        return progression.grant(s, a.id)
    have = set(s.player.get("conquistas", []))
    return ["🏆 Conquistas:"] + [f"   {'✅' if x['id'] in have else '⬜'} {x['nome']} — {x['descricao']}"
                                for x in data("achievements") if x["id"] in have or not x.get("secreta")]


def h_talents(a, s):
    have = set(s.player.get("talentos", []))
    return ["🎖 Talentos:"] + [f"   {'✅' if t['id'] in have else '  '} {t['id']:<24} {t['nome']:<26} {t['descricao']}"
                              + (f" [req: {t['requisitos']}]" if t.get("requisitos") else "") for t in data("talents")]


def h_honor(a, s):
    return social.honor_add(s, a.n, a.reason, a.coerente)


def h_fame(a, s):
    return social.fame_add(s, a.n, a.reason, "fama")


def h_infamy(a, s):
    return social.fame_add(s, a.n, a.reason, "infamia")


def h_relevance(a, s):
    return social.relevance_add(s, a.n, a.reason)


def h_rep(a, s):
    if a.sub == "show":
        return social.rep_show(s)
    return social.rep_add(s, a.faction, a.n, a.reason)


def h_rel(a, s):
    if a.sub == "add":
        return social.rel_add(s, a.npc, a.n, a.memory)
    if a.sub == "meet":
        return social.rel_meet(s, a.npc, a.how)
    if a.sub == "know":
        return social.rel_know(s, a.npc, a.fact)
    if a.sub == "state":
        return social.rel_state(s, a.npc, a.estado)
    if a.sub == "show":
        return social.rel_show(s, a.npc)
    return social.rel_list(s)


def h_npc(a, s):
    sub = a.sub
    if sub == "show":
        return npcs.show(s, a.id, gm=True)
    if sub == "list":
        return npcs.list_(s, a.filtro)
    if sub == "create":
        if a.from_:
            return npcs.create_from(s, load_json(a.from_))
        if not a.id or not a.nome:
            raise GameError("npc create exige --id e --nome (ou --from arquivo.json)")
        return npcs.create(s, a.id, a.nome, a.tier, a.nivel, a.papel or "", a.attrs, a.quirk_nome, a.quirk_desc, a.efeitos,
                           a.personalidade or "", a.objetivos or "", a.local)
    if sub == "gen":
        return npcs.gen(s, a.molde, a.nome)
    if sub == "set":
        return npcs.set_(s, a.id, a.campo, a.valor, a.ate)
    if sub == "where":
        loc = world.where(s, a.id)
        return [f"📍 {s.get(a.id, materialize=False).get('nome')}: {locations().get(loc, {}).get('nome', loc) if loc else 'desconhecido'}"]


def h_time(a, s):
    if a.sub == "now":
        return [f"🕒 {cal.fmt(cal.now(s))}"]
    mins = cal.parse_duration(a.dur, cal.now(s))
    if mins > 60 * 24 * 31:
        raise GameError("Avanço máximo de 31 dias por comando (o mundo precisa ser narrado).")
    if s.world.get("eventos_em_cena"):
        raise GameError(f"Há cena canônica pendente ({', '.join(s.world['eventos_em_cena'])}). "
                        "Resolva com 'canon resolve <id>' antes de avançar o tempo.")
    note = []
    if not a.atividade and not a.agenda and mins > 6 * 60:
        a.agenda = True
        note = ["   (avanço longo sem --atividade: usando a agenda semanal — a vida segue a rotina)"]
    out = world.advance(s, mins, a.atividade, a.agenda, not a.no_interrupt)
    out = out[:1] + note + out[1:]
    if mins > 3 * 24 * 60 and not a.verbose:
        noise = ("📰 ", "🚨", "   🌦", "── 📅")
        n_news = sum(1 for l in out if l.startswith(("📰 ", "🚨")))
        out = [l for l in out if not l.startswith(noise)]
        out.append(f"   ({n_news} manchetes/incidentes gerados no período — 'news show' para ler; --verbose para ver tudo)")
    if mins >= 60 * 24:
        s.backup(f"auto-{cal.now(s):%Y%m%d-%H%M}")
    return out


def h_go(a, s):
    return world.go(s, a.dest, a.min)


def h_here(a, s):
    return world.here(s)


def h_agenda(a, s):
    if a.sub == "set":
        return life.agenda_set(s, a.dias, a.bloco, a.atividade)
    if a.sub == "local":
        if not (a.dias and a.bloco):
            raise GameError("uso: agenda local <atividade> <local>")
        return life.agenda_set_location(s, a.dias, a.bloco)
    return life.agenda_show(s)


def h_job(a, s):
    f = life.finance(s)
    if a.sub == "quit":
        old = f.get("emprego")
        f["emprego"] = None
        return [f"💼 Saiu do emprego{': ' + old['nome'] if old else ''}."]
    f["emprego"] = {"nome": a.nome, "local": a.local, "pagamento_hora": a.salario, "limite_semana": a.limite}
    return [f"💼 Emprego: {a.nome} @ {a.local} — {a.salario}¥/h, até {a.limite}h pagas por semana "
            "(use a atividade 'trabalho' na agenda)"]


def h_money(a, s):
    return life.money(s, a.n, a.reason)


def h_finance(a, s):
    f = life.finance(s)
    if a.sub == "set":
        if a.renda is not None:
            f["renda_mensal"] = a.renda
        if a.custos is not None:
            f["custos_mensais"] = a.custos
    return [f"💴 Renda mensal {f['renda_mensal']}¥ · custos {f['custos_mensais']}¥ · emprego: "
            f"{f['emprego']['nome'] + ' ' + str(f['emprego']['pagamento_hora']) + '¥/h' if f.get('emprego') else 'nenhum'} · "
            f"saldo {s.player.get('ienes', 0)}¥"]


def h_clock(a, s):
    if a.sub == "add":
        return life.clock_add(s, a.id, a.nome, a.seg, a.avanca, a.prazo, a.ao_completar or "", a.visivel)
    if a.sub == "tick":
        return life.clock_tick(s, a.id, a.n, a.reason or "")
    if a.sub == "remove":
        s.world["relogios"] = [c for c in s.world.get("relogios", []) if c["id"] != a.id]
        return [f"⏳ relógio '{a.id}' removido"]
    if a.sub == "reveal":
        for c in s.world.get("relogios", []):
            if c["id"] == a.id:
                c["visivel"] = True
                return [f"👁 O jogador agora percebe: {c['nome']}"]
        raise GameError("Relógio não existe.")
    return life.clock_list(s, gm=True)


def h_opp(a, s):
    if a.sub == "add":
        return life.opp_add(s, a.id, a.titulo, a.prazo, a.desc or "", not a.oculta, a.define, a.custo,
                            a.custo_mensal, a.abre)
    if a.sub == "take":
        return life.opp_take(s, a.id)
    if a.sub == "reveal":
        return life.opp_reveal(s, a.id)
    return life.opp_list(s, gm=True)


def h_quest(a, s):
    sub = a.sub
    if sub == "add":
        return life.quest_add(s, a.id, a.titulo, a.tipo, a.prazo, a.obj or [], a.xp, a.ienes, a.falha or "")
    if sub == "obj":
        return life.quest_obj(s, a.id, a.idx)
    if sub == "done":
        return life.quest_done(s, a.id, a.cat)
    if sub == "fail":
        return life.quest_fail(s, a.id, a.reason or "")
    if sub == "accept":
        return life.quest_accept(s, a.id)
    return life.quest_list(s, a.all)


def h_contract(a, s):
    return life.contract_gen(s, a.caminho, a.n)


def h_news(a, s):
    if a.sub == "deed":
        return news.deed(s, a.txt, a.impacto)
    if a.sub == "add":
        if not a.txt:
            raise GameError('uso: news add "manchete"')
        news.add(s, a.txt, "mestre")
        return [f"📰 {a.txt}"]
    if a.sub == "billboard":
        return news.billboard(s)
    if a.sub == "rumor":
        return news.hear_rumor(s)
    return news.show(s, a.n)


def h_canon(a, s):
    if a.sub == "upcoming":
        return canon.upcoming(s, a.dias)
    if a.sub == "diverge":
        return canon.diverge(s, a.flag, a.desc)
    if a.sub == "flag":
        return canon.flag(s, a.name, not a.off)
    if a.sub == "event":
        return canon.show_event(a.id)
    if a.sub == "resolve":
        if not a.name:
            raise GameError("uso: canon resolve <id> [--divergiu --flag X ... --manchete TEXTO]")
        return canon.resolve(s, a.name, a.manchete, a.divergiu, a.flag_ or [])
    done = set(s.world.get("eventos_ocorridos", []))
    canc = set(s.world.get("eventos_cancelados", []))
    return ["📜 Timeline:"] + [f"   {'✔' if e['id'] in done else '✖' if e['id'] in canc else '·'} {e['inicio'][:10]} "
                              f"{e['id']:<26} {e['titulo']}" for e in canon.events()]


def h_exam(a, s):
    if a.sub == "start":
        return exam.start(s, a.escola, a.forcar)
    if a.sub == "escrito":
        return exam.written(s)
    if a.sub == "fase":
        return exam.phase(s, a.skill, a.attr, a.push, a.pu, a.tech, a.abordagem or "")
    if a.sub == "resgate":
        return exam.rescue(s, a.n, a.motivo or "")
    return exam.result(s)


def journal_add(s, txt):
    with open(s.journal_path(), "a", encoding="utf-8") as f:
        f.write(f"\n### [{cal.fmt(cal.now(s), countdown=False)}]\n{txt.strip()}\n")


def h_journal(a, s):
    if a.sub == "add":
        journal_add(s, a.txt)
        return ["📓 Cena registrada no diário."]
    p = s.journal_path()
    entries = p.read_text(encoding="utf-8").split("\n### ")[1:] if p.exists() else []
    return ["📓 Diário:"] + ["### " + e.strip() for e in entries[-a.n:]]


def h_inv(a, s):
    sub = a.sub
    if sub == "add":
        return npcs.inv_add(s, a.id, a.qtd)
    if sub == "remove":
        return npcs.inv_remove(s, a.id, a.qtd)
    if sub == "use":
        return npcs.inv_use(s, a.id, a.target)
    if sub == "equip":
        return npcs.inv_equip(s, a.id, True)
    if sub == "unequip":
        return npcs.inv_equip(s, a.id, False)
    if sub == "catalog":
        return [f"   {i['id']:<22} {i['nome']:<30} {i['preco']:>7}¥ [{i['tipo']}] {i.get('descricao', '')}" for i in data("items")]
    db = npcs.items_db()
    inv = s.player.get("inventario", [])
    if not inv:
        return ["🎒 Inventário vazio."]
    return ["🎒 Inventário:"] + [f"   {i['id']:<22} {db.get(i['id'], {}).get('nome', i['id']):<30} x{i.get('qtd', 1)}"
                                 f"{' (equipado)' if i.get('equipado') else ''}" for i in inv]


def h_shop(a, s):
    return npcs.shop(s)


def h_buy(a, s):
    return npcs.buy(s, a.id, a.qtd)


PLAYER_FIELDS = {"caminho": str, "escola": str, "nome_heroi": str, "licenca_pro": lambda v: v.lower() in ("1", "true", "sim"),
                 "alias": str, "local": str}


def h_player(a, s):
    if a.campo not in PLAYER_FIELDS:
        raise GameError(f"Campo não alterável. Use: {', '.join(PLAYER_FIELDS)}")
    if a.campo == "local":
        if a.valor not in locations():
            raise GameError("Local desconhecido.")
        s.world["local"] = a.valor
        return [f"📍 Jogador posicionado em {locations()[a.valor]['nome']} (sem passagem de tempo)"]
    s.player[a.campo] = PLAYER_FIELDS[a.campo](a.valor)
    if a.campo == "caminho":
        s.player.setdefault("historico_caminhos", []).append({"data": s.world["data"], "caminho": a.valor})
    return [f"✏ {a.campo} = {s.player[a.campo]}"]


def h_pendencia(a, s):
    pend = s.world.setdefault("pendencias_mestre", [])
    if a.sub == "done":
        if a.idx is None or not 0 <= a.idx < len(pend):
            raise GameError("Índice inválido (pendencia list).")
        return [f"✔ pendência resolvida: {pend.pop(a.idx)}"]
    if a.sub == "add":
        pend.append(a.txt)
        return [f"📌 pendência: {a.txt}"]
    return ["📌 Pendências do mestre:"] + [f"   {i}. {p}" for i, p in enumerate(pend)] if pend else ["📌 Nenhuma pendência."]


def h_locations(a, s):
    return ["🗺 Locais:"] + [f"   {l['id']:<22} {l['nome']:<34} perigo {l.get('perigo', 0):.2f}  {', '.join(l.get('tags', []))}"
                            for l in data("locations")]


# ======================================================================= parser
def pos_int(v):
    try:
        n = int(v)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{v!r} não é um número inteiro")
    if n <= 0:
        raise argparse.ArgumentTypeError("precisa ser um inteiro positivo (o mundo não aceita atalhos)")
    return n


def nonneg_int(v):
    n = int(v)
    if n < 0:
        raise argparse.ArgumentTypeError("não pode ser negativo")
    return n


def build():
    P = argparse.ArgumentParser(prog="mha", description="Motor do RPG PLUS ULTRA (My Hero Academia)")
    P.add_argument("--slot", help="slot de save (padrão: o ativo)")
    sp = P.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, ro=False, nosave=False, **kw):
        p = sp.add_parser(name, **kw)
        p.set_defaults(fn=fn, ro=ro, nosave=nosave)
        return p

    def subs(p):
        return p.add_subparsers(dest="sub", required=True)

    p = cmd("new-game", h_new_game, nosave=True, help="cria um mundo novo")
    p.add_argument("--slot", dest="slot_new")
    p.add_argument("--hardcore", action="store_true")
    p.add_argument("--overwrite", action="store_true")
    p = cmd("load", h_load, nosave=True, help="troca o slot ativo")
    p.add_argument("slot")
    cmd("slots", h_slots, nosave=True)
    cmd("backup", h_backup, ro=True)

    p = cmd("char", h_char, help="criação de personagem")
    p.add_argument("sub", choices=["create", "validate"])
    p.add_argument("--from", dest="from_", required=True)
    p = cmd("sheet", h_sheet, ro=True, help="ficha completa")
    p.add_argument("who", nargs="?", default="player")
    p.add_argument("--gm", action="store_true")
    cmd("status", h_status, ro=True)
    p = cmd("hud", h_hud, ro=True)
    p.add_argument("--gm", action="store_true")
    p = cmd("recap", h_recap, ro=True)
    p.add_argument("--gm", action="store_true")
    p.add_argument("--n", type=int, default=5)
    cmd("here", h_here, ro=True, help="onde estou, quem está aqui")
    cmd("locations", h_locations, ro=True)

    p = cmd("roll", h_roll, help="rolagem livre")
    p.add_argument("expr")
    p.add_argument("--label")
    p = cmd("check", h_check, help="teste: d20+atributo+perícia vs CD")
    p.add_argument("who")
    p.add_argument("--skill")
    p.add_argument("--attr")
    p.add_argument("--dc", type=int, default=15)
    p.add_argument("--adv", action="store_true")
    p.add_argument("--dis", action="store_true")
    p.add_argument("--bonus", type=int, default=0)
    p.add_argument("--vs", help="id do oponente (aplica diferença de tier)")
    p.add_argument("--efeito", help="efeito do quirk que ajuda (sensorial, mobilidade, utilidade...)")
    p.add_argument("--label")
    p = cmd("contest", h_contest, help="teste resistido: id:ATTR[:pericia] vs id:ATTR[:pericia]")
    p.add_argument("a")
    p.add_argument("b")
    for f in ("--adv-a", "--dis-a", "--adv-b", "--dis-b"):
        p.add_argument(f, action="store_true")

    p = cmd("quirk", h_quirk)
    q = subs(p)
    x = q.add_parser("info")
    x.add_argument("who", nargs="?", default="player")
    x = q.add_parser("use")
    x.add_argument("--who", default="player")
    x.add_argument("--efeito", default="utilidade")
    x.add_argument("--push", type=int, default=0)
    x.add_argument("--pu", action="store_true")
    x.add_argument("--tech")
    x = q.add_parser("overload")
    x.add_argument("who")
    x.add_argument("n", type=int)

    p = cmd("combat", h_combat)
    q = subs(p)
    x = q.add_parser("start")
    x.add_argument("--enemies", nargs="+", required=True)
    x.add_argument("--allies", nargs="*")
    x.add_argument("--surpresa", choices=["aliado", "inimigo"])
    x = q.add_parser("attack")
    x.add_argument("--who", default="player")
    x.add_argument("--target", required=True)
    x.add_argument("--skill", default="luta")
    x.add_argument("--attr")
    x.add_argument("--efeito", choices=["dano", "fortalecimento"])
    x.add_argument("--tech")
    x.add_argument("--push", type=int, default=0)
    x.add_argument("--pu", action="store_true")
    x.add_argument("--adv", action="store_true")
    x.add_argument("--dis", action="store_true")
    x.add_argument("--bonus", type=int, default=0)
    x.add_argument("--extra", help="dano extra situacional, ex.: 1d6")
    x = q.add_parser("control")
    x.add_argument("--who", default="player")
    x.add_argument("--target", required=True)
    x.add_argument("--cond", required=True)
    x.add_argument("--dur", type=int, default=2)
    x.add_argument("--push", type=int, default=0)
    x.add_argument("--pu", action="store_true")
    x.add_argument("--tech")
    x = q.add_parser("act")
    x.add_argument("--who", default="player")
    x.add_argument("--acao", required=True, choices=list(combat.ACTIONS))
    x.add_argument("--dc", type=int)
    q.add_parser("next")
    q.add_parser("status")
    x = q.add_parser("end")
    x.add_argument("--resultado", required=True, choices=["vitoria", "derrota", "fuga", "interrompido"])
    x.add_argument("--xp", type=nonneg_int)

    p = cmd("damage", h_damage)
    p.add_argument("target")
    p.add_argument("expr")
    p.add_argument("--source")
    p.add_argument("--ignore-rd", action="store_true")
    p = cmd("heal", h_heal)
    p.add_argument("target")
    p.add_argument("expr")
    p.add_argument("--source")
    p = cmd("cond", h_cond, help="condições")
    q = subs(p)
    x = q.add_parser("add")
    x.add_argument("target")
    x.add_argument("cond")
    x.add_argument("--dur", type=int)
    x.add_argument("--unidade", default="rodadas", choices=["rodadas", "dias"])
    x = q.add_parser("remove")
    x.add_argument("target")
    x.add_argument("cond")
    q.add_parser("list").set_defaults(target="player", cond=None)
    p = cmd("pu", h_pu, help="Pontos Plus Ultra")
    p.add_argument("sub", choices=["use", "gain"])
    p.add_argument("n", type=pos_int, nargs="?", default=1)
    p.add_argument("--who", default="player")
    p.add_argument("--reason", default="")

    p = cmd("xp", h_xp)
    p.add_argument("sub", choices=["add"])
    p.add_argument("n", type=pos_int)
    p.add_argument("--cat", default="heroismo", choices=progression.XP_CATS)
    p.add_argument("--reason")
    p.add_argument("--who", default="player")
    p = cmd("spend", h_spend, help="gastar pontos: atributo|pericia|quirk|talento|tecnica")
    p.add_argument("kind", choices=["atributo", "pericia", "quirk", "talento", "tecnica"])
    p.add_argument("target", nargs="?")
    p.add_argument("--desc")
    p.add_argument("--nome")
    p.add_argument("--efeito")
    p.add_argument("--bonus", type=int, default=0)
    p.add_argument("--area", action="store_true")
    p.add_argument("--pericia")
    p = cmd("maestria", h_maestria)
    p.add_argument("sub", choices=["add"])
    p.add_argument("horas", type=pos_int)
    p.add_argument("--reason", default="treino narrado")
    p = cmd("achieve", h_achieve)
    p.add_argument("sub", choices=["list", "grant"])
    p.add_argument("id", nargs="?")
    cmd("talents", h_talents, ro=True)

    for name, fn in (("honor", h_honor), ("fame", h_fame), ("infamy", h_infamy), ("relevance", h_relevance)):
        p = cmd(name, fn)
        p.add_argument("sub", choices=["add"])
        p.add_argument("n", type=int)
        p.add_argument("--reason", required=True)
        if name == "honor":
            p.add_argument("--coerente", action="store_true", help="a ação toca o código de honra do personagem")
    p = cmd("rep", h_rep)
    p.add_argument("sub", choices=["add", "show"])
    p.add_argument("faction", nargs="?")
    p.add_argument("n", type=int, nargs="?", default=0)
    p.add_argument("--reason", default="")
    p = cmd("rel", h_rel, help="relações com NPCs")
    q = subs(p)
    x = q.add_parser("add")
    x.add_argument("npc")
    x.add_argument("n", type=int)
    x.add_argument("--memory")
    x = q.add_parser("meet")
    x.add_argument("npc")
    x.add_argument("--how")
    x = q.add_parser("know")
    x.add_argument("npc")
    x.add_argument("fact")
    x = q.add_parser("state")
    x.add_argument("npc")
    x.add_argument("estado")
    x = q.add_parser("show")
    x.add_argument("npc")
    q.add_parser("list")

    p = cmd("npc", h_npc)
    q = subs(p)
    x = q.add_parser("show")
    x.add_argument("id")
    x = q.add_parser("list")
    x.add_argument("--filtro")
    x = q.add_parser("create")
    x.add_argument("--from", dest="from_")
    x.add_argument("--id")
    x.add_argument("--nome")
    x.add_argument("--tier", default="civil")
    x.add_argument("--nivel", type=int, default=1)
    x.add_argument("--papel")
    x.add_argument("--attrs", help="FOR=2,AGI=1")
    x.add_argument("--quirk-nome")
    x.add_argument("--quirk-desc")
    x.add_argument("--efeitos", help="dano=2,mobilidade=1")
    x.add_argument("--personalidade")
    x.add_argument("--objetivos")
    x.add_argument("--local")
    x = q.add_parser("gen")
    x.add_argument("molde")
    x.add_argument("--nome")
    x = q.add_parser("set")
    x.add_argument("id")
    x.add_argument("campo")
    x.add_argument("valor")
    x.add_argument("--ate")
    x = q.add_parser("where")
    x.add_argument("id")

    p = cmd("time", h_time, help="tempo: advance <dur> | now")
    p.add_argument("sub", choices=["advance", "now"])
    p.add_argument("dur", nargs="?", default="1h")
    p.add_argument("--atividade", choices=list(life.ACTIVITIES))
    p.add_argument("--agenda", action="store_true", help="usa a agenda semanal (montagem de treino)")
    p.add_argument("--no-interrupt", action="store_true")
    p.add_argument("--verbose", action="store_true")
    p = cmd("go", h_go, help="deslocar-se (avança o tempo da viagem)")
    p.add_argument("dest")
    p.add_argument("--min", type=int)
    p = cmd("agenda", h_agenda)
    p.add_argument("sub", choices=["show", "set", "local"])
    p.add_argument("dias", nargs="?")
    p.add_argument("bloco", nargs="?")
    p.add_argument("atividade", nargs="?")
    p = cmd("job", h_job)
    p.add_argument("sub", choices=["set", "quit"])
    p.add_argument("--nome")
    p.add_argument("--local")
    p.add_argument("--salario", type=int, default=0)
    p.add_argument("--limite", type=int, default=life.WORK_LIMIT_WEEK, help="horas pagas por semana")
    p = cmd("money", h_money)
    p.add_argument("sub", choices=["add"])
    p.add_argument("n", type=int)
    p.add_argument("--reason", required=True)
    p = cmd("finance", h_finance)
    p.add_argument("sub", choices=["show", "set"])
    p.add_argument("--renda", type=int)
    p.add_argument("--custos", type=int)

    p = cmd("clock", h_clock, help="relógios de consequência")
    q = subs(p)
    x = q.add_parser("add")
    x.add_argument("id")
    x.add_argument("nome")
    x.add_argument("--seg", type=int, default=6)
    x.add_argument("--avanca", choices=["dia", "semana"])
    x.add_argument("--prazo")
    x.add_argument("--ao-completar")
    x.add_argument("--visivel", action="store_true")
    x = q.add_parser("tick")
    x.add_argument("id")
    x.add_argument("n", type=int, nargs="?", default=1)
    x.add_argument("--reason")
    for nm in ("remove", "reveal"):
        x = q.add_parser(nm)
        x.add_argument("id")
    q.add_parser("list")
    p = cmd("opp", h_opp, help="oportunidades com prazo")
    q = subs(p)
    x = q.add_parser("add")
    x.add_argument("id")
    x.add_argument("titulo")
    x.add_argument("--prazo")
    x.add_argument("--desc")
    x.add_argument("--oculta", action="store_true")
    x.add_argument("--define", nargs="*")
    x.add_argument("--custo", type=int, default=0)
    x.add_argument("--custo-mensal", type=int, default=0)
    x.add_argument("--abre", help="data a partir da qual pode ser aproveitada")
    for nm in ("take", "reveal"):
        x = q.add_parser(nm)
        x.add_argument("id")
    q.add_parser("list")
    p = cmd("quest", h_quest)
    q = subs(p)
    x = q.add_parser("add")
    x.add_argument("id")
    x.add_argument("titulo")
    x.add_argument("--tipo", default="pessoal", choices=["pessoal", "principal", "contrato", "rumor", "escola", "submundo"])
    x.add_argument("--prazo")
    x.add_argument("--obj", nargs="*")
    x.add_argument("--xp", type=nonneg_int, default=0)
    x.add_argument("--ienes", type=nonneg_int, default=0)
    x.add_argument("--falha")
    x = q.add_parser("obj")
    x.add_argument("id")
    x.add_argument("idx", type=int)
    x = q.add_parser("done")
    x.add_argument("id")
    x.add_argument("--cat", default="heroismo", choices=progression.XP_CATS)
    x = q.add_parser("fail")
    x.add_argument("id")
    x.add_argument("--reason")
    x = q.add_parser("accept")
    x.add_argument("id")
    x = q.add_parser("list")
    x.add_argument("--all", action="store_true")
    p = cmd("contract", h_contract, help="gera contratos/bicos do dia")
    p.add_argument("sub", choices=["gen"])
    p.add_argument("--caminho")
    p.add_argument("--n", type=int, default=3)

    p = cmd("news", h_news)
    p.add_argument("sub", choices=["show", "deed", "billboard", "rumor", "add"])
    p.add_argument("txt", nargs="?")
    p.add_argument("--impacto", type=int, default=1)
    p.add_argument("--n", type=int, default=10)
    p = cmd("canon", h_canon, help="timeline canônica")
    p.add_argument("sub", choices=["upcoming", "diverge", "flag", "event", "list", "resolve"])
    p.add_argument("--manchete")
    p.add_argument("--divergiu", action="store_true", help="o jogador mudou o desfecho: efeitos canônicos não se aplicam")
    p.add_argument("--flag", dest="flag_", action="append", help="flag de divergência a registrar (repetível)")
    p.add_argument("name", nargs="?")
    p.add_argument("desc", nargs="?")
    p.add_argument("--dias", type=int, default=14)
    p.add_argument("--off", action="store_true")
    p = cmd("exam", h_exam, help="exame de admissão")
    p.add_argument("sub", choices=["start", "escrito", "fase", "resgate", "resultado"])
    p.add_argument("n", type=int, nargs="?", default=0)
    p.add_argument("--escola", default="ua")
    p.add_argument("--forcar", action="store_true")
    p.add_argument("--skill", default="luta")
    p.add_argument("--attr")
    p.add_argument("--push", type=int, default=0)
    p.add_argument("--pu", action="store_true")
    p.add_argument("--tech")
    p.add_argument("--abordagem")
    p.add_argument("--motivo")
    p = cmd("journal", h_journal)
    p.add_argument("sub", choices=["add", "show"])
    p.add_argument("txt", nargs="?")
    p.add_argument("--n", type=int, default=10)

    p = cmd("inv", h_inv, help="inventário")
    p.add_argument("sub", choices=["add", "remove", "use", "equip", "unequip", "list", "catalog"])
    p.add_argument("id", nargs="?")
    p.add_argument("qtd", type=pos_int, nargs="?", default=1)
    p.add_argument("--target", default="player")
    cmd("shop", h_shop, ro=True)
    p = cmd("buy", h_buy)
    p.add_argument("id")
    p.add_argument("qtd", type=pos_int, nargs="?", default=1)
    p = cmd("pendencia", h_pendencia, help="pendências do mestre")
    p.add_argument("sub", choices=["list", "done", "add"])
    p.add_argument("idx", type=int, nargs="?")
    p.add_argument("--txt")
    p = cmd("player", h_player, help="alterar campos narrativos do jogador")
    p.add_argument("sub", choices=["set"])
    p.add_argument("campo")
    p.add_argument("valor")
    return P


def normalize(a):
    # mapeia argumentos posicionais genéricos para nomes específicos
    if a.cmd == "canon":
        a.flag, a.id = a.name, a.name
        if a.sub == "diverge" and (not a.name or not a.desc):
            raise GameError('uso: canon diverge <flag> "descrição"')
    if a.cmd == "rep" and a.sub == "add" and not a.faction:
        raise GameError("uso: rep add <faccao> <n> --reason ...")
    if a.cmd == "agenda" and a.sub == "set" and not all((a.dias, a.bloco, a.atividade)):
        raise GameError("uso: agenda set <seg..dom|uteis|fds|todos> <madrugada|manha|tarde|noite> <atividade>")
    if a.cmd == "news" and a.sub == "deed" and not a.txt:
        raise GameError('uso: news deed "o que o jogador fez" --impacto 1-5')
    if a.cmd == "journal" and a.sub == "add" and not a.txt:
        raise GameError('uso: journal add "resumo da cena"')
    if a.cmd == "achieve" and a.sub == "grant" and not a.id:
        raise GameError("uso: achieve grant <id>")
    if a.cmd == "job" and a.sub == "set" and not (a.nome and a.salario):
        raise GameError("uso: job set --nome X --local Y --salario N")
    if a.cmd == "inv" and a.sub in ("add", "remove", "use", "equip", "unequip") and not a.id:
        raise GameError("informe o id do item (inv catalog lista todos)")
    return a


def main(argv=None):
    parser = build()
    a = parser.parse_args(argv)
    try:
        normalize(a)
        if a.nosave:
            out = a.fn(a)
        else:
            s = Save(a.slot)
            out = a.fn(a, s)
            if not a.ro:
                s.save()
        print("\n".join(out or []))
        return 0
    except GameError as e:
        if a.cmd in ("hud", "recap"):  # usados por hooks: nunca falham
            print(f"[MHA] {e}")
            return 0
        print(f"❌ {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
