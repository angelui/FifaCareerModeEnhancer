"""Ruta de la temporada: walkthrough por hitos de periodo en periodo.

La temporada se divide en tres periodos que se recorren en orden:

* «summer»  Mercado de verano  (ventana de verano abierta)
* «winter»  Mercado de invierno (ventana de invierno abierta y aún sin cerrar)
* «end»     Final de temporada (cerraste el invierno en la ruta; termina al pasar de temporada)

Cada periodo tiene unos hitos. Muchos se marcan solos con lo que ya guarda la partida
(movimientos de la ventana, cierres apuntados, bandeja al día, ventana abierta) y otros al
visitar su sección. Todos se pueden marcar o saltar a mano. Se guarda aparte de la plantilla
(data/career_saves/<edición>/<club>/<perfil>/season_path.json) para que «Restaurar plantilla
original» no lo borre.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from .saves import save_dir

PHASES = ("summer", "winter", "end")
PHASE_LABELS = {"summer": "Mercado de verano", "winter": "Mercado de invierno", "end": "Final de temporada"}
REVIEW_PHASE_LABELS = {"summer": "Tras la revisión de octubre", "winter": "Tras la revisión de marzo"}
PHASE_SHORT = {"summer": "Verano", "winter": "Invierno", "end": "Final"}

# auto: cómo se marca solo · visit: sección cuya visita lo marca · final: hito que cierra el periodo.
MILESTONES: dict[str, list[dict[str, Any]]] = {
    "summer": [
        {"id": "summer.board", "label": "Objetivos de la junta", "short": "Junta",
         "hint": "Mira qué te pide la junta esta temporada antes de gastar.",
         "section": "objectives-matches", "visit": "objectives-matches"},
        {"id": "summer.squad", "label": "Plantilla y roles", "short": "Plantilla",
         "hint": "Repasa roles, contratos que vencen y huecos por posición.",
         "section": "squad-info", "visit": "squad-info"},
        {"id": "summer.sales", "label": "Salidas y ventas", "short": "Salidas",
         "hint": "Haz sitio y caja: ventas, cesiones o rescisiones en el Editor.",
         "section": "squad-editor", "auto": "departures"},
        {"id": "summer.signings", "label": "Fichajes de verano", "short": "Fichajes",
         "hint": "Busca refuerzos en el Mercado y apúntalos en el Editor.",
         "section": "roster-tools", "auto": "arrivals"},
        {"id": "summer.review", "label": "Revisión de octubre", "short": "Octubre",
         "hint": "A mediados de octubre: avisos, retos en peligro y precios de tu preselección. No abre ventana.",
         "section": "squad-editor", "tab": "season", "auto": "review"},
        {"id": "summer.close", "label": "Cerrar el verano", "short": "Abrir invierno",
         "hint": "Cuando llegues al mercado de invierno en el FIFA, ábrelo en el Editor.",
         "section": "squad-editor", "tab": "season", "auto": "winter_open", "final": True},
    ],
    "winter": [
        {"id": "winter.checkpoint", "label": "Cierre de mitad de temporada", "short": "Cierre",
         "hint": "Apunta clasificación y top 5 de goles, partidos y asistencias.",
         "section": "squad-editor", "tab": "season", "auto": "checkpoint_winter"},
        {"id": "winter.inbox", "label": "Bandeja al día", "short": "Bandeja",
         "hint": "Responde a la junta, la prensa y el vestuario.",
         "section": "inbox", "auto": "inbox_clear"},
        {"id": "winter.moves", "label": "Movimientos de invierno", "short": "Mercado",
         "hint": "Corrige la plantilla: un fichaje o una salida si hace falta.",
         "section": "roster-tools", "auto": "winter_moves"},
        {"id": "winter.review", "label": "Revisión de marzo", "short": "Marzo",
         "hint": "A mediados de marzo: avisos, retos en peligro y precios de tu preselección. No abre ventana.",
         "section": "squad-editor", "tab": "season", "auto": "review"},
        {"id": "winter.close", "label": "Cerrar el invierno", "short": "Cerrar mercado",
         "hint": "Cuando el FIFA cierre el mercado de invierno, márcalo aquí para pasar al final de temporada.",
         "section": None, "auto": "winter_closed", "final": True},
    ],
    "end": [
        {"id": "end.checkpoint", "label": "Clasificación final y top 5", "short": "Cierre",
         "hint": "Apunta cómo acabó la liga y tus máximos goleadores.",
         "section": "squad-editor", "tab": "season", "auto": "checkpoint_end"},
        {"id": "end.inbox", "label": "Bandeja al día", "short": "Bandeja",
         "hint": "Cierra los mensajes pendientes antes de hacer balance.",
         "section": "inbox", "auto": "inbox_clear"},
        {"id": "end.story", "label": "Historia de la temporada", "short": "Historia",
         "hint": "Repasa los arcos de la temporada en la Historia de la carrera.",
         "section": "journal", "visit": "journal"},
        {"id": "end.renewals", "label": "Contratos y renovaciones", "short": "Contratos",
         "hint": "Decide a quién renuevas: los demás se irán libres al pasar de temporada.",
         "section": "squad-info", "visit": "squad-info"},
        {"id": "end.advance", "label": "Pasar de temporada", "short": "Nueva temporada",
         "hint": "Responde las preguntas de cierre y pasa a la temporada siguiente en el Editor.",
         "section": "squad-editor", "tab": "season", "auto": "advanced", "final": True},
    ],
}

_BY_ID = {m["id"]: m for phase in PHASES for m in MILESTONES[phase]}


def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "season_path.json"


def load(edition: int, team: str, profile: str) -> dict:
    path = _path(edition, team, profile)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("marks", {})
    data.setdefault("winterClosed", [])
    data.setdefault("hidden", False)
    return data


def _store(edition: int, team: str, profile: str, data: dict) -> None:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def _key(offset: int, milestone_id: str) -> str:
    return f"{int(offset)}:{milestone_id}"


def current_phase(window: str, offset: int, data: dict) -> str:
    if window != "winter":
        return "summer"
    return "end" if int(offset) in {int(x) for x in data.get("winterClosed") or []} else "winter"


def _auto_done(kind: str | None, facts: dict) -> bool:
    if not kind:
        return False
    return bool(facts.get(kind))


def view(*, data: dict, season: str, offset: int, window: str, facts: dict) -> dict:
    phase = current_phase(window, offset, data)
    marks = data.get("marks") or {}
    milestones = []
    for m in MILESTONES[phase]:
        mark = marks.get(_key(offset, m["id"]))
        auto = _auto_done(m.get("auto"), facts)
        if auto:
            status, how = "done", "auto"
        elif mark in ("done", "visited"):
            status, how = "done", "manual" if mark == "done" else "visited"
        elif mark == "skipped":
            status, how = "skipped", "manual"
        else:
            status, how = "todo", None
        milestones.append({
            "id": m["id"],
            "label": m["label"],
            "short": m["short"],
            "hint": m["hint"],
            "section": m.get("section"),
            # Pestaña de la sección (p. ej. «Temporada y ventanas» del Editor).
            "tab": m.get("tab"),
            "final": bool(m.get("final")),
            "status": status,
            "how": how,
            # Hitos que se marcan solos: no se pueden desmarcar a mano mientras el dato siga ahí.
            "locked": auto,
            "autoRule": m.get("auto"),
            "visitRule": m.get("visit"),
        })
    pending = [m for m in milestones if m["status"] == "todo"]
    # El siguiente paso es el primer hito pendiente que no sea el de cierre; si solo queda ese, el cierre.
    nxt = next((m for m in pending if not m["final"]), pending[0] if pending else None)
    for m in milestones:
        m["current"] = nxt is not None and m["id"] == nxt["id"]
    index = PHASES.index(phase)
    done = sum(1 for m in milestones if m["status"] != "todo")
    phases = [
        {"id": p, "label": PHASE_LABELS[p], "short": PHASE_SHORT[p],
         "state": "done" if i < index else "current" if i == index else "todo"}
        for i, p in enumerate(PHASES)
    ]
    return {
        "season": season,
        "seasonOffset": int(offset),
        "window": window,
        "phase": phase,
        # Con la revisión hecha el mercado ya cerró: se dice aunque los hitos sigan siendo los del periodo.
        "phaseLabel": (REVIEW_PHASE_LABELS.get(phase) if facts.get("review") else None) or PHASE_LABELS[phase],
        "phases": phases,
        "milestones": milestones,
        "next": nxt,
        "progress": {"done": done, "total": len(milestones)},
        "hidden": bool(data.get("hidden")),
        "facts": facts,
    }


def _stamp(data: dict) -> None:
    data["updatedAt"] = datetime.now(timezone.utc).isoformat()


def mark(data: dict, offset: int, milestone_id: str, value: str | None) -> dict:
    if milestone_id not in _BY_ID:
        raise ValueError("Hito desconocido")
    key = _key(offset, milestone_id)
    if value:
        data["marks"][key] = value
    else:
        data["marks"].pop(key, None)
    _stamp(data)
    return data


def visit(data: dict, offset: int, phase: str, section: str) -> bool:
    """Marca como visitados los hitos del periodo actual que se cumplen al entrar en esa sección."""
    changed = False
    for m in MILESTONES.get(phase, []):
        key = _key(offset, m["id"])
        if m.get("visit") == section and key not in data["marks"]:
            data["marks"][key] = "visited"
            changed = True
    if changed:
        _stamp(data)
    return changed


def set_winter_closed(data: dict, offset: int, closed: bool) -> dict:
    current = {int(x) for x in data.get("winterClosed") or []}
    if closed:
        current.add(int(offset))
    else:
        current.discard(int(offset))
    data["winterClosed"] = sorted(current)
    _stamp(data)
    return data


def save(edition: int, team: str, profile: str, data: dict) -> None:
    _store(edition, team, profile, data)
