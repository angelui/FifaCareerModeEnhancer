"""Motor de reglas de realismo.

Traduce los datos de la base (OVR, reputación internacional, contratos, salarios, liga)
en reglas parecidas a las del modo carrera de FIFA: prestigio del club, viabilidad de un
fichaje, jerarquía salarial, roles de plantilla, objetivos de la junta por categorías y
retos opcionales. No simula partidos ni lleva el seguimiento de nada: solo da criterios
para consultar mientras juegas tu carrera.
"""

from __future__ import annotations

from typing import Any

from . import foreign_rules
from . import dataset_extra

# --------------------------------------------------------------------------------------
# Ligas
# --------------------------------------------------------------------------------------

# (fragmento del nombre de liga en minúsculas, estrellas 1-5, nombre corto)
_LEAGUE_TABLE: list[tuple[str, int, str]] = [
    ("english premier league", 5, "Premier League"),
    ("spain primera division", 5, "LaLiga"),
    ("german 1. bundesliga", 5, "Bundesliga"),
    ("italian serie a", 5, "Serie A"),
    ("french ligue 1", 4, "Ligue 1"),
    ("portuguese liga", 4, "Liga NOS"),
    ("holland eredivisie", 4, "Eredivisie"),
    ("turkish", 3, "Süper Lig"),
    ("russian premier", 3, "Liga Premier rusa"),
    ("belgian", 3, "Jupiler Pro League"),
    ("english league championship", 3, "Championship"),
    ("campeonato brasileiro série a", 3, "Brasileirão"),
    ("argentina primera", 3, "Superliga argentina"),
    ("mexican liga mx", 3, "Liga MX"),
    ("usa major league soccer", 3, "MLS"),
    ("scottish premiership", 3, "Scottish Premiership"),
    ("ukrainian", 3, "Liga Premier ucraniana"),
    ("italian serie b", 2, "Serie B"),
    ("spanish segunda", 2, "LaLiga 2"),
    ("german 2. bundesliga", 2, "2. Bundesliga"),
    ("french ligue 2", 2, "Ligue 2"),
    ("swiss", 2, "Super League suiza"),
    ("austrian", 2, "Bundesliga austriaca"),
    ("greek", 2, "Superliga griega"),
    ("danish", 2, "Superliga danesa"),
    ("saudi", 2, "Liga saudí"),
    ("chinese", 2, "Superliga china"),
    ("japanese", 2, "J1 League"),
    ("korean", 2, "K League 1"),
    ("english league one", 1, "League One"),
    ("english league two", 1, "League Two"),
    ("chilian campeonato", 2, "Primera chilena"),
    ("australian", 2, "A-League"),
    ("south african", 2, "Premier sudafricana"),
    ("romanian", 2, "Liga I rumana"),
    # Ligas que solo aparecen en el dataset secundario (sobre todo FIFA 21-22).
    ("campeonato brasileiro série b", 2, "Brasileirão Série B"),
    ("colombian", 2, "Liga BetPlay"),
    ("polish", 2, "Ekstraklasa"),
    ("swedish", 2, "Allsvenskan"),
    ("norwegian", 2, "Eliteserien"),
    ("croatian", 2, "HNL croata"),
    ("czech", 2, "Liga checa"),
    ("uruguayan", 2, "Primera uruguaya"),
    ("ecuadorian", 2, "LigaPro"),
    ("uae arabian", 2, "Liga de los EAU"),
    ("german 3. bundesliga", 1, "3. Liga"),
    ("english national league", 1, "National League"),
    ("rep. ireland", 1, "Premier irlandesa"),
    ("finnish", 1, "Veikkausliiga"),
    ("cypriot", 1, "Primera chipriota"),
    ("hungarian", 1, "NB I húngara"),
    ("indian", 1, "Indian Super League"),
    ("peruvian", 1, "Liga 1 peruana"),
    ("paraguayan", 1, "Primera paraguaya"),
    ("boliviano", 1, "Primera boliviana"),
    ("venezuelan", 1, "Primera venezolana"),
]

