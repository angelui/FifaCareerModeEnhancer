"""IA local (Ollama) para la sección "Despacho".

Cada herramienta es un rol del modo carrera de FIFA (ojeador, director deportivo, prensa,
junta directiva). Todas reciben como contexto los datos reales del club y las reglas del
motor de realismo, para que la IA no invente fichajes imposibles ni objetivos absurdos.
"""

from __future__ import annotations

import ast
import json
import os
import random
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from . import config, data

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "qwen2.5:3b"  # Solo si no hay OLLAMA_MODEL ni "ai.ollamaModel" en app.json
REQUEST_TIMEOUT_SEC = 240
SIGNING_CANDIDATE_LIMIT = 20
DIRECTOR_AI_CANDIDATES = 12  # candidatos que ve la IA (el modo sin IA puntúa los 20)
DIRECTOR_AI_PICKS = 4  # con IA se muestran 4 jugadores; sin IA, 8
DIRECTOR_MAX_TOKENS = 400  # plan + 5 motivos + 1-2 salidas caben de sobra

TOOLS = {"temporada", "ojeador", "director", "prensa", "junta"}
LEGACY_SCOPES = {"all": "temporada", "narrative": "temporada", "context": "temporada", "objectives": "junta", "signings": "director"}

STYLE_RULES = (
    "Escribe SIEMPRE en español de España, con tono de prensa deportiva y del modo carrera de FIFA. "
    "Usa SOLO los datos del contexto JSON: no inventes jugadores, cifras, títulos ni resultados. "
    "Respeta las reglas de realismo del contexto (prestigio, viabilidad, presupuesto, jerarquía salarial). "
    "Sé concreto: nombra jugadores y cifras del contexto. Nada de markdown. "
    "Si el contexto trae «partida» (clasificación real, goleadores, fichajes, progresión, retos en peligro), "
    "manda sobre las previsiones: cuenta lo que está pasando de verdad en la partida."
)


def _clean_setting(value: Any) -> str:
    """Quita espacios y comillas sobrantes (p. ej. `set OLLAMA_MODEL="qwen2.5:3b"` en Windows)."""
    return str(value or "").strip().strip("\"'").strip()


# Modelo elegido en «Herramientas de IA». Es un ajuste del ordenador (depende de lo que haya instalado
# en Ollama), no de la partida, así que no entra en las copias de «Guardar partida».
SETTINGS_PATH = config.DATA_DIR / "ai_settings.json"


