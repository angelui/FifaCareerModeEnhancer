"""Cierres de ventana y de temporada que apunta el jugador.

Al abrir el mercado de invierno y al pasar de temporada, el jugador puede apuntar cómo va su
partida en el juego: el orden de la clasificación de su liga y sus 5 máximos goleadores, los 5
con más partidos y los 5 con más asistencias, y hasta dónde llegó en cada copa y en la competición
continental (con el nombre oficial de la temporada, ver competitions.py). Todo es opcional.

Se guarda aparte de la plantilla editada (data/career_saves/<edición>/<club>/<perfil>/season_log.json)
para que «Restaurar plantilla original» no lo borre.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from .saves import save_dir

MOMENTS = {"winter": "Mitad de temporada (mercado de invierno)", "end": "Final de temporada"}
STAT_KEYS = ("scorers", "appearances", "assists")
TOP_N = 5


def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "season_log.json"


def load(edition: int, team: str, profile: str) -> list[dict]:
    path = _path(edition, team, profile)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def _store(edition: int, team: str, profile: str, entries: list[dict]) -> None:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _int(value: Any, low: int, high: int) -> int | None:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    return max(low, min(high, number))


def _top(rows: Any, squad_by_id: dict[str, dict]) -> list[dict]:
    """Hasta 5 filas {id, name, count}; se ignoran las vacías y los repetidos."""
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        pid = str(row.get("id") or "").strip()
        name = str(row.get("name") or "").strip()
        if pid and pid in squad_by_id:
            name = squad_by_id[pid].get("name") or name
        if not name:
            continue
        key = pid or name.casefold()
        if key in seen:
            continue
        count = _int(row.get("count"), 0, 999)
        if count is None:
            continue
        seen.add(key)
        out.append({"id": pid or None, "name": name, "count": count})
    out.sort(key=lambda r: -r["count"])
    return out[:TOP_N]


def clean(raw: dict | None, club: str, squad: list[dict], competitions: dict | None = None) -> dict | None:
    """Valida lo que manda el formulario. None si no hay nada que guardar."""
    if not isinstance(raw, dict):
        return None
    squad_by_id = {str(p.get("id")): p for p in squad if p.get("id")}
    standings = [str(c).strip() for c in raw.get("standings") or [] if str(c or "").strip()]
    standings = list(dict.fromkeys(standings))[:40]
    position = None
    if standings:
        mine = next((i for i, c in enumerate(standings) if c.casefold() == club.strip().casefold()), None)
        position = mine + 1 if mine is not None else None
    if position is None and raw.get("position") not in (None, ""):
        position = _int(raw.get("position"), 1, 40)
    entry = {
        "standings": standings,
        "position": position,
        "teams": len(standings) or None,
        **{key: _top(raw.get(key), squad_by_id) for key in STAT_KEYS},
    }
    if competitions:
        from . import competitions as comps

        cups = comps.clean_results(raw.get("cups"), competitions)
        if cups:
            entry["cups"] = cups
        entry["league"] = (competitions.get("league") or {}).get("name")
    if not standings and position is None and not any(entry[key] for key in STAT_KEYS) and not entry.get("cups"):
        return None
    return entry


def add(
    edition: int, team: str, profile: str, entry: dict, *, moment: str, season_offset: int, season_label: str,
) -> dict:
    """Guarda el cierre. Si ya había uno de la misma temporada y momento, lo sustituye."""
    moment = moment if moment in MOMENTS else "end"
    record = {
        "id": f"cp-{uuid.uuid4().hex[:10]}",
        "at": datetime.now(timezone.utc).isoformat(),
        "seasonOffset": int(season_offset),
        "season": season_label,
        "moment": moment,
        "momentLabel": MOMENTS[moment],
        **entry,
    }
    entries = [
        e for e in load(edition, team, profile)
        if not (int(e.get("seasonOffset") or 0) == int(season_offset) and e.get("moment") == moment)
    ]
    entries.insert(0, record)
    _store(edition, team, profile, entries[:100])
    return record


def remove(edition: int, team: str, profile: str, entry_id: str) -> bool:
    entries = load(edition, team, profile)
    kept = [e for e in entries if e.get("id") != entry_id]
    if len(kept) == len(entries):
        return False
    _store(edition, team, profile, kept)
    return True


def last_standings(entries: list[dict]) -> list[str]:
    for entry in entries:
        if entry.get("standings"):
            return list(entry["standings"])
    return []