# Los cupos de extranjeros/extracomunitarios por liga y temporada están en foreign_rules.py.


def league_info(league: str | None, *, edition: int | None = None, club: str | None = None) -> dict[str, Any]:
    name = str(league or "").strip()
    key = name.casefold()
    level = dataset_extra.league_level(name) if name else None
    # Liga sin entrada en la tabla: el nivel (1 = primera división) da una estimación de estrellas.
    info = {"name": name or "Liga desconocida", "short": name or "—", "stars": 1 if level and level >= 2 else 2}
    for fragment, stars, short in _LEAGUE_TABLE:
        if fragment in key:
            info = {"name": name, "short": short, "stars": stars}
            break
    info["level"] = level
    season = season_start_year(edition) if edition else None
    if season and name:
        from . import competitions

        info["official"] = competitions.official_league(name, season)  # nombre oficial de esa temporada
    rule = foreign_rules.rule_for(info["short"], season, club)
    info["club"] = club
    info["foreignRule"] = foreign_rules.public(rule)
    # Solo los cupos de plantilla son un tope de jugadores en el club.
    info["nonEuSlots"] = rule["limit"] if rule and rule["scope"] == "plantilla" else None
    return info


# --------------------------------------------------------------------------------------
# Prestigio
# --------------------------------------------------------------------------------------

_PRESTIGE_LABELS = {
    1: "Local", 2: "Local", 3: "Regional", 4: "Nacional", 5: "Nacional",
    6: "Continental", 7: "Continental", 8: "Élite", 9: "Élite", 10: "Mundial",
}


def _foreign_rule(league: dict[str, Any] | None) -> dict | None:
    """Regla completa (con conjuntos de nacionalidades) a partir del dict de liga."""
    pub = (league or {}).get("foreignRule")
    if not pub:
        return None
    return foreign_rules.rule_for(pub["league"], pub["season"], (league or {}).get("club"))


def _clamp(value: float, low: int, high: int) -> int:
    return int(max(low, min(high, round(value))))


def club_prestige(best11: int | None, league: dict[str, Any], league_rank: dict | None = None) -> dict[str, Any]:
    base = _clamp(((best11 or 65) - 68) / 2 + 1, 1, 10)
    stars = league.get("stars", 2)
    cap = {5: 10, 4: 8, 3: 7, 2: 6, 1: 4}.get(stars, 6)
    floor = {5: 3, 4: 2}.get(stars, 1)
    value = max(floor, min(cap, base))
    if league_rank and league_rank.get("total", 0) >= 6:
        # Ajuste por posición real dentro de su liga (el líder de una liga menor sigue siendo un grande local).
        pct = league_rank["rank"] / league_rank["total"]
        if pct <= 0.1:
            value = min(cap, value + 1)
        elif pct >= 0.7:
            value = max(1, value - 1)
    return {
        "value": value,
        "label": _PRESTIGE_LABELS[value],
        "best11": best11,
        "leagueStars": stars,
        "leagueRank": (league_rank or {}).get("rank"),
        "leagueSize": (league_rank or {}).get("total"),
    }


def player_level(overall: int, reputation: int) -> int:
    return _clamp((overall - 60) / 2.6 + max(0, reputation - 1) * 0.8, 1, 10)


def season_start_year(edition: int) -> int:
    # FIFA 17 -> temporada 2016/17 (+ temporadas avanzadas en la partida editada)
    from . import overlay

    return 2000 + edition - 1 + overlay.season_offset(edition)


def _int(value, default: int = 0) -> int:
    try:
        if value in ("", None):
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def contract_status(player: dict, edition: int) -> dict[str, Any] | None:
    end = _int(player.get("contract"))
    if not end:
        return None
    years_left = end - season_start_year(edition)
    if years_left <= 1:
        return {"yearsLeft": max(years_left, 0), "label": "Último año", "tone": "warn"}
    if years_left == 2:
        return {"yearsLeft": 2, "label": "2 años", "tone": "muted"}
    return {"yearsLeft": years_left, "label": f"{years_left} años", "tone": "ok"}


