"""Plantilla editada de una partida guardada.

La base raíz (data/players_XX.csv) nunca se toca. Cuando el usuario edita la plantilla de su
partida, se guarda una copia completa de la plantilla en
data/career_saves/<edición>/<club>/<perfil>/squad.json y, mientras una petición llega con
ese contexto (parámetro ``ctx=edición|club|perfil``), todo el backend (plantilla, realismo,
narrativa, mercado e IA) ve esa plantilla en lugar de la de la base.
"""

from __future__ import annotations

import json
import random
import uuid
import threading
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .saves import save_dir
from . import stories
from . import ages

_ACTIVE: ContextVar[tuple[int, str, str] | None] = ContextVar("active_save", default=None)
# Memo por petición: el Mercado evalúa miles de jugadores y cada uno preguntaba por la plantilla
# editada (stat de squad.json en disco). Con esto se mira el disco una sola vez por petición.
_REQUEST_MEMO: ContextVar[dict | None] = ContextVar("overlay_request_memo", default=None)
_LOCK = threading.Lock()
_CACHE: dict[Path, tuple[float, dict]] = {}

EDITABLE_FIELDS = {
    "overall": (1, 99),
    "potential": (1, 99),
    "age": (14, 50),
    "value": (0, 2_000_000_000),
    "wage": (0, 10_000_000),
    "contract": (2000, 2100),
    "releaseClause": (0, 5_000_000_000),
    "reputation": (1, 5),
}


# --------------------------------------------------------------------------------------
# Contexto activo
# --------------------------------------------------------------------------------------

def parse_ctx(raw: str | None) -> tuple[int, str, str] | None:
    if not raw:
        return None
    parts = str(raw).split("|")
    if len(parts) < 2:
        return None
    try:
        edition = int(parts[0])
    except ValueError:
        return None
    team = parts[1].strip()
    profile = (parts[2] if len(parts) > 2 else "default").strip() or "default"
    if not team:
        return None
    return edition, team, profile


def set_active(ctx: tuple[int, str, str] | None):
    return (_ACTIVE.set(ctx), _REQUEST_MEMO.set({}))


def reset_active(token) -> None:
    active_token, memo_token = token
    _REQUEST_MEMO.reset(memo_token)
    _ACTIVE.reset(active_token)


def active() -> tuple[int, str, str] | None:
    return _ACTIVE.get()


def _path(edition: int, team: str, profile: str) -> Path:
    return save_dir(edition, team, profile) / "squad.json"


def load(edition: int, team: str, profile: str) -> dict | None:
    memo = _REQUEST_MEMO.get()
    key = (int(edition), team, profile)
    if memo is not None and key in memo:
        return memo[key]
    payload = _load_from_disk(edition, team, profile)
    if memo is not None:
        memo[key] = payload
    return payload


def _forget(edition: int, team: str, profile: str) -> None:
    memo = _REQUEST_MEMO.get()
    if memo is not None:
        memo.pop((int(edition), team, profile), None)


def _load_from_disk(edition: int, team: str, profile: str) -> dict | None:
    path = _path(edition, team, profile)
    if not path.is_file():
        return None
    mtime = path.stat().st_mtime
    cached = _CACHE.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    # Edad según la fecha de nacimiento y el periodo actual (no se escribe en disco aquí).
    ages.apply_to_payload(payload)
    _CACHE[path] = (mtime, payload)
    return payload


def store(edition: int, team: str, profile: str, payload: dict) -> dict:
    path = _path(edition, team, profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload["updatedAt"] = datetime.now(timezone.utc).isoformat()
    ages.apply_to_payload(payload)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
    _CACHE.pop(path, None)
    _forget(edition, team, profile)
    try:
        ages.record_period(edition, team, profile, payload)  # histórico de edades por periodo
    except Exception:
        pass
    return payload


def delete(edition: int, team: str, profile: str) -> None:
    path = _path(edition, team, profile)
    if path.is_file():
        path.unlink()
    _CACHE.pop(path, None)
    _forget(edition, team, profile)


def active_overlay() -> dict | None:
    ctx = active()
    if not ctx:
        return None
    return load(*ctx)


def overlay_for(edition: int, club: str) -> dict | None:
    """Plantilla editada si la petición activa es de esta edición y este club."""
    ctx = active()
    if not ctx or ctx[0] != int(edition) or ctx[1].casefold() != str(club).strip().casefold():
        return None
    return load(*ctx)


def season_offset(edition: int) -> int:
    ctx = active()
    if not ctx or ctx[0] != int(edition):
        return 0
    payload = load(*ctx)
    return int((payload or {}).get("seasonOffset") or 0)


def taken_ids(edition: int) -> set[str]:
    """Ids de jugadores que están en la plantilla editada (no aparecen en otros clubes)."""
    ctx = active()
    if not ctx or ctx[0] != int(edition):
        return set()
    payload = load(*ctx) or {}
    return {str(p.get("id")) for p in payload.get("players") or [] if p.get("id")}


def released_ids(edition: int) -> set[str]:
    ctx = active()
    if not ctx or ctx[0] != int(edition):
        return set()
    payload = load(*ctx) or {}
    return {str(i) for i in payload.get("released") or []}


# --------------------------------------------------------------------------------------
# Operaciones de edición
# --------------------------------------------------------------------------------------

# Rol en el equipo (importancia prometida en el contrato, como en el modo carrera).
SQUAD_ROLES = ["Crucial", "Importante", "Rotación", "Promesa", "Suplente"]


def _role(value: Any) -> str | None:
    text = str(value or "").strip()
    return next((r for r in SQUAD_ROLES if r.casefold() == text.casefold()), None)


SQUAD_STATUSES = {
    "transfer": "En lista de traspasos",
    "loan": "En lista de cesiones",
    "retire": "Se retira al acabar la temporada",
}


FIELD_LABELS = {
    "overall": "la media", "potential": "el potencial", "age": "la edad",
    "value": "el valor", "wage": "el sueldo", "contract": "el contrato",
}


def _clamp(field: str, value: Any) -> int:
    low, high = EDITABLE_FIELDS[field]
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError) as error:
        raise ValueError(f"{FIELD_LABELS.get(field, field)} tiene que ser un número") from error
    return max(low, min(high, number))


def materialize(edition: int, team: str, profile: str, base_players: list[dict]) -> dict:
    with _LOCK:
        existing = load(edition, team, profile)
        if existing:
            return existing
        payload = {
            "edition": int(edition),
            "team": team,
            "profile": profile,
            "seasonOffset": 0,
            "budget": None,
            "players": [dict(p, club=team) for p in base_players],
            "seasonStart": stories.snapshot(base_players),
            "released": [],
            "log": [],
        }
        return store(edition, team, profile, payload)


def _log(payload: dict, text: str) -> None:
    payload.setdefault("log", []).insert(0, {
        "at": datetime.now(timezone.utc).isoformat(),
        "season": int(payload.get("seasonOffset") or 0),
        "text": text,
    })
    payload["log"] = payload["log"][:200]


