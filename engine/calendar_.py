"""Calendário do mundo (datas fictícias: 2030 = Ano Zero, exame em 26/02/2031)."""
import re
from datetime import datetime, timedelta

from .state import GameError, data

FMT = "%Y-%m-%dT%H:%M"
WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
WD_KEYS = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]
MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
PERIODS = ["madrugada", "manha", "tarde", "noite"]
PERIOD_NAMES = {"madrugada": "madrugada", "manha": "manhã", "tarde": "tarde", "noite": "noite"}
PERIOD_START = {"madrugada": 0, "manha": 6, "tarde": 12, "noite": 18}


def parse(s):
    try:
        return datetime.strptime(s, FMT)
    except ValueError:
        try:
            return datetime.strptime(s, "%Y-%m-%d")
        except ValueError:
            raise GameError(f"Data inválida '{s}'. Use AAAA-MM-DDTHH:MM")


def fmt_iso(dt):
    return dt.strftime(FMT)


def now(save):
    return parse(save.world["data"])


def set_now(save, dt):
    save.world["data"] = fmt_iso(dt)


def period(dt):
    h = dt.hour
    return "madrugada" if h < 6 else "manha" if h < 12 else "tarde" if h < 18 else "noite"


def season(dt):
    m = dt.month
    return "primavera" if m in (3, 4, 5) else "verao" if m in (6, 7, 8) else "outono" if m in (9, 10, 11) else "inverno"


def exam_date():
    return parse(data("campanha")["data_exame"])


def era(dt):
    c = data("campanha")
    if dt < exam_date():
        return "Ano Zero"
    ano1 = parse(c["inicio_ano_letivo"])
    if dt < ano1:
        return "Pós-exame"
    years = (dt - ano1).days // 365 + 1
    return f"Ano {years}"


def is_vacation(dt):
    for v in data("campanha").get("ferias", []):
        if parse(v["de"]) <= dt <= parse(v["ate"]) + timedelta(hours=23, minutes=59):
            return v["nome"]
    return None


def fmt(dt, countdown=True):
    s = (f"{WEEKDAYS[dt.weekday()].capitalize()}, {dt.day:02d}/{MONTHS[dt.month - 1]} {dt.hour:02d}:{dt.minute:02d}"
         f" ({PERIOD_NAMES[period(dt)]}) — {era(dt)}")
    if countdown and dt < exam_date():
        s += f" · faltam {(exam_date().date() - dt.date()).days} dias para o exame da U.A."
    v = is_vacation(dt)
    if v:
        s += f" · {v}"
    return s


_DUR = re.compile(r"(\d+)\s*(w|sem|d|h|m|min)")


def parse_duration(s, current=None):
    """'3h', '1h30m', '2d', '1w' ou 'ate:manha' / 'ate:2030-03-01T08:00'. Retorna minutos."""
    s = s.strip().lower()
    if s.startswith("ate:") or s.startswith("até:"):
        target = s.split(":", 1)[1]
        if target in PERIOD_START:
            t = current.replace(hour=PERIOD_START[target], minute=0)
            if t <= current:
                t += timedelta(days=1)
        elif target in WD_KEYS:
            days = (WD_KEYS.index(target) - current.weekday()) % 7 or 7
            t = (current + timedelta(days=days)).replace(hour=6, minute=0)
        else:
            t = parse(target)
        mins = int((t - current).total_seconds() // 60)
        if mins <= 0:
            raise GameError("O alvo de tempo já passou.")
        return mins
    total = 0
    pos = 0
    for m in _DUR.finditer(s):
        n, u = int(m.group(1)), m.group(2)
        total += n * {"w": 10080, "sem": 10080, "d": 1440, "h": 60, "m": 1, "min": 1}[u]
        pos += 1
    if not pos or total <= 0:
        raise GameError(f"Duração inválida '{s}'. Ex.: 30m, 3h, 1h30m, 2d, 1w, ate:manha, ate:seg")
    return total