# --------------------------------------------------------------------------------------
# Viabilidad de fichajes
# --------------------------------------------------------------------------------------

def assess_signing(
    player: dict,
    *,
    edition: int,
    prestige: dict[str, Any],
    best11: int | None,
    top_wage: int,
    budget: int,
    league: dict[str, Any] | None = None,
    source_best11: int | None = None,
    squad_nationalities: dict[str, int] | None = None,
) -> dict[str, Any]:
    ovr = _int(player.get("overall"))
    rep = _int(player.get("reputation"), 1) or 1
    age = _int(player.get("age"), 25)
    value = _int(player.get("value"))
    wage = _int(player.get("wage"))
    level = player_level(ovr, rep)

    gap = level - prestige["value"]
    reasons: list[str] = []
    notes: list[str] = []

    if player.get("reason") == "ex-player":
        gap -= 1
        notes.append("Conoce el club: más fácil convencerle")
    if player.get("isFreeAgent"):
        gap -= 1
        notes.append("Agente libre: sin traspaso")
    if age >= 31:
        gap -= 1
        notes.append("Veterano: acepta proyectos menores")

    # Afinidad: si en el vestuario hay más de un compatriota, se adapta antes y es más fácil convencerle.
    nationality = str(player.get("nationality") or "").strip()
    compatriots = int((squad_nationalities or {}).get(nationality, 0)) if nationality else 0
    if compatriots >= 2:
        gap -= 1
        notes.insert(0, f"{compatriots} compatriotas en el vestuario: se adapta antes")

    contract = contract_status(player, edition)
    fee = value
    if contract and contract["yearsLeft"] <= 1 and not player.get("isFreeAgent"):
        fee = int(value * 0.6)
        notes.append("Último año de contrato: rebaja o precontrato en enero")

    release = _int(player.get("releaseClause"))
    if release:
        notes.append(f"Cláusula: {release:,} €".replace(",", "."))

    # Un club mucho más grande no vende a sus jóvenes promesas a un club pequeño: como mucho las cede.
    pot = _int(player.get("potential"), ovr)
    if source_best11 and best11 and source_best11 - best11 >= 7 and age <= 21 and pot - ovr >= 8:
        gap = max(gap, 1)
        reasons.append("Su club no vende a esta promesa: como mucho, cesión")

    if budget and fee > budget:
        reasons.append("Fuera de presupuesto")
        gap = max(gap, 2)
    elif budget and fee > budget * 0.6:
        notes.append("Se come más del 60% del presupuesto")

    # Los sueldos del juego son poco fiables: no cambian el veredicto, solo dejan un aviso.
    wage_cap = int(top_wage * 1.2) if top_wage else 0
    if wage_cap and wage > wage_cap:
        notes.append(f"Su sueldo ({wage:,} €/sem) pasa del 120% de tu mejor pagado: revisa la jerarquía salarial".replace(",", "."))

    role = None
    if best11:
        if ovr >= best11 + 4:
            role = "Crucial"
            notes.append("Llegaría como estrella: exigirá rol Crucial")
        elif ovr >= best11 - 1:
            role = "Importante"
        elif ovr >= best11 - 5:
            role = "Rotación"
        else:
            role = "Suplente"
            if age >= 23:
                notes.append("Solo aporta fondo de armario")

    if gap <= 0:
        verdict, tone = "Viable", "ok"
    elif gap <= 2:
        verdict, tone = "Difícil", "warn"
        if not reasons:
            reasons.append("Le cuesta ver el proyecto: tendrás que pagar más o prometer minutos")
    else:
        verdict, tone = "Improbable", "bad"
        if not reasons:
            reasons.append("Jugador de un nivel muy superior al prestigio del club")

    frule = _foreign_rule(league)
    non_eu = foreign_rules.is_foreign(player, frule)
    extra = non_eu and foreign_rules.is_extra(player, frule)
    if non_eu:
        kind = "Extracomunitario" if frule["basis"] == "eu" else "Extranjero"
        if frule["scope"] == "fichajes":
            notes.append(f"{kind}: si llega del extranjero ocupa una de las {frule['limit']} plazas de la temporada")
        elif frule["scope"] == "plantilla":
            notes.append(f"{kind}: ocupa plaza (máx. {frule['limit']}{' + ' + str(frule['extraSlots']) + ' ' + frule['extraLabel'] if frule.get('extraSlots') else ''})"
                         + (" o la plaza " + frule["extraLabel"] if extra else ""))
        else:
            notes.append(f"{kind}: máx. {frule['limit']} {frule['scopeText']}")

    return {
        "verdict": verdict,
        "tone": tone,
        "estimatedFee": fee,
        "expectedRole": role,
        "playerLevel": level,
        "nonEu": non_eu,
        "nonEuExtra": extra,
        "compatriots": compatriots,
        "reasons": reasons,
        "notes": notes,
    }