def update_players(payload: dict, updates: dict[str, dict]) -> list[dict]:
    """«Guardar todo» del Editor: varias filas de una vez. Si una falla lanza el error con el nombre del
    jugador y quien llama no guarda nada, así que o entran todas o ninguna."""
    if not updates:
        raise ValueError("No hay cambios que guardar")
    payload["log"] = list(payload.get("log") or [])  # sin tocar la lista en caché si algo falla a medias
    names = {str(p.get("id")): p.get("name") for p in payload["players"]}
    saved = []
    for player_id, changes in updates.items():
        try:
            saved.append(update_player(payload, player_id, changes))
        except ValueError as error:
            raise ValueError(f"{names.get(str(player_id)) or 'Un jugador'}: {error}. No se ha guardado nada") from error
    return saved


def update_player(payload: dict, player_id: str, changes: dict) -> dict:
    for player in payload["players"]:
        if str(player.get("id")) == str(player_id):
            applied = []
            for field, value in (changes or {}).items():
                if field == "squadRole":
                    role = _role(value)
                    if role:
                        player["squadRole"] = role
                        applied.append(f"rol {role}")
                    else:
                        player.pop("squadRole", None)
                        applied.append("rol automático")
                    continue
                if field == "squadStatus":
                    status = str(value or "").strip()
                    if status in SQUAD_STATUSES:
                        player["squadStatus"] = status
                        applied.append(SQUAD_STATUSES[status].lower())
                    else:
                        player.pop("squadStatus", None)
                        applied.append("sin marca de salida")
                    continue
                if field == "positions":
                    player["positions"] = ", ".join(
                        p.strip().upper() for p in str(value).split(",") if p.strip()
                    ) or player.get("positions", "")
                    applied.append("posiciones")
                    continue
                if field == "age" and str(value or "").strip().lower() in ("", "auto"):
                    # Vuelve a calcularse desde la fecha de nacimiento.
                    player.pop("ageManual", None)
                    applied.append("edad automática")
                    continue
                if field not in EDITABLE_FIELDS:
                    continue
                new = _clamp(field, value)
                if field == "contract":
                    player["contract"] = str(new)
                elif field == "age":
                    # Edad corregida a mano: deja de calcularse desde la fecha de nacimiento.
                    player["age"] = new
                    player["ageManual"] = True
                else:
                    player[field] = new
                applied.append(field)
            if player.get("potential", 0) < player.get("overall", 0):
                player["potential"] = player["overall"]
            if applied:
                _log(payload, f"Editado {player.get('name')}: {', '.join(applied)}")
            return player
    raise ValueError("Ese jugador no está en la plantilla de la partida")


def remove_player(payload: dict, player_id: str, reason: str = "", kind: str = "exit", fee: int = 0, extra_slot: bool = False) -> dict:
    if kind not in ("exit", "sale", "loan_out", "release"):
        kind = "exit"
    for idx, player in enumerate(payload["players"]):
        if str(player.get("id")) == str(player_id):
            if player.get("onLoan") and kind in ("sale", "loan_out"):
                raise ValueError(f"{player.get('name')} está cedido: no puedes venderlo ni cederlo, solo terminar la cesión")
            payload["players"].pop(idx)
            if player.get("onLoan"):
                pass  # fin de cesión: vuelve a su club, no queda libre
            elif kind == "loan_out":
                payload.setdefault("loanedOut", []).append(player)
            elif player.get("id"):
                payload.setdefault("released", []).append(str(player["id"]))
            meta = {"wage": int(player.get("wage") or 0)}
            if extra_slot:
                # Se va un titular: da un fichaje más para reemplazarlo (regla de ventanas).
                meta["extraSlot"] = True
            _movement(payload, kind, player, fee, meta)
            label = {"exit": "Sale", "sale": "Venta", "loan_out": "Cedido", "release": "Rescinde"}[kind]
            if player.get("onLoan"):
                label = "Fin de cesión (vuelve a su club)"
            _log(
                payload,
                f"{label}: {player.get('name')}"
                + (f" por {fee:,} €".replace(",", ".") if fee else "")
                + (f" ({reason})" if reason else ""),
            )
            return player
    raise ValueError("Ese jugador no está en la plantilla de la partida")


KIND_LABELS = {
    "signing": "Fichaje",
    "loan_in": "Cedido (llega)",
    "free_in": "Fichaje libre",
    "exit": "Salida",
    "sale": "Venta",
    "loan_out": "Cedido (sale)",
    "release": "Rescisión",
    "youth": "Sube de la cantera",
}


# --------------------------------------------------------------------------------------
# Ventanas de fichajes (verano / invierno)
# --------------------------------------------------------------------------------------
#
# Cada temporada empieza en la ventana de verano. «Abrir mercado de invierno» la pasa a
# invierno y «Pasar de temporada» vuelve a verano. Cada movimiento guarda su ventana; los
# movimientos y partidas anteriores a esta función no la tienen y cuentan como verano.

WINDOWS = ("summer", "winter")
WINDOW_LABELS = {"summer": "verano", "winter": "invierno"}


def current_window(payload: dict | None) -> str:
    return "winter" if (payload or {}).get("window") == "winter" else "summer"


def movement_window(move: dict) -> str:
    return "winter" if move.get("window") == "winter" else "summer"


def _manual_slots_key(offset: int, window: str) -> str:
    # Verano conserva la clave antigua (solo la temporada) para no perder lo guardado.
    return str(offset) if window == "summer" else f"{offset}w"


def _movement(payload: dict, kind: str, player: dict, fee: int, meta: dict | None = None) -> None:
    payload.setdefault("movements", []).insert(0, {
        "mid": uuid.uuid4().hex[:12],  # enlaza el movimiento con su apunte en el diario de fichajes
        "season": int(payload.get("seasonOffset") or 0),
        "window": current_window(payload),
        "kind": kind,
        "id": str(player.get("id") or ""),
        "name": player.get("name"),
        "fee": int(fee or 0),
        **(meta or {}),
    })


def drop_movements(payload: dict, mids: set[str]) -> int:
    """Quita movimientos de la temporada por su id (al borrar su apunte del diario de fichajes).

    Dejan de contar en las reglas (fichajes, gasto, cupos) y, si al apuntarlo se tocó el
    presupuesto, se deshace ese cambio. La plantilla no cambia.
    """
    before = len(payload.get("movements") or [])
    gone = [m for m in payload.get("movements") or [] if m.get("mid") in mids]
    payload["movements"] = [m for m in payload.get("movements") or [] if m.get("mid") not in mids]
    removed = before - len(payload["movements"])
    fee_back = sum(int(m.get("budgetFee") or 0) for m in gone)
    wage_back = sum(int(m.get("budgetWage") or 0) for m in gone)
    budget = dict(payload.get("budget") or {})
    if fee_back and budget.get("maxTransfer") is not None:
        budget["maxTransfer"] = int(budget["maxTransfer"]) - fee_back
    if wage_back and budget.get("maxWage") is not None:
        budget["maxWage"] = int(budget["maxWage"]) - wage_back
    if fee_back or wage_back:
        payload["budget"] = budget
    if removed:
        _log(payload, f"Borrado del diario: {removed} movimiento(s) ya no cuentan en las reglas"
             + (" y se deshace su efecto en el presupuesto" if fee_back or wage_back else ""))
    return removed


