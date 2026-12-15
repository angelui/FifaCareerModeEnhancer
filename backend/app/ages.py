"""Edad de los jugadores calculada desde su fecha de nacimiento.

La edad no se guarda fija: se deriva de la fecha de nacimiento (columna ``dob`` de la base) y
de la fecha de referencia del periodo que se está jugando:

* Mercado de verano de la temporada AAAA/AA+1: 1 de agosto de AAAA.
* Mercado de invierno de esa temporada: 1 de enero de AAAA+1.

Así un jugador nacido en octubre cumple años al pasar al invierno, y uno nacido en marzo al
pasar al verano siguiente. Los jugadores sin fecha de nacimiento (canteranos creados a mano) y
los que tienen la edad corregida a mano (``ageManual``) conservan la edad guardada.

Además, cada partida guarda un histórico con la edad de su plantilla en cada periodo:
data/career_saves/<edición>/<club>/<perfil>/edades_por_periodo.json (+ .csv para Excel).
"""

from __future__ import annotations

import csv
import json
from datetime import date
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

SUMMER_REF = (8, 1)  # 1 de agosto del año en que empieza la temporada
WINTER_REF = (1, 1)  # 1 de enero del año siguiente
HISTORY_FILE = "edades_por_periodo.json"
HISTORY_CSV = "edades_por_periodo.csv"


def first_start_year(edition: int) -> int:
    """FIFA 17 -> 2016 (temporada 2016/17)."""
    return 2000 + int(edition) - 1


def reference_date(edition: int, season_offset: int = 0, window: str = "summer") -> date:
    start = first_start_year(edition) + int(season_offset or 0)
    if window == "winter":
        return date(start + 1, *WINTER_REF)
    return date(start, *SUMMER_REF)


def reference_for_step(first_year: int, step: int) -> date:
    """Fecha de referencia de un paso del mercado (medias temporadas desde el verano inicial)."""
    full, half = divmod(int(step), 2)
    return date(first_year + full + 1, *WINTER_REF) if half else date(first_year + full, *SUMMER_REF)


def parse_dob(value: Any) -> date | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def age_on(dob: Any, ref: date) -> int | None:
    born = parse_dob(dob)
    if born is None:
        return None
    return ref.year - born.year - ((ref.month, ref.day) < (born.month, born.day))


def ages_on(dob: pd.Series, ref: date) -> np.ndarray:
    """Edades (float, NaN si no hay fecha) de una columna de fechas de nacimiento."""
    born = pd.to_datetime(dob, errors="coerce")
    years = ref.year - born.dt.year
    before = (born.dt.month > ref.month) | ((born.dt.month == ref.month) & (born.dt.day > ref.day))
    return (years - before.astype(float)).to_numpy(dtype=float)


@lru_cache(maxsize=16)
def dob_by_id(edition: int) -> dict[str, str]:
    """sofifa_id -> fecha de nacimiento (AAAA-MM-DD) de la base de la edición."""
    from . import data  # import diferido: data importa overlay, que importa este módulo

    try:
        frame = data.load_players_frame(int(edition))
    except Exception:
        return {}
    if "dob" not in frame.columns:
        return {}
    from .config import player_columns

    id_col = player_columns()["id"]
    born = pd.to_datetime(frame["dob"], errors="coerce").dt.strftime("%Y-%m-%d")
    return {str(pid): d for pid, d in zip(frame[id_col], born) if isinstance(d, str)}


def clear_cache() -> None:
    dob_by_id.cache_clear()


def payload_reference(payload: dict) -> date:
    window = "winter" if payload.get("window") == "winter" else "summer"
    return reference_date(int(payload.get("edition") or 0), int(payload.get("seasonOffset") or 0), window)


def _squad_lists(payload: dict) -> list[list]:
    return [payload.get(key) or [] for key in ("players", "loanedOut")]


def apply_to_payload(payload: dict | None) -> dict | None:
    """Recalcula en sitio la edad de la plantilla de una partida para su periodo actual."""
    if not payload or not payload.get("edition"):
        return payload
    try:
        ref = payload_reference(payload)
        known = dob_by_id(int(payload["edition"]))
    except Exception:
        return payload
    for group in _squad_lists(payload):
        for player in group:
            dob = player.get("dob") or known.get(str(player.get("id") or ""))
            if not dob:
                continue
            player["dob"] = dob
            if player.get("ageManual"):
                continue
            age = age_on(dob, ref)
            if age is not None:
                player["age"] = age
    return payload