# --------------------------------------------------------------------------------------
# Roles de plantilla (como las promesas de FIFA)
# --------------------------------------------------------------------------------------

_SLOTS = {"GK": 1, "DEF": 4, "MID": 3, "FWD": 3}


def _group(positions: str) -> str:
    token = str(positions or "").split(",")[0].strip().upper()
    if token == "GK":
        return "GK"
    if token in {"CB", "LB", "RB", "LWB", "RWB"}:
        return "DEF"
    if token in {"CDM", "CM", "CAM", "LM", "RM"}:
        return "MID"
    return "FWD"


def squad_roles(players: list[dict], edition: int, best11: int | None) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for player in players:
        groups.setdefault(_group(player.get("positions", "")), []).append(player)

    top_two = {p.get("id") for p in sorted(players, key=lambda p: -_int(p.get("overall")))[:2]}
    result: list[dict] = []
    for group, members in groups.items():
        members = sorted(members, key=lambda p: -_int(p.get("overall")))
        slots = _SLOTS.get(group, 2)
        for index, player in enumerate(members):
            ovr = _int(player.get("overall"))
            pot = _int(player.get("potential"))
            age = _int(player.get("age"), 25)
            if index < slots:
                is_star = player.get("id") in top_two or (bool(best11) and ovr >= best11 + 4)
                role = "Crucial" if is_star else "Importante"
            elif index < slots * 2:
                role = "Rotación"
            elif age <= 21 and pot - ovr >= 8:
                role = "Promesa"
            elif best11 and ovr < best11 - 10 and age >= 24:
                role = "Transferible"
            else:
                role = "Suplente"
            if role in {"Rotación", "Suplente"} and age <= 21 and pot - ovr >= 8:
                role = "Promesa"
            # Rol fijado a mano en el Editor (lo que dice su contrato en el juego).
            manual = player.get("squadRole")
            if manual in {"Crucial", "Importante", "Rotación", "Promesa", "Suplente"}:
                role = manual

            flags: list[str] = []
            contract = contract_status(player, edition)
            if contract and contract["yearsLeft"] <= 1:
                flags.append("Renovar o vender: último año")
            if age >= 32 and role in {"Crucial", "Importante"}:
                flags.append("Planifica su relevo")
            if role == "Promesa" and pot >= 80:
                flags.append("Proyecto de crack: cesión o minutos")

            result.append({
                "id": player.get("id"),
                "name": player.get("name"),
                "positions": player.get("positions"),
                "group": group,
                "age": age,
                "overall": ovr,
                "potential": pot,
                "wage": _int(player.get("wage")),
                "contract": player.get("contract"),
                "role": role,
                "squadRole": manual if manual in {"Crucial", "Importante", "Rotación", "Promesa", "Suplente"} else "",
                "flags": flags,
            })

    order = {"Crucial": 0, "Importante": 1, "Rotación": 2, "Promesa": 3, "Suplente": 4, "Transferible": 5}
    result.sort(key=lambda r: (order.get(r["role"], 9), -r["overall"]))
    return result


# --------------------------------------------------------------------------------------
# Objetivos de la junta por categorías (como en FIFA)
# --------------------------------------------------------------------------------------

_IMPORTANCE = ["Bajo", "Medio", "Alto", "Muy alto", "Crítico"]