def _chosen_model() -> str:
    try:
        return _clean_setting(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")).get("model"))
    except (OSError, ValueError, AttributeError):
        return ""


def set_model(name: str) -> dict:
    """Guarda el modelo que usarán todas las funciones de IA. Solo admite uno instalado en Ollama."""
    name = _clean_setting(name)
    status = check_status()
    if not status["available"]:
        raise ConnectionError(status["hint"])
    if name not in status["models"]:
        raise ValueError(f"El modelo {name or '(vacío)'} no está instalado en Ollama.")
    tmp = SETTINGS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps({"model": name}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(SETTINGS_PATH)
    return check_status()


def _configured_model() -> str:
    """Orden: elegido en la app, OLLAMA_MODEL, app.json y, si no hay nada, DEFAULT_MODEL."""
    chosen = _chosen_model()
    if chosen:
        return chosen
    env_model = _clean_setting(os.environ.get("OLLAMA_MODEL"))
    if env_model:
        return env_model
    try:
        ai_cfg = config.load_app_config().get("ai") or {}
    except (OSError, ValueError):
        ai_cfg = {}
    return _clean_setting(ai_cfg.get("ollamaModel")) or DEFAULT_MODEL


def ollama_config() -> tuple[str, str]:
    base = (_clean_setting(os.environ.get("OLLAMA_BASE_URL")) or DEFAULT_OLLAMA_URL).rstrip("/")
    model = _configured_model()
    # Si check_status() ya encontró el nombre exacto instalado en Ollama, se usa ese.
    return base, _RESOLVED_MODELS.get(model, model)


# Nombre configurado -> nombre exacto tal y como lo lista Ollama (/api/tags).
_RESOLVED_MODELS: dict[str, str] = {}


def _match_installed(model: str, installed: list[str]) -> str | None:
    """Busca el modelo configurado entre los instalados, sin depender de una lista fija.

    Acepta cualquier nombre de Ollama (qwen2.5:3b, phi3:mini, llama3.2:3b...). Si el nombre
    configurado no lleva etiqueta (p. ej. "qwen2.5"), vale "qwen2.5:latest" o la primera
    variante instalada ("qwen2.5:3b").
    """
    if model in installed:
        return model
    lowered = {name.lower(): name for name in installed}
    if model.lower() in lowered:
        return lowered[model.lower()]
    if ":" not in model:
        if f"{model.lower()}:latest" in lowered:
            return lowered[f"{model.lower()}:latest"]
        for name in installed:
            if name.lower().startswith(f"{model.lower()}:"):
                return name
    return None


def check_status() -> dict:
    base = (_clean_setting(os.environ.get("OLLAMA_BASE_URL")) or DEFAULT_OLLAMA_URL).rstrip("/")
    model = _configured_model()
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return {
            "available": False,
            "model": model,
            "baseUrl": base,
            "modelReady": False,
            "models": [],
            "hint": f"Ollama no está arrancado. Ábrelo y ejecuta: ollama pull {model}",
        }

    models: list[str] = []
    for entry in payload.get("models") or []:
        name = entry.get("name") or entry.get("model") or ""
        # Los modelos de «embeddings» no escriben texto: no sirven para ninguna función.
        family = str((entry.get("details") or {}).get("family") or "").lower()
        if "embed" in name.lower() or "bert" in family:
            continue
        if name and name not in models:
            models.append(name)
    resolved = _match_installed(model, models)
    if resolved:
        _RESOLVED_MODELS[model] = resolved
    else:
        _RESOLVED_MODELS.pop(model, None)
    installed_hint = f" Instalados: {', '.join(models[:6])}." if models else ""
    return {
        "available": True,
        "model": resolved or model,
        "configuredModel": model,
        "baseUrl": base,
        "modelReady": resolved is not None,
        "models": models,
        "hint": None if resolved else f"Falta el modelo {model}. Ejecuta: ollama pull {model}.{installed_hint}",
    }


# --------------------------------------------------------------------------------------
# Contexto
# --------------------------------------------------------------------------------------

def _partida(edition: int, club: str, profile_id: str | None, real: dict) -> dict | None:
    """Contexto de la partida (clasificación, cambios, goleadores, progresión, retos en peligro)."""
    from . import game_context, overlay

    profile = profile_id or ((overlay.active() or (None, None, None))[2]) or "default"
    try:
        return game_context.compact(game_context.build(edition, club, profile, real=real))
    except Exception:  # sin partida o con datos raros: la IA sigue con el contexto del club
        return None


def _club_context(edition: int, club: str, profile_id: str | None = None, with_partida: bool = True) -> dict[str, Any]:
    real = data.club_realism(edition, club)
    narrative = data.club_narrative(edition, club)
    profile = narrative.get("profile") or {}
    roles = real.get("roles") or []
    return {
        "club": club,
        "fifa": edition,
        "temporada": real.get("season"),
        "liga": (real.get("league") or {}).get("short"),
        "prestigio": f"{real['prestige']['value']}/10 ({real['prestige']['label']})",
        "posicionPrevistaEnLiga": real["prestige"].get("leagueRank"),
        "equiposEnLiga": real["prestige"].get("leagueSize"),
        "nivel": (narrative.get("philosophy") or {}).get("tierLabel"),
        "identidad": (narrative.get("philosophy") or {}).get("tags"),
        "presupuestoFichajes": real["budget"]["maxTransfer"],
        "topeSalarialSemanal": real["marketRules"]["wageCap"],
        "plantilla": {
            "jugadores": profile.get("count"),
            "mediaOnceIdeal": profile.get("best11Overall"),
            "edadMedia": profile.get("avgAge"),
            "sub23": profile.get("youngUnder23Count"),
            "nacionalidadesPrincipales": profile.get("dominantNationalities") or [],
        },
        "rolesClave": [
            {"nombre": r["name"], "pos": r["positions"], "media": r["overall"], "edad": r["age"], "rol": r["role"], "avisos": r["flags"]}
            for r in roles[:10]
        ],
        "promesas": [
            {"nombre": r["name"], "edad": r["age"], "media": r["overall"], "potencial": r["potential"]}
            for r in roles if r["role"] == "Promesa"
        ][:4],
        "historia": (
            {"titulo": ((real.get("rules") or {}).get("story") or {}).get("title"), "idea": ((real.get("rules") or {}).get("story") or {}).get("tagline")}
            if (real.get("rules") or {}).get("story")
            else None
        ),
        "objetivosJunta": [f"{o['category']}: {o['text']} ({o['importance']})" for o in real.get("boardObjectives") or []],
        "reglas": [
            f"{r['title']} (dificultad {r['levelLabel']}): {r['levels'][r['level']]['text']}"
            for r in ((real.get("rules") or {}).get("rules") or [])
            if r.get("active")
        ][:8],
        "reglasRotas": [v["text"] for v in ((real.get("rules") or {}).get("violations") or [])],
        # Lo que ha pasado en la partida: úsalo para que el texto encaje con el momento real.
        "partida": _partida(edition, club, profile_id, real) if with_partida else None,
    }


def _director_context(edition: int, club: str, profile_id: str | None = None) -> dict[str, Any]:
    """Contexto reducido para el Director deportivo.

    El contexto completo incluye «partida» (clasificación, goleadores, historia, reglas repetidas…:
    más de 12.000 caracteres, el 60 % del prompt) y el director no lo necesita para elegir fichajes.
    Solo se manda lo que pesa en un fichaje: presupuesto, ventana, plantilla por posiciones y reglas.
    """
    ctx = _club_context(edition, club, profile_id, with_partida=False)
    real = data.club_realism(edition, club)
    market = (real.get("rules") or {}).get("market") or {}
    ctx["ventana"] = {
        "fichajesHechos": market.get("arrivals"),
        "fichajesMaximos": market.get("maxArrivals"),
        "presupuestoQueQueda": market.get("budgetLeft"),
        "traspasoMaximoPorJugador": market.get("maxSingleFee"),
        "plantilla": f"{market.get('squadSize')} de {market.get('squadMax')}" if market.get("squadSize") else None,
        "rivales": market.get("rivals"),
    }
    by_group: dict[str, list[str]] = {}
    for r in real.get("roles") or []:
        by_group.setdefault(r.get("group") or "?", []).append(f"{r['name']} {r['overall']} ({r['age']}a)")
    ctx["plantillaPorPosicion"] = by_group
    ctx.pop("historia", None)
    return ctx


def _candidate_pool(edition: int, club: str, max_value, max_wage, position, filters: dict | None = None, limit: int = SIGNING_CANDIDATE_LIMIT) -> list[dict]:
    """Candidatos con los mismos filtros que el Mercado (posición AND/OR, nacionalidad, edad…)."""
    f = filters or {}
    suggestions = data.signing_suggestions(
        edition, club, max_value=max_value, max_wage=max_wage, limit=30, position=position,
        min_age=f.get("minAge"), max_age=f.get("maxAge"), nat_min=int(f.get("natMin") or 0),
        nationality=f.get("nationality") or None, position_mode=f.get("positionMode") or "or",
    )
    pool: list[dict] = []
    # «Generar más»: los ya mostrados no vuelven a salir.
    seen: set[str] = {str(x) for x in (f.get("excludeIds") or [])}
    for bucket in ("exPlayers", "futurePlayers", "otherPlayers"):
        for player in suggestions.get(bucket) or []:
            feas = player.get("feasibility") or {}
            if feas.get("verdict") == "Improbable" and not f.get("includeImprobable"):
                continue
            if f.get("excludeFree") and player.get("isFreeAgent"):
                continue
            pid = str(player.get("id") or "")
            if pid in seen:
                continue
            seen.add(pid)
            pool.append(player)
    nat_min = int(f.get("natMin") or 0)
    if nat_min:
        # Como en el Mercado: primero los de nacionalidades ya presentes en el club.
        nats = suggestions.get("clubNationalities") or {}
        hit = lambda p: (nats.get(p.get("nationality")) or 0) >= nat_min  # noqa: E731
        pool = [p for p in pool if hit(p)] + [p for p in pool if not hit(p)]
    return pool[:limit]


def _compact_candidate(player: dict, index: int) -> dict:
    feas = player.get("feasibility") or {}
    return {
        "i": index,
        "nombre": player.get("name"),
        "club": player.get("club"),
        "pos": player.get("positions"),
        "edad": player.get("age"),
        "media": player.get("overall"),
        "potencial": player.get("potential"),
        "precioEstimado": feas.get("estimatedFee"),
        "viabilidad": feas.get("verdict"),
        "rolEsperado": feas.get("expectedRole"),
        "vinculo": {"ex-player": "exjugador", "future-player": "fichaje futuro real"}.get(player.get("reason"), "mercado"),
    }


# --------------------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------------------

def _prompt(tool: str, context: dict[str, Any], extra: dict[str, Any]) -> str:
    ctx = json.dumps({k: v for k, v in context.items() if v is not None}, ensure_ascii=False, separators=(",", ":"))
    angle = extra.get("angle")

    if tool == "temporada":
        return f"""Eres el narrador del modo carrera de FIFA. {STYLE_RULES}
Enfoque de esta versión: {angle}.
Devuelve un único objeto JSON con estas claves:
- titular: titular de periódico sobre el arranque de temporada (máx. 12 palabras)
- apertura: un párrafo de 3-4 frases que presente la temporada del club
- historias: lista de 3 objetos con claves titulo y texto (2 frases cada una), sobre jugadores concretos del contexto
- claves: lista de 3 frases cortas con lo que decidirá la temporada

Contexto:
{ctx}"""

    if tool == "ojeador":
        player = json.dumps(extra.get("player"), ensure_ascii=False)
        return f"""Eres el jefe de ojeadores del club en el modo carrera de FIFA. {STYLE_RULES}
Redacta un informe sobre el jugador observado y si encaja en el club según su rol esperado y la viabilidad.
Devuelve un único objeto JSON con estas claves:
- veredicto: una de "Fichar", "Seguir observando", "Descartar"
- resumen: 2-3 frases
- fortalezas: lista de 3 frases cortas
- riesgos: lista de 2 frases cortas
- encaje: una frase sobre el rol que tendría en la plantilla
- negociacion: una frase con consejo de negociación (precio, sueldo, promesa de rol)

Jugador observado:
{player}

Contexto del club:
{ctx}"""

    if tool == "director":
        candidates = json.dumps(extra.get("candidates"), ensure_ascii=False, separators=(",", ":"))
        return f"""Eres el director deportivo del club en el modo carrera de FIFA. {STYLE_RULES}
Elige exactamente 4 fichajes de la lista de candidatos (usa el campo "i"). Prioriza necesidades de la plantilla,
viabilidad "Viable" sobre "Difícil", presupuesto y no más de 2 exjugadores o fichajes futuros.
Devuelve un único objeto JSON con estas claves:
- plan: 2 frases con la estrategia del mercado
- fichajes: lista de 4 objetos con claves i (entero) y motivo (máx. 15 palabras)
- ventas: lista de 1-2 frases sobre a quién vender o ceder de los rolesClave/promesas, si procede

Candidatos:
{candidates}

Contexto del club:
{ctx}"""

    if tool == "prensa":
        situation = extra.get("situation") or "Rueda de prensa de presentación de la temporada."
        return f"""Eres la sala de prensa del modo carrera de FIFA. {STYLE_RULES}
Situación que describe el entrenador: "{situation}"
Devuelve un único objeto JSON con estas claves:
- titulares: lista de 3 cadenas de texto (no objetos), cada una un titular de prensa de máx. 15 palabras, en este orden: uno elogioso, uno crítico y uno de rumores
- preguntas: lista de 3 objetos con claves periodista (nombre de un medio inventado, sin marcas reales), pregunta (una frase), y respuestas (lista de 3 cadenas de texto en este orden: calmada, ambiciosa y polémica; sin poner la etiqueta delante)
Ejemplo de forma (no copies el contenido): {{"titulares": ["...", "...", "..."], "preguntas": [{{"periodista": "Diario Gol", "pregunta": "...", "respuestas": ["...", "...", "..."]}}]}}

Contexto del club:
{ctx}"""

    # junta
    situation = extra.get("situation") or "Revisión de mitad de temporada sin más detalles."
    return f"""Eres el presidente de la junta directiva en el modo carrera de FIFA. {STYLE_RULES}
El entrenador te cuenta cómo va la temporada: "{situation}"
Valora su trabajo comparándolo con los objetivosJunta del contexto.
Devuelve un único objeto JSON con estas claves:
- confianza: entero de 0 a 100
- valoracion: 2-3 frases en primera persona como presidente
- porObjetivo: lista de objetos con claves objetivo y estado ("Cumplido", "En curso", "En peligro", "Sin datos")
- exigencia: una frase con lo que la junta exige para lo que queda de temporada

Contexto del club:
{ctx}"""


_ANGLES = [
    "la presión de la grada y las expectativas",
    "el vestuario y los líderes",
    "el mercado de fichajes y la economía del club",
    "los jóvenes que piden paso",
    "la rivalidad con los clubes de la liga",
    "la figura del entrenador recién llegado",
]


# --------------------------------------------------------------------------------------
# Limpieza de la salida del modelo
# --------------------------------------------------------------------------------------
#
# Los modelos pequeños (phi3:mini) a veces devuelven objetos donde se pedía texto
# ({'titulo': '...'} en vez de una cadena) o se "rompen" a mitad de palabra con una
# ristra de dígitos ("gran poten015151525253 promesa"). Todo lo que se guarda y se
# muestra pasa por aquí.

_TEXT_KEYS = ("texto", "text", "titular", "titulo", "title", "respuesta", "pregunta", "frase", "contenido", "valor")
# Palabra pegada a 4 o más dígitos ("poten015151525253") o ristra larga de dígitos sueltos.
_GARBLE_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+\d{4,}|(?<![\d.,])\d{9,}(?![\d.,])")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\ufffd]")


def _cut_garbled(text: str) -> str:
    match = _GARBLE_RE.search(text)
    if not match:
        return text
    head = text[: match.start()].rstrip(" ,;:-–—(\"'«")
    if len(head) < 12:
        return ""
    return head + "…"


def _clean_str(text: str) -> str:
    text = _CTRL_RE.sub("", str(text))
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^(?:[-*•]\s+|\d+[.)]\s+)", "", text)
    return _cut_garbled(text).strip()


