"""Revisión de mercado entre ventanas: lo que depende de datos fuera de la plantilla.

La marca de la revisión vive en la partida (`overlay.run_review`, clave `reviews`). Aquí está lo
que necesita mirar la preselección, las promesas o las reglas:

* «Antes / Ahora» de la preselección: antes de cada cambio de ventana (abrir el invierno o pasar de
  temporada) se guarda una foto de los jugadores preseleccionados (`shortlistRef`). Después,
  `compare` enseña qué cambió de precio o de situación. La revisión NO sustituye esa foto: así
  se ve todo lo ocurrido desde el último mercado.
* Promesas de cesión o venta: se quedan pendientes. Aquí solo se calcula cómo se muestran
  («Pendiente hasta la ventana…») y si están cerca de vencer. La revisión no las cumple, no las
  incumple y no crea promesas.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from . import overlay

# Campos que se comparan en la preselección: (clave del jugador, etiqueta).
WATCHED = (("value", "Valor"), ("wage", "Sueldo"), ("overall", "Media"), ("club", "Club"), ("contract", "Contrato"),
           ("releaseClause", "Cláusula"))


def _row(record: dict) -> dict:
    return {
        "value": int(record.get("value") or 0),
        "wage": int(record.get("wage") or 0),
        "overall": int(record.get("overall") or 0),
        "club": str(record.get("club") or ""),
        "contract": str(record.get("contract") or ""),
        "releaseClause": int(record.get("releaseClause") or 0),
        "inMySquad": bool(record.get("inMySquad")),
        "isFreeAgent": bool(record.get("isFreeAgent")),
    }


def snapshot(players: list[dict]) -> dict[str, dict]:
    """Foto de los jugadores preseleccionados: {id: datos que se comparan}."""
    return {str(p.get("id")): _row(p) for p in players if p.get("id")}


def compare(before: dict | None, record: dict) -> dict | None:
    """Qué cambió de un jugador desde la foto. None si no hay foto suya o no cambió nada."""
    if not before:
        return None
    now = _row(record)
    fields = [{"key": key, "label": label, "before": before.get(key), "now": now.get(key)}
              for key, label in WATCHED if before.get(key) != now.get(key)]
    # Situación: ya es tuyo o ha quedado libre.
    for key, label in (("inMySquad", "En tu plantilla"), ("isFreeAgent", "Agente libre")):
        if bool(before.get(key)) != now[key]:
            fields.append({"key": key, "label": label, "before": bool(before.get(key)), "now": now[key]})
    return {"fields": fields, "before": before, "now": now} if fields else None


def capture_ref(edition: int, team: str, profile: str, payload: dict, label: str) -> None:
    """Guarda en `payload` la foto de la preselección antes de cambiar de ventana.

    Se llama con el contexto de la partida activo. Nunca bloquea la acción principal.
    """
    try:
        from . import transfer_report

        players = transfer_report.shortlist(edition, team, profile)["players"]
        payload["shortlistRef"] = {
            "label": label,
            "at": datetime.now(timezone.utc).isoformat(),
            "players": snapshot(players),
        }
    except Exception:
        pass


def shortlist_changes(payload: dict | None, players: list[dict]) -> list[dict]:
    """Cambios de la preselección desde la última foto: [{id, label, fields, before, now}]."""
    ref = (payload or {}).get("shortlistRef") or {}
    rows = ref.get("players") or {}
    out = []
    for player in players:
        change = compare(rows.get(str(player.get("id"))), player)
        if change:
            out.append({"id": str(player.get("id")), "name": player.get("name"), "since": ref.get("label"), **change})
    return out


# --------------------------------------------------------------------------------------
# Promesas pendientes entre ventanas
# --------------------------------------------------------------------------------------

# Qué mercado hay al llegar a cada cierre: el cierre «winter» se revisa al abrir el invierno y el
# «end» al pasar de temporada (mercado de verano).
DUE_WINDOW = {"winter": "winter", "end": "summer"}
DUE_TEXT = {"winter": "Pendiente hasta el mercado de invierno", "end": "Pendiente hasta el mercado de verano"}
PROMISE_KINDS_BY_WINDOW = ("sell", "loan")


def due_info(promise: dict, payload: dict | None) -> dict:
    """Texto «Pendiente hasta la ventana…» y si vence en el próximo mercado (ya hecha la revisión).

    Solo informa: nunca cambia la promesa.
    """
    due = promise.get("due") or {}
    moment = due.get("moment")
    waiting = promise.get("status") == "open"
    label = DUE_TEXT.get(moment, "")
    current_offset = int((payload or {}).get("seasonOffset") or 0)
    window = overlay.current_window(payload)
    # Cerca de vencer: la revisión de este periodo ya está hecha y el cierre que la revisa es el siguiente.
    next_closure = "winter" if window == "summer" else "end"
    near = bool(
        waiting and overlay.review_done(payload) and int(due.get("offset") or 0) == current_offset and moment == next_closure
    )
    return {"pendingUntil": label if waiting else "", "nearDue": near,
            "nearText": "Vence en el próximo mercado" if near else ""}


def review_view(payload: dict | None, season_start: int, risk: dict | None = None, promises: list[dict] | None = None) -> dict:
    """Estado de la revisión para el Editor, el Resumen, el Mapa y la barra superior."""
    status = overlay.review_status(payload)
    year = season_start if status["window"] == "summer" else season_start + 1
    month = 10 if status["slot"] == "oct" else 3
    status["date"] = f"15 de {'octubre' if month == 10 else 'marzo'} de {year}"
    status["advice"] = "Fuera de ventana: solo agentes libres" if status["outsideWindow"] else ""
    atrisk = [r for r in (risk or {}).get("atRisk") or []]
    failing = [r for r in (risk or {}).get("failing") or []]
    status["risk"] = {"failing": failing, "atRisk": atrisk}
    near = [p for p in promises or [] if p.get("nearDue")]
    status["promisesNearDue"] = [{"id": p.get("id"), "text": p.get("text")} for p in near]
    status["autoProgression"] = overlay.auto_progression(payload)
    return status