# Objetivo de finanzas de la junta: masa salarial máxima = la del inicio de temporada × este factor.
WAGE_BILL_BOARD_FACTOR = 1.10


def board_objectives(
    club: str,
    tier: str,
    prestige: dict[str, Any],
    profile: dict,
    league: dict[str, Any],
    budget: dict,
    wage_bill_ref: int | None = None,

) -> list[dict]:
    """wage_bill_ref: masa salarial semanal al empezar la temporada (si se conoce). El tope de
    masa salarial de la junta se calcula sobre ella; si no, sobre la plantilla actual."""
    p = prestige["value"]
    stars = league.get("stars", 2)
    league_name = league.get("official") or league.get("short") or "la liga"

    rank = prestige.get("leagueRank")
    size = prestige.get("leagueSize") or 0
    if rank and size >= 6:
        pct = rank / size
        if rank <= 2:
            domestic = f"Ganar {league_name}"
        elif pct <= 0.2:
            domestic = f"Terminar entre los 4 primeros de {league_name}"
        elif pct <= 0.35:
            domestic = f"Clasificarse para Europa en {league_name}"
        elif pct <= 0.6:
            domestic = f"Terminar en la mitad alta de {league_name}"
        elif pct <= 0.8:
            domestic = f"Lograr la permanencia con margen en {league_name}"
        else:
            domestic = f"Evitar el descenso en {league_name}"
    elif p >= 9:
        domestic = f"Ganar {league_name}"
    elif p >= 7:
        domestic = f"Terminar entre los 3 primeros de {league_name}"
    elif p >= 5:
        domestic = f"Clasificarse para Europa en {league_name}"
    elif p >= 3:
        domestic = f"Terminar en la mitad alta de {league_name}"
    else:
        domestic = f"Evitar el descenso en {league_name}"

    objectives = [
        {
            "category": "Éxito nacional",
            "text": domestic,
            "importance": _IMPORTANCE[min(4, 2 + (p >= 7) + (p >= 9))] if not domestic.startswith("Evitar") else "Crítico",
        },
    ]

    if stars >= 4 and p >= 7:
        continental = "Alcanzar las semifinales de la Champions" if p >= 9 else "Pasar la fase de grupos en Europa"
        objectives.append({"category": "Competición continental", "text": continental, "importance": _IMPORTANCE[3 if p >= 9 else 2]})
    elif stars >= 3 and p >= 5:
        objectives.append({"category": "Competición continental", "text": "Competir con dignidad en la Europa League", "importance": "Medio"})
    else:
        objectives.append({"category": "Copa", "text": "Hacer una buena ronda en la copa nacional", "importance": "Medio" if p >= 4 else "Bajo"})

    wage_bill = int(wage_bill_ref or profile.get("totalWageBill") or 0)
    current_bill = int(profile.get("totalWageBill") or 0)
    wage_limit = int(wage_bill * WAGE_BILL_BOARD_FACTOR)
    objectives.append({
        "category": "Finanzas",
        "text": f"Mantener la masa salarial semanal por debajo de {wage_limit:,} €".replace(",", "."),
        "importance": "Alto" if p <= 5 else "Medio",
        "wageLimit": wage_limit,
        "measures": [{"label": "Masa salarial (€/sem)", "current": current_bill, "limit": wage_limit, "kind": "max", "unit": "money"}],
        "progress": {
            "state": "done" if current_bill <= wage_limit else "pending",
            "text": f"Masa salarial actual {current_bill:,} €/sem".replace(",", "."),
        } if wage_bill_ref else None,
    })
    if objectives[-1]["progress"] is None:
        objectives[-1].pop("progress")

    young = profile.get("youngUnder23Count") or 0
    prospects = profile.get("prospectCount") or 0
    if prospects >= 3 or young >= 6:
        youth = "Dar minutos a 2 jugadores sub-21 de la plantilla"
        youth_imp = "Alto"
    else:
        youth = "Fichar o subir a un juvenil con potencial 80+"
        youth_imp = "Medio" if p >= 6 else "Bajo"
    objectives.append({"category": "Desarrollo de cantera", "text": youth, "importance": youth_imp})

    if p >= 8:
        brand = "Fichar a un jugador de reputación internacional (3★ o más)"
    elif stars <= 2:
        brand = "Fichar a un jugador de una liga top para atraer público"
    else:
        brand = "Firmar a un jugador del país de la liga para conectar con la afición"
    objectives.append({"category": "Exposición de marca", "text": brand, "importance": "Medio" if p >= 6 else "Bajo"})

    for index, item in enumerate(objectives, start=1):
        item["id"] = f"board-{index}"
        item["gold"] = item["importance"] in {"Crítico", "Muy alto"}
    return objectives