def clean_text(value: Any) -> str:
    """Texto limpio a partir de lo que devuelva el modelo (cadena, objeto o lista)."""
    if value is None:
        return ""
    if isinstance(value, dict):
        for key in _TEXT_KEYS:
            if isinstance(value.get(key), (str, int, float)) and str(value.get(key)).strip():
                return clean_text(value[key])
        parts = [clean_text(v) for v in value.values() if isinstance(v, (str, int, float))]
        return " ".join(p for p in parts if p)
    if isinstance(value, (list, tuple)):
        return " ".join(p for p in (clean_text(v) for v in value) if p)
    text = str(value).strip()
    # Un objeto convertido a texto: "{'titulo': '...'}" o '{"texto": "..."}'.
    if len(text) > 2 and text[0] in "{[" and text[-1] in "}]":
        for parser in (json.loads, ast.literal_eval):
            try:
                parsed = parser(text)
            except Exception:
                continue
            if isinstance(parsed, (dict, list, tuple)):
                return clean_text(parsed)
    return _clean_str(text)


def _text_list(value: Any, limit: int | None = None) -> list[str]:
    items = value if isinstance(value, list) else ([value] if value else [])
    out = [t for t in (clean_text(v) for v in items) if t]
    return out[:limit] if limit else out


_TONE_PREFIX_RE = re.compile(r"^(?:respuesta\s+)?(?:muy\s+)?(calmada|tranquila|ambiciosa|polémica|polemica|crítica|critica)\s*[:.\-–]\s*", re.IGNORECASE)
_HEADLINE_PREFIX_RE = re.compile(r"^(?:titular\s+)?(elogioso|crítico|critico|de\s+rumores|rumores?)\s*[:.\-–]\s*", re.IGNORECASE)


