from __future__ import annotations

import hashlib

from .config import editions


def _pick(options: list[str], *seed_parts) -> str:
    """Deterministic variant choice: same club/edition always gets the same wording, different clubs differ."""
    key = "|".join(str(part) for part in seed_parts).encode("utf-8")
    index = int(hashlib.md5(key).hexdigest(), 16) % len(options)
    return options[index]


def nationalities_to_show(counts: dict[str, int], minimum: int = 3) -> list[str]:
    """Todas las nacionalidades con más de 1 jugador (y como mínimo las `minimum` principales)."""
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].casefold()))
    return [nat for index, (nat, n) in enumerate(ordered) if n > 1 or index < minimum]


def _to_int(value) -> int | None:
    if value in ("", None):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _primary_position(positions: str) -> str:
    token = str(positions or "").split(",")[0].strip().upper()
    if token in {"GK"}:
        return "GK"
    if token in {"CB", "LB", "RB", "LWB", "RWB", "LCB", "RCB"}:
        return "DEF"
    if token in {"CDM", "CM", "CAM", "LM", "RM", "LAM", "RAM", "LCM", "RCM", "LDM", "RDM"}:
        return "MID"
    return "FWD"


def analyze_squad(players: list[dict]) -> dict:
    if not players:
        return {
            "count": 0,
            "avgAge": None,
            "avgOverall": None,
            "best11Overall": None,
            "subsOverall": None,
            "avgPotential": None,
            "youthCount": 0,
            "veteranCount": 0,
            "starCount": 0,
            "prospectCount": 0,
            "totalSquadValue": 0,
            "totalWageBill": 0,
            "topValue": 0,
            "topWage": 0,
            "medianWage": 0,
            "positionMix": {"GK": 0, "DEF": 0, "MID": 0, "FWD": 0},
            "dominantNationalities": [],
            "nationalityCount": 0,
            "nationalityCounts": {},
            "youngUnder23Count": 0,
            "seniorOver32Count": 0,
        }

    ages: list[int] = []
    overalls: list[int] = []
    nationality_samples: list[str] = []
    potentials: list[int] = []
    values: list[int] = []
    wages: list[int] = []
    position_mix = {"GK": 0, "DEF": 0, "MID": 0, "FWD": 0}

    for player in players:
        age = _to_int(player.get("age"))
        overall = _to_int(player.get("overall"))
        potential = _to_int(player.get("potential"))
        value = _to_int(player.get("value")) or 0
        wage = _to_int(player.get("wage")) or 0

        if age is not None:
            ages.append(age)
        if overall is not None:
            overalls.append(overall)
        nat = str(player.get("nationality") or "").strip()
        if nat and nat.lower() != "nan":
            nationality_samples.append(nat)
        if potential is not None:
            potentials.append(potential)
        values.append(value)
        wages.append(wage)
        position_mix[_primary_position(player.get("positions", ""))] += 1

    youth_count = sum(1 for age in ages if age <= 21)
    veteran_count = sum(1 for age in ages if age >= 30)
    young_under_23_count = sum(1 for age in ages if age < 23)
    senior_over_32_count = sum(1 for age in ages if age > 32)
    star_count = sum(1 for overall in overalls if overall >= 85)
    prospect_count = sum(
        1
        for overall, potential in zip(overalls, potentials, strict=False)
        if potential is not None and overall is not None and potential - overall >= 8
    )

    sorted_wages = sorted(wages)
    median_wage = sorted_wages[len(sorted_wages) // 2] if sorted_wages else 0

    overalls_sorted = sorted(overalls, reverse=True) if overalls else []
    best11 = overalls_sorted[:11]
    subs = overalls_sorted[11:]
    best11_overall = round(sum(best11) / len(best11)) if best11 else None
    subs_overall = round(sum(subs) / len(subs)) if subs else None

    nationality_counts: dict[str, int] = {}
    for nat in nationality_samples:
        nationality_counts[nat] = nationality_counts.get(nat, 0) + 1

    dominant_nationalities: list[str] = []
    distinct_nats_count = len({nat.casefold() for nat in nationality_counts.keys()}) if nationality_counts else 0

    if nationality_counts:
        dominant_nationalities = nationalities_to_show(nationality_counts)

    return {
        "count": len(players),
        "avgAge": round(sum(ages) / len(ages), 1) if ages else None,
        "avgOverall": round(sum(overalls) / len(overalls)) if overalls else None,
        "best11Overall": best11_overall,
        "subsOverall": subs_overall,
        "avgPotential": round(sum(potentials) / len(potentials)) if potentials else None,
        "youthCount": youth_count,
        "veteranCount": veteran_count,
        "youngUnder23Count": young_under_23_count,
        "seniorOver32Count": senior_over_32_count,
        "starCount": star_count,
        "prospectCount": prospect_count,
        "totalSquadValue": sum(values),
        "totalWageBill": sum(wages),
        "topValue": max(values) if values else 0,
        "topWage": max(wages) if wages else 0,
        "medianWage": median_wage,
        "positionMix": position_mix,
        "dominantNationalities": dominant_nationalities,
        "nationalityCount": distinct_nats_count,
        "nationalityCounts": nationality_counts,
    }


def _sample(options: list, count: int, *seed_parts) -> list:
    """Elige `count` elementos distintos de forma reproducible para una semilla dada."""
    if count >= len(options):
        ordered = list(options)
    else:
        ordered = sorted(
            options,
            key=lambda item: hashlib.md5(("|".join(map(str, seed_parts)) + repr(item)).encode("utf-8")).hexdigest(),
        )
    return ordered[:count]


def _money(value: int | float | None) -> str:
    amount = int(value or 0)
    if amount >= 1_000_000:
        return f"{amount / 1_000_000:.1f} M€".replace(".", ",")
    if amount >= 1_000:
        return f"{round(amount / 1_000)} mil €"
    return f"{amount} €"


def tier_from_overall(avg_overall: int | None) -> str:
    if avg_overall is None:
        return "unknown"
    if avg_overall >= 78:
        return "elite"
    if avg_overall >= 74:
        return "contender"
    if avg_overall >= 70:
        return "midtable"
    return "underdog"


def tier_from_prestige(prestige: dict | None, best11: int | None) -> str:
    """Nivel del club relativo a su liga (si se conoce), si no por media absoluta."""
    rank = (prestige or {}).get("leagueRank")
    size = (prestige or {}).get("leagueSize") or 0
    if rank and size >= 6:
        pct = rank / size
        if rank <= 2 or pct <= 0.12:
            return "elite"
        if pct <= 0.35:
            return "contender"
        if pct <= 0.65:
            return "midtable"
        return "underdog"
    return tier_from_overall(best11)


# Compatibilidad con código antiguo.
_tier_from_overall = tier_from_overall

TIER_LABELS = {
    "elite": "Aspirante al título",
    "contender": "Candidato a Europa",
    "midtable": "Zona media",
    "underdog": "Modesto",
    "unknown": "Sin datos",
}


# --------------------------------------------------------------------------------------
# Filosofía del club
# --------------------------------------------------------------------------------------

_TIER_VOICE = {
    "elite": [
        "En {club} no se negocia: cada temporada se juega para ganar títulos.",
        "Cualquier cosa que no sea pelear la liga se considerará un fracaso en {club}.",
        "{club} vive con la presión del favorito: cada empate abre portadas.",
        "La afición de {club} está acostumbrada a celebrar; el banquillo se mide en trofeos.",
        "En {club} el mercado no es para completar plantilla, es para fichar diferencia.",
    ],
    "contender": [
        "{club} está a un buen mercado de sentarse en la mesa de los grandes.",
        "El objetivo de {club} es Europa, y el sueño, asaltar a alguno de los gigantes.",
        "{club} es el rival que nadie quiere en un cruce de copa.",
        "En {club} la exigencia crece: la afición ya no se conforma con competir.",
        "{club} tiene base para crecer, pero un mal arranque puede apagar el proyecto.",
    ],
    "midtable": [
        "{club} vive en la zona templada de la tabla: sin agobios, pero sin identidad clara.",
        "Una buena dirección deportiva puede convertir a {club} en la revelación del año.",
        "{club} puede ir hacia arriba o hacia abajo: un fichaje acertado marca la diferencia.",
        "En {club} se valora más la gestión inteligente que los nombres grandes.",
        "{club} necesita una idea clara para no quedarse en tierra de nadie.",
    ],
    "underdog": [
        "{club} juega sin red: la permanencia es el primer objetivo y cada punto vale oro.",
        "Las expectativas en {club} son bajas, y eso convierte cada victoria en una historia.",
        "{club} no tiene nada que perder, y eso lo hace peligroso.",
        "En {club} se ficha con lupa: cedidos, libres y jugadores con hambre.",
        "Sobrevivir con {club} es una hazaña; hacer algo más sería leyenda.",
    ],
    "unknown": ["{club} no tiene datos suficientes para definir una identidad clara."],
}


def derive_philosophy(club_name: str, profile: dict, top_players: list[dict], variant: int = 0, tier: str | None = None) -> dict:
    avg_age = profile.get("avgAge")
    count = profile.get("count") or 1
    tier = tier or tier_from_overall(profile.get("best11Overall") or profile.get("avgOverall"))

    tags: list[str] = []
    pillars: list[str] = []

    if avg_age is not None and avg_age <= 24.5:
        tags.append("Proyecto joven")
        pillars.append("Hacer crecer a los jóvenes y vender caro antes de que sus contratos se estanquen.")
    elif avg_age is not None and avg_age >= 28.5:
        tags.append("Ganar ya")
        pillars.append("La ventana es corta: importan los resultados, no los activos a largo plazo.")
    else:
        tags.append("Plantilla equilibrada")
        pillars.append("Mezclar titulares con experiencia y jugadores que aún tienen margen de mejora.")

    if (profile.get("youngUnder23Count", 0) or 0) / count >= 0.25:
        tags.append("Núcleo sub-23")
        pillars.append("Dar minutos constantes a los sub-23 para acelerar su progresión.")
    if (profile.get("seniorOver32Count", 0) or 0) >= 4:
        tags.append("Vestuario veterano")
        pillars.append("Los veteranos son el ancla en las transiciones: protégelos pero planifica relevos.")
    if profile.get("starCount", 0) >= 2:
        tags.append("Equipo de estrellas")
        pillars.append("Construir alrededor de los cracks: la profundidad de plantilla les sirve a ellos.")
    if profile.get("prospectCount", 0) >= 4:
        tags.append("Club formador")
        pillars.append("Fichar o subir perfiles de alto potencial aunque su media actual sea irregular.")

    mix = profile.get("positionMix", {})
    if mix.get("FWD", 0) / count >= 0.38:
        tags.append("Ataque primero")
        pillars.append("Invertir en generar y finalizar ocasiones: el riesgo atrás se asume.")
    elif mix.get("DEF", 0) / count >= 0.38:
        tags.append("Bloque defensivo")
        pillars.append("Controlar los partidos con orden; mejorar solo cuando haya un salto claro.")

    voice = _pick(_TIER_VOICE[tier], club_name, tier, variant).format(club=club_name)

    star_line = ""
    if top_players:
        names = ", ".join(player["name"] for player in top_players[:3])
        star_line = _pick([
            f"El equipo gira alrededor de {names}.",
            f"Los nombres que mandan en el vestuario: {names}.",
            f"{names} marcan el techo competitivo de la plantilla.",
        ], club_name, "stars", variant)

    dom = profile.get("dominantNationalities") or []
    nat_line = ""
    if dom:
        counts = profile.get("nationalityCounts") or {}
        nat_line = f"Base nacional: {', '.join(f'{n} ({counts.get(n, 0)})' for n in dom)}."

    summary = " ".join(part for part in [voice, star_line, nat_line, pillars[0] if pillars else ""] if part)
    return {
        "title": tags[0] if tags else "Identidad del club",
        "tags": tags[:4],
        "tier": tier,
        "tierLabel": TIER_LABELS[tier],
        "summary": summary,
        "pillars": pillars[:3],
    }


# --------------------------------------------------------------------------------------
# Presupuesto
# --------------------------------------------------------------------------------------

def derive_budget(profile: dict, prestige: dict | None = None, league: dict | None = None) -> dict:
    total_value = profile.get("totalSquadValue") or 0
    top_value = profile.get("topValue") or 0
    top_wage = profile.get("topWage") or 0
    median_wage = profile.get("medianWage") or 0
    tier = tier_from_prestige(prestige, profile.get("best11Overall") or profile.get("avgOverall"))

    floors = {"elite": 45_000_000, "contender": 22_000_000, "midtable": 9_000_000, "underdog": 3_000_000, "unknown": 5_000_000}
    wage_floors = {"elite": 220_000, "contender": 120_000, "midtable": 55_000, "underdog": 18_000, "unknown": 25_000}
    multipliers = {"elite": 0.28, "contender": 0.22, "midtable": 0.16, "underdog": 0.12, "unknown": 0.15}

    # Las ligas con más ingresos (TV) dan algo más de margen, como en FIFA.
    league_factor = {5: 1.15, 4: 0.9, 3: 0.75, 2: 0.6, 1: 0.45}.get((league or {}).get("stars", 3), 0.75)

    if total_value > 0 or top_value > 0:
        transfer = max(int(top_value * 0.85), int(total_value * multipliers[tier]), floors[tier] // 3)
        wage = max(int(top_wage * 0.75), int(median_wage * 2.5), wage_floors[tier] // 2)
    else:
        transfer = floors[tier]
        wage = wage_floors[tier]

    transfer = int(transfer * league_factor)
    wage = int(wage * max(0.7, league_factor))

    rationale = (
        f"Estimado a partir del valor de la plantilla ({_money(total_value)}), el nivel del club "
        f"({TIER_LABELS[tier].lower()})"
        + (f" y la liga ({(league or {}).get('short')})" if league else "")
        + ". Da para un fichaje importante o dos refuerzos sin romper la estructura salarial."
    )
    return {
        "maxTransfer": max(transfer, 500_000),
        "maxWage": max(wage, 5_000),
        "rationale": rationale,
    }


# --------------------------------------------------------------------------------------
# Eras (evolución entre ediciones)
# --------------------------------------------------------------------------------------

def _player_delta(current_players: list[dict], previous_players: list[dict]) -> dict:
    current_ids = {player["id"] for player in current_players if player.get("id")}
    previous_ids = {player["id"] for player in previous_players if player.get("id")}
    arrivals = [player for player in current_players if player.get("id") not in previous_ids]
    departures = [player for player in previous_players if player.get("id") not in current_ids]
    return {"arrivals": arrivals[:5], "departures": departures[:5], "turnover": len(arrivals) + len(departures)}


def _league_move(league, previous_league) -> tuple[str, str] | None:
    """("up" | "down", liga) si el club cambió de categoría entre dos ediciones (según league_level)."""
    if not league or not previous_league or league == previous_league:
        return None
    from . import dataset_extra, realism

    level, prev_level = dataset_extra.league_level(league), dataset_extra.league_level(previous_league)
    if not level or not prev_level or level == prev_level:
        return None
    return ("up" if level < prev_level else "down", realism.league_info(league)["short"])


def derive_era_narrative(club_name, edition, summary, previous_summary, delta, league=None, variant: int = 0, previous_league=None) -> dict:
    count = summary.get("count") or 0
    best11 = summary.get("best11Overall")
    if count == 0:
        return {
            "edition": edition,
            "headline": f"Fuera de FIFA {edition}",
            "narrative": f"{club_name} no aparece en la base de datos de FIFA {edition}.",
            "avgOverall": None,
            "best11Overall": None,
            "deltaOverall": None,
            "league": league,
        }

    prev = (previous_summary or {}).get("best11Overall")
    delta_overall = best11 - prev if best11 is not None and prev is not None else None
    headline = f"FIFA {edition}"
    if delta_overall is not None:
        if delta_overall >= 2:
            headline += " · " + _pick(["salto de calidad", "el club da un paso adelante", "año de ambición"], club_name, edition, variant)
        elif delta_overall <= -2:
            headline += " · " + _pick(["reconstrucción", "año de transición", "la plantilla pierde nivel"], club_name, edition, variant)
        else:
            headline += " · " + _pick(["continuidad", "pocos cambios", "evolución tranquila"], club_name, edition, variant)

    parts: list[str] = []
    move = _league_move(league, previous_league)
    if move:
        direction, short = move
        if direction == "up":
            headline = f"FIFA {edition} · ascenso"
            parts.append(_pick([f"El club sube a {short}.", f"Ascenso: ahora compite en {short}.", f"Temporada de estreno en {short} tras subir."], club_name, edition, "move", variant))
        else:
            headline = f"FIFA {edition} · descenso"
            parts.append(_pick([f"El club baja a {short}.", f"Descenso: toca jugar en {short}.", f"Año de reconstrucción en {short} tras bajar."], club_name, edition, "move", variant))
    if delta.get("arrivals"):
        names = ", ".join(p["name"] for p in delta["arrivals"][:3])
        parts.append(_pick([f"Llegan {names}.", f"Caras nuevas: {names}.", f"El mercado trae a {names}."], club_name, edition, "in", variant))
    if delta.get("departures"):
        names = ", ".join(p["name"] for p in delta["departures"][:3])
        parts.append(_pick([f"Se marchan {names}.", f"Salidas destacadas: {names}.", f"El club despide a {names}."], club_name, edition, "out", variant))
    if delta_overall:
        direction = "sube" if delta_overall > 0 else "baja"
        parts.append(f"El once ideal {direction} {abs(delta_overall)} puntos (ahora {best11}).")
    elif best11 is not None and not parts:
        parts.append(f"Once ideal de {best11} de media con {count} jugadores.")
    if delta.get("turnover", 0) >= 12:
        parts.append("Mucho movimiento: temporada de transición.")

    return {
        "edition": edition,
        "headline": headline,
        "narrative": " ".join(parts),
        "avgOverall": summary.get("avgOverall"),
        "best11Overall": best11,
        "deltaOverall": delta_overall,
        "league": league,
    }


# --------------------------------------------------------------------------------------
# Historias de la temporada
# --------------------------------------------------------------------------------------

def derive_storylines(club_name, edition, profile, philosophy, era_narratives, future_players, ex_players, variant: int = 0) -> list[dict]:
    stories: list[dict] = []
    v = variant

    young = profile.get("youngUnder23Count", 0) or 0
    if young >= 4:
        stories.append({"type": "squad", "title": _pick(["La ola joven", "Generación sub-23", "Hambre de minutos"], club_name, "y", v),
                        "body": _pick([
                            f"{young} jugadores tienen menos de 23 años. Es la temporada perfecta para apostar por ellos y gastar menos en fichajes.",
                            f"Con {young} sub-23 en plantilla, el vestuario pide oportunidades. Darlas puede ahorrar millones en el mercado.",
                            f"El futuro de {club_name} ya está en la plantilla: {young} jugadores sub-23 esperan su momento.",
                        ], club_name, "yb", v)})

    seniors = profile.get("seniorOver32Count", 0) or 0
    if seniors >= 4:
        stories.append({"type": "squad", "title": _pick(["La vieja guardia", "Última bala", "El reloj corre"], club_name, "s", v),
                        "body": _pick([
                            f"{seniors} jugadores pasan de los 32. Hay una ventana para ganar algo antes de una reconstrucción inevitable.",
                            f"El vestuario tiene {seniors} veteranos: experiencia de sobra, pero piernas contadas. Planifica relevos.",
                        ], club_name, "sb", v)})

    if future_players:
        names = ", ".join(p["name"] for p in future_players[:3])
        nxt = min(p.get("joinsClubEdition", edition + 1) for p in future_players)
        stories.append({"type": "future", "title": _pick(["Fichajes del destino", "Escrito en el futuro", "Se adelanta la historia"], club_name, "f", v),
                        "body": f"En la vida real {names} acabaron en {club_name} (FIFA {nxt}). Puedes ficharlos antes y cambiar la historia."})

    if ex_players:
        names = ", ".join(p["name"] for p in ex_players[:3])
        stories.append({"type": "legacy", "title": _pick(["Vuelta a casa", "Hijos pródigos", "Deudas pendientes"], club_name, "l", v),
                        "body": _pick([
                            f"Exjugadores de {club_name} siguen en activo: {names}. Recuperar a uno encaja con la identidad del club.",
                            f"{names} vistieron esta camiseta. La afición aplaudiría un regreso.",
                        ], club_name, "lb", v)})

    later = [e for e in era_narratives if e["edition"] > edition and e.get("best11Overall")]
    if later and profile.get("best11Overall"):
        peak = max(later, key=lambda e: e.get("best11Overall") or 0)
        if peak["best11Overall"] - profile["best11Overall"] >= 2:
            stories.append({"type": "timeline", "title": f"El techo llega en FIFA {peak['edition']}",
                            "body": f"La base de datos muestra que el club alcanza su mejor nivel en FIFA {peak['edition']} (once de {peak['best11Overall']}). Un proyecto paciente tiene premio."})

    if profile.get("starCount", 0) == 0 and philosophy.get("tier") in {"midtable", "underdog"}:
        stories.append({"type": "philosophy", "title": _pick(["Sin estrellas, con bloque", "El colectivo manda"], club_name, "c", v),
                        "body": "No hay ningún jugador de 85 o más. La fuerza está en el grupo: un sistema claro vale más que un fichaje caro."})

    return stories


def _story_event(event_id: str, title: str, body: str, question: str, options: list[str], tag: str) -> dict:
    return {"id": event_id, "title": title, "body": body, "question": question, "options": options, "tag": tag}


def derive_season_events(club_name: str, edition: int, players: list[dict], profile: dict, philosophy: dict,
                         ex_players: list[dict], future_players: list[dict], variant: int = 0) -> list[dict]:
    """Eventos tipo carta: situaciones realistas que el usuario decide cómo vivir en su partida."""
    from .realism import contract_status  # import local para evitar ciclos

    pool: list[dict] = []
    by_ovr = sorted(players, key=lambda p: -(_to_int(p.get("overall")) or 0))
    best11 = profile.get("best11Overall") or 0
    tier = philosophy.get("tier")

    if by_ovr:
        star = by_ovr[0]
        if tier in {"midtable", "underdog", "contender"}:
            pool.append(_story_event(
                "big-club-offer", f"Un grande pregunta por {star['name']}",
                f"Un club de mayor prestigio sondea a {star['name']} ({star['overall']}). El jugador escucha.",
                "¿Qué haces?", ["Lo vendes y reinviertes", "Le subes el sueldo y le prometes rol Crucial", "Lo blindas y asumes el riesgo de que se enfade"],
                "Mercado"))
        if star.get("wage") and profile.get("medianWage") and star["wage"] < profile["medianWage"] * 3:
            pool.append(_story_event(
                "wage-demand", f"{star['name']} pide un aumento",
                f"{star['name']} cree que cobra poco para lo que aporta y su agente ya ha llamado.",
                "¿Cómo respondes?", ["Renuevas con aumento", "Esperas a final de temporada", "Le invitas a buscar equipo"], "Vestuario"))

    for player in by_ovr[:11]:
        status = contract_status(player, edition)
        if status and status["yearsLeft"] <= 1:
            pool.append(_story_event(
                f"contract-{player.get('id')}", f"El caso {player['name']}",
                f"A {player['name']} le queda un año de contrato. Si no renueva, en enero podrá negociar con otros clubes.",
                "¿Qué decides?", ["Renovar cueste lo que cueste", "Venderlo en verano", "Dejarlo marchar gratis y usar el sueldo en otro"],
                "Contratos"))
            break

    prospects = [p for p in players if (_to_int(p.get("age")) or 99) <= 21 and (_to_int(p.get("potential")) or 0) - (_to_int(p.get("overall")) or 0) >= 8]
    if prospects:
        kid = max(prospects, key=lambda p: _to_int(p.get("potential")) or 0)
        pool.append(_story_event(
            "youth-push", f"{kid['name']} pide paso",
            f"{kid['name']} ({kid['age']} años, potencial {kid['potential']}) brilla en los entrenamientos y su entorno quiere minutos.",
            "¿Qué haces?", ["Le das rol de Rotación", "Lo cedes a un club de tu liga", "Paciencia: sigue en el filial"], "Cantera"))

    veterans = [p for p in by_ovr if (_to_int(p.get("age")) or 0) >= 33]
    if veterans:
        vet = veterans[0]
        pool.append(_story_event(
            "farewell", f"¿Última temporada de {vet['name']}?",
            f"{vet['name']} tiene {vet['age']} años. La prensa especula con su retirada.",
            "¿Cómo lo gestionas?", ["Renovación de un año como líder", "Homenaje y despedida en el último partido", "Lo vendes a una liga exótica"], "Vestuario"))

    if ex_players:
        ex = ex_players[0]
        pool.append(_story_event(
            "homecoming", f"{ex['name']} quiere volver",
            f"{ex['name']} ha dicho en una entrevista que le encantaría volver a {club_name}.",
            "¿Abres la puerta?", ["Le fichas si encaja en presupuesto", "Solo como agente libre", "El pasado, pasado está"], "Mercado"))

    if future_players:
        fut = future_players[0]
        pool.append(_story_event(
            "destiny", f"El ojeador insiste con {fut['name']}",
            f"Tu jefe de ojeadores está convencido de que {fut['name']} será clave en {club_name} en el futuro.",
            "¿Te adelantas?", ["Lo fichas ya", "Lo sigues una temporada", "Lo descartas"], "Ojeo"))

    if tier == "elite":
        pool.append(_story_event(
            "pressure", "La prensa aprieta",
            "Tras un arranque irregular, los periódicos hablan de crisis y de posibles sustitutos en el banquillo.",
            "¿Cómo respondes?", ["Rueda de prensa contundente", "Rotaciones para revolucionar el once", "Silencio y trabajo"], "Prensa"))
    else:
        pool.append(_story_event(
            "cup-dream", "Sueño de copa",
            "El sorteo de copa te empareja con uno de los grandes del país. La ciudad se vuelca.",
            "¿Qué planteas?", ["Once de gala aunque peligre la liga", "Oportunidad para los suplentes", "Partido de orgullo con los veteranos"], "Competición"))

    injured = (by_ovr[1] if len(by_ovr) > 1 else by_ovr[0])["name"] if by_ovr else "Un titular"
    pool.append(_story_event(
        "injury", "Lesión en el peor momento",
        f"{injured} se lesiona tres meses justo antes del mercado de invierno.",
        "¿Cómo lo cubres?", ["Fichaje urgente en enero", "Oportunidad para un canterano", "Cambio de sistema"], "Plantilla"))

    if best11 and (profile.get("subsOverall") or best11) <= best11 - 8:
        pool.append(_story_event(
            "depth", "Banquillo corto",
            f"Hay mucha distancia entre titulares ({best11}) y suplentes ({profile.get('subsOverall')}). La junta pide profundidad.",
            "¿Cuál es el plan?", ["Dos fichajes baratos de Rotación", "Subir juveniles", "Asumir el riesgo"], "Plantilla"))

    return _sample(pool, 4, club_name, edition, "events", variant)


# --------------------------------------------------------------------------------------
# Ensamblado
# --------------------------------------------------------------------------------------

def build_club_narrative(
    club_name: str,
    edition: int,
    players: list[dict],
    timeline: list[dict],
    future_players: list[dict] | None = None,
    ex_players: list[dict] | None = None,
    variant: int = 0,
    league: dict | None = None,
    prestige: dict | None = None,
) -> dict:
    profile = analyze_squad(players)
    top_players = sorted(players, key=lambda p: (_to_int(p.get("overall")) or 0, p.get("name", "")), reverse=True)[:3]
    # La edad "real" del proyecto la marca el núcleo (los 16 mejores), no los juveniles de relleno.
    core = sorted(players, key=lambda p: -(_to_int(p.get("overall")) or 0))[:16]
    core_ages = [_to_int(p.get("age")) for p in core if _to_int(p.get("age"))]
    philosophy_profile = {**profile, "avgAge": round(sum(core_ages) / len(core_ages), 1) if core_ages else profile.get("avgAge")}
    tier = tier_from_prestige(prestige, profile.get("best11Overall"))
    philosophy = derive_philosophy(club_name, philosophy_profile, top_players, variant, tier=tier)
    budget = derive_budget(profile, prestige=prestige, league=league)

    era_narratives: list[dict] = []
    previous_players: list[dict] | None = None
    previous_summary: dict | None = None
    previous_league: str | None = None
    for entry in timeline:
        current = entry.get("players") or []
        summary = entry.get("summary") or {}
        era_narratives.append(derive_era_narrative(
            club_name, entry["edition"], summary, previous_summary, _player_delta(current, previous_players or []),
            league=entry.get("league"), variant=variant, previous_league=previous_league,
        ))
        previous_players = current
        previous_summary = summary
        previous_league = entry.get("league") or previous_league

    storylines = derive_storylines(club_name, edition, profile, philosophy, era_narratives, future_players or [], ex_players or [], variant)
    events = derive_season_events(club_name, edition, players, profile, philosophy, ex_players or [], future_players or [], variant)

    return {
        "edition": edition,
        "club": club_name,
        "variant": variant,
        "profile": profile,
        "philosophy": philosophy,
        "budget": budget,
        "league": league,
        "prestige": prestige,
        "eraNarratives": era_narratives,
        "storylines": storylines,
        "seasonEvents": events,
        "datasetEditions": editions(),
    }
