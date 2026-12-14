from __future__ import annotations

import threading
import time
from typing import Any

from .config import editions
from . import data, dataset_extra, overlay
from .config import DATA_DIR

_lock = threading.RLock()
_thread: threading.Thread | None = None
_started_at: float | None = None
_status: str = "idle"
_error_message: str | None = None
_steps: list[dict[str, Any]] = []


def _build_steps() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = [
        {
            "id": "health",
            "label": "API connection",
            "state": "pending",
            "rows": None,
            "clubs": None,
            "message": None,
        }
    ]

    for edition in editions():
        steps.append(
            {
                "id": f"edition-{edition}",
                "label": f"FIFA {edition} players",
                "state": "pending",
                "rows": None,
                "clubs": None,
                "message": None,
            }
        )

    steps.append(
        {
            "id": "clubs-index",
            "label": "Global club index",
            "state": "pending",
            "rows": None,
            "clubs": None,
            "message": None,
        }
    )

    return steps


def _find_step(step_id: str) -> dict[str, Any]:
    for step in _steps:
        if step["id"] == step_id:
            return step
    raise KeyError(step_id)


def _set_step(
    step_id: str,
    state: str,
    *,
    rows: int | None = None,
    clubs: int | None = None,
    message: str | None = None,
) -> None:
    step = _find_step(step_id)
    step["state"] = state
    if rows is not None:
        step["rows"] = rows
    if clubs is not None:
        step["clubs"] = clubs
    if message is not None:
        step["message"] = message


def _progress_payload() -> dict[str, int]:
    total = len(_steps)
    completed = sum(1 for step in _steps if step["state"] == "done")
    percent = round((completed / total) * 100) if total else 0
    return {
        "completedSteps": completed,
        "totalSteps": total,
        "percent": percent,
    }


def get_status() -> dict[str, Any]:
    with _lock:
        elapsed_ms = None
        if _started_at is not None:
            elapsed_ms = int((time.time() - _started_at) * 1000)

        return {
            "status": _status,
            "phase": "editions" if _status == "loading" else _status,
            "errorMessage": _error_message,
            "steps": [dict(step) for step in _steps],
            "progress": _progress_payload(),
            "elapsedMs": elapsed_ms,
        }


def _run_warmup() -> None:
    global _status, _error_message

    try:
        _set_step("health", "active")
        _set_step("health", "done")

        for edition in editions():
            step_id = f"edition-{edition}"
            _set_step(step_id, "active")

            try:
                stats = data.edition_dataset_stats(edition)
            except FileNotFoundError as error:
                _set_step(step_id, "error", message=str(error))
                with _lock:
                    _status = "error"
                    _error_message = str(error)
                return
            except ValueError as error:
                _set_step(step_id, "error", message=str(error))
                with _lock:
                    _status = "error"
                    _error_message = str(error)
                return

            _set_step(step_id, "done", rows=stats["rows"], clubs=stats["clubs"])

        _set_step("clubs-index", "active")
        clubs = data.list_all_clubs()
        _set_step("clubs-index", "done", clubs=len(clubs))

        with _lock:
            _status = "ready"
            _error_message = None
    except Exception as error:  # pragma: no cover - safety net for unexpected failures
        with _lock:
            _status = "error"
            _error_message = str(error)
        return

    # Ya «listo» para la interfaz: el buscador de jugadores se sigue preparando en segundo plano,
    # primero la edición de las partidas usadas más recientemente.
    for edition in _editions_by_recent_save():
        try:
            warm_search(edition)
        except Exception:  # pragma: no cover - el calentamiento nunca debe tumbar el backend
            continue


# --------------------------------------------------------------------------------------
# Buscador de jugadores precargado
# --------------------------------------------------------------------------------------
#
# El buscador comparte en el backend (un solo proceso para todas las secciones) el índice de
# texto, las nacionalidades, las selecciones excluidas, el mapa club -> liga y los niveles de liga.
# Todo eso se calcula la primera vez que alguien busca (unos 6 s en frío) y se pierde cada vez que
# uvicorn --reload reinicia el proceso. Aquí se precalcula para que ninguna sección pague ese coste.

_search_lock = threading.Lock()
_search_warm: set[int] = set()


def _editions_by_recent_save() -> list[int]:
    """Ediciones con partidas guardadas, de la usada más recientemente a la menos."""
    root = DATA_DIR / "career_saves"
    latest: dict[int, float] = {}
    valid = {int(e) for e in editions()}
    try:
        for path in root.glob("*/*/*/*"):
            try:
                edition = int(path.relative_to(root).parts[0])
            except (ValueError, IndexError):
                continue
            if edition in valid:
                latest[edition] = max(latest.get(edition, 0.0), path.stat().st_mtime)
    except OSError:
        return []
    return sorted(latest, key=lambda e: -latest[e])


def search_ready(edition: int) -> bool:
    return int(edition) in _search_warm


def warm_search(edition: int) -> bool:
    """Precalcula las cachés del buscador para la edición. Devuelve True si ya estaban."""
    edition = int(edition)
    already = edition in _search_warm
    if not already:
        with _search_lock:
            if edition not in _search_warm:
                data._search_index(edition)
                data._folded_nationalities(edition)
                data._national_team_clubs(edition)
                data._best11_by_club_raw(edition)
                dataset_extra.league_levels()
                for league in set(data.load_club_to_league_map(edition).values()):
                    data._league_short(league)
                _search_warm.add(edition)
    # Con una partida activa (?ctx=), el mercado puede estar «evolucionado»: también se prepara.
    ctx = overlay.active()
    if ctx and ctx[0] == edition:
        data.market_frame(edition)
    return already


def start_saved_editions_warmup() -> None:
    """Al arrancar el backend: prepara solo las ediciones con partidas guardadas (no las seis),
    en un hilo aparte, para no frenar el arranque cada vez que uvicorn --reload reinicia."""

    def run() -> None:
        for edition in _editions_by_recent_save():
            try:
                warm_search(edition)
            except Exception:  # pragma: no cover
                continue

    threading.Thread(target=run, name="search-warmup-saved", daemon=True).start()


def start_search_warmup(edition: int) -> dict[str, Any]:
    """Calienta el buscador de una edición en un hilo aparte (no bloquea la petición)."""
    edition = int(edition)
    if edition in _search_warm:
        warm_search(edition)  # rápido: solo el mercado «evolucionado» de la partida, si falta
        return {"edition": edition, "ready": True}
    ctx = overlay.active()

    def run() -> None:
        token = overlay.set_active(ctx)
        try:
            warm_search(edition)
        except Exception:  # pragma: no cover
            pass
        finally:
            overlay.reset_active(token)

    threading.Thread(target=run, name=f"search-warmup-{edition}", daemon=True).start()
    return {"edition": edition, "ready": False}


def start_warmup() -> dict[str, Any]:
    global _thread, _started_at, _status, _error_message, _steps

    with _lock:
        if _status == "ready":
            return get_status()

        if _status == "loading" and _thread is not None and _thread.is_alive():
            return get_status()

        _steps = _build_steps()
        _status = "loading"
        _error_message = None
        _started_at = time.time()
        _thread = threading.Thread(target=_run_warmup, name="bootstrap-warmup", daemon=True)
        _thread.start()

    return get_status()