def _window_block(payload: dict | None, offset: int, window: str, moves: list[dict]) -> dict:
    mine = [m for m in moves if movement_window(m) == window]
    arrivals = [m for m in mine if m["kind"] in ARRIVAL_KINDS]
    departures = [m for m in mine if m["kind"] not in ARRIVAL_KINDS and m["kind"] not in PROMOTION_KINDS]
    sold = sum(1 for m in departures if m.get("extraSlot"))
    manual = int(((payload or {}).get("manualExtraSlots") or {}).get(_manual_slots_key(offset, window)) or 0)
    return {
        "window": window,
        "label": WINDOW_LABELS[window],
        "arrivals": arrivals,
        "departures": departures,
        "spent": sum(int(m.get("fee") or 0) for m in arrivals),
        "earned": sum(int(m.get("fee") or 0) for m in departures),
        "extraSlotsSold": sold,
        "extraSlotsManual": manual,
        "extraSlots": sold + manual,
    }


def season_movements(payload: dict | None) -> dict:
    offset = int((payload or {}).get("seasonOffset") or 0)
    current = [m for m in (payload or {}).get("movements") or [] if int(m.get("season") or 0) == offset]
    arrivals = [m for m in current if m["kind"] in ("signing", "loan_in", "free_in")]
    departures = [m for m in current if m["kind"] not in ("signing", "loan_in", "free_in") and m["kind"] not in PROMOTION_KINDS]
    # Subidas de la cantera: no son fichajes (no ocupan plaza) pero sí tocan presupuesto y salarios.
    promotions = [m for m in current if m["kind"] in PROMOTION_KINDS]
    window = current_window(payload)
    by_window = {w: _window_block(payload, offset, w, current) for w in WINDOWS}
    return {
        # Ventana abierta ahora y movimientos de cada ventana de la temporada.
        "window": window,
        "windowLabel": WINDOW_LABELS[window],
        # Hecha la revisión de octubre o marzo no hay mercado abierto, aunque la ventana siga contando.
        "outsideWindow": outside_window(payload),
        "momentLabel": moment_label(payload),
        "byWindow": by_window,
        "arrivals": arrivals,
        "departures": departures,
        "spent": sum(m["fee"] for m in arrivals),
        "earned": sum(m["fee"] for m in departures),
        "net": sum(m["fee"] for m in arrivals) - sum(m["fee"] for m in departures),
        "promotions": promotions,
        "promotionCost": sum(int(m.get("fee") or 0) for m in promotions),
        # Movimientos de la temporada del más reciente al más antiguo (llegadas y salidas juntas).
        "recent": current[:8],
        # Fichajes extra de la ventana abierta: por titulares vendidos + los que añades a mano.
        "extraSlotsSold": by_window[window]["extraSlotsSold"],
        "extraSlotsManual": by_window[window]["extraSlotsManual"],
        "extraSlots": by_window[window]["extraSlots"],
        "loanedOut": [
            {"id": p.get("id"), "name": p.get("name"), "overall": p.get("overall")}
            for p in (payload or {}).get("loanedOut") or []
        ],
    }


def add_player(
    payload: dict, record: dict, team: str, kind: str = "signing", fee: int = 0, meta: dict | None = None,
    wage: Any = None, loan_seasons: Any = None, role: Any = None, contract: Any = None,
) -> dict:
    pid = str(record.get("id") or "")
    if pid and any(str(p.get("id")) == pid for p in payload["players"]):
        raise ValueError(f"{record.get('name')} ya está en tu plantilla")
    if kind not in ("signing", "loan_in", "free_in"):
        kind = "signing"
    origin = record.get("club") or ""
    player = dict(record, club=team, joinedFrom=origin, joinedAs=kind)
    if kind == "loan_in":
        player["onLoan"] = True
        seasons = max(1, min(2, int(loan_seasons or 1)))
        player["loanSeasonsLeft"] = seasons
    if wage not in (None, ""):
        player["wage"] = _clamp("wage", wage)
    # Año en que acaba el contrato (en una cesión manda el contrato con su club, no se toca).
    if contract not in (None, "") and kind != "loan_in":
        player["contract"] = str(_clamp("contract", contract))
    if _role(role):
        player["squadRole"] = _role(role)
    for key in ("reason", "feasibility", "sourceClub", "isFreeAgent", "inMySquad", "contractStatus"):
        player.pop(key, None)
    payload["players"].append(player)
    if pid in (payload.get("released") or []):
        payload["released"].remove(pid)
    # El sueldo queda apuntado en el movimiento para el saldo de masa salarial por temporada.
    _movement(payload, kind, player, fee, {**(meta or {}), "wage": int(player.get("wage") or 0)})
    label = {"signing": "Fichaje", "loan_in": "Cesión", "free_in": "Fichaje libre"}[kind]
    if kind == "loan_in" and player.get("loanSeasonsLeft", 1) > 1:
        label = "Cesión de dos años"
    _log(payload, f"{label}: llega {player.get('name')}" + (f" desde {origin}" if origin else "") + (f" por {fee:,} €".replace(",", ".") if fee else ""))
    return player


def adjust_wage_budget(payload: dict, delta: int) -> int | None:
    """Presupuesto salarial (€/semana) como en el juego: fichar resta el sueldo, vender lo libera.

    Solo se toca si lo has fijado en el Editor; si no, no hay cifra del juego que ajustar.
    """
    budget = dict(payload.get("budget") or {})
    if budget.get("wageBudget") is None:
        # Sin la cifra del juego se empieza en 0: así se ve lo que gastas y liberas.
        budget["wageBudget"] = 0
        budget["wageBudgetFromZero"] = True
    budget["wageBudget"] = int(budget["wageBudget"]) + int(delta)
    payload["budget"] = budget
    return budget["wageBudget"]


ARRIVAL_KINDS = ("signing", "loan_in", "free_in")
# Canteranos que suben al primer equipo: ni fichaje ni salida.
PROMOTION_KINDS = ("youth",)


def season_balance(payload: dict | None, first_start_year: int) -> list[dict]:
    """Saldo por temporada para el diario de fichajes: compras, ventas, neto y masa salarial.

    Usa los mismos movimientos que season_movements (y por tanto que Reglas y el Resumen):
    compras = suma de traspasos de llegadas, ventas = suma de traspasos de salidas.
    La masa salarial es la variación semanal: sueldos que llegan menos sueldos que se van,
    igual que el salario disponible del Editor.
    """
    payload = payload or {}
    current_offset = int(payload.get("seasonOffset") or 0)
    wages_now = {str(p.get("id")): int(p.get("wage") or 0) for p in payload.get("players") or [] if p.get("id")}
    seasons: dict[int, dict] = {}
    for move in payload.get("movements") or []:
        offset = int(move.get("season") or 0)
        row = seasons.setdefault(offset, {
            "seasonOffset": offset,
            "spent": 0, "earned": 0, "wageIn": 0, "wageOut": 0,
            "arrivals": 0, "departures": 0,
            "windows": {w: {"spent": 0, "earned": 0, "arrivals": 0, "departures": 0} for w in WINDOWS},
        })
        fee = int(move.get("fee") or 0)
        win = row["windows"][movement_window(move)]
        wage = move.get("wage")
        if wage is None:
            # Movimientos antiguos sin sueldo guardado: el de la plantilla actual si sigue en ella.
            wage = wages_now.get(str(move.get("id") or ""), 0)
        wage = int(wage or 0)
        if move.get("kind") in PROMOTION_KINDS:
            row["promotions"] = row.get("promotions", 0) + 1
            row["promotionCost"] = row.get("promotionCost", 0) + fee
            row["wageIn"] += wage
            continue
        if move.get("kind") in ARRIVAL_KINDS:
            row["spent"] += fee
            row["wageIn"] += wage
            row["arrivals"] += 1
            win["spent"] += fee
            win["arrivals"] += 1
        else:
            row["earned"] += fee
            row["wageOut"] += wage
            row["departures"] += 1
            win["earned"] += fee
            win["departures"] += 1
    seasons.setdefault(current_offset, {
        "seasonOffset": current_offset,
        "spent": 0, "earned": 0, "wageIn": 0, "wageOut": 0, "arrivals": 0, "departures": 0,
        "windows": {w: {"spent": 0, "earned": 0, "arrivals": 0, "departures": 0} for w in WINDOWS},
    })
    result = []
    for offset in sorted(seasons):
        row = seasons[offset]
        start = int(first_start_year) + offset
        row["season"] = f"{start}/{str(start + 1)[-2:]}"
        row.setdefault("promotions", 0)
        row.setdefault("promotionCost", 0)
        row["net"] = row["earned"] - row["spent"]
        row["wageDelta"] = row["wageIn"] - row["wageOut"]
        row["current"] = offset == current_offset
        row["window"] = current_window(payload) if row["current"] else None
        row["momentLabel"] = moment_label(payload) if row["current"] else None
        result.append(row)
    return result

