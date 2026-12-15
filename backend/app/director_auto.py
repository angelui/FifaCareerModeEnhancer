"""Director deportivo sin IA: el mismo plan de mercado, calculado con los datos de la partida.

Reutiliza la evaluación automática del Informe de fichaje (transfer_report): cada candidato se
puntúa con las mismas "opiniones" (ojeador, director, cuerpo técnico, junta, vestuario, afición
y prensa) y se eligen los 5 mejores respetando el presupuesto, el máximo de exjugadores y la
variedad de posiciones. Es instantáneo y no necesita Ollama.
"""

from __future__ import annotations

from typing import Any

from . import transfer_report as tr

PICKS = 8  # fichajes que muestra el modo sin IA (la IA muestra 4)
MAX_LINKED = 2  # exjugadores o fichajes futuros reales, como pide el prompt de la IA
MAX_PER_GROUP = 2


def _ovr_age(f: dict) -> str:
    return f"MED {f['ovr']}/POT {f['pot']}, {f['age']} años"


def _need_text(f: dict) -> str:
    rival = f.get("bestRival")
    if not rival:
        return f"cubre un hueco: no tienes a nadie para {f['main']}"
    diff = f.get("vsRival") or 0
    if diff >= 2:
        return f"sería titular en {f['main']} (supera a {rival['name']} por {diff})"
    if diff >= -2:
        return f"competiría el puesto en {f['main']} con {rival['name']}"
    if f["depth"] <= 1:
        return f"da fondo de plantilla en {f['main']}, donde solo tienes {f['depth']}"
    return f"llegaría de suplente de {rival['name']} en {f['main']}"


def _price_text(f: dict) -> str:
    if f["free"]:
        return "llega libre"
    share = f.get("feeShare")
    txt = f"cuesta {tr._money(f['fee'])}"
    if share is not None and share > 0:
        txt += f" ({round(share * 100)}% de tu {f['budgetLabel']})"
    return txt


def _reason(f: dict) -> str:
    text = f"{_ovr_age(f)}: {_need_text(f)}; {_price_text(f)}."
    return text[:1].upper() + text[1:]


def _sales(club: dict) -> list[str]:
    """A quién vender o ceder, según los avisos del motor de realismo."""
    roles = (club["real"] or {}).get("roles") or []
    out: list[str] = []
    sell = [r for r in roles if any("vender" in str(fl).lower() for fl in r.get("flags") or []) or r.get("role") == "Transferible"]
    sell.sort(key=lambda r: (-int(r.get("age") or 0), int(r.get("overall") or 0)))
    if sell:
        names = ", ".join(f"{r['name']} ({r['overall']}, {r['age']} años)" for r in sell[:3])
        out.append(f"Salidas a valorar (último año de contrato o ya transferibles): {names}.")
    loans = [r for r in roles if any("cesión" in str(fl).lower() for fl in r.get("flags") or [])]
    if loans:
        names = ", ".join(f"{r['name']} ({r['age']} años, {r['overall']}/{r['potential']})" for r in loans[:3])
        out.append(f"Ceder para que jueguen minutos: {names}.")
    return out[:2]


def _plan(club: dict, picks: list[dict], facts: list[dict], lim: dict) -> str:
    budget = club.get("budgetLeft")
    first = "Plan automático con los datos de la partida"
    if budget is not None:
        first += f": hasta {tr._money(budget)} por fichaje según tus filtros"
    first += "."
    holes = [f["main"] for f in facts if f["depth"] <= 1 or not f.get("bestRival")]
    second = f"Te propongo {len(picks)} jugadores, ordenados por encaje con tu plantilla; cada uno cumple tus filtros por separado"
    if holes:
        second += f" y varios refuerzan puestos con poco fondo ({', '.join(dict.fromkeys(holes))})"
    return f"{first} {second}."


def _limits(n: int) -> dict:
    """Cada jugador solo tiene que estar dentro de los rangos del formulario (ya aplicados al
    buscar candidatos): no se exige que la combinación entera quepa en presupuesto o cupos."""
    return {"cap": n, "budget": None, "single": None, "wageCap": None, "nonEuFull": False}


