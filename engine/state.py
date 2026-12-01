"""Persistência: dados estáticos (data/) e estado da partida (saves/<slot>/)."""
import copy
import difflib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SAVES = ROOT / "saves"


class GameError(Exception):
    """Erro de regra/uso: é mostrado ao mestre sem traceback."""


def load_json(path, default=None):
    path = Path(path)
    if not path.exists():
        if default is not None:
            return copy.deepcopy(default)
        raise GameError(f"Arquivo não encontrado: {path}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


_cache = {}


def data(name):
    """data('factions') -> data/factions.json ; data('tables/clima')."""
    if name not in _cache:
        _cache[name] = load_json(DATA / f"{name}.json")
    return _cache[name]


def table(name):
    return data(f"tables/{name}")


def npc_templates():
    """Todas as fichas base de NPC (data/npcs/*.json), indexadas por id."""
    if "_npcs" not in _cache:
        out = {}
        for f in sorted((DATA / "npcs").glob("*.json")):
            for npc in load_json(f):
                out[npc["id"]] = npc
        _cache["_npcs"] = out
    return _cache["_npcs"]


def locations():
    if "_locs" not in _cache:
        locs = {l["id"]: copy.deepcopy(l) for l in data("locations")}
        for lid, l in list(locs.items()):  # conexões são bidirecionais
            for other, mins in l.get("conexoes", {}).items():
                if other in locs:
                    locs[other].setdefault("conexoes", {}).setdefault(lid, mins)
        _cache["_locs"] = locs
    return _cache["_locs"]


def suggest(name, options):
    m = difflib.get_close_matches(name, list(options), n=3, cutoff=0.5)
    return f" Você quis dizer: {', '.join(m)}?" if m else ""


def current_slot():
    f = SAVES / ".current"
    return f.read_text(encoding="utf-8").strip() if f.exists() else "main"


def set_current_slot(slot):
    SAVES.mkdir(parents=True, exist_ok=True)
    (SAVES / ".current").write_text(slot, encoding="utf-8")


FILES = {
    "player": ("player.json", {}),
    "world": ("world.json", {}),
    "npcs": ("npcs_state.json", {}),
    "quests": ("quests.json", []),
    "combat": ("combat.json", {}),
    "relations": ("relations.json", {}),
}


class Save:
    def __init__(self, slot=None, must_exist=True):
        self.slot = slot or current_slot()
        self.dir = SAVES / self.slot
        if must_exist and not (self.dir / "world.json").exists():
            raise GameError(f"Nenhum jogo no slot '{self.slot}'. Use: python engine/mha.py new-game --slot {self.slot}")
        for attr, (fname, default) in FILES.items():
            setattr(self, attr, load_json(self.dir / fname, default))

    # ------------------------------------------------------------------ io
    def save(self):
        for attr, (fname, _) in FILES.items():
            write_json(self.dir / fname, getattr(self, attr))

    def backup(self, tag=None):
        bdir = self.dir / "backups"
        bdir.mkdir(exist_ok=True)
        stamp = tag or datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = bdir / stamp
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir()
        for fname, _ in FILES.values():
            src = self.dir / fname
            if src.exists():
                shutil.copy2(src, dest / fname)
        for extra in ("journal.md",):
            if (self.dir / extra).exists():
                shutil.copy2(self.dir / extra, dest / extra)
        backups = sorted(p for p in bdir.iterdir() if p.is_dir())
        for old in backups[:-15]:
            shutil.rmtree(old)
        return dest

    def log_roll(self, text):
        game_time = self.world.get("data", "?")
        real = datetime.now().isoformat(timespec="seconds")
        with open(self.dir / "rolls.log", "a", encoding="utf-8") as f:
            f.write(f"[{game_time} | real {real}] {text}\n")

    # ------------------------------------------------------------ entities
    def has_player(self):
        return bool(self.player.get("nome"))

    def get(self, ent_id, materialize=True):
        """Retorna a ficha (referência mutável) de 'player', NPC temporário de combate ou NPC persistente."""
        if ent_id in ("player", "jogador", "eu", "pj"):
            if not self.has_player():
                raise GameError("Ainda não há personagem. Use /novo-personagem (char create).")
            return self.player
        temp = self.combat.get("temp", {}) if self.combat else {}
        if ent_id in temp:
            return temp[ent_id]
        if ent_id in self.npcs:
            return self.npcs[ent_id]
        tpl = npc_templates()
        if ent_id in tpl:
            if tpl[ent_id].get("generico"):
                raise GameError(f"'{ent_id}' é um molde genérico. Use 'npc gen {ent_id}' ou inclua no combate.")
            from . import rules  # evita import circular
            sheet = copy.deepcopy(tpl[ent_id])
            rules.refresh(sheet, full=True)
            if materialize:
                self.npcs[ent_id] = sheet
            return sheet
        options = list(self.npcs) + list(tpl) + list(temp) + ["player"]
        raise GameError(f"Entidade desconhecida: '{ent_id}'." + suggest(ent_id, options))

    def journal_path(self):
        return self.dir / "journal.md"