# Posiciones que admite el alta de canteranos (las mismas del desplegable del front).
YOUTH_POSITIONS = (
    "GK", "CB", "LB", "RB", "LWB", "RWB", "CDM", "CM", "CAM", "LM", "RM",
    "LW", "RW", "LF", "CF", "RF", "ST", "LS", "RS",
)


def check_youth_fields(data: dict, nationalities: list[str], fold) -> dict:
    """Valida nacionalidad y posiciones de un canterano nuevo (alta del Editor o de la Cantera).

    La nacionalidad debe ser una de la edición: se guarda con el nombre exacto de la base
    («russia » → «Russia») para que las reglas de extranjeros la reconozcan. No se aplica al subir
    un juvenil ya apuntado, para que las partidas antiguas sigan valiendo."""
    clean = dict(data or {})
    nat = str(clean.get("nationality") or "").strip()
    if nat:
        by_fold = {fold(n): n for n in nationalities}
        if fold(nat) not in by_fold:
            raise ValueError(f"«{nat}» no es una nacionalidad de esta edición: elígela del buscador")
        clean["nationality"] = by_fold[fold(nat)]
    wrong = [p.strip() for p in str(clean.get("positions") or "").split(",") if p.strip() and p.strip().upper() not in YOUTH_POSITIONS]
    if wrong:
        raise ValueError(f"Posición no válida: {', '.join(wrong)}. Elígela del desplegable")
    return clean


def add_youth(payload: dict, data: dict, team: str, estimate_value) -> dict:
    """Canterano creado por el juego (no existe en la base): se da de alta a mano."""
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Pon el nombre del canterano")
    positions = ", ".join(p.strip().upper() for p in str(data.get("positions") or "").split(",") if p.strip())
    if not positions:
        raise ValueError("Pon al menos una posición (por ejemplo ST o CB)")
    age = _clamp("age", data.get("age") or 17)
    overall = _clamp("overall", data.get("overall") or 55)
    potential = max(overall, _clamp("potential", data.get("potential") or overall))
    player = {
        "id": f"youth-{uuid.uuid4().hex[:10]}",
        "name": name,
        "fullName": name,
        "positions": positions,
        "age": age,
        "overall": overall,
        "potential": potential,
        "nationality": str(data.get("nationality") or "").strip(),
        "wage": _clamp("wage", data.get("wage") or 0),
        "contract": str(_clamp("contract", data.get("contract") or 2000)),
        "value": int(estimate_value(overall, age, potential)),
        "reputation": 1,
        "club": team,
        "joinedAs": "youth",
        "fromAcademy": True,
    }
    if _role(data.get("squadRole")):
        player["squadRole"] = _role(data.get("squadRole"))
    payload["players"].append(player)
    _log(payload, f"Cantera: sube {name} ({positions}, {age} años, {overall}/{potential})")
    return player


def add_fictional(payload: dict, data: dict, team: str, estimate_value, kind: str = "signing", fee: int = 0) -> dict:
    """Traspaso de un jugador ficticio (no existe en la base): llega con traspaso, cedido o libre."""
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Pon el nombre del jugador")
    positions = ", ".join(p.strip().upper() for p in str(data.get("positions") or "").split(",") if p.strip())
    if not positions:
        raise ValueError("Pon al menos una posición (por ejemplo ST o CB)")
    if kind not in ("signing", "loan_in", "free_in"):
        kind = "signing"
    age = _clamp("age", data.get("age") or 22)
    overall = _clamp("overall", data.get("overall") or 60)
    potential = max(overall, _clamp("potential", data.get("potential") or overall))
    origin = str(data.get("club") or "").strip()
    value = int(data.get("value") or 0) or int(estimate_value(overall, age, potential))
    player = {
        "id": f"fict-{uuid.uuid4().hex[:10]}",
        "name": name,
        "fullName": name,
        "positions": positions,
        "age": age,
        "overall": overall,
        "potential": potential,
        "nationality": str(data.get("nationality") or "").strip(),
        "wage": _clamp("wage", data.get("wage") or 0),
        "value": _clamp("value", value),
        "reputation": 1,
        "club": team,
        "joinedFrom": origin,
        "joinedAs": kind,
        "fictional": True,
    }
    if data.get("contract") not in (None, "") and kind != "loan_in":
        player["contract"] = str(_clamp("contract", data.get("contract")))
    if kind == "loan_in":
        player["onLoan"] = True
        player["loanSeasonsLeft"] = max(1, min(2, int(data.get("loanSeasons") or 1)))
    if _role(data.get("squadRole")):
        player["squadRole"] = _role(data.get("squadRole"))
    payload["players"].append(player)
    _movement(payload, kind, player, fee, {"wage": int(player["wage"]), "fictional": True})
    label = {"signing": "Traspaso ficticio", "loan_in": "Cesión ficticia", "free_in": "Fichaje libre ficticio"}[kind]
    _log(payload, f"{label}: llega {name} ({positions}, {age} años, {overall}/{potential})" + (f" desde {origin}" if origin else "") + (f" por {int(fee):,} €".replace(",", ".") if fee else ""))
    return player


# --------------------------------------------------------------------------------------
# Cantera: juveniles que aún no están en el primer equipo
# --------------------------------------------------------------------------------------

ACADEMY_MAX_AGE = 21  # misma frontera que la regla «Identidad de cantera» (sub-21)
PROMOTION_FEE = 25_000
PROMOTION_WAGE = 500


def academy_players(payload: dict | None) -> list[dict]:
    return [dict(p) for p in (payload or {}).get("academy") or []]


