"""Resumen con IA del «tipo de reto» que forman los retos activos de la partida.

Se genera al pulsar «Actualizar datos» (o el botón del propio resumen) y se guarda en la
partida (retos_ia.json) con la huella de los ajustes de reglas usados. Si después cambias los
retos, el resumen se sigue mostrando pero marcado como desactualizado.
Usa la misma IA local (Ollama) que el Despacho IA.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from . import data, genai, overlay, rules_engine
from .saves import save_dir


def _path(edition: int, team: str, profile: str):
    return save_dir(edition, team, profile) / "retos_ia.json"


def fingerprint(edition: int, team: str, profile: str) -> str:
    settings = rules_engine.load_settings(edition, team, profile)
    raw = json.dumps(settings, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _load(edition: int, team: str, profile: str) -> dict | None:
    path = _path(edition, team, profile)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def status(edition: int, team: str, profile: str) -> dict:
    stored = _load(edition, team, profile)
    fp = fingerprint(edition, team, profile)
    return {
        "summary": (stored or {}).get("summary"),
        "generatedAt": (stored or {}).get("generatedAt"),
        "stale": not stored or stored.get("fingerprint") != fp,
        "fingerprint": fp,
    }


def _active_rules(edition: int, team: str, profile: str) -> dict:
    token = overlay.set_active((edition, team, profile))
    try:
        return data.rules_state(edition, team)
    finally:
        overlay.reset_active(token)


def _clean(text) -> str:
    cleaner = getattr(genai, "clean_text", None)
    text = str(text or "").strip()
    return cleaner(text) if callable(cleaner) else text


def _prompt(state: dict, club: str) -> str:
    active = [r for r in state["rules"] if r.get("active")]
    retos = [
        {
            "reto": r["title"],
            "limite": r["levels"][r["level"]]["text"],
            "nivel": r.get("levelLabel"),
            "historia": r.get("storyTitle") or (state.get("story") or {}).get("title") if r.get("story") else None,
        }
        for r in active
    ]
    context = {
        "club": club,
        "dificultad": state.get("modeLabel"),
        "historia": (state.get("story") or {}).get("title"),
        "retosActivos": retos,
        "retosQuitados": [r["title"] for r in state["rules"] if r.get("applies") and not r.get("active")],
    }
    return (
        "Eres el analista de un modo carrera de FIFA. Escribe SIEMPRE en español de España, sin markdown. "
        "Usa solo los datos del JSON. Describe qué tipo de partida forman estos retos juntos: el estilo de gestión "
        "que obligan a seguir, lo que lo hace difícil y cómo afrontarlo.\n"
        f"Contexto JSON:\n{json.dumps(context, ensure_ascii=False)}\n"
        "Responde SOLO con un JSON con estas claves: "
        "tipo (nombre corto y evocador del tipo de reto, máximo 6 palabras), "
        "dificultad (una de: Suave, Equilibrada, Exigente, Extrema), "
        "resumen (3 o 4 frases), "
        "claves (lista de 3 consejos cortos)."
    )


def generate(edition: int, team: str, profile: str) -> dict:
    team = team.strip()
    st = genai.check_status()
    if not st.get("available"):
        raise ConnectionError(st.get("hint") or "La IA local (Ollama) no está disponible.")
    if not st.get("modelReady"):
        raise RuntimeError(st.get("hint") or "Falta el modelo de la IA local.")
    state = _active_rules(edition, team, profile)
    if not any(r.get("active") for r in state["rules"]):
        summary = {
            "tipo": "Carrera libre",
            "dificultad": "Suave",
            "resumen": "No tienes ningún reto activo: juegas sin restricciones. Marca algunos retos para darle un objetivo a tu carrera.",
            "claves": [],
        }
    else:
        raw = genai._extract_json(genai._ollama_chat(_prompt(state, team), max_tokens=500, temperature=0.6))
        summary = {
            "tipo": _clean(raw.get("tipo"))[:80],
            "dificultad": _clean(raw.get("dificultad"))[:20],
            "resumen": _clean(raw.get("resumen")),
            "claves": [_clean(c) for c in (raw.get("claves") or []) if isinstance(c, str)][:4],
        }
    stored = {
        "summary": {**summary, "model": st.get("model"), "activeCount": state.get("activeCount")},
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "fingerprint": fingerprint(edition, team, profile),
    }
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
    return {**stored, "stale": False}