def _fits(lim: dict, chosen_facts: list[dict], f: dict) -> bool:
    """¿Entra este fichaje junto a los ya elegidos? (ventana, plantilla, dinero, sueldo y cupo)."""
    if len(chosen_facts) >= lim["cap"]:
        return False
    if lim["nonEuFull"] and f.get("nonEu"):
        return False
    if lim["single"] and f["fee"] and f["fee"] > lim["single"]:
        return False
    if lim["wageCap"] and f["wage"] > int(lim["wageCap"]):
        return False
    if lim["budget"] is not None and f["fee"] and sum(x["fee"] for x in chosen_facts) + f["fee"] > max(lim["budget"], 0):
        return False
    return True


def generate(edition: int, club_name: str, pool: list[dict], note: str = "", preferred: list[tuple[dict, str]] | None = None, picks: int = PICKS) -> dict[str, Any]:
    """Plan de mercado: una COMBINACIÓN de fichajes que se puede hacer entera.

    `preferred` son las elecciones de la IA (jugador, motivo): se conservan mientras sigan
    cabiendo juntas y los huecos se rellenan con los mejor puntuados que encajen.
    """
    preferred = (preferred or [])[:picks]
    club = tr._club_state(edition, club_name, include_partida=False)
    lim = _limits(picks)
    scored: list[tuple[float, dict, dict]] = []
    for player in pool:
        market = None
        try:
            market = tr.market_check(player, tr.comparables(edition, player))
        except Exception:  # sin referencias de mercado se puntúa igual, solo con menos matices
            market = None
        facts = tr._facts(player, club, market)
        verdict = tr._verdict(tr._auto_actors(player, facts, edition), facts)
        scored.append((verdict["nota"], player, facts))
    scored.sort(key=lambda row: -row[0])
    by_id = {str(p.get("id")): (n, p, f) for n, p, f in scored}

    chosen: list[tuple[float, dict, dict]] = []
    reasons: dict[str, str] = {}
    kept = 0
    for player, why in preferred or []:
        row = by_id.get(str(player.get("id")))
        if row and _fits(lim, [c[2] for c in chosen], row[2]):
            linked = sum(1 for c in chosen if c[1].get("reason") in ("ex-player", "future-player"))
            if player.get("reason") in ("ex-player", "future-player") and linked >= MAX_LINKED:
                continue
            chosen.append(row)
            reasons[str(player.get("id"))] = why
            kept += 1

    def take(strict: bool, even: bool) -> None:
        groups: dict[str, int] = {}
        for _, _, f in chosen:
            groups[f["group"]] = groups.get(f["group"], 0) + 1
        linked = sum(1 for _, p, _ in chosen if p.get("reason") in ("ex-player", "future-player"))
        for row in scored:
            if len(chosen) >= lim["cap"]:
                return
            if any(row[1] is c[1] for c in chosen):
                continue
            _, player, f = row
            is_linked = player.get("reason") in ("ex-player", "future-player")
            if is_linked and linked >= MAX_LINKED:
                continue
            if strict and groups.get(f["group"], 0) >= (1 if f["group"] == "GK" else MAX_PER_GROUP):
                continue
            facts_now = [c[2] for c in chosen]
            if not _fits(lim, facts_now, f):
                continue
            budget = lim["budget"]
            if even and budget and f["fee"] and f["fee"] > 1.6 * (budget - sum(x["fee"] for x in facts_now)) / max(1, lim["cap"] - len(chosen)):
                continue  # reparte el dinero para que lleguen todos los fichajes posibles
            chosen.append(row)
            groups[f["group"]] = groups.get(f["group"], 0) + 1
            linked += is_linked

    take(True, True)
    take(True, False)
    take(False, False)

    picks = [{**player, "aiReason": reasons.get(str(player.get("id"))) or _reason(f), "autoScore": nota} for nota, player, f in chosen]
    swapped = len(preferred) - kept
    out_note = note or "Plan calculado con los datos de la partida, sin IA local."
    if swapped:
        out_note += f" {swapped} elección(es) de la IA no cumplían tus filtros o repetían perfil y se sustituyeron."
    return {
        "tool": "director",
        "source": "auto",
        "model": None,
        "note": out_note,
        "plan": _plan(club, picks, [f for _, _, f in chosen], lim),
        "fichajes": picks,
        "ventas": _sales(club),
        "swapped": swapped,
    }