def academy_add(payload: dict, data: dict) -> dict:
    """Apunta un juvenil de la cantera del juego. No cuenta en la plantilla hasta que sube."""
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Pon el nombre del canterano")
    positions = ", ".join(p.strip().upper() for p in str(data.get("positions") or "").split(",") if p.strip())
    if not positions:
        raise ValueError("Pon al menos una posición (por ejemplo ST o CB)")
    age = _clamp("age", data.get("age") or 17)
    if age > ACADEMY_MAX_AGE:
        raise ValueError(f"La cantera es para sub-21: {name} tiene {age} años")
    overall = _clamp("overall", data.get("overall") or 55)
    potential = max(overall, _clamp("potential", data.get("potential") or overall))
    entry = {
        "id": f"academy-{uuid.uuid4().hex[:10]}",
        "name": name,
        "positions": positions,
        "age": age,
        "overall": overall,
        "potential": potential,
        "nationality": str(data.get("nationality") or "").strip(),
        "addedSeason": int(payload.get("seasonOffset") or 0),
    }
    payload.setdefault("academy", []).append(entry)
    _log(payload, f"Cantera: apuntas a {name} ({positions}, {age} años, {overall}/{potential})")
    return entry


def academy_update(payload: dict, academy_id: str, changes: dict, nationalities: list[str], fold) -> dict:
    """Corrige a mano los datos de un juvenil de la cantera (nombre, posiciones, nacionalidad, edad, media y potencial)."""
    entry = next((p for p in payload.get("academy") or [] if str(p.get("id")) == str(academy_id)), None)
    if not entry:
        raise ValueError("Ese juvenil ya no está en la cantera")
    changes = dict(changes or {})
    applied = []
    if "name" in changes:
        name = str(changes["name"] or "").strip()
        if not name:
            raise ValueError("El nombre no puede estar vacío")
        entry["name"] = name
        applied.append("nombre")
    if "positions" in changes or "nationality" in changes:
        checked = check_youth_fields(
            {"positions": changes.get("positions", ""), "nationality": changes.get("nationality", "")},
            nationalities, fold,
        )
        if "positions" in changes:
            positions = ", ".join(p.strip().upper() for p in str(changes["positions"]).split(",") if p.strip())
            if not positions:
                raise ValueError("Pon al menos una posición (por ejemplo ST o CB)")
            entry["positions"] = positions
            applied.append("posiciones")
        if "nationality" in changes:
            entry["nationality"] = checked.get("nationality", "")
            applied.append("nacionalidad")
    if "age" in changes:
        entry["age"] = _clamp("age", changes["age"])
        applied.append("edad")
    if "overall" in changes:
        entry["overall"] = _clamp("overall", changes["overall"])
        applied.append("media")
    if "potential" in changes:
        entry["potential"] = _clamp("potential", changes["potential"])
        applied.append("potencial")
    # El potencial nunca baja de la media.
    entry["potential"] = max(int(entry.get("overall") or 0), int(entry.get("potential") or 0))
    if applied:
        _log(payload, f"Cantera: corriges {', '.join(applied)} de {entry.get('name')}")
    return entry


def academy_remove(payload: dict, academy_id: str) -> dict:
    academy = payload.get("academy") or []
    entry = next((p for p in academy if str(p.get("id")) == str(academy_id)), None)
    if not entry:
        raise ValueError("Ese juvenil ya no está en la cantera")
    payload["academy"] = [p for p in academy if p is not entry]
    _log(payload, f"Cantera: {entry.get('name')} deja la cantera")
    return entry


def promote_youth(
    payload: dict, academy_id: str, team: str, estimate_value, fee: Any, wage: Any,
    contract_end: int, role: Any = None,
) -> dict:
    """Sube un juvenil al primer equipo: pasa a la plantilla como canterano (igual que el alta
    de cantera del Editor) y se apunta un movimiento «youth» con su coste y su sueldo."""
    academy = payload.get("academy") or []
    entry = next((p for p in academy if str(p.get("id")) == str(academy_id)), None)
    if not entry:
        raise ValueError("Ese juvenil ya no está en la cantera")
    fee = max(0, int(round(float(PROMOTION_FEE if fee in (None, "") else fee))))
    wage = _clamp("wage", PROMOTION_WAGE if wage in (None, "") else wage)
    player = add_youth(
        payload,
        {**entry, "wage": wage, "contract": contract_end, "squadRole": role or "Promesa"},
        team, estimate_value,
    )
    player["promotionFee"] = fee
    payload["academy"] = [p for p in academy if p is not entry]
    _movement(payload, "youth", player, fee, {"wage": wage})
    return player


def age_academy(payload: dict, rng: random.Random | None = None) -> int:
    """Al pasar de temporada los juveniles cumplen un año y progresan como los del primer equipo."""
    rng = rng or random.Random()
    academy = payload.get("academy") or []
    for p in academy:
        age = int(p.get("age") or 17)
        ovr = int(p.get("overall") or 50)
        pot = int(p.get("potential") or ovr)
        # Si en invierno ya progresó media temporada, aquí solo se aplica el resto.
        winter_delta = int(p.pop("winterDelta", 0) or 0)
        delta = _progression(age, ovr - winter_delta, pot, rng) - winter_delta
        p["overall"] = max(1, min(99, ovr + delta))
        p["age"] = min(50, age + 1)
    return len(academy)


def set_extra_slots(payload: dict, count: Any) -> int:
    """Fichajes extra añadidos a mano para la temporada en curso (no baja de 0)."""
    window = current_window(payload)
    key = _manual_slots_key(int(payload.get("seasonOffset") or 0), window)
    value = max(0, min(10, int(count or 0)))
    extra = dict(payload.get("manualExtraSlots") or {})
    extra[key] = value
    payload["manualExtraSlots"] = extra
    _log(payload, f"Fichajes extra a mano en el mercado de {WINDOW_LABELS[window]}: {value}")
    return value


def set_budget(payload: dict, transfer: Any, wage: Any, wage_budget: Any = None) -> dict:
    budget = dict(payload.get("budget") or {})
    if transfer not in (None, ""):
        budget["maxTransfer"] = max(0, int(float(transfer)))
    if wage not in (None, ""):
        budget["maxWage"] = max(0, int(float(wage)))
    if wage_budget not in (None, ""):
        new_wage_budget = max(0, int(float(wage_budget)))
        if new_wage_budget != budget.get("wageBudget"):
            budget["wageBudget"] = new_wage_budget
            budget.pop("wageBudgetFromZero", None)
    payload["budget"] = budget or None
    _log(payload, "Presupuesto actualizado")
    return payload


# --------------------------------------------------------------------------------------
# Pasar de temporada
# --------------------------------------------------------------------------------------

def _progression(age: int, ovr: int, pot: int, rng: random.Random) -> int:
    """Cambio de media en una temporada. Rangos suaves: la edad marca la tendencia,
    pero un año no mueve a nadie más de unos pocos puntos."""
    gap = max(0, pot - ovr)
    if age <= 20:
        delta = rng.randint(1, 4)
    elif age <= 23:
        delta = rng.randint(0, 3)
    elif age <= 26:
        delta = rng.randint(0, 1)
    elif age <= 29:
        delta = rng.randint(-1, 1)
    elif age <= 31:
        delta = rng.randint(-1, 0)
    elif age <= 33:
        delta = rng.randint(-2, 0)
    else:
        delta = rng.randint(-3, -1)
    if delta > 0:
        delta = min(delta, gap)
    return delta