def _strip_prefix(text: str, pattern: re.Pattern) -> str:
    stripped = pattern.sub("", text, count=1).strip()
    return (stripped[:1].upper() + stripped[1:]) if stripped else text


def sanitize_result(result: dict | None) -> dict | None:
    """Normaliza un resultado del Despacho IA (recién generado o guardado en la partida)."""
    if not isinstance(result, dict):
        return result
    out = dict(result)
    tool = out.get("tool")
    if tool == "prensa":
        out["titulares"] = [_strip_prefix(t, _HEADLINE_PREFIX_RE) for t in _text_list(out.get("titulares"), 3)]
        preguntas = []
        for q in out.get("preguntas") or []:
            if not isinstance(q, dict):
                text = clean_text(q)
                if text:
                    preguntas.append({"periodista": "Periodista", "pregunta": text, "respuestas": []})
                continue
            pregunta = clean_text(q.get("pregunta"))
            if not pregunta:
                continue
            preguntas.append({
                "periodista": clean_text(q.get("periodista")) or "Periodista",
                "pregunta": pregunta,
                "respuestas": [_strip_prefix(r, _TONE_PREFIX_RE) for r in _text_list(q.get("respuestas"), 3)],
            })
        out["preguntas"] = preguntas[:3]
    elif tool == "temporada":
        out["titular"] = clean_text(out.get("titular"))
        out["apertura"] = clean_text(out.get("apertura"))
        historias = []
        for h in out.get("historias") or []:
            if isinstance(h, dict):
                titulo, texto = clean_text(h.get("titulo") or h.get("title")), clean_text(h.get("texto") or h.get("text"))
            else:
                titulo, texto = "", clean_text(h)
            if titulo or texto:
                historias.append({"titulo": titulo, "texto": texto})
        out["historias"] = historias
        out["claves"] = _text_list(out.get("claves"))
    elif tool == "ojeador":
        for key in ("veredicto", "resumen", "encaje", "negociacion"):
            out[key] = clean_text(out.get(key))
        out["fortalezas"] = _text_list(out.get("fortalezas"))
        out["riesgos"] = _text_list(out.get("riesgos"))
    elif tool == "director":
        out["plan"] = clean_text(out.get("plan"))
        out["ventas"] = _text_list(out.get("ventas"))
        out["fichajes"] = [
            {**p, "aiReason": clean_text(p.get("aiReason"))} if isinstance(p, dict) else p
            for p in out.get("fichajes") or []
        ]
    elif tool == "junta":
        out["valoracion"] = clean_text(out.get("valoracion"))
        out["exigencia"] = clean_text(out.get("exigencia"))
        out["porObjetivo"] = [
            {"objetivo": clean_text(o.get("objetivo")), "estado": clean_text(o.get("estado"))}
            for o in out.get("porObjetivo") or []
            if isinstance(o, dict) and clean_text(o.get("objetivo"))
        ]
    return out


