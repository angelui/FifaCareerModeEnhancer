"""Copias de la partida: guardar un punto de control y volver a él.

Cada copia es la carpeta completa de la partida (plantilla, reglas, Bandeja, diario, IA…), porque
restaurar solo una parte dejaría datos que no cuadran entre sí. Se guardan fuera de
``data/career_saves`` para que no aparezcan como partidas y no entren en git:

    _backups/partidas/<edición>/<club>/<perfil>/<id>/info.json   ficha con fecha y características
    _backups/partidas/<edición>/<club>/<perfil>/<id>/partida/    los archivos de la partida

``info.json`` se escribe al final: una carpeta sin él es una copia a medias y no se ofrece. Antes de
cargar una copia se guarda sola la partida que había (``kind: "auto"``), para poder deshacerlo.

También se guarda sola antes de los pasos sin vuelta atrás del Editor (``kind: "step"``, con ``step`` =
winter, advance o reset): ver ``before_step``.

Solo se conservan las 3 copias más nuevas del usuario, la última automática de carga y la última de cada
paso: al guardar, cargar o dar el paso bien, las demás se borran.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import ai_jobs, career_chat, inbox, overlay, transfer_report
from .config import PROJECT_ROOT
from .saves import save_dir

COPIES_ROOT = PROJECT_ROOT / "_backups" / "partidas"
KEEP_MANUAL, KEEP_AUTO = 3, 1
LOCK_TIMEOUT_S = 15
KIND_MANUAL, KIND_AUTO, KIND_STEP = "manual", "auto", "step"
STEP_LABEL = {  # acciones del Editor que no se pueden deshacer
    "winter": "Antes de abrir el invierno",
    "advance": "Antes de pasar de temporada",
    "reset": "Antes de restaurar la plantilla",
}
MOVE_LABEL = {  # tipos de movimiento de overlay
    "signing": "Llega", "free_in": "Llega libre", "loan_in": "Llega cedido", "youth": "Sube de la cantera",
    "sale": "Vendido", "loan_out": "Sale cedido", "exit": "Sale", "release": "Rescindido",
}
_ID_RE = re.compile(r"^\d{8}-\d{6}-\d{3}$")


def _root(edition: int, team: str, profile: str) -> Path:
    # Mismos nombres de carpeta que la partida (save_dir ya los limpia).
    folder = save_dir(edition, team, profile)
    return COPIES_ROOT / folder.parent.parent.name / folder.parent.name / folder.name


@contextmanager
def _quiet():
    """Espera a que Bandeja, chat, informes e IA terminen de escribir, para no copiar ni pisar a medias."""
    taken = []
    try:
        for lock in (inbox._LOCK, career_chat._LOCK, transfer_report._LOCK, ai_jobs._LOCK, overlay._LOCK):
            if not lock.acquire(timeout=LOCK_TIMEOUT_S):
                raise ValueError("La partida se está actualizando. Espera unos segundos y vuelve a intentarlo.")
            taken.append(lock)
        yield
    finally:
        for lock in reversed(taken):
            lock.release()


def _files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix != ".tmp")


def _same(a: Path, b: Path) -> bool:
    left, right = _files(a), _files(b)
    return [p.name for p in left] == [p.name for p in right] and all(
        x.read_bytes() == y.read_bytes() for x, y in zip(left, right)
    )


def _json(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def describe(folder: Path, edition: int) -> dict:
    """Características de una partida guardada, leídas de sus archivos."""
    squad, story, path = (_json(folder / n) for n in ("squad.json", "story_state.json", "season_path.json"))
    offset = int(squad.get("seasonOffset") or 0)
    players = squad.get("players") or []
    ratings = [int(p["overall"]) for p in players if p.get("overall")]
    budget = squad.get("budget") or {}
    last = next((m for m in squad.get("movements") or [] if m.get("name")), None)  # el más nuevo va primero
    meters = story.get("meters") or {}
    return {
        "season": inbox._season_label(edition, offset),
        "moment": overlay.moment_label(squad, winter_closed=offset in (path.get("winterClosed") or [])),
        "players": len(players) or None,  # None: la plantilla nunca se editó, es la original
        "average": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "transferBudget": budget.get("maxTransfer"),
        "wageBudget": budget.get("maxWage"),
        "meters": [{"label": label, "value": meters[key]} for key, label in inbox.METERS.items() if key in meters],
        "lastMove": f"{MOVE_LABEL.get(last.get('kind'), 'Último movimiento')}: {last['name']}" if last else None,
    }


def _all(edition: int, team: str, profile: str) -> list[dict]:
    root = _root(edition, team, profile)
    if not root.is_dir():
        return []
    found = []
    for folder in root.iterdir():
        info = _json(folder / "info.json") if _ID_RE.match(folder.name) else {}
        if info:
            found.append({**info, "id": folder.name})
    return sorted(found, key=lambda c: c["id"], reverse=True)


def _split(copies: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """Separa las copias (de más nueva a más antigua) en: del usuario, de carga y de pasos del Editor."""
    auto = [c for c in copies if c.get("kind") == KIND_AUTO]
    steps = [c for c in copies if c.get("kind") == KIND_STEP]
    return [c for c in copies if c.get("kind") not in (KIND_AUTO, KIND_STEP)], auto, steps


def _latest_steps(steps: list[dict]) -> list[dict]:
    """La copia más nueva de cada paso."""
    latest: dict[str, dict] = {}
    for copy in steps:
        latest.setdefault(str(copy.get("step")), copy)
    return list(latest.values())


def listing(edition: int, team: str, profile: str) -> dict:
    """Las 3 copias más nuevas hechas por el usuario y, aparte, las automáticas: la de la última carga
    (``undo``) y la última de cada paso sin vuelta atrás (``steps``)."""
    manual, auto, steps = _split(_all(edition, team, profile))
    # Las características se leen de la propia copia, no de su ficha: así mejoran también en las antiguas.
    root = _root(edition, team, profile)

    def fresh(copy: dict) -> dict:
        return {**copy, **describe(root / copy["id"] / "partida", edition)}

    return {
        "copies": [fresh(c) for c in manual[:KEEP_MANUAL]],
        "undo": fresh(auto[0]) if auto else None,
        "steps": [{**fresh(c), "stepLabel": STEP_LABEL.get(str(c.get("step")), "Copia automática")} for c in _latest_steps(steps)],
    }


def _prune(edition: int, team: str, profile: str) -> None:
    """Borra las copias que sobran. Se llama solo después de guardar, cargar o dar un paso bien."""
    manual, auto, steps = _split(_all(edition, team, profile))
    keep = {c["id"] for c in _latest_steps(steps)}
    for copy in manual[KEEP_MANUAL:] + auto[KEEP_AUTO:] + [c for c in steps if c["id"] not in keep]:
        _remove(edition, team, profile, copy["id"])


def _remove(edition: int, team: str, profile: str, copy_id: str) -> None:
    folder = _root(edition, team, profile) / copy_id
    try:
        (folder / "info.json").unlink()  # primero la ficha: a medio borrar ya no se ofrece
    except OSError:
        return  # en uso: se borrará la próxima vez
    shutil.rmtree(folder, ignore_errors=True)


def _write(edition: int, team: str, profile: str, kind: str, **extra) -> dict:
    source = save_dir(edition, team, profile)
    files = _files(source)
    if not files:
        raise ValueError("Esta partida todavía no tiene nada que guardar.")
    root = _root(edition, team, profile)
    while True:
        now = datetime.now(timezone.utc)
        target = root / f"{now:%Y%m%d-%H%M%S}-{now.microsecond // 1000:03d}"
        if not target.exists():
            break
        time.sleep(0.002)
    data = target / "partida"
    data.mkdir(parents=True)
    for path in files:
        shutil.copy2(path, data / path.name)  # copy2: la fecha del archivo dice si la IA está al día
    if not _same(source, data):
        shutil.rmtree(target, ignore_errors=True)
        raise ValueError("La partida cambió mientras se guardaba. Vuelve a intentarlo.")
    info = {"createdAt": now.isoformat(), "kind": kind, **extra, **describe(data, edition)}
    (target / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return {**info, "id": target.name}


def save(edition: int, team: str, profile: str) -> dict:
    """Guarda la partida. Si no ha cambiado desde la última copia no crea otra igual."""
    with _quiet():
        latest = next(iter(_split(_all(edition, team, profile))[0]), None)
        if latest and _same(save_dir(edition, team, profile), _root(edition, team, profile) / latest["id"] / "partida"):
            return {"copy": latest, "unchanged": True}
        copy = _write(edition, team, profile, KIND_MANUAL)
        _prune(edition, team, profile)
        return {"copy": copy, "unchanged": False}


def before_step(edition: int, team: str, profile: str, step: str) -> dict | None:
    """Copia la partida antes de un paso sin vuelta atrás. None si la partida aún no tiene archivos.

    No borra la copia anterior del mismo paso: eso lo hace ``step_done`` cuando el paso sale bien. Si el
    paso se rechaza, ``step_failed`` quita esta copia y la anterior sigue ahí."""
    if not _files(save_dir(edition, team, profile)):
        return None
    try:
        with _quiet():
            return _write(edition, team, profile, KIND_STEP, step=step)
    except (OSError, ValueError) as error:
        detail = str(error) if isinstance(error, ValueError) else "Comprueba que queda espacio en el disco."
        raise ValueError(f"No se pudo hacer la copia de seguridad previa, así que no se ha cambiado nada. {detail}") from error


def step_done(edition: int, team: str, profile: str) -> None:
    _prune(edition, team, profile)


def step_failed(edition: int, team: str, profile: str, copy: dict | None) -> None:
    if copy:
        _remove(edition, team, profile, copy["id"])


def _replace(source: Path, target: Path) -> None:
    for attempt in range(10):  # en Windows falla si alguien lo está leyendo justo en ese momento
        try:
            source.replace(target)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.05)


def _put(source: Path, target: Path) -> None:
    """Deja en ``target`` exactamente los archivos de ``source``."""
    files = _files(source)
    target.mkdir(parents=True, exist_ok=True)
    staged = []
    for path in files:  # primero se copia todo: si falta espacio, la partida sigue intacta
        tmp = target / f"{path.name}.tmp"
        shutil.copy2(path, tmp)
        staged.append((tmp, target / path.name))
    for tmp, final in staged:
        _replace(tmp, final)
    names = {p.name for p in files}
    for path in _files(target):
        if path.name not in names:
            path.unlink()


def load(edition: int, team: str, profile: str, copy_id: str) -> dict:
    """Vuelve a una copia. Antes guarda sola la partida actual; si algo falla, la deja como estaba."""
    source = _root(edition, team, profile) / str(copy_id) / "partida"
    if not _ID_RE.match(str(copy_id or "")) or not (source.parent / "info.json").is_file() or not _files(source):
        raise ValueError("Esa copia ya no existe o está incompleta.")
    current = save_dir(edition, team, profile)
    loaded = {**_json(source.parent / "info.json"), "id": copy_id}
    with _quiet():
        before = _write(edition, team, profile, KIND_AUTO) if _files(current) else None
        try:
            _put(source, current)
        except OSError as error:
            if before:
                _put(_root(edition, team, profile) / before["id"] / "partida", current)
            raise ValueError("No se pudo cargar la copia. Tu partida sigue como estaba.") from error
        finally:
            overlay._CACHE.pop(overlay._path(edition, team, profile), None)
            overlay._forget(edition, team, profile)
        _prune(edition, team, profile)
    return {"loaded": loaded, "undo": before}