def advance_season(payload: dict, start_year: int, estimate_value, renew_ids: set[str] | None = None, short_renewal_age: int | None = None) -> dict:
    """Avanza una temporada sin cambiar de edición.

    start_year es el año de inicio de la temporada que termina. Los contratos que vencen
    ese verano (contrato <= start_year + 1) se marchan libres; el resto envejece un año y
    progresa o decae según edad y potencial (aleatorio pero reproducible).
    """
    offset = int(payload.get("seasonOffset") or 0)
    new_start = start_year + 1
    rng_seed = f"{payload.get('edition')}|{payload.get('team')}|{offset}"
    leaving: list[dict] = []
    renewed: list[dict] = []
    retiring: list[dict] = []
    changes: list[dict] = []
    staying: list[dict] = []

    auto_progress = auto_progression(payload)
    loans_back = payload.get("loanedOut") or []
    payload["loanedOut"] = []
    loans_end: list[dict] = []
    for player in payload["players"] + loans_back:
        if player.get("onLoan"):
            left = int(player.get("loanSeasonsLeft") or 1)
            if left <= 1:
                loans_end.append({"id": player.get("id"), "name": player.get("name"), "overall": player.get("overall")})
                continue
            # Cesión de dos años: se queda una temporada más y progresa como el resto.
            player["loanSeasonsLeft"] = left - 1
        if player in loans_back and player.get("squadStatus") == "loan":
            player.pop("squadStatus", None)
        rng = random.Random(f"{rng_seed}|{player.get('id') or player.get('name')}")
        age = int(player.get("age") or 24)
        ovr = int(player.get("overall") or 50)
        if player.get("squadStatus") == "retire":
            retiring.append({"id": player.get("id"), "name": player.get("name"), "overall": ovr, "age": age})
            continue
        pot = int(player.get("potential") or ovr)
        contract = str(player.get("contract") or "").strip()
        contract_end = int(float(contract)) if contract.replace(".", "", 1).isdigit() else 0
        if player.get("onLoan"):
            contract_end = 0  # el contrato es con su club; la cesión decide cuándo se va

        if contract_end and contract_end <= new_start and str(player.get("id")) in (renew_ids or set()):
            short = bool(short_renewal_age and age + 1 >= short_renewal_age)
            contract_end = new_start + (1 if short else 2)
            player["contract"] = str(contract_end)
            player["wage"] = int(round(int(player.get("wage") or 0) * 1.1 / 100) * 100)
            renewed.append({"id": player.get("id"), "name": player.get("name"), "until": contract_end, "short": short})
        if contract_end and contract_end <= new_start:
            leaving.append({"id": player.get("id"), "name": player.get("name"), "overall": ovr, "age": age})
            continue
        if age >= 35 and rng.random() < (0.35 + 0.15 * (age - 35)):
            retiring.append({"id": player.get("id"), "name": player.get("name"), "overall": ovr, "age": age})
            continue

        # Si en el mercado de invierno ya progresó media temporada, aquí solo se aplica el resto:
        # la progresión total de la temporada es la misma que sin pasar por el invierno.
        winter_delta = int(player.pop("winterDelta", 0) or 0)
        # Con la progresión automática desactivada, las medias no se tocan al pasar de temporada.
        delta = _progression(age, ovr - winter_delta, pot, rng) - winter_delta if auto_progress else 0
        new_ovr = max(40, min(99, ovr + delta))
        new_age = age + 1
        if new_age >= 27:
            new_pot = max(new_ovr, pot - (1 if new_age < 30 else 2))
        else:
            new_pot = max(new_ovr, pot + rng.choice([-1, 0, 0, 0, 1]))
        old_estimate = max(1, estimate_value(ovr, age, pot))
        new_estimate = estimate_value(new_ovr, new_age, new_pot)
        value = int(player.get("value") or old_estimate)
        player["value"] = int(round(value * new_estimate / old_estimate / 1000) * 1000)
        if player.get("releaseClause"):
            player["releaseClause"] = int(round(player["releaseClause"] * new_estimate / old_estimate / 1000) * 1000)
        player["age"] = new_age
        player["overall"] = new_ovr
        player["potential"] = new_pot
        if new_ovr != ovr:
            changes.append({"id": player.get("id"), "name": player.get("name"), "from": ovr, "to": new_ovr, "age": new_age})
        staying.append(player)

    payload["players"] = staying
    payload["seasonStart"] = stories.snapshot(staying)
    # La temporada nueva empieza en el mercado de verano.
    payload["window"] = "summer"
    payload.pop("winterStart", None)
    for gone in leaving + retiring:
        if gone.get("id"):
            payload.setdefault("released", []).append(str(gone["id"]))
    payload["seasonOffset"] = offset + 1
    changes.sort(key=lambda c: -(c["to"] - c["from"]))
    summary = {
        "season": f"{new_start}/{str(new_start + 1)[-2:]}",
        "leaving": leaving,
        "renewed": renewed,
        "loansEnded": loans_end,
        "loansBack": [{"id": p.get("id"), "name": p.get("name"), "overall": p.get("overall")} for p in loans_back if p in staying],
        "retiring": retiring,
        "risers": [c for c in changes if c["to"] > c["from"]][:8],
        "fallers": [c for c in reversed(changes) if c["to"] < c["from"]][:8],
    }
    _log(
        payload,
        f"Nueva temporada {summary['season']}: {len(renewed)} renovaciones, {len(leaving)} salidas libres, {len(retiring)} retiradas",
    )
    payload["lastAdvance"] = summary
    return summary


# --------------------------------------------------------------------------------------
# Abrir el mercado de invierno
# --------------------------------------------------------------------------------------

WINTER_VALUE_MODES = ("auto", "manual", "none")


def _winter_progression(payload: dict, player: dict, offset: int) -> int:
    """Media temporada de progresión: la mitad (truncada) de la que tocará al pasar de temporada.

    Usa la misma semilla y el mismo orden de sorteos que advance_season, así que la progresión
    total de la temporada no cambia por pasar por el invierno.
    """
    rng = random.Random(f"{payload.get('edition')}|{payload.get('team')}|{offset}|{player.get('id') or player.get('name')}")
    age = int(player.get("age") or 24)
    ovr = int(player.get("overall") or 50)
    pot = int(player.get("potential") or ovr)
    if age >= 35:
        rng.random()  # el sorteo de retirada de advance_season
    return int(_progression(age, ovr, pot, rng) / 2)


def winter_preview(payload: dict, start_year: int, estimate_value) -> list[dict]:
    """Lo que haría la progresión automática de invierno, sin guardar nada.

    Para que el jugador vea (y corrija) la media y el valor nuevos antes de abrir el invierno.
    """
    import copy

    if current_window(payload) == "winter":
        raise ValueError("El mercado de invierno ya está abierto.")
    trial = copy.deepcopy(payload)
    trial["window"] = "summer"
    open_winter(trial, start_year, estimate_value, "auto")
    after = {str(p.get("id")): p for p in trial.get("players") or []}
    rows = []
    for player in payload.get("players") or []:
        new = after.get(str(player.get("id"))) or player
        rows.append({
            "id": player.get("id"), "name": player.get("name"), "positions": player.get("positions"),
            "age": player.get("age"),
            "overall": int(player.get("overall") or 0), "newOverall": int(new.get("overall") or 0),
            "value": int(player.get("value") or 0), "newValue": int(new.get("value") or 0),
        })
    for young in payload.get("academy") or []:
        new = next((a for a in trial.get("academy") or [] if str(a.get("id")) == str(young.get("id"))), young)
        rows.append({
            "id": young.get("id"), "name": young.get("name"), "positions": young.get("positions"),
            "age": young.get("age"), "academy": True,
            "overall": int(young.get("overall") or 0), "newOverall": int(new.get("overall") or 0),
            "value": None, "newValue": None,
        })
    return rows


