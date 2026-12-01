"""Testes do motor. Rodar: python -m unittest discover -s tests -v"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import dice, mha, progression, quirks, rules, state  # noqa: E402

FICHA = ROOT / "tests" / "fixtures" / "ficha_exemplo.json"


def run(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = mha.main(["--slot", "t"] + list(args))
    return code, buf.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._saves = state.SAVES
        state.SAVES = self.tmp
        mha.SAVES = self.tmp
        dice.reseed(1234)
        code, out = run("new-game", "--slot", "t")
        self.assertEqual(code, 0, out)

    def tearDown(self):
        state.SAVES = self._saves
        mha.SAVES = self._saves
        shutil.rmtree(self.tmp, ignore_errors=True)

    def create(self):
        code, out = run("char", "create", "--from", str(FICHA))
        self.assertEqual(code, 0, out)
        return state.Save("t")


class TestDice(unittest.TestCase):
    def test_expr(self):
        dice.reseed(1)
        for _ in range(200):
            r = dice.roll("2d6+3")
            self.assertTrue(5 <= r["total"] <= 15)
        self.assertEqual(dice.roll("5")["total"], 5)
        with self.assertRaises(state.GameError):
            dice.roll("2x6")

    def test_crit_doubles_dice(self):
        dice.reseed(2)
        r = dice.roll("1d6", crit=True)
        self.assertIn("2d6", r["texto"])

    def test_advantage(self):
        dice.reseed(3)
        for _ in range(100):
            kept, rolls, mode = dice.d20(adv=True)
            self.assertEqual(kept, max(rolls))
            kept, rolls, mode = dice.d20(dis=True)
            self.assertEqual(kept, min(rolls))


class TestRules(unittest.TestCase):
    def test_degree(self):
        self.assertEqual(rules.degree(20, 5, 30)[0], "critico")
        self.assertEqual(rules.degree(1, 40, 10)[0], "desastre")
        self.assertEqual(rules.degree(10, 15, 15)[0], "sucesso")
        self.assertEqual(rules.degree(10, 13, 15)[0], "por_pouco")
        self.assertEqual(rules.degree(10, 10, 15)[0], "falha")

    def test_tiers(self):
        self.assertEqual(rules.tier_for_level(1), "civil")
        self.assertEqual(rules.tier_for_level(5), "estudante")
        self.assertEqual(rules.tier_for_level(20), "calamidade")
        self.assertEqual(rules.dmg_mult(-9), 0.15)

    def test_xp_curve(self):
        self.assertEqual(progression.xp_for_level(2), 100)
        self.assertEqual(progression.xp_for_level(5), 1000)


class TestQuirkBudget(unittest.TestCase):
    def test_budget(self):
        ok = {"nome": "x", "tipo": "emissor", "descricao": "d", "efeitos": [{"tipo": "dano", "rank": 3}],
              "drawbacks": [{"tipo": "sobrecarga", "rank": 1}]}
        self.assertEqual(quirks.validate_creation(ok)[0], [])
        too_much = dict(ok, efeitos=[{"tipo": "dano", "rank": 3}, {"tipo": "mobilidade", "rank": 3}, {"tipo": "defesa", "rank": 2}])
        self.assertTrue(quirks.validate_creation(too_much)[0])
        no_draw = dict(ok, drawbacks=[])
        self.assertTrue(quirks.validate_creation(no_draw)[0])


class TestData(unittest.TestCase):
    def test_json_valid_and_refs(self):
        for f in list((ROOT / "data").rglob("*.json")):
            json.loads(f.read_text(encoding="utf-8"))
        locs = state.locations()
        for n in state.npc_templates().values():
            for r in n.get("rotina", []):
                for loc in r.get("blocos", {}).values():
                    self.assertIn(loc, locs, f"{n['id']} rotina -> {loc}")
        for e in state.data("timeline"):
            self.assertIn(e["local"], locs, e["id"])
        conds = {c["id"] for c in state.data("conditions")}
        for n in state.npc_templates().values():
            for d in (n.get("quirk") or {}).get("drawbacks", []):
                if d["tipo"] == "condicao":
                    self.assertIn(d["condicao"], conds, n["id"])
        for l in locs.values():
            for other in l.get("conexoes", {}):
                self.assertIn(other, locs, l["id"])


class TestGame(Base):
    def test_create_and_sheet(self):
        s = self.create()
        self.assertEqual(s.player["nome"], "Ren Takeda")
        self.assertEqual(s.player["pericias"]["sobrevivencia"], 2)
        self.assertTrue(any(c["id"] == "saude_irmao" for c in s.world["relogios"]))
        code, out = run("sheet")
        self.assertIn("Impacto Retido", out)

    def test_invalid_char(self):
        bad = json.loads(FICHA.read_text(encoding="utf-8"))
        bad["atributos"]["FOR"] = 3
        p = self.tmp / "bad.json"
        p.write_text(json.dumps(bad), encoding="utf-8")
        code, out = run("char", "create", "--from", str(p))
        self.assertEqual(code, 1)
        self.assertIn("soma dos atributos", out)

    def test_check_logged(self):
        self.create()
        code, out = run("check", "player", "--skill", "acrobacia", "--dc", "15")
        self.assertEqual(code, 0)
        self.assertIn("vs CD 15", out)
        self.assertIn("check player", (self.tmp / "t" / "rolls.log").read_text(encoding="utf-8"))

    def test_combat_flow(self):
        self.create()
        self.assertEqual(run("combat", "start", "--enemies", "robo_1pt*2")[0], 0)
        for _ in range(12):
            run("combat", "attack", "--target", "robo_1pt_1")
            run("combat", "attack", "--target", "robo_1pt_2")
        s = state.Save("t")
        self.assertTrue(all(e["status"] == "nocauteado" for e in s.combat["temp"].values()))
        code, out = run("combat", "end", "--resultado", "vitoria")
        self.assertIn("XP", out)
        self.assertFalse(state.Save("t").combat)

    def test_tier_gap(self):
        self.create()
        code, out = run("check", "player", "--skill", "luta", "--vs", "all_might")
        self.assertIn("desvantagem", out)

    def test_time_and_canon_interrupt(self):
        self.create()
        run("time", "advance", "30d", "--agenda")
        run("time", "advance", "ate:2030-04-15T17:00", "--agenda")
        run("player", "set", "local", "rua_comercial")
        code, out = run("time", "advance", "2h")
        self.assertIn("O JOGADOR ESTÁ NO LOCAL", out)
        s = state.Save("t")
        self.assertEqual(s.world["data"], "2030-04-15T17:15")
        self.assertIn("lodo_captura_bakugo", s.world["eventos_em_cena"])

    def test_divergence_blocks_event(self):
        self.create()
        run("canon", "diverge", "lodo_capturado_antes", "jogador capturou o lodo")
        run("time", "advance", "30d", "--agenda")
        run("time", "advance", "ate:2030-04-16T08:00", "--agenda")
        s = state.Save("t")
        self.assertIn("lodo_ataca_midoriya", s.world["eventos_cancelados"])
        self.assertIn("lodo_captura_bakugo", s.world["eventos_cancelados"])
        self.assertIn("ofa_oferta", s.world["eventos_cancelados"])

    def test_opportunity_expires(self):
        self.create()
        run("time", "advance", "14d", "--agenda")
        s = state.Save("t")
        opp = next(o for o in s.world["oportunidades"] if o["id"] == "vaga_konbini")
        self.assertEqual(opp["status"], "expirada")

    def test_exam_requires_inscription(self):
        self.create()
        code, out = run("exam", "start")
        self.assertEqual(code, 1)
        self.assertIn("inscrito", out)

    def test_level_up_and_spend(self):
        self.create()
        run("xp", "add", "300", "--cat", "treino", "--reason", "teste")
        s = state.Save("t")
        self.assertEqual(s.player["nivel"], 3)
        code, out = run("spend", "atributo", "FOR")
        self.assertEqual(code, 0, out)
        self.assertEqual(state.Save("t").player["atributos"]["FOR"], 2)

    def test_relevance_gate(self):
        self.create()
        run("news", "deed", "algo pequeno", "--impacto", "1")
        run("time", "advance", "1d", "--agenda")
        s = state.Save("t")
        self.assertFalse(any(n["tipo"] == "jogador" for n in s.world["noticias"]))


class TestFixesEtapa1e2(Base):
    """Regressões dos bugs apontados na revisão (XP farm, montagem, escola, canon, exploits)."""

    def player(self):
        return state.Save("t").player

    def test_xp_unique_npc_uses_formula_and_diminishes(self):
        self.create()
        gains = []
        for _ in range(2):
            run("combat", "start", "--enemies", "shun_hayakawa")
            run("damage", "shun_hayakawa", "10d10")
            before = self.player()["xp"]
            run("combat", "end", "--resultado", "vitoria")
            gains.append(self.player()["xp"] - before)
        # shun: nível 2, tier civil -> 10*2*1 = 20 XP (não a XP acumulada dele), e a 2ª vitória vale metade
        self.assertLessEqual(gains[0], 20 + 25)  # +25 possível da conquista "primeira vitória"
        self.assertEqual(gains[1], 10)

    def test_interrupted_combat_gives_no_xp(self):
        self.create()
        run("combat", "start", "--enemies", "capanga")
        before = self.player()["xp"]
        run("combat", "end", "--resultado", "interrompido")
        self.assertEqual(self.player()["xp"], before)

    def test_clock_completion_interrupts_montage(self):
        self.create()
        run("clock", "add", "teste", "Teste", "--seg", "1", "--avanca", "dia", "--ao-completar", "algo")
        code, out = run("time", "advance", "3d", "--agenda")
        self.assertIn("RELÓGIO COMPLETO", out)
        self.assertIn("AVANÇO INTERROMPIDO", out)
        self.assertTrue(state.Save("t").world["data"].startswith("2030-02-27"))

    def test_collapse_forces_sleep(self):
        self.create()
        code, out = run("time", "advance", "30h", "--atividade", "treino")
        self.assertIn("COLAPSO", out)
        p = self.player()
        self.assertEqual(p["status"], "inconsciente")
        fad = p["vida"]["fadiga"]
        run("time", "advance", "4h", "--atividade", "treino")
        p = self.player()
        self.assertLess(p["vida"]["fadiga"], fad)  # dormiu à força, não treinou
        self.assertEqual(p["status"], "inconsciente")
        run("time", "advance", "5h", "--atividade", "treino")
        self.assertEqual(self.player()["status"], "ativo")

    def test_unconscious_does_not_follow_agenda(self):
        self.create()
        run("damage", "player", "60")
        fad = self.player()["vida"]["fadiga"]
        run("time", "advance", "3h", "--atividade", "treino")
        self.assertLessEqual(self.player()["vida"]["fadiga"], fad)

    def test_school_presence_by_location(self):
        self.create()
        run("go", "escola_hinode")
        run("time", "advance", "5h")
        run("go", "casa_jogador")
        run("time", "advance", "ate:2030-02-27T07:00", "--atividade", "sono")
        self.assertEqual(self.player().get("stats", {}).get("faltas", 0), 0)

    def test_agenda_moves_player(self):
        self.create()
        run("time", "advance", "ate:2030-02-27T08:00", "--agenda")
        self.assertEqual(state.Save("t").world["local"], "escola_hinode")

    def test_long_advance_defaults_to_agenda(self):
        self.create()
        code, out = run("time", "advance", "2d")
        self.assertIn("usando a agenda", out)
        self.assertEqual(self.player().get("stats", {}).get("faltas", 0), 0)

    def _at_sludge_scene(self):
        self.create()
        run("time", "advance", "30d", "--agenda")
        run("time", "advance", "ate:2030-04-15T17:00", "--agenda")
        run("player", "set", "local", "rua_comercial")
        run("time", "advance", "2h", "--atividade", "livre")

    def test_canon_effects_wait_for_scene(self):
        self._at_sludge_scene()
        s = state.Save("t")
        self.assertFalse(s.world["flags"].get("deku_ofa_oferta"))
        code, out = run("time", "advance", "1h")
        self.assertEqual(code, 1)  # tempo travado até resolver a cena
        run("canon", "resolve", "lodo_captura_bakugo")
        self.assertTrue(state.Save("t").world["flags"].get("deku_ofa_oferta"))
        run("time", "advance", "2h", "--atividade", "livre")
        self.assertIn("ofa_oferta", state.Save("t").world["eventos_ocorridos"])

    def test_canon_divergent_resolution(self):
        self._at_sludge_scene()
        code, out = run("canon", "resolve", "lodo_captura_bakugo", "--divergiu", "--flag", "deku_sem_oferta",
                        "--manchete", "Garoto anônimo puxa estudante do lodo")
        self.assertEqual(code, 0, out)
        run("time", "advance", "3d", "--agenda")
        s = state.Save("t")
        self.assertIn("ofa_oferta", s.world["eventos_cancelados"])
        self.assertIn("aim_to_pass_inicio", s.world["eventos_cancelados"])
        # sem o treino, Midoriya não está na praia à tarde
        from engine import world
        from datetime import datetime
        self.assertNotEqual(world.where(s, "midoriya", datetime(2030, 4, 20, 14, 0)), "praia_dagobah")

    def test_npc_growth_never_lowers_rank(self):
        self.create()
        from engine import world
        from datetime import datetime
        s = state.Save("t")
        s.world["flags"]["deku_treina_dagobah"] = True
        m = s.get("midoriya")
        m["quirk"] = {"nome": "OFA", "tipo": "emissor", "maestria": 1, "efeitos": [{"tipo": "fortalecimento", "rank": 9}],
                      "drawbacks": []}
        m["nivel"], m["xp"] = 3, 0
        for _ in range(10):
            world.weekly(s, datetime(2030, 5, 6))
        self.assertGreaterEqual(m["quirk"]["efeitos"][0]["rank"], 9)

    def test_cli_rejects_negative_amounts(self):
        self.create()
        for args in (("buy", "onigiri", "-10"), ("xp", "add", "-50")):
            with self.assertRaises(SystemExit):
                with contextlib.redirect_stderr(io.StringIO()):
                    run(*args)

    def test_rel_meet_counts_once_and_rel_add_does_not_introduce(self):
        self.create()
        run("rel", "add", "bakugo", "-3", "--memory", "ouviu falar de um nerd")
        self.assertFalse(state.Save("t").relations["bakugo"]["conhece"])
        for _ in range(3):
            run("rel", "meet", "haruka_tsuchida")
        self.assertEqual(self.player()["stats"]["npcs_conhecidos"], 1)


class TestBalanceEtapa3(Base):
    def player(self):
        return state.Save("t").player

    def test_passive_xp_diminishes_with_level(self):
        from engine import life
        self.assertEqual(life.passive_xp_mult(1), 1.0)
        self.assertLess(life.passive_xp_mult(5), 0.5)
        self.assertEqual(life.passive_xp_mult(20), 0.2)

    def test_grades_drift_to_45(self):
        self.create()
        s = state.Save("t")
        s.player["vida"]["notas"] = 100
        s.save()
        run("time", "advance", "30d", "--atividade", "descanso", "--no-interrupt")
        self.assertLess(self.player()["vida"]["notas"], 75)

    def test_work_hours_capped_per_week(self):
        self.create()
        run("job", "set", "--nome", "Konbini", "--local", "konbini_tsuchida", "--salario", "600")
        before = self.player()["ienes"]
        run("time", "advance", "30h", "--atividade", "trabalho", "--no-interrupt")
        self.assertLessEqual(self.player()["ienes"] - before, 20 * 600)

    def test_debt_interest_and_collection_clock(self):
        self.create()
        run("money", "add", "-50000", "--reason", "teste")
        run("time", "advance", "31d", "--atividade", "descanso", "--no-interrupt")
        run("time", "advance", "31d", "--atividade", "descanso", "--no-interrupt")
        s = state.Save("t")
        self.assertLess(s.player["ienes"], -50000 - 2 * 1000)  # juros + custos
        self.assertTrue(any(c["id"] == "cobranca_divida" for c in s.world["relogios"]))

    def test_registration_not_open_before_november(self):
        self.create()
        run("money", "add", "30000", "--reason", "teste")
        code, out = run("opp", "take", "inscricao_ua")
        self.assertEqual(code, 1)
        self.assertIn("ainda não está aberta", out)

    def test_monthly_cost_opportunity(self):
        self.create()
        before = state.Save("t").world["financas"]["custos_mensais"]
        run("opp", "take", "academia_okabe")
        s = state.Save("t")
        self.assertEqual(s.world["financas"]["custos_mensais"], before + 5000)
        self.assertTrue(s.world["flags"]["aluno_okabe"])


if __name__ == "__main__":
    unittest.main()