# --------------------------------------------------------------------------------------
# Reglas de mercado y retos opcionales
# --------------------------------------------------------------------------------------

def market_rules(prestige: dict[str, Any], league: dict[str, Any], budget: dict, top_wage: int) -> dict[str, Any]:
    p = prestige["value"]
    summer = 2 if p <= 2 else 3 if p <= 5 else 4 if p <= 8 else 5
    winter = 1 if p <= 5 else 2
    transfer = int(budget.get("maxTransfer") or 0)
    if budget.get("customWage") and budget.get("maxWage"):
        wage_cap = int(budget["maxWage"])
    else:
        wage_cap = int(top_wage * 1.2) if top_wage else int(budget.get("maxWage") or 0)
    return {
        "maxArrivalsSummer": summer,
        "maxArrivalsWinter": winter,
        "maxSingleFee": int(transfer * 0.6),
        "wageCap": wage_cap,
        "wageCapCustom": bool(budget.get("customWage")),
        "nonEuSlots": league.get("nonEuSlots"),
        "foreignRule": league.get("foreignRule"),
    }


def challenge_rules(rules: dict[str, Any], prestige: dict[str, Any]) -> list[dict]:
    money = lambda v: f"{int(v):,} €".replace(",", ".")  # noqa: E731
    items = [
        {
            "id": "ventanas",
            "title": "Ventanas realistas",
            "text": f"Máximo {rules['maxArrivalsSummer']} fichajes en verano y {rules['maxArrivalsWinter']} en invierno.",
        },
        {
            "id": "jerarquia",
            "title": "Jerarquía salarial",
            "text": f"Nadie nuevo cobra más de {money(rules['wageCap'])}/semana"
            + (" (tu tope salarial fijado)." if rules.get("wageCapCustom") else " (120% de tu mejor pagado)."),
        },
        {
            "id": "fichaje-estrella",
            "title": "Un solo fichaje estrella",
            "text": f"Ningún traspaso supera {money(rules['maxSingleFee'])} (60% del presupuesto).",
        },
        {
            "id": "viabilidad",
            "title": "Respeta el prestigio",
            "text": "Solo puedes fichar jugadores marcados como Viables o Difíciles; los Improbables no aceptarían.",
        },
        {
            "id": "vender-comprar",
            "title": "Vender para comprar",
            "text": "Si te quedas sin presupuesto, hay que vender antes de volver a fichar. Nada de editar fondos.",
        },
        {
            "id": "promesas",
            "title": "Promesas cumplidas",
            "text": "Si prometes rol Crucial o Importante, ese jugador es titular. Si no se cumple, lo dejas salir.",
        },
        {
            "id": "cantera",
            "title": "Identidad de cantera",
            "text": "Al menos un jugador con rol Promesa debe tener minutos cada temporada.",
        },
        {
            "id": "rival",
            "title": "No se ficha al rival",
            "text": "Prohibido fichar del rival directo salvo pagando la cláusula o el valor completo.",
        },
    ]
    frule = rules.get("foreignRule")
    if frule:
        items.insert(3, {
            "id": "extracomunitarios",
            "title": "Cupo de " + frule["label"],
            "text": foreign_rules.describe(frule),
        })
    if prestige["value"] <= 3:
        items.append({
            "id": "cedidos",
            "title": "Club modesto",
            "text": "Máximo 2 cedidos de clubes grandes por temporada y solo jugadores sub-23.",
        })
    return items