def _apply_player_values(players: list[dict], values: Any) -> int:
    """Media y valor que el jugador corrige a mano en la vista previa de invierno."""
    if not isinstance(values, dict):
        return 0
    by_id = {str(p.get("id")): p for p in players}
    touched = 0
    for pid, fields in values.items():
        player = by_id.get(str(pid))
        if not player or not isinstance(fields, dict):
            continue
        if fields.get("overall") not in (None, ""):
            new = _clamp("overall", fields["overall"])
            if new != int(player.get("overall") or 0):
                player["overall"] = new
                touched += 1
            player["potential"] = max(int(player.get("potential") or 0), new)
        if fields.get("value") not in (None, ""):
            new = _clamp("value", fields["value"])
            if new != int(player.get("value") or 0):
                player["value"] = new
                touched += 1
    return touched


def open_winter(
    payload: dict, start_year: int, estimate_value, mode: str = "auto", squad_value: Any = None,
    player_values: Any = None,
) -> dict:
    """Cierra el mercado de verano y abre el de invierno de la temporada en curso.

    mode:
      * "auto": media temporada de progresión (media y valor). La edad pasa a ser la del 1 de enero.
      * "manual": el valor total de la plantilla lo pones tú (el que ves en el juego) y se
        reparte en proporción al valor de cada jugador; las medias no cambian.
      * "none": solo cambia de ventana.

    player_values ({id: {overall, value}}): con "auto", la media y el valor que el jugador ha
    corregido en la vista previa sustituyen a los calculados. La parte automática de la temporada
    sigue apuntada (winterDelta), así que al pasar de temporada se respeta su corrección.
    """
    if current_window(payload) == "winter":
        raise ValueError("El mercado de invierno ya está abierto. Se cierra al pasar de temporada.")
    mode = mode if mode in WINTER_VALUE_MODES else "auto"
    if mode == "auto" and not auto_progression(payload):
        mode = "none"  # «progresión automática» desactivada en los ajustes de la partida
    offset = int(payload.get("seasonOffset") or 0)
    players = payload.get("players") or []
    value_before = sum(int(p.get("value") or 0) for p in players)
    changes: list[dict] = []
    # Media y valor de cada jugador antes de abrir el invierno: la tarjeta de progresión se queda
    # visible con el invierno abierto (qué cambió en cada uno).
    before_rows = {str(p.get("id")): (int(p.get("overall") or 0), int(p.get("value") or 0)) for p in players}

    if mode == "auto":
        for player in players:
            if player.get("onLoan") and int(player.get("loanSeasonsLeft") or 1) <= 1:
                continue  # se va al acabar la temporada: no progresa con nosotros
            if player.get("squadStatus") == "retire":
                continue
            half = _winter_progression(payload, player, offset)
            if not half:
                continue
            age = int(player.get("age") or 24)
            ovr = int(player.get("overall") or 50)
            pot = int(player.get("potential") or ovr)
            new_ovr = max(40, min(99, ovr + half))
            applied = new_ovr - ovr
            if not applied:
                continue
            new_pot = max(pot, new_ovr)
            old_estimate = max(1, estimate_value(ovr, age, pot))
            new_estimate = estimate_value(new_ovr, age, new_pot)
            value = int(player.get("value") or old_estimate)
            player["value"] = int(round(value * new_estimate / old_estimate / 1000) * 1000)
            if player.get("releaseClause"):
                player["releaseClause"] = int(round(player["releaseClause"] * new_estimate / old_estimate / 1000) * 1000)
            player["overall"] = new_ovr
            player["potential"] = new_pot
            player["winterDelta"] = int(player.get("winterDelta") or 0) + applied
            changes.append({"id": player.get("id"), "name": player.get("name"), "from": ovr, "to": new_ovr, "age": age})
    elif mode == "manual":
        try:
            target = int(float(squad_value))
        except (TypeError, ValueError) as error:
            raise ValueError("Pon el valor total de la plantilla que marca el juego") from error
        if target <= 0:
            raise ValueError("El valor de la plantilla tiene que ser mayor que 0")
        if value_before <= 0:
            raise ValueError("Tu plantilla no tiene valores que repartir: ponlos en la tabla")
        ratio = target / value_before
        for player in players:
            if player.get("value"):
                player["value"] = int(round(int(player["value"]) * ratio / 1000) * 1000)
            if player.get("releaseClause"):
                player["releaseClause"] = int(round(int(player["releaseClause"]) * ratio / 1000) * 1000)
        # El redondeo a miles se compensa en el más valioso para que el total sea el que pusiste.
        top = max((p for p in players if p.get("value")), key=lambda p: int(p["value"]), default=None)
        if top is not None:
            top["value"] = max(0, int(top["value"]) + target - sum(int(p.get("value") or 0) for p in players))

    # Cantera: la progresión automática también actúa sobre los juveniles (sin valor de mercado).
    academy = payload.get("academy") or []
    academy_before = {str(p.get("id")): int(p.get("overall") or 0) for p in academy}
    if mode == "auto":
        for young in academy:
            half = _winter_progression(payload, young, offset)
            ovr = int(young.get("overall") or 50)
            new_ovr = max(1, min(99, ovr + half))
            if new_ovr != ovr:
                young["overall"] = new_ovr
                young["potential"] = max(int(young.get("potential") or 0), new_ovr)
                young["winterDelta"] = int(young.get("winterDelta") or 0) + (new_ovr - ovr)

    edited = 0
    if mode == "auto" and player_values:
        edited += _apply_player_values(academy, {k: {"overall": v.get("overall")} for k, v in player_values.items()
                                                 if isinstance(v, dict) and str(k) in academy_before})
        before = {str(c["id"]): c["from"] for c in changes}
        originals = {str(p.get("id")): before.get(str(p.get("id")), int(p.get("overall") or 0)) for p in players}
        edited += _apply_player_values(players, {k: v for k, v in player_values.items() if str(k) not in academy_before})
        changes = []
        for player in players:
            old, new = originals[str(player.get("id"))], int(player.get("overall") or 0)
            if old != new:
                changes.append({"id": player.get("id"), "name": player.get("name"), "from": old, "to": new, "age": player.get("age")})

    value_after = sum(int(p.get("value") or 0) for p in players)
    summer = season_movements(payload)["byWindow"]["summer"]
    expiring = []
    for player in players:
        contract = str(player.get("contract") or "").strip()
        end = int(float(contract)) if contract.replace(".", "", 1).isdigit() else 0
        if end and end <= start_year + 1 and not player.get("onLoan"):
            expiring.append({"id": player.get("id"), "name": player.get("name"), "overall": player.get("overall"), "until": end})

    progression = []
    for player in players:
        ovr0, val0 = before_rows.get(str(player.get("id")), (None, None))
        if ovr0 is None:
            continue
        ovr1, val1 = int(player.get("overall") or 0), int(player.get("value") or 0)
        if ovr0 != ovr1 or val0 != val1:
            progression.append({
                "id": player.get("id"), "name": player.get("name"), "positions": player.get("positions"),
                "age": player.get("age"), "from": ovr0, "to": ovr1, "valueFrom": val0, "valueTo": val1,
            })
    progression.sort(key=lambda r: (-(r["to"] - r["from"]), -r["to"]))
    payload["window"] = "winter"
    payload["winterStart"] = stories.snapshot(players)
    changes.sort(key=lambda c: -(c["to"] - c["from"]))
    summary = {
        "season": f"{start_year}/{str(start_year + 1)[-2:]}",
        "mode": mode,
        "valueBefore": value_before,
        "valueAfter": value_after,
        "summer": {
            "arrivals": [m.get("name") for m in summer["arrivals"]],
            "departures": [m.get("name") for m in summer["departures"]],
            "spent": summer["spent"],
            "earned": summer["earned"],
        },
        "risers": [c for c in changes if c["to"] > c["from"]][:8],
        "fallers": [c for c in reversed(changes) if c["to"] < c["from"]][:8],
        "expiring": expiring,
        "edited": edited,
        "progression": progression,
        "academyProgression": [
            {"id": y.get("id"), "name": y.get("name"), "positions": y.get("positions"), "age": y.get("age"),
             "from": academy_before[str(y.get("id"))], "to": int(y.get("overall") or 0)}
            for y in academy
            if str(y.get("id")) in academy_before and academy_before[str(y.get("id"))] != int(y.get("overall") or 0)
        ],
    }
    payload["lastWinter"] = summary
    how = {"auto": "progresión de media temporada", "manual": "valor de la plantilla puesto a mano", "none": "sin cambios de valor"}[mode]
    if edited:
        how += f", {edited} valores corregidos a mano"
    _log(payload, f"Se abre el mercado de invierno {summary['season']} ({how})")
    return summary


