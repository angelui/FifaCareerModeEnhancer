"""Resultados guardados del Despacho IA.

La IA ya no se lanza sola al abrir la app: cada parte del Despacho IA tiene su botón y se
ejecuta solo cuando el usuario lo pulsa. Cada resultado se guarda en la partida
(ai_cache.json) con la "huella" de los datos usados y la fecha. Si después cambian los datos
(Editor, fichajes, reglas, nueva temporada), la huella deja de coincidir: el Despacho IA sigue
mostrando la última generación, pero avisa de que no está actualizada.
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from typing import Any

from . import genai, overlay, rules_engine
from .saves import load_state, save_dir

TOOLS = ["temporada", "ojeador", "director", "prensa", "junta"]
TOOL_LABELS = {
    "temporada": "Narrador",
    "ojeador": "Ojeador",
    "director": "Director deportivo",
    "director_auto": "Director deportivo (sin IA)",
    "prensa": "Sala de prensa",
    "junta": "Presidente",
}

RETIRED_TOOLS = {"temporada", "prensa", "junta"}

_LOCK = threading.Lock()


def _key(edition: int, team: str, profile: str | None) -> tuple[int, str, str]:
    return int(edition), team.strip(), (profile or "default").strip() or "default"


def _cache_path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "ai_cache.json"


def fingerprint(edition: int, team: str, profile: str) -> str:
    """Huella de los datos que usa la IA: plantilla editada + temporada + reglas de la partida."""
    edited = overlay.load(edition, team, profile) or {}
    try:
        season = load_state(edition, team, profile).season
    except Exception:
        season = 1
    raw = json.dumps(
        {"e": edition, "t": team, "p": profile, "o": edited.get("updatedAt") or "base", "s": season,
         "r": rules_engine.settings_mtime(edition, team, profile)},
        sort_keys=True,
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def load_cache(edition: int, team: str, profile: str) -> dict:
    path = _cache_path(edition, team, profile)
    if not path.is_file():
        return {"results": {}, "meta": {}}
    try:
        cache = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"results": {}, "meta": {}}
    results = cache.setdefault("results", {})
    # Generaciones antiguas pueden traer objetos como texto o caracteres rotos: se limpian al leer.
    for tool, result in list(results.items()):
        results[tool] = genai.sanitize_result(result)
    meta = cache.setdefault("meta", {})
    # Formato antiguo (generación en segundo plano): una sola huella y fecha para todo.
    for tool in cache["results"]:
        meta.setdefault(tool, {"fingerprint": cache.get("fingerprint"), "generatedAt": cache.get("generatedAt")})
    return cache


def _store_cache(edition: int, team: str, profile: str, cache: dict) -> None:
    path = _cache_path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def record_result(edition: int, team: str, profile: str | None, tool: str, result: dict) -> None:
    """Guarda la última ejecución de una parte del Despacho IA."""
    key = _key(edition, team, profile)
    fp = fingerprint(*key)
    with _LOCK:
        cache = load_cache(*key)
        cache["results"][tool] = result
        cache["meta"][tool] = {"fingerprint": fp, "generatedAt": datetime.now(timezone.utc).isoformat()}
        cache.pop("fingerprint", None)
        cache.pop("generatedAt", None)
        cache.pop("errors", None)
        _store_cache(*key, cache)


def background_status(edition: int, team: str, profile: str, ollama: dict | None = None) -> dict:
    """Estado de las generaciones guardadas: cuáles hay y cuáles están desactualizadas."""
    key = _key(edition, team, profile)
    fp = fingerprint(*key)
    cache = load_cache(*key)
    meta = {
        tool: {
            "generatedAt": info.get("generatedAt"),
            "stale": info.get("fingerprint") != fp,
        }
        for tool, info in cache["meta"].items()
        if tool in cache["results"]
    }
    # Narrador, Sala de prensa y Presidente pasaron a la Bandeja del despacho: sus generaciones
    # antiguas se siguen viendo, pero ya no avisan de «desactualizada».
    stale_tools = [tool for tool, info in meta.items() if info["stale"] and tool not in RETIRED_TOOLS]
    dates = [info["generatedAt"] for info in meta.values() if info.get("generatedAt")]
    return {
        "tools": TOOLS,
        "labels": TOOL_LABELS,
        "running": False,
        "current": None,
        "done": list(cache["results"].keys()),
        "errors": {},
        "results": cache["results"],
        "meta": meta,
        "generatedAt": max(dates) if dates else None,
        "fingerprint": fp,
        # Hay generaciones hechas con datos anteriores a los cambios del usuario.
        "stale": bool(stale_tools),
        "staleTools": stale_tools,
        "ollama": ollama,
    }


def start(edition: int, team: str, profile: str, *, force: bool = False) -> dict:
    """Compatibilidad: ya no se genera nada en segundo plano; solo devuelve el estado."""
    return background_status(edition, team, profile)