# --------------------------------------------------------------------------------------
# Llamada a Ollama
# --------------------------------------------------------------------------------------

def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("{"):
        return json.loads(cleaned)
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fenced:
        return json.loads(fenced.group(1))
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start >= 0 and end > start:
        return json.loads(cleaned[start : end + 1])
    raise ValueError("El modelo local no devolvió un JSON válido. Prueba otra vez.")


def _context_window(*texts: str, max_tokens: int = 700) -> int:
    """Tamaño de contexto para Ollama según lo que se le envía.

    Ollama usa por defecto una ventana pequeña (2048 o 4096 tokens según la versión) y corta
    lo que no cabe sin avisar: con los datos de la partida (más de 4.000 tokens) el modelo
    respondía sin ver buena parte del contexto. Se estima ~3 caracteres por token en español.
    """
    chars = sum(len(t or "") for t in texts)
    need = chars // 3 + max_tokens + 512
    for size in (4096, 6144, 8192, 12288, 16384):
        if need <= size:
            return size
    return 16384


def _ollama_chat_raw(
    prompt: str, *, max_tokens: int = 700, temperature: float = 0.8, system: str | None = None, json_mode: bool = True,
    messages_before: list[dict] | None = None,
) -> str:
    base, model = ollama_config()
    messages = [{"role": "system", "content": system}] if system else []
    messages.extend(m for m in messages_before or [] if isinstance(m, dict) and m.get("content"))
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "keep_alive": "10m",
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
            "num_ctx": _context_window(*(m["content"] for m in messages), max_tokens=max_tokens),
            "repeat_penalty": 1.15,
            "seed": random.randint(1, 10_000_000),
        },
    }
    if json_mode:
        payload["format"] = "json"
    req = urllib.request.Request(
        f"{base}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    timeout_msg = (
        f"Ollama ha tardado más de {REQUEST_TIMEOUT_SEC}s. Vuelve a intentarlo, usa un modelo más pequeño "
        "o cierra programas pesados."
    )
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SEC) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except TimeoutError as error:
        raise RuntimeError(timeout_msg) from error
    except urllib.error.URLError as error:
        if isinstance(error.reason, (TimeoutError, socket.timeout)):
            raise RuntimeError(timeout_msg) from error
        raise ConnectionError(
            f"No se puede conectar con Ollama en {base}. Instálalo desde https://ollama.com y ejecuta: ollama pull {model}"
        ) from error

    content = (body.get("message") or {}).get("content", "")
    if not content.strip():
        raise RuntimeError("Ollama devolvió una respuesta vacía.")
    return content