def set_market_evolution(payload: dict, enabled: Any) -> bool:
    """El mercado (jugadores de otros clubes) envejece y progresa con tu partida."""
    payload["marketEvolution"] = bool(enabled)
    _log(payload, "Mercado que evoluciona: " + ("activado" if payload["marketEvolution"] else "desactivado"))
    return payload["marketEvolution"]


def market_steps(edition: int) -> int:
    """Medias temporadas que ha avanzado la partida activa (0 = como en la base de datos)."""
    ctx = active()
    if not ctx or ctx[0] != int(edition):
        return 0
    return steps_for_payload(load(*ctx))


def steps_for_payload(payload: dict | None) -> int:
    payload = payload or {}
    if payload.get("marketEvolution") is False:
        return 0
    return int(payload.get("seasonOffset") or 0) * 2 + (1 if current_window(payload) == "winter" else 0)


# --------------------------------------------------------------------------------------
# Revisión de mercado entre ventanas
# --------------------------------------------------------------------------------------
#
# Entre el mercado de verano (1 ago) y el de invierno (1 ene), y entre el de invierno y el
# siguiente verano, hay un periodo sin ventana. La revisión de mediados de periodo (octubre y
# marzo) es solo una MARCA en la partida: no crea una tercera ventana, no cambia `window`,
# `winterStart`, `lastWinter`, `lastAdvance` ni las medias. Los movimientos que se apunten entre
# medias cuentan en la ventana a la que pertenecen: un fichaje de verano abarca de agosto a
# diciembre y uno de invierno, de enero a julio (`current_window` no cambia con la revisión).

REVIEW_SLOTS = {"summer": "oct", "winter": "mar"}
REVIEW_LABELS = {"oct": "Revisión de octubre", "mar": "Revisión de marzo"}
REVIEW_NEXT_WINDOW = {"oct": "winter", "mar": "summer"}  # el mercado que llega después de cada revisión


def auto_progression(payload: dict | None) -> bool:
    """«Progresión automática»: las medias se actualizan al llegar a cada mercado (por defecto, sí)."""
    return (payload or {}).get("autoProgression") is not False


def set_auto_progression(payload: dict, enabled: Any) -> bool:
    payload["autoProgression"] = bool(enabled)
    _log(payload, "Progresión automática de medias: " + ("activada" if payload["autoProgression"] else "desactivada"))
    return payload["autoProgression"]


def review_key(payload: dict | None, window: str | None = None) -> str:
    """Clave de la revisión del periodo actual: «<temporada>:oct» (verano) o «<temporada>:mar» (invierno)."""
    window = window or current_window(payload)
    return f"{int((payload or {}).get('seasonOffset') or 0)}:{REVIEW_SLOTS[window]}"


def reviews(payload: dict | None) -> dict:
    value = (payload or {}).get("reviews")
    return value if isinstance(value, dict) else {}


def review_done(payload: dict | None) -> bool:
    return review_key(payload) in reviews(payload)


def outside_window(payload: dict | None) -> bool:
    """True cuando ya hiciste la revisión del periodo: estás entre ventanas (solo agentes libres)."""
    return review_done(payload)


def moment_label(payload: dict | None, winter_closed: bool = False) -> str:
    """Momento de la temporada para enseñarlo: tras la revisión ya no hay mercado abierto.

    `window` no sirve para esto: sigue en verano hasta enero porque decide dónde cuentan los movimientos.
    """
    window = current_window(payload)
    if window == "winter" and winter_closed:
        return "Final de temporada"
    if review_done(payload):
        return f"Tras la {REVIEW_LABELS[REVIEW_SLOTS[window]].lower()}"
    return f"Mercado de {WINDOW_LABELS[window]}"


def review_status(payload: dict | None) -> dict:
    window = current_window(payload)
    key = review_key(payload)
    done = reviews(payload).get(key)
    slot = REVIEW_SLOTS[window]
    return {
        "key": key,
        "slot": slot,
        "label": REVIEW_LABELS[slot],
        "window": window,
        "done": bool(done),
        "doneAt": (done or {}).get("at"),
        "runs": int((done or {}).get("runs") or 0),
        "outsideWindow": bool(done),
        "nextWindow": REVIEW_NEXT_WINDOW[slot],
        "nextWindowLabel": WINDOW_LABELS[REVIEW_NEXT_WINDOW[slot]],
        "autoProgression": auto_progression(payload),
    }


def run_review(payload: dict, extra: dict | None = None, repeat: bool = False) -> dict:
    """Marca la revisión del periodo. Una sola vez por temporada y periodo; `repeat` solo la refresca.

    No toca jugadores, ventana ni contadores de temporada: únicamente `reviews[clave]` y el log.
    """
    key = review_key(payload)
    slot = REVIEW_SLOTS[current_window(payload)]
    found = dict(reviews(payload))
    if key in found and not repeat:
        raise ValueError(f"La {REVIEW_LABELS[slot].lower()} de esta temporada ya está hecha")
    previous = found.get(key) or {}
    moves = season_movements(payload)["byWindow"][current_window(payload)]
    found[key] = {
        "key": key,
        "slot": slot,
        "window": current_window(payload),
        "at": previous.get("at") or datetime.now(timezone.utc).isoformat(),
        "refreshedAt": datetime.now(timezone.utc).isoformat(),
        "runs": int(previous.get("runs") or 0) + 1,
        "arrivals": len(moves["arrivals"]),
        "departures": len(moves["departures"]),
        **(extra or {}),
    }
    payload["reviews"] = found
    _log(payload, f"{REVIEW_LABELS[slot]}{' (actualizada)' if previous else ''}: {found[key]['arrivals']} llegadas y {found[key]['departures']} salidas hasta ahora")
    return found[key]
