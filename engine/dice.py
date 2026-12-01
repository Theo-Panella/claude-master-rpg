"""Dados. Toda aleatoriedade do jogo passa por aqui (semente via MHA_SEED para testes)."""
import os
import random
import re

from .state import GameError

_seed = os.environ.get("MHA_SEED")
rng = random.Random(int(_seed) if _seed else None)

_VALID = re.compile(r"^([+-](\d*d\d+|\d+))+$")
_TERM = re.compile(r"([+-])(?:(\d*)d(\d+)|(\d+))")


def reseed(seed):
    rng.seed(seed)


def roll(expr, crit=False):
    """Rola uma expressão tipo '2d6+3', '1d8+1d4-1'. crit=True dobra a quantidade de dados.
    Retorna {'expr', 'total', 'partes': [...], 'texto'}"""
    e = str(expr).replace(" ", "").lower()
    if not e:
        raise GameError("Expressão de dados vazia.")
    if e[0] not in "+-":
        e = "+" + e
    if not _VALID.match(e):
        raise GameError(f"Expressão de dados inválida: '{expr}' (ex.: 2d6+3)")
    total, partes = 0, []
    for sign, n, faces, const in _TERM.findall(e):
        s = -1 if sign == "-" else 1
        if faces:
            n = int(n or 1) * (2 if crit else 1)
            faces = int(faces)
            if n > 200 or faces > 1000:
                raise GameError("Dados demais.")
            rs = [rng.randint(1, faces) for _ in range(n)]
            total += s * sum(rs)
            partes.append(f"{sign if s < 0 or partes else ''}{n}d{faces}{rs}")
        else:
            total += s * int(const)
            partes.append(f"{sign}{const}")
    return {"expr": expr, "total": total, "partes": partes, "texto": " ".join(partes)}


def d20(adv=False, dis=False):
    """Retorna (valor_mantido, [rolagens], modo)."""
    if adv and dis:
        adv = dis = False
    r = [rng.randint(1, 20)]
    if adv or dis:
        r.append(rng.randint(1, 20))
    kept = max(r) if adv else min(r) if dis else r[0]
    mode = "vantagem" if adv else "desvantagem" if dis else ""
    return kept, r, mode


def chance(p):
    return rng.random() < p


def pick(items, weight_key="peso"):
    items = list(items)
    if not items:
        return None
    weights = [max(0.0, float(i.get(weight_key, 1))) if isinstance(i, dict) else 1.0 for i in items]
    if sum(weights) <= 0:
        return None
    return rng.choices(items, weights=weights, k=1)[0]


def randint(a, b):
    return rng.randint(a, b)