# Ollama atiende las peticiones de una en una. La Bandeja redacta sus mensajes en segundo plano
# (hasta 20 seguidos): una petición que el usuario acaba de pulsar (Director deportivo, Ojeador,
# Informe…) quedaba detrás de toda esa cola. Las llamadas de segundo plano esperan ahora a que
# no haya ninguna petición del usuario en curso.
BACKGROUND_WAIT_SEC = 150
_FG_LOCK = threading.Lock()
_FG_ACTIVE = 0


def _ollama_chat(*args: Any, background: bool = False, **kwargs: Any) -> str:
    global _FG_ACTIVE
    if background:
        give_up = time.monotonic() + BACKGROUND_WAIT_SEC
        while _FG_ACTIVE and time.monotonic() < give_up:
            time.sleep(0.4)
        return _ollama_chat_raw(*args, **kwargs)
    with _FG_LOCK:
        _FG_ACTIVE += 1
    try:
        return _ollama_chat_raw(*args, **kwargs)
    finally:
        with _FG_LOCK:
            _FG_ACTIVE -= 1


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _enhance_director(edition: int, club: str, profile_id: str | None, max_value, max_wage, position, filters: dict | None) -> dict[str, Any]:
    """Director deportivo: con IA local (prompt reducido) o sin ella (director_auto, al instante)."""
    from . import director_auto

    use_ai = (filters or {}).get("useAi", True) is not False
    note = "Has elegido no usar la IA local: plan calculado con los datos de la partida."
    status: dict[str, Any] = {}
    if use_ai:
        status = check_status()
        if not (status.get("available") and status.get("modelReady")):
            use_ai = False
            note = f"Sin IA local ({status.get('hint') or 'Ollama no disponible'}). Plan calculado con los datos de la partida."

    pool = _candidate_pool(edition, club, max_value, max_wage, position, filters)
    if not pool:
        raise ValueError("No hay candidatos viables con esos filtros. Sube el presupuesto o cambia la posición.")
    if not use_ai:
        return sanitize_result(director_auto.generate(edition, club, pool, note))

    shown = pool[:DIRECTOR_AI_CANDIDATES]
    extra = {"candidates": [_compact_candidate(p, i) for i, p in enumerate(shown)]}
    try:
        raw = _extract_json(_ollama_chat(_prompt("director", _director_context(edition, club, profile_id), extra), max_tokens=DIRECTOR_MAX_TOKENS, temperature=0.6))
    except Exception as error:  # noqa: BLE001 - si el modelo falla, el usuario recibe igualmente un plan
        failed = clean_text(str(error))[:160]
        return sanitize_result(director_auto.generate(edition, club, pool, f"La IA falló ({failed}). Plan calculado con los datos de la partida."))

    liked: list[tuple[dict, str]] = []
    used: set[int] = set()
    for item in _as_list(raw.get("fichajes")):
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("i"))
        except (TypeError, ValueError):
            continue
        if 0 <= index < len(shown) and index not in used:
            used.add(index)
            liked.append((shown[index], clean_text(item.get("motivo"))))
    # La IA elige jugador a jugador: cada jugador solo tiene que cumplir los filtros del formulario (presupuesto,
    # fichajes que quedan en la ventana, plantilla, cupo y sueldos) y sustituye los que no.
    combo = director_auto.generate(edition, club, pool, "Fichajes elegidos por la IA local.", preferred=liked, picks=DIRECTOR_AI_PICKS)
    swapped = combo.pop("swapped", 0)
    result = {
        "tool": "director", "source": "ollama", "model": status.get("model"),
        "plan": raw.get("plan") if not swapped else combo["plan"],
        "fichajes": combo["fichajes"],
        "ventas": _as_list(raw.get("ventas")) or combo["ventas"],
        "note": combo["note"] if swapped else "Fichajes elegidos por la IA local; cada jugador cumple tus filtros.",
    }
    return sanitize_result(result)