# --------------------------------------------------------------------------------------
# Histórico por periodo
# --------------------------------------------------------------------------------------

def _period_key(payload: dict) -> tuple[int, str]:
    return int(payload.get("seasonOffset") or 0), ("winter" if payload.get("window") == "winter" else "summer")


def _period_label(edition: int, offset: int, window: str) -> str:
    start = first_start_year(edition) + offset
    return f"{start}/{str(start + 1)[-2:]} {'invierno' if window == 'winter' else 'verano'}"


def current_period(payload: dict) -> dict:
    edition = int(payload.get("edition") or 0)
    offset, window = _period_key(payload)
    players = []
    for group, where in zip(_squad_lists(payload), ("plantilla", "cedido fuera")):
        for p in group:
            players.append({
                "id": str(p.get("id") or ""), "name": p.get("name"), "dob": p.get("dob"),
                "age": p.get("age"), "ageManual": bool(p.get("ageManual")), "where": where,
            })
    for p in payload.get("academy") or []:
        players.append({"id": str(p.get("id") or ""), "name": p.get("name"), "dob": p.get("dob"),
                        "age": p.get("age"), "ageManual": False, "where": "cantera"})
    return {
        "seasonOffset": offset,
        "window": window,
        "label": _period_label(edition, offset, window),
        "referenceDate": reference_date(edition, offset, window).isoformat(),
        "players": players,
    }


def _history_path(edition: int, team: str, profile: str):
    from .saves import save_dir

    return save_dir(edition, team, profile) / HISTORY_FILE


def load_history(edition: int, team: str, profile: str) -> dict:
    path = _history_path(edition, team, profile)
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"periods": []}


def record_period(edition: int, team: str, profile: str, payload: dict) -> dict:
    """Apunta (o completa) la edad de la plantilla en el periodo actual de la partida.

    Un periodo se va completando mientras dura: quien ficha en la ventana se añade y quien se
    marcha se queda apuntado con la edad que tenía en ese periodo.
    """
    history = load_history(edition, team, profile)
    now = current_period(payload)
    periods = history.setdefault("periods", [])
    entry = next((p for p in periods if (p.get("seasonOffset"), p.get("window")) == (now["seasonOffset"], now["window"])), None)
    if entry is None:
        periods.append(now)
    else:
        by_id = {p["id"] or p.get("name"): p for p in entry.get("players") or []}
        for p in now["players"]:
            by_id[p["id"] or p.get("name")] = p
        entry["players"] = list(by_id.values())
        entry["referenceDate"], entry["label"] = now["referenceDate"], now["label"]
    periods.sort(key=lambda p: (int(p.get("seasonOffset") or 0), p.get("window") == "winter"))
    path = _history_path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
    _write_csv(path.with_name(HISTORY_CSV), periods)
    return history


def _write_csv(path, periods: list[dict]) -> None:
    try:
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(["periodo", "fecha_referencia", "id", "jugador", "fecha_nacimiento", "edad", "donde", "edad_manual"])
            for period in periods:
                for p in period.get("players") or []:
                    writer.writerow([period.get("label"), period.get("referenceDate"), p.get("id"), p.get("name"),
                                     p.get("dob") or "", p.get("age"), p.get("where"), "sí" if p.get("ageManual") else ""])
    except OSError:
        pass  # p. ej. el CSV abierto en Excel: el JSON ya está guardado


# ---- Grupos de edad (interno) -----------------------------------------------------------
# Un solo sitio para decidir quién es «muy joven», «joven», etc. Límites (edad cumplida):
#   muy joven: hasta 19 · joven: 20-24 · adulto: 25-29 · veterano: 30-33 · leyenda: 34 o más.
AGE_GROUPS = ("muy_joven", "joven", "adulto", "veterano", "leyenda")
AGE_GROUP_LABEL = {"muy_joven": "Muy joven", "joven": "Joven", "adulto": "Adulto", "veterano": "Veterano", "leyenda": "Leyenda"}


def age_group(age: Any) -> str:
    """Grupo de edad de un jugador. Sin edad válida se trata como adulto."""
    try:
        years = int(float(age))
    except (TypeError, ValueError):
        return "adulto"
    if years < 20:
        return "muy_joven"
    if years < 25:
        return "joven"
    if years < 30:
        return "adulto"
    if years < 34:
        return "veterano"
    return "leyenda"