# --------------------------------------------------------------------------------------
# Entrada principal
# --------------------------------------------------------------------------------------

def enhance(
    edition: int,
    club: str,
    profile_id: str | None = None,
    scope: str = "temporada",
    max_value: int | None = None,
    max_wage: int | None = None,
    position: str | None = None,
    player_id: str | None = None,
    situation: str | None = None,
    filters: dict | None = None,
) -> dict[str, Any]:
    tool = LEGACY_SCOPES.get(scope, scope)
    if tool not in TOOLS:
        tool = "temporada"

    if tool == "director":
        return _enhance_director(edition, club.strip(), profile_id, max_value, max_wage, position, filters)

    status = check_status()
    if not status.get("available"):
        raise ConnectionError(status.get("hint") or "Ollama no está disponible.")
    if not status.get("modelReady"):
        raise RuntimeError(status.get("hint") or f"El modelo {status.get('model')} no está instalado.")

    club = club.strip()
    context = _club_context(edition, club, profile_id)
    extra: dict[str, Any] = {"situation": (situation or "").strip()[:600]}
    result: dict[str, Any] = {"tool": tool, "source": "ollama", "model": status.get("model")}

    if tool == "temporada":
        extra["angle"] = random.choice(_ANGLES)
        result["angle"] = extra["angle"]
        raw = _extract_json(_ollama_chat(_prompt(tool, context, extra), max_tokens=800, temperature=0.9))
        result.update({
            "titular": str(raw.get("titular") or ""),
            "apertura": str(raw.get("apertura") or ""),
            "historias": [h for h in _as_list(raw.get("historias")) if isinstance(h, dict)],
            "claves": [str(c) for c in _as_list(raw.get("claves"))],
        })
        return sanitize_result(result)

    if tool == "ojeador":
        if not player_id:
            raise ValueError("Elige un jugador para el informe del ojeador.")
        assessed = data.assess_player(edition, club, player_id)
        player = assessed["player"]
        feas = assessed["feasibility"]
        extra["player"] = {
            "nombre": player.get("name"), "nombreCompleto": player.get("fullName"), "club": player.get("club"),
            "pos": player.get("positions"), "edad": player.get("age"), "media": player.get("overall"),
            "potencial": player.get("potential"), "valor": player.get("value"), "sueldo": player.get("wage"),
            "nacionalidad": player.get("nationality"), "reputacion": player.get("reputation"),
            "finContrato": player.get("contract"), "viabilidad": feas.get("verdict"),
            "rolEsperado": feas.get("expectedRole"), "motivos": feas.get("reasons"), "notas": feas.get("notes"),
        }
        raw = _extract_json(_ollama_chat(_prompt(tool, context, extra), max_tokens=600, temperature=0.6))
        result.update({"player": player, "feasibility": feas, **{k: raw.get(k) for k in ("veredicto", "resumen", "fortalezas", "riesgos", "encaje", "negociacion")}})
        return sanitize_result(result)

    if tool == "prensa":
        raw = _extract_json(_ollama_chat(_prompt(tool, context, extra), max_tokens=900, temperature=0.7))
        result.update({"titulares": _as_list(raw.get("titulares")), "preguntas": _as_list(raw.get("preguntas"))})
        result = sanitize_result(result)
        if not result["titulares"] and not result["preguntas"]:
            raise RuntimeError("La IA devolvió un texto ilegible. Pulsa «Ejecutar IA» otra vez.")
        return result

    raw = _extract_json(_ollama_chat(_prompt("junta", context, extra), max_tokens=600, temperature=0.5))
    try:
        confidence = max(0, min(100, int(raw.get("confianza"))))
    except (TypeError, ValueError):
        confidence = None
    result.update({
        "confianza": confidence,
        "valoracion": str(raw.get("valoracion") or ""),
        "porObjetivo": [o for o in _as_list(raw.get("porObjetivo")) if isinstance(o, dict)],
        "exigencia": str(raw.get("exigencia") or ""),
    })
    return sanitize_result(result)
