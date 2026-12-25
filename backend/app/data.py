from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

import numpy as np
import pandas as pd

from .config import club_column, editions, player_columns, players_csv_path, DATA_DIR
from . import realism
from . import overlay
from . import rules_engine
from . import stories
from . import dataset_extra
from . import wage_fixes
from . import market_evolution
from . import ages
from .club_relations import build_club_catalog, partition_club_relations, infer_club_country


def _validate_players_frame(frame: pd.DataFrame, edition: int) -> pd.DataFrame:
    required = {club_column(), *player_columns().values()}
    # Columnas opcionales (reputación, cláusula): si faltan se rellenan vacías.
    for optional in ("international_reputation", "release_clause_eur"):
        if optional not in frame.columns:
            frame[optional] = pd.NA
        required.discard(optional)
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"FIFA {edition} dataset is missing columns: {', '.join(missing)}")

    if "sofifa_id" in frame.columns:
        frame["sofifa_id"] = frame["sofifa_id"].astype("Int64").astype(str)

    for numeric_col in ("overall", "potential", "value_eur", "wage_eur", "age", "international_reputation", "release_clause_eur"):
        if numeric_col in frame.columns:
            frame[numeric_col] = pd.to_numeric(frame[numeric_col], errors="coerce")

    # La edad sale de la fecha de nacimiento: la de la base es a ~1 de julio y la partida empieza
    # en el mercado de verano (1 de agosto). Sin fecha se deja la edad de la base.
    if "dob" in frame.columns and "age" in frame.columns:
        derived = ages.ages_on(frame["dob"], ages.reference_date(edition, 0, "summer"))
        merged = np.where(np.isnan(derived), frame["age"].to_numpy(dtype=float), derived)
        frame["age"] = merged.astype(int) if not np.isnan(merged).any() else merged

    return frame


@lru_cache(maxsize=16)
def load_players_frame(edition: int) -> pd.DataFrame:
    path = players_csv_path(edition)
    if path.is_file():
        frame = pd.read_csv(path, low_memory=False)
        # Liga, nivel de liga y valores reales que faltan en la base raíz (FIFA 15 sin valores).
        frame = dataset_extra.enrich_base(frame, edition)
        # Clubes a los que las dos fuentes ponen sueldos absurdos (Shakhtar, Olympiacos...).
        frame = wage_fixes.fix_club_wages(frame, edition)
    elif dataset_extra.has_other(edition):
        # Ediciones que solo tiene el dataset secundario (FIFA 21 y 22), ya normalizadas.
        frame = dataset_extra.from_other(edition)
    else:
        raise FileNotFoundError(f"Dataset not found for FIFA {edition}: {path.name}")
    return _validate_players_frame(frame, edition)


@lru_cache(maxsize=16)
def load_club_to_league_map(edition: int) -> dict[str, str]:
    """club (minúsculas, nombre de la base raíz) -> liga.

    La liga solo existe en el dataset secundario, así que se cruza por sofifa_id: cada club de
    la base raíz recibe la liga mayoritaria de sus jugadores. Así no dependemos de que los
    nombres de club coincidan entre datasets ("Real Madrid" vs "Real Madrid CF").
    """
    path = DATA_DIR / "other_dataset_15_22" / f"players_{edition}.csv"
    if not path.is_file():
        return {}
    try:
        other = pd.read_csv(path, usecols=["sofifa_id", "club_name", "league_name"], low_memory=False)
        other = other.dropna(subset=["league_name"])
        id_to_league = dict(zip(other["sofifa_id"].astype("Int64").astype(str), other["league_name"].astype(str).str.strip()))

        mapping: dict[str, str] = {}
        frame = load_players_frame(edition)
        club_col = club_column()
        id_col = player_columns()["id"]
        for club, group in frame.groupby(frame[club_col].astype(str).str.strip()):
            leagues = [id_to_league.get(str(pid)) for pid in group[id_col]]
            leagues = [league for league in leagues if league]
            if leagues:
                mapping[str(club).lower()] = max(set(leagues), key=leagues.count)

        # Respaldo por nombre para clubes sin coincidencias de id.
        aliases = dataset_extra.club_name_aliases()
        for row in other.dropna(subset=["club_name"]).itertuples(index=False):
            club_name = str(row.club_name).strip()
            mapping.setdefault(aliases.get(club_name, club_name).lower(), str(row.league_name).strip())
        return mapping
    except Exception:
        return {}


@lru_cache(maxsize=8)
def _evolved_frame(edition: int, steps: int) -> pd.DataFrame:
    return market_evolution.evolve(load_players_frame(edition), steps, 2000 + int(edition) - 1)


def market_frame(edition: int, steps: int | None = None) -> pd.DataFrame:
    """Jugadores de la edición tal como están en el momento de tu partida.

    Sin partida activa (o con el mercado que evoluciona desactivado) es la base tal cual. Si la
    partida ha avanzado (invierno, temporadas siguientes), los demás clubes también envejecen,
    progresan y cambian de valor (market_evolution). Mismo índice y filas que la base.
    """
    steps = overlay.market_steps(edition) if steps is None else int(steps)
    if steps <= 0:
        return load_players_frame(edition)
    return _evolved_frame(int(edition), steps)


def clear_frame_cache() -> None:
    _evolved_frame.cache_clear()
    _national_team_clubs_cached.cache_clear()
    _search_index.cache_clear()
    _folded_nationalities.cache_clear()
    _best11_by_club_raw.cache_clear()
    load_players_frame.cache_clear()
    ages.clear_cache()
    list_all_clubs.cache_clear()
    load_club_to_league_map.cache_clear()
    dataset_extra.clear_cache()


def _estimate_value(overall: int, age: int, potential: int) -> int:
    if overall < 50:
        val = 30000 + (overall - 40) * 2000
    elif overall < 60:
        val = 50000 + (overall - 50) * 15000
    elif overall < 70:
        val = 200000 + (overall - 60) * 80000
    elif overall < 80:
        val = 1000000 + (overall - 70) * 500000
    elif overall < 90:
        val = 6000000 + (overall - 80) * 4000000
    else:
        val = 46000000 + (overall - 90) * 12000000

    if age < 20:
        age_mult = 1.2
    elif age < 24:
        age_mult = 1.3
    elif age < 28:
        age_mult = 1.1
    elif age < 32:
        age_mult = 0.8
    elif age < 35:
        age_mult = 0.5
    else:
        age_mult = 0.2
    
    pot_diff = max(0, potential - overall)
    pot_mult = 1.0 + (pot_diff * 0.08)

    return int(val * age_mult * pot_mult)


def _estimate_wage(overall: int, value: int) -> int:
    if overall < 50:
        base_wage = 500 + (overall - 40) * 50
    elif overall < 60:
        base_wage = 1000 + (overall - 50) * 200
    elif overall < 70:
        base_wage = 3000 + (overall - 60) * 700
    elif overall < 80:
        base_wage = 10000 + (overall - 70) * 3000
    elif overall < 90:
        base_wage = 40000 + (overall - 80) * 15000
    else:
        base_wage = 190000 + (overall - 90) * 45000

    val_bonus = int(value * 0.001)
    return int(base_wage + val_bonus)


def _player_records(frame: pd.DataFrame) -> list[dict]:
    columns_map = player_columns()
    subset = frame[list(columns_map.values())].copy()
    subset.columns = list(columns_map.keys())

    records: list[dict] = []
    for row in subset.itertuples(index=False):
        record = row._asdict()
        record["id"] = "" if pd.isna(record["id"]) else str(record["id"])
        for key in ("reputation", "releaseClause"):
            value = record.get(key)
            record[key] = 0 if value is None or pd.isna(value) else int(value)
        if not record.get("reputation"):
            record["reputation"] = 1

        for key in ("overall", "potential", "value", "wage", "age"):
            value = record.get(key)
            if pd.isna(value):
                record[key] = 0
            elif key in ("overall", "potential", "age"):
                record[key] = int(value)
            else:
                record[key] = int(value)

        ovr = record.get("overall") or 50
        pot = record.get("potential") or ovr
        age = record.get("age") or 24

        if not record.get("value") or int(record["value"]) <= 0:
            record["value"] = _estimate_value(ovr, age, pot)

        if not record.get("wage") or int(record["wage"]) <= 0:
            record["wage"] = _estimate_wage(ovr, int(record["value"]))

        contract_value = record.get("contract")
        if pd.isna(contract_value) or contract_value == "":
            record["contract"] = ""
        elif isinstance(contract_value, (int, float)) and float(contract_value).is_integer():
            record["contract"] = str(int(contract_value))
        else:
            record["contract"] = str(contract_value).strip()

        for key in ("name", "fullName", "club", "positions", "nationality"):
            value = record.get(key)
            record[key] = "" if pd.isna(value) else str(value).strip()
        records.append(record)

    return records


def edition_dataset_stats(edition: int) -> dict[str, int]:
    frame = load_players_frame(edition)
    club_col = club_column()
    clubs = frame[club_col].dropna().astype(str).str.strip()
    clubs = clubs[clubs != ""]
    return {"rows": len(frame), "clubs": int(clubs.nunique())}


def list_clubs_for_edition(edition: int) -> list[str]:
    frame = load_players_frame(edition)
    club_col = club_column()
    clubs = frame[club_col].dropna().astype(str).str.strip()
    clubs = clubs[clubs != ""]
    return sorted(clubs.unique().tolist(), key=str.casefold)


@lru_cache(maxsize=1)
def list_all_clubs() -> list[str]:
    merged: set[str] = set()
    for edition in editions():
        try:
            merged.update(list_clubs_for_edition(edition))
        except FileNotFoundError:
            continue
    return sorted(merged, key=str.casefold)


def base_players_for_club(edition: int, club_name: str) -> list[dict]:
    """Plantilla tal cual viene en la base raíz (sin ediciones de la partida)."""
    frame = load_players_frame(edition)
    club_col = club_column()
    filtered = frame[frame[club_col].astype(str).str.strip() == club_name.strip()]
    filtered = filtered.sort_values("overall", ascending=False)
    return _player_records(filtered)


def players_for_club(edition: int, club_name: str) -> list[dict]:
    """Plantilla del club. Si la petición es de una partida con plantilla editada, se usa esa."""
    edited = overlay.overlay_for(edition, club_name)
    if edited is not None:
        players = [dict(p) for p in edited.get("players") or []]
        players.sort(key=lambda p: (-int(p.get("overall") or 0), p.get("name") or ""))
        return players
    players = base_players_for_club(edition, club_name)
    taken = overlay.taken_ids(edition)
    if taken:
        players = [p for p in players if p.get("id") not in taken]
    return players


def list_all_players_in_edition(edition: int) -> list[dict]:
    frame = load_players_frame(edition)
    return _player_records(frame)


COUNTRY_ALIASES = {
    "cotedivoire": "ivorycoast",
    "ctedivoire": "ivorycoast",
    "ivorycoast": "ivorycoast",
}


def _country_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", ascii_text.casefold())


def _canonical_country_key(value: str) -> str:
    key = _country_key(value)
    return COUNTRY_ALIASES.get(key, key)


@lru_cache(maxsize=16)
def _national_team_clubs_cached(edition: int) -> frozenset[str]:
    """Clubes que en realidad son selecciones. Solo depende de la base raíz, así que se calcula
    una vez por edición (antes se recalculaba en cada búsqueda y en cada carga del Mercado)."""
    return frozenset(_compute_national_team_clubs(load_players_frame(edition)))


def _national_team_clubs(edition: int) -> set[str]:
    return set(_national_team_clubs_cached(edition))


def _compute_national_team_clubs(frame: pd.DataFrame) -> set[str]:
    club_col = club_column()
    nat_col = player_columns()["nationality"]
    national_team_clubs: set[str] = set()

    for club, group in frame.groupby(frame[club_col].astype(str).str.strip(), sort=False):
        club_name = str(club).strip()
        if not club_name:
            continue

        nationalities = group[nat_col].astype(str).str.strip()
        nationalities = nationalities[nationalities != ""]
        if nationalities.empty:
            continue

        top_nationality = str(nationalities.mode().iloc[0]).strip()
        share = (nationalities == top_nationality).sum() / len(nationalities)
        club_key = _canonical_country_key(club_name)
        nationality_key = _canonical_country_key(top_nationality)
        if share >= 0.85 and club_key == nationality_key:
            national_team_clubs.add(club_name)

    return national_team_clubs


# Letras que NFKD no descompone en «letra + acento».
_FOLD_EXTRA = str.maketrans({
    "ø": "o", "Ø": "o", "ł": "l", "Ł": "l", "đ": "d", "Đ": "d", "ð": "d", "Ð": "d",
    "ß": "ss", "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe", "ı": "i", "þ": "th", "Þ": "th",
})


def fold_text(value) -> str:
    """Texto para buscar sin mayúsculas ni acentos: «Barça» -> «barca», «Radošević» -> «radosevic»."""
    text = str(value or "").translate(_FOLD_EXTRA)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.casefold().strip()


@lru_cache(maxsize=16)
def _search_index(edition: int) -> pd.Series:
    """Nombre, nombre completo, club y nacionalidad ya «plegados», calculado una vez por edición."""
    frame = load_players_frame(edition)
    columns_map = player_columns()
    # El buscador promete «nombre, club o nacionalidad»: la nacionalidad también se busca.
    search_cols = [columns_map["name"], columns_map["fullName"], columns_map["club"], columns_map["nationality"]]
    joined = frame[search_cols].fillna("").astype(str).agg("\x1f".join, axis=1)
    return joined.map(fold_text)


@lru_cache(maxsize=16)
def _folded_nationalities(edition: int) -> pd.Series:
    frame = load_players_frame(edition)
    return frame[player_columns()["nationality"]].fillna("").astype(str).map(fold_text)


def list_nationalities(edition: int, club_name: str | None = None) -> list[dict]:
    """Nacionalidades de la edición. Primero las que ya tienen representación en tu plantilla
    (de más a menos jugadores) y después el resto por orden alfabético."""
    frame = load_players_frame(edition)
    nats = frame[player_columns()["nationality"]].dropna().astype(str).str.strip()
    total = nats[nats != ""].value_counts()
    squad = _nationality_counts(players_for_club(edition, club_name)) if club_name and club_name.strip() else {}
    mine = sorted(squad.items(), key=lambda kv: (-kv[1], fold_text(kv[0])))
    rest = sorted((n for n in total.index if n not in squad), key=fold_text)
    return [
        *({"name": n, "inSquad": c, "players": int(total.get(n, 0))} for n, c in mine),
        *({"name": n, "inSquad": 0, "players": int(total[n])} for n in rest),
    ]


@lru_cache(maxsize=256)
def _league_short(league: str) -> str:
    return realism.league_info(league)["short"]


def annotate_leagues(edition: int, records: list[dict]) -> list[dict]:
    """Añade `leagueShort` (liga del club del jugador, en español) a cada registro del Mercado."""
    league_map = load_club_to_league_map(edition)
    for record in records:
        if record.get("isFreeAgent") or record.get("club") in ("Libre", "Free agent"):
            record["leagueShort"] = None
            continue
        league = league_map.get(str(record.get("club") or "").strip().lower())
        record["leagueShort"] = _league_short(league) if league else None
    return records


def search_players(
    edition: int,
    query: str,
    limit: int = 50,
    nationality: str | None = None,
    position=None,
    position_mode: str = "or",
) -> list[dict]:
    """Busca por nombre, club o nacionalidad (sin mayúsculas ni acentos). Con `nationality` o
    `position`, filtra también por ellas; entonces el texto es opcional."""
    normalized = fold_text(query)
    nat = fold_text(nationality)
    wanted_positions = parse_positions(position)
    position_mode = "and" if str(position_mode).lower() == "and" else "or"
    if len(normalized) < 2 and not nat and not wanted_positions:
        return []

    frame = market_frame(edition)
    mask = pd.Series(True, index=frame.index)
    if len(normalized) >= 2:
        mask &= _search_index(edition).str.contains(normalized, regex=False)
    if nat:
        mask &= _folded_nationalities(edition) == nat
    if wanted_positions:
        positions_col = player_columns()["positions"]
        mask &= frame[positions_col].map(lambda raw: positions_match(raw, wanted_positions, position_mode))

    filtered = frame[mask].copy()

    club_col = club_column()
    clubs_to_exclude = _national_team_clubs(edition)

    if clubs_to_exclude:
        filtered_clubs = filtered[club_col].astype(str).str.strip()
        filtered = filtered[~filtered_clubs.isin(clubs_to_exclude)]

    filtered = filtered.sort_values("overall", ascending=False).head(limit)
    records = _player_records(filtered)
    ctx = overlay.active()
    if ctx and ctx[0] == int(edition):
        taken = overlay.taken_ids(edition)
        released = overlay.released_ids(edition)
        for record in records:
            if record.get("id") in taken:
                record["club"] = ctx[1]
                record["inMySquad"] = True
            elif record.get("id") in released and record.get("club", "").casefold() == ctx[1].casefold():
                record["club"] = "Libre"
                record["isFreeAgent"] = True
    return annotate_leagues(edition, records)


def summarize_squad(players: list[dict]) -> dict:
    empty = {
        "count": 0,
        "avgOverall": None,
        "best11Overall": None,
        "subsOverall": None,
        "topPlayers": [],
        "dominantNationalities": [],
        "nationalityCount": 0,
        "nationalityCounts": {},
        "youngUnder23Count": 0,
        "seniorOver32Count": 0,
    }
    if not players:
        return empty

    overalls: list[int] = []
    for player in players:
        overall = player.get("overall")
        if str(overall).isdigit():
            overalls.append(int(overall))

    if not overalls:
        return {**empty, "count": len(players)}

    avg_overall = round(sum(overalls) / len(overalls))
    best11 = overalls[:11]
    subs = overalls[11:]

    counts: dict[str, int] = {}
    young_under_23 = 0
    senior_over_32 = 0
    for player in players:
        age = player.get("age")
        if isinstance(age, int):
            if age < 23:
                young_under_23 += 1
            if age > 32:
                senior_over_32 += 1
        nat = str(player.get("nationality") or "").strip()
        if not nat or nat.lower() == "nan":
            continue
        counts[nat] = counts.get(nat, 0) + 1

    distinct_count = len({nat.casefold() for nat in counts.keys()}) if counts else 0

    top_nats: list[str] = []
    if counts:
        from .narrative import nationalities_to_show

        top_nats = nationalities_to_show(counts)

    return {
        "count": len(players),
        "avgOverall": avg_overall,
        "best11Overall": round(sum(best11) / len(best11)),
        "subsOverall": round(sum(subs) / len(subs)) if subs else None,
        "topPlayers": players[:3],
        "dominantNationalities": top_nats,
        "nationalityCount": distinct_count,
        "nationalityCounts": counts,
        "youngUnder23Count": young_under_23,
        "seniorOver32Count": senior_over_32,
    }


def infer_league_for_club(edition: int, club_name: str, players: list[dict]) -> str | None:
    # Require at least one player to make inference meaningful.
    if not players:
        return None

    # 1. Try to look up from the other dataset mapping
    league_map = load_club_to_league_map(edition)
    cleaned_club = club_name.strip().lower()
    if cleaned_club in league_map:
        return league_map[cleaned_club]

    # 2. Fallback to country-based mapping
    try:
        frame = load_players_frame(edition)
    except FileNotFoundError:
        return None

    # Try to infer the club's country from the players in this edition.
    country = infer_club_country(frame, club_name)
    if not country:
        return None

    # Map common countries to their primary/top domestic league name used in our datasets.
    mapping = {
        "england": "English Premier League",
        "spain": "Spain Primera Division",
        "germany": "German 1. Bundesliga",
        "italy": "Italian Serie A",
        "france": "French Ligue 1",
        "netherlands": "Holland Eredivisie",
        "portugal": "Portuguese Liga ZON SAGRES",
        "scotland": "Scottish Premiership",
        "usa": "USA Major League Soccer",
        "united states": "USA Major League Soccer",
        "argentina": "Argentina Primera División",
        "mexico": "Mexican Liga MX",
        "brazil": "Campeonato Brasileiro Série A",
        "australia": "Australian Hyundai A-League",
        "china": "Chinese Super League",
        "japan": "Japanese J. League Division 1",
        "switzerland": "Swiss Super League",
    }

    key = str(country).strip().casefold()
    for k, v in mapping.items():
        if key == k or key.startswith(k) or k in key:
            return v
    return None


def squad_highlights(players: list[dict], top_players: list[dict]) -> tuple[list[dict], list[dict]]:
    """Dos promesas y dos veteranos de una plantilla, sin repetir a los jugadores clave."""
    # Prospects: age < 23, not in top 3 players, sorted by potential descending, then overall descending
    top_3_ids = {p["id"] for p in top_players if p.get("id")}

    prospects_pool = [
        p
        for p in players
        if p.get("id") not in top_3_ids
        and isinstance(p.get("age"), (int, float))
        and p["age"] < 23
    ]
    prospects_pool.sort(
        key=lambda x: (-int(x.get("potential") or 0), -int(x.get("overall") or 0))
    )
    prospects = prospects_pool[:2]

    # Seniors: age >= 30, not in top 3 players, sorted by overall descending
    seniors_pool = [
        p
        for p in players
        if p.get("id") not in top_3_ids
        and isinstance(p.get("age"), (int, float))
        and p["age"] >= 30
    ]
    seniors_pool.sort(key=lambda x: -int(x.get("overall") or 0))

    if not seniors_pool:
        # Fallback to oldest players not in top 3
        fallback_pool = [
            p
            for p in players
            if p.get("id") not in top_3_ids
            and isinstance(p.get("age"), (int, float))
        ]
        fallback_pool.sort(
            key=lambda x: (-int(x.get("age") or 0), -int(x.get("overall") or 0))
        )
        seniors = fallback_pool[:2]
    else:
        seniors = seniors_pool[:2]

    return prospects, seniors


def club_archive(club_name: str) -> list[dict]:
    """El club en cada edición con los datos originales del juego, nunca con los de la partida abierta."""
    timeline: list[dict] = []
    for edition in editions():
        try:
            players = base_players_for_club(edition, club_name)
        except FileNotFoundError:
            players = []
        league = infer_league_for_club(edition, club_name, players)
        summary = summarize_squad(players)
        prospects, seniors = squad_highlights(players, summary["topPlayers"])

        timeline.append(
            {
                "edition": edition,
                "summary": summary,
                "league": league,
                "prospects": prospects,
                "seniors": seniors,
            }
        )
    return timeline


def _club_sofifa_ids(edition: int, club_name: str) -> set[str]:
    frame = load_players_frame(edition)
    club_col = club_column()
    id_col = player_columns()["id"]
    filtered = frame[frame[club_col].astype(str).str.strip() == club_name.strip()]
    ids = filtered[id_col].dropna().astype(str).str.strip()
    return {player_id for player_id in ids if player_id and player_id.lower() != "nan"}


def _player_records_for_ids(edition: int, player_ids: set[str], steps: int | None = None) -> dict[str, dict]:
    """steps: medias temporadas de evolución del mercado (None = las de la partida activa)."""
    if not player_ids:
        return {}

    frame = market_frame(edition, steps)
    id_col = player_columns()["id"]
    ids = frame[id_col].astype(str).str.strip()
    filtered = frame[ids.isin(player_ids)]
    records = _player_records(filtered)
    winter = market_evolution.WINTER_DELTA_COLUMN
    if winter in filtered.columns:
        # Progresión de invierno ya aplicada a cada jugador (se resta al pasar de temporada).
        deltas = dict(zip(filtered[id_col].astype(str).str.strip(), filtered[winter]))
        for record in records:
            delta = int(deltas.get(record["id"]) or 0)
            if delta:
                record["winterDelta"] = delta
    return {record["id"]: record for record in records if record["id"]}


def parse_positions(raw) -> list[str]:
    """«CB,CM» o ['CB','CM'] -> ['CB','CM'] (en mayúsculas)."""
    if raw is None:
        return []
    items = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
    return [str(item).strip().upper() for item in items if str(item).strip()]


def _player_position_tokens(raw) -> set[str]:
    return {token.strip().upper() for token in str(raw or "").split(",") if token.strip()}


def positions_match(raw, wanted: list[str], mode: str = "or") -> bool:
    """AND: el jugador tiene todas las posiciones pedidas. OR: tiene al menos una."""
    if not wanted:
        return True
    have = _player_position_tokens(raw)
    want = set(wanted)
    return want <= have if mode == "and" else bool(want & have)


def _affinity_bonus(compatriots: int, squad_size: int = 0) -> float:
    """Plus de fichaje por compatriotas en el club (solo cuenta a partir de 2).

    La nacionalidad local (mayoría del vestuario) suma menos: si no, el mercado de un club
    español solo propondría españoles.
    """
    if compatriots < 2:
        return 0
    if squad_size and compatriots > squad_size * 0.4:
        return 2
    return 4 if compatriots >= 4 else 3


def signing_suggestions(
    edition: int,
    club_name: str,
    max_value: int | None = None,
    max_wage: int | None = None,
    limit: int = 40,
    position: str | None = None,
    min_age: int | None = None,
    max_age: int | None = None,
    nat_min: int = 0,
    nationality: str | None = None,
    position_mode: str = "or",
) -> dict:
    """nat_min: prioriza jugadores con al menos nat_min compatriotas en el club (0 = sin prioridad).
    nationality: solo jugadores de esa nacionalidad (sin mayúsculas ni acentos)."""
    normalized_club = club_name.strip()
    wanted_nat = fold_text(nationality) if nationality and nationality.strip() else ""
    wanted_positions = parse_positions(position)
    position_mode = "and" if str(position_mode).lower() == "and" else "or"
    current_frame = market_frame(edition)
    national_team_clubs = _national_team_clubs(edition)
    current_ids = _club_sofifa_ids(edition, normalized_club) | {
        p.get("id") for p in players_for_club(edition, normalized_club) if p.get("id")
    }

    def _mark_free_agent(player: dict) -> dict:
        if str(player.get("club") or "").strip() not in national_team_clubs:
            return player
        return {
            **player,
            "sourceClub": player.get("club", ""),
            "club": "Free agent",
            "isFreeAgent": True,
        }

    ex_meta: dict[str, int] = {}
    future_meta: dict[str, int] = {}

    for other_edition in editions():
        if other_edition == edition:
            continue

        try:
            historical_ids = _club_sofifa_ids(other_edition, normalized_club)
        except FileNotFoundError:
            continue

        for player_id in historical_ids:
            if player_id in current_ids:
                continue

            if other_edition < edition:
                ex_meta[player_id] = max(ex_meta.get(player_id, 0), other_edition)
            else:
                stored = future_meta.get(player_id)
                if stored is None or other_edition < stored:
                    future_meta[player_id] = other_edition

    candidate_ids = set(ex_meta) | set(future_meta)
    current_players = _player_records_for_ids(edition, candidate_ids)

    ex_players: dict[str, dict] = {}
    for player_id, last_edition in ex_meta.items():
        candidate = current_players.get(player_id)
        if not candidate or candidate["club"] == normalized_club:
            continue
        ex_players[player_id] = {
            **_mark_free_agent(candidate),
            "reason": "ex-player",
            "lastAtClubEdition": last_edition,
        }

    future_players: dict[str, dict] = {}
    future_ids_by_edition: dict[int, set[str]] = {}
    for player_id, join_edition in future_meta.items():
        future_ids_by_edition.setdefault(join_edition, set()).add(player_id)

    future_snapshots: dict[str, dict] = {}
    for join_edition, player_ids in future_ids_by_edition.items():
        future_snapshots.update(_player_records_for_ids(join_edition, player_ids))

    for player_id, join_edition in future_meta.items():
        future_snapshot = future_snapshots.get(player_id)
        if not future_snapshot or future_snapshot["club"] != normalized_club:
            continue
        current_snapshot = current_players.get(player_id)
        if not current_snapshot or current_snapshot["club"] == normalized_club:
            continue
        future_players[player_id] = {
            **_mark_free_agent(current_snapshot),
            "reason": "future-player",
            "joinsClubEdition": join_edition,
        }

    def _within_filters(player: dict) -> bool:
        # Empty fields pass through unless the filter is explicitly active.
        if wanted_nat and fold_text(player.get("nationality")) != wanted_nat:
            return False
        if max_value is not None and max_value > 0:
            value = player.get("value")
            if value in ("", None):
                return False
            if int(value) > max_value:
                return False

        if max_wage is not None and max_wage > 0:
            wage = player.get("wage")
            if wage in ("", None):
                return False
            if int(wage) > max_wage:
                return False

        age = int(player.get("age") or 0)
        if min_age and age and age < min_age:
            return False
        if max_age and age and age > max_age:
            return False

        if wanted_positions and not positions_match(player.get("positions"), wanted_positions, position_mode):
            return False

        return True

    own_nats = _nationality_counts(players_for_club(edition, normalized_club))

    def _prioritized(player: dict) -> bool:
        return bool(nat_min) and own_nats.get(str(player.get("nationality") or "").strip(), 0) >= nat_min

    def _sort_key(player: dict) -> tuple:
        value = player.get("overall")
        overall = int(value) if str(value).isdigit() else 0
        return (0 if _prioritized(player) else 1, -overall, player.get("name", ""))

    ex_list = sorted(
        [player for player in ex_players.values() if _within_filters(player)],
        key=_sort_key,
    )[:limit]
    future_list = sorted(
        [player for player in future_players.values() if _within_filters(player)],
        key=_sort_key,
    )[:limit]

    # Mercado general: jugadores de otros clubes con un nivel acorde al club (no simplemente los
    # mejores del juego), dentro de presupuesto y sueldo, y ordenados por encaje realista.
    try:
        baseline = club_baseline(edition, normalized_club)
    except Exception:
        baseline = None

    squad_nats: dict[str, int] = {}
    for member in (baseline or {}).get("players") or []:
        nat = str(member.get("nationality") or "").strip()
        if nat:
            squad_nats[nat] = squad_nats.get(nat, 0) + 1

    # Una sola vez por petición: antes se recalculaba (copiando ~650 clubes y mirando la
    # plantilla editada en disco) para cada uno de los miles de candidatos.
    best11_map = _best11_by_club(edition) if baseline else {}

    def _assess(player: dict) -> dict:
        if baseline:
            player["feasibility"] = realism.assess_signing(
                player,
                edition=edition,
                prestige=baseline["prestige"],
                best11=baseline["best11"],
                top_wage=baseline["topWage"],
                budget=max_value or baseline["budget"]["maxTransfer"],
                league=baseline["league"],
                source_best11=best11_map.get(str(player.get("sourceClub") or player.get("club") or "").strip()),
                squad_nationalities=squad_nats,
            )
        return player

    for bucket in (ex_list, future_list):
        for player in bucket:
            _assess(player)

    exclude_ids = set(ex_players.keys()) | set(future_players.keys())
    other_list: list[dict] = []
    try:
        frame = current_frame
        club_col = club_column()
        id_col = player_columns()["id"]
        overall_col = player_columns()["overall"]

        clubs = frame[club_col].astype(str).str.strip()
        ids = frame[id_col].astype(str).str.strip()
        mask = (~ids.isin(current_ids)) & (ids != "") & (ids.str.lower() != "nan")
        if national_team_clubs:
            mask = mask & ~clubs.isin(national_team_clubs)

        best11 = (baseline or {}).get("best11")
        if best11:
            # Franja realista: desde suplente útil hasta estrella para este club.
            mask = mask & frame[overall_col].between(best11 - 8, best11 + 6)
        if min_age:
            mask = mask & (frame["age"] >= int(min_age))
        if max_age:
            mask = mask & (frame["age"] <= int(max_age))
        if wanted_positions:
            positions_col = player_columns()["positions"]
            mask = mask & frame[positions_col].map(lambda raw: positions_match(raw, wanted_positions, position_mode))

        working = frame[mask]
        if exclude_ids:
            working = working[~working[id_col].astype(str).str.strip().isin(exclude_ids)]

        # Los filtros de precio se aplican después de estimar valores (FIFA 15/16 tienen huecos).
        candidates = [p for p in _player_records(working) if _within_filters(p)]
        verdict_bonus = {"Viable": 8, "Difícil": 0, "Improbable": -40}
        target = (best11 or 70) + 1
        scored = []
        for player in candidates:
            player["reason"] = "other-player"
            _assess(player)
            verdict = (player.get("feasibility") or {}).get("verdict")
            if verdict == "Improbable":
                continue
            ovr = int(player.get("overall") or 0)
            pot = int(player.get("potential") or ovr)
            age = int(player.get("age") or 25)
            score = (
                -abs(ovr - target) * 2
                + min(pot - ovr, 12) * 0.5
                + verdict_bonus.get(verdict, 0)
                + (3 if age <= 24 else 0)
                - (4 if age >= 32 else 0)
                + _affinity_bonus(squad_nats.get(str(player.get("nationality") or "").strip(), 0), sum(squad_nats.values()))
                + (25 if _prioritized(player) else 0)
            )
            scored.append((score, player))
        scored.sort(key=lambda item: (-item[0], -int(item[1].get("overall") or 0)))
        other_list = [player for _, player in scored[:limit]]
    except Exception:
        other_list = []

    for bucket in (ex_list, future_list, other_list):
        annotate_leagues(edition, bucket)
    return {
        "edition": edition,
        "club": normalized_club,
        "prestige": baseline["prestige"] if baseline else None,
        "maxValue": max_value,
        "natPriority": nat_min,
        "clubNationalities": own_nats,
        "exPlayers": ex_list,
        "futurePlayers": future_list,
        "otherPlayers": other_list,
        "counts": {
            "exPlayers": len(ex_list),
            "futurePlayers": len(future_list),
            "otherPlayers": len(other_list),
        },
    }


def _own_squad_summary(edition: int, club_name: str) -> dict:
    """Media del once y figura del propio club (para el mapa de rivales)."""
    try:
        players = players_for_club(edition, club_name)
    except Exception:
        return {}
    overalls = sorted((int(p.get("overall") or 0) for p in players), reverse=True)
    best11 = overalls[:11]
    top = players[0] if players else None
    return {
        "best11Overall": round(sum(best11) / len(best11)) if best11 else None,
        "topPlayer": (top or {}).get("name"),
    }


def fixture_hints(edition: int, club_name: str, limit: int = 24) -> dict:
    normalized_club = club_name.strip()
    frame = load_players_frame(edition)
    catalog = build_club_catalog(frame, normalized_club)
    relations = partition_club_relations(catalog, limit=limit)

    from .club_relations import infer_club_city, load_city_coords

    own_city = infer_club_city(normalized_club)
    own_coords = load_city_coords().get(own_city.casefold()) if own_city else None
    return {
        "edition": edition,
        "club": normalized_club,
        "own": {
            "club": normalized_club,
            "city": own_city,
            "lat": own_coords[0] if own_coords else None,
            "lon": own_coords[1] if own_coords else None,
            **_own_squad_summary(edition, normalized_club),
        },
        "hints": relations["hints"],
        "rivals": relations["rivals"],
        "nearestClubs": relations["nearestClubs"],
        "totalPeers": len(catalog),
    }


def club_narrative(edition: int, club_name: str, variant: int = 0) -> dict:
    from . import narrative as narrative_module

    normalized_club = club_name.strip()
    timeline: list[dict] = []
    current_players: list[dict] = []

    for other_edition in editions():
        try:
            players = players_for_club(other_edition, normalized_club)
        except FileNotFoundError:
            players = []

        if other_edition == edition:
            current_players = players

        timeline.append(
            {
                "edition": other_edition,
                "summary": summarize_squad(players),
                "league": infer_league_for_club(other_edition, normalized_club, players),
                "players": [
                    {"id": player["id"], "name": player["name"]}
                    for player in players
                    if player.get("id")
                ],
            }
        )

    suggestions = signing_suggestions(edition, normalized_club, limit=4)
    league = realism.league_info(infer_league_for_club(edition, normalized_club, current_players), edition=edition, club=normalized_club)
    profile = narrative_module.analyze_squad(current_players)
    prestige = realism.club_prestige(profile.get("best11Overall"), league, league_rank(edition, normalized_club))

    return narrative_module.build_club_narrative(
        normalized_club,
        edition,
        current_players,
        timeline,
        future_players=suggestions.get("futurePlayers") or [],
        ex_players=suggestions.get("exPlayers") or [],
        variant=variant,
        league=league,
        prestige=prestige,
    )


def random_club(edition: int) -> dict:
    import random

    clubs = list_clubs_for_edition(edition)
    if not clubs:
        raise ValueError(f"No clubs found for edition {edition}")
    club_name = random.choice(clubs)

    players = base_players_for_club(edition, club_name)
    summary = summarize_squad(players)

    prospects, seniors = squad_highlights(players, summary["topPlayers"])

    return {
        "club": club_name,
        "edition": edition,
        "league": infer_league_for_club(edition, club_name, players),
        "best11Overall": summary["best11Overall"],
        "nationalityCounts": summary["nationalityCounts"],
        "topPlayers": summary["topPlayers"],
        "prospects": prospects,
        "seniors": seniors,
    }


def random_player(edition: int) -> dict:
    import random

    frame = load_players_frame(edition)
    if frame.empty:
        raise ValueError(f"No players found for edition {edition}")

    row_idx = random.randint(0, len(frame) - 1)
    row = frame.iloc[row_idx]

    player_dict = {}
    for col in frame.columns:
        val = row[col]
        if pd.isna(val):
            player_dict[col] = ""
        else:
            if hasattr(val, "item"):
                val = val.item()
            player_dict[col] = val

    positions_str = str(player_dict.get("player_positions", ""))
    is_gk = "GK" in [pos.strip().upper() for pos in positions_str.split(",")]

    stats = {}
    if is_gk:
        stats_keys = [
            "gk_diving",
            "gk_handling",
            "gk_kicking",
            "gk_reflexes",
            "gk_speed",
            "gk_positioning",
        ]
        for k in stats_keys:
            val = player_dict.get(k)
            if val == "" or val is None:
                gk_sub = k.replace("gk_", "goalkeeping_")
                val = player_dict.get(gk_sub, 50)
            stats[k] = (
                int(val) if str(val).isdigit() or isinstance(val, (int, float)) else 50
            )
    else:
        stats_keys = ["pace", "shooting", "passing", "dribbling", "defending", "physic"]
        for k in stats_keys:
            val = player_dict.get(k)
            stats[k] = (
                int(val) if str(val).isdigit() or isinstance(val, (int, float)) else 50
            )

    overall = int(player_dict.get("overall", 50)) if player_dict.get("overall") else 50
    potential = int(player_dict.get("potential", 50)) if player_dict.get("potential") else 50
    age = int(player_dict.get("age", 20)) if player_dict.get("age") else 20

    value = 0
    raw_value = player_dict.get("value_eur")
    if raw_value not in ("", None):
        try:
            value = int(float(raw_value))
        except (TypeError, ValueError):
            value = 0
    if value <= 0:
        value = _estimate_value(overall, age, potential)

    wage = 0
    raw_wage = player_dict.get("wage_eur")
    if raw_wage not in ("", None):
        try:
            wage = int(float(raw_wage))
        except (TypeError, ValueError):
            wage = 0
    if wage <= 0:
        wage = _estimate_wage(overall, value)

    return {
        "id": str(player_dict.get("sofifa_id", "")),
        "name": str(player_dict.get("short_name", "")),
        "fullName": str(player_dict.get("long_name", "")),
        "club": str(player_dict.get("club", "")),
        "overall": overall,
        "potential": potential,
        "value": value,
        "wage": wage,
        "positions": positions_str,
        "nationality": str(player_dict.get("nationality", "")),
        "age": age,
        "isGoalkeeper": is_gk,
        "stats": stats,
    }



def _best11_by_club(edition: int) -> dict[str, int]:
    ratings = _best11_by_club_raw(edition)
    ctx = overlay.active()
    if not ctx or ctx[0] != int(edition) or not overlay.overlay_for(edition, ctx[1]):
        return ratings
    ratings = dict(ratings)
    for club in list(ratings):
        if club.casefold() == ctx[1].casefold():
            top = sorted((int(p.get("overall") or 0) for p in players_for_club(edition, club)), reverse=True)[:11]
            if len(top) >= 11:
                ratings[club] = int(round(sum(top) / len(top)))
    return ratings


@lru_cache(maxsize=8)
def _best11_by_club_raw(edition: int) -> dict[str, int]:
    frame = load_players_frame(edition)
    club_col = club_column()
    result: dict[str, int] = {}
    for club, group in frame.groupby(frame[club_col].astype(str).str.strip()):
        top = group["overall"].dropna().sort_values(ascending=False).head(11)
        if len(top) >= 11:
            result[str(club)] = int(round(top.mean()))
    return result


def league_rank(edition: int, club_name: str) -> dict | None:
    league_map = load_club_to_league_map(edition)
    league = league_map.get(club_name.strip().lower())
    if not league:
        return None
    ratings = _best11_by_club(edition)
    peers = [(club, ovr) for club, ovr in ratings.items() if league_map.get(club.lower()) == league]
    if not peers:
        return None
    peers.sort(key=lambda item: -item[1])
    names = [club for club, _ in peers]
    if club_name.strip() not in names:
        return None
    return {"rank": names.index(club_name.strip()) + 1, "total": len(names), "table": peers}


def _active_settings(edition: int, club_name: str) -> dict:
    ctx = overlay.active()
    if ctx and ctx[0] == int(edition) and ctx[1].casefold() == club_name.strip().casefold():
        return rules_engine.load_settings(edition, ctx[1], ctx[2])
    return rules_engine.default_settings()


def club_baseline(edition: int, club_name: str) -> dict:
    """Datos base del club que usan el motor de realismo y la narrativa."""
    from . import narrative as narrative_module

    normalized_club = club_name.strip()
    players = players_for_club(edition, normalized_club)
    profile = narrative_module.analyze_squad(players)
    league = realism.league_info(infer_league_for_club(edition, normalized_club, players), edition=edition, club=normalized_club)
    best11 = profile.get("best11Overall")
    prestige = realism.club_prestige(best11, league, league_rank(edition, normalized_club))
    budget = narrative_module.derive_budget(profile, prestige=prestige, league=league)
    edited = overlay.overlay_for(edition, normalized_club)
    custom = (edited or {}).get("budget") or {}
    # wageBudget (presupuesto salarial del juego) no cambia el presupuesto calculado.
    if custom.get("maxTransfer") is not None or custom.get("maxWage") is not None:
        budget = dict(budget)
        if custom.get("maxTransfer") is not None:
            budget["maxTransfer"] = int(custom["maxTransfer"])
        if custom.get("maxWage") is not None:
            budget["maxWage"] = int(custom["maxWage"])
            budget["customWage"] = True
        budget["custom"] = True
        budget["rationale"] = "Presupuesto fijado por ti en el editor de plantilla (el que te da el juego)."
        # Extra de la junta (Bandeja) de esta temporada: ya está dentro de maxTransfer; las reglas lo tratan aparte.
        extra = custom.get("boardExtra")
        if isinstance(extra, dict) and int(extra.get("amount") or 0) > 0 \
                and int(extra.get("offset") or 0) == int((edited or {}).get("seasonOffset") or 0):
            budget["boardExtra"] = int(extra["amount"])
            budget["boardExtraNotes"] = list(extra.get("notes") or [])[:6]
    if custom.get("maxTransfer") is None:
        settings = _active_settings(edition, normalized_club)
        story_id = settings.get("story")
        if story_id:
            factor = stories.budget_factor(story_id, stories.story_level(settings["global"]))
            if factor != 1.0:
                budget = dict(budget)
                budget["maxTransfer"] = max(100_000, int(budget["maxTransfer"] * factor))
                budget["rationale"] = (
                    f"{budget.get('rationale', '')} Historia «{stories.STORIES[story_id]['title']}»: presupuesto de fichajes ×{factor:g}."
                ).strip()
                budget["story"] = story_id
    own_wages = [int(p.get("wage") or 0) for p in players if not p.get("onLoan")]
    top_wage = max(own_wages) if own_wages else (profile.get("topWage") or 0)
    return {
        "players": players,
        "profile": profile,
        "league": league,
        "prestige": prestige,
        "best11": best11,
        # Los cedidos no marcan la jerarquía salarial del club.
        "topWage": top_wage,
        "budget": budget,
    }


def assess_record(
    edition: int,
    club_name: str,
    record: dict,
    base: dict | None = None,
    *,
    best11_map: dict[str, int] | None = None,
    squad_nats: dict[str, int] | None = None,
) -> dict:
    """Viabilidad de un jugador ya cargado (mismas reglas que el Mercado)."""
    base = base or club_baseline(edition, club_name)
    if best11_map is None:
        best11_map = _best11_by_club(edition)
    if squad_nats is None:
        squad_nats = _nationality_counts(base["players"])
    return realism.assess_signing(
        record,
        edition=edition,
        prestige=base["prestige"],
        best11=base["best11"],
        top_wage=base["topWage"],
        budget=base["budget"]["maxTransfer"],
        league=base["league"],
        source_best11=best11_map.get(str(record.get("club") or "").strip()),
        squad_nationalities=squad_nats,
    )


def annotate_feasibility(edition: int, club_name: str, records: list[dict]) -> list[dict]:
    """Añade `feasibility` (veredicto, precio estimado, motivos) a resultados de búsqueda.

    Calcula la base del club una sola vez. Los jugadores que ya son del club se saltan.
    """
    club = club_name.strip()
    if not club or not records:
        return records
    base = club_baseline(edition, club)
    best11_map = _best11_by_club(edition)
    squad_nats = _nationality_counts(base["players"])
    for record in records:
        if record.get("inMySquad") or str(record.get("club") or "").strip().casefold() == club.casefold():
            record["inMySquad"] = True
            continue
        try:
            record["feasibility"] = assess_record(edition, club, record, base, best11_map=best11_map, squad_nats=squad_nats)
        except Exception:  # un jugador con datos raros no debe tumbar la búsqueda
            continue
    return records


def _rivals_for_rules(edition: int, club: str, profile: str | None) -> list[str]:
    """Rivales elegidos en la Bandeja (primero) y los detectados por el nombre o la ciudad."""
    auto = list(rules_engine.rival_names(edition, club))
    if not profile:
        return auto
    from . import inbox

    chosen = inbox.chosen_rivals(edition, club, profile)
    return chosen + [c for c in auto if c not in chosen]


def rules_state(edition: int, club_name: str, base: dict | None = None) -> dict:
    """Reglas con dificultad, ya evaluadas con la plantilla y los movimientos de la partida."""
    club = club_name.strip()
    base = base or club_baseline(edition, club)
    ctx = overlay.active()
    mine = bool(ctx and ctx[0] == int(edition) and ctx[1].casefold() == club.casefold())
    settings = (
        rules_engine.load_settings(edition, club, ctx[2])
        if mine
        else rules_engine.default_settings()
    )
    edited = overlay.overlay_for(edition, club)
    movements = (
        overlay.season_movements(edited)
        if edited
        else {"arrivals": [], "departures": [], "spent": 0, "earned": 0, "loanedOut": []}
    )
    return rules_engine.evaluate(
        edition=edition,
        club=club,
        prestige=base["prestige"],
        league=base["league"],
        budget=base["budget"],
        squad=base["players"],
        base_squad=base_players_for_club(edition, club),
        movements=movements,
        rivals=_rivals_for_rules(edition, club, ctx[2] if mine else None),
        settings=settings,
        season_start=realism.season_start_year(edition),
        start_snapshot=(edited or {}).get("seasonStart"),
    )


_TIER_LADDER = ["underdog", "midtable", "contender", "elite"]
_STORY_REPLACES = {"Finanzas", "Desarrollo de cantera", "Exposición de marca"}


def club_realism(edition: int, club_name: str) -> dict:
    from . import club_challenges, narrative as narrative_module

    base = club_baseline(edition, club_name)
    profile = base["profile"]
    tier = narrative_module.tier_from_prestige(base["prestige"], base["best11"])
    rules_block = rules_state(edition, club_name, base)
    story = rules_block.get("story")
    if story and tier in _TIER_LADDER:
        shifted = max(0, min(len(_TIER_LADDER) - 1, _TIER_LADDER.index(tier) + stories.tier_shift(story["id"])))
        tier = _TIER_LADDER[shifted]
    market = realism.market_rules(base["prestige"], base["league"], base["budget"], base["topWage"])
    objectives = realism.board_objectives(
        club_name.strip(), tier, base["prestige"], profile, base["league"], base["budget"],
        wage_bill_ref=(rules_block.get("seasonStart") or {}).get("wageBill"),
    )
    if story and rules_block.get("storyObjectives"):
        objectives = [o for o in objectives if o["category"] not in _STORY_REPLACES] + rules_block["storyObjectives"]
        for index, item in enumerate(objectives, start=1):
            item["id"] = f"board-{index}"
            item["gold"] = item["importance"] in {"Crítico", "Muy alto"}
    objectives = club_challenges.apply_duty(edition, club_name, objectives)  # «El deber» de los retos del club
    edited = overlay.overlay_for(edition, club_name)
    try:
        # País del club: nacionalidad más común de su plantilla original de la edición.
        country = infer_club_country(load_players_frame(edition), club_name)
    except Exception:
        country = None
    return {
        "edition": edition,
        "club": club_name.strip(),
        "country": country,
        "season": f"{realism.season_start_year(edition)}/{str(realism.season_start_year(edition) + 1)[-2:]}",
        "league": base["league"],
        "prestige": base["prestige"],
        "budget": base["budget"],
        "marketRules": market,
        "rules": rules_block,
        "boardObjectives": objectives,
        "roles": realism.squad_roles(base["players"], edition, base["best11"]),
        "seasonMovements": overlay.season_movements(edited) if edited else None,
        # Saldo compras-ventas-masa salarial de cada temporada (Plantilla > Diario de fichajes).
        "seasonBalance": overlay.season_balance(
            edited, 2000 + int(edition) - 1  # temporada inicial de la edición (FIFA 17 -> 2016/17)
        ) if edited else [],
        "leagueTable": [
            {"club": club, "best11": ovr}
            for club, ovr in (league_rank(edition, club_name) or {}).get("table", [])
        ],
    }


def _nationality_counts(players: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for member in players:
        nat = str(member.get("nationality") or "").strip()
        if nat:
            counts[nat] = counts.get(nat, 0) + 1
    return counts


def assess_player(edition: int, club_name: str, player_id: str) -> dict:
    base = club_baseline(edition, club_name)
    records = _player_records_for_ids(edition, {str(player_id)})
    player = records.get(str(player_id))
    if not player:
        raise ValueError(f"Jugador {player_id} no encontrado en FIFA {edition}")
    return {
        "player": player,
        "feasibility": realism.assess_signing(
            player,
            edition=edition,
            prestige=base["prestige"],
            best11=base["best11"],
            top_wage=base["topWage"],
            budget=base["budget"]["maxTransfer"],
            league=base["league"],
            squad_nationalities=_nationality_counts(base["players"]),
        ),
        "contract": realism.contract_status(player, edition),
    }


# ---------------------------------------------------------------------------
# Ficha completa de un jugador (atributos del CSV que el resto de la app no usa)
# ---------------------------------------------------------------------------

_MAIN_STATS = [
    ("pace", "Ritmo"),
    ("shooting", "Tiro"),
    ("passing", "Pase"),
    ("dribbling", "Regate"),
    ("defending", "Defensa"),
    ("physic", "Físico"),
]

_GK_MAIN_STATS = [
    ("gk_diving", "Estirada"),
    ("gk_handling", "Paradas"),
    ("gk_kicking", "Saque"),
    ("gk_reflexes", "Reflejos"),
    ("gk_speed", "Velocidad"),
    ("gk_positioning", "Colocación"),
]

_ATTRIBUTE_GROUPS = [
    ("Ataque", [
        ("attacking_crossing", "Centros"),
        ("attacking_finishing", "Definición"),
        ("attacking_heading_accuracy", "Precisión de cabeza"),
        ("attacking_short_passing", "Pase corto"),
        ("attacking_volleys", "Voleas"),
    ]),
    ("Habilidad", [
        ("skill_dribbling", "Regate"),
        ("skill_curve", "Efecto"),
        ("skill_fk_accuracy", "Precisión en faltas"),
        ("skill_long_passing", "Pase largo"),
        ("skill_ball_control", "Control del balón"),
    ]),
    ("Movimiento", [
        ("movement_acceleration", "Aceleración"),
        ("movement_sprint_speed", "Velocidad"),
        ("movement_agility", "Agilidad"),
        ("movement_reactions", "Reacciones"),
        ("movement_balance", "Equilibrio"),
    ]),
    ("Potencia", [
        ("power_shot_power", "Potencia de tiro"),
        ("power_jumping", "Salto"),
        ("power_stamina", "Resistencia"),
        ("power_strength", "Fuerza"),
        ("power_long_shots", "Tiros lejanos"),
    ]),
    ("Mentalidad", [
        ("mentality_aggression", "Agresividad"),
        ("mentality_interceptions", "Intercepciones"),
        ("mentality_positioning", "Colocación"),
        ("mentality_vision", "Visión"),
        ("mentality_penalties", "Penaltis"),
        ("mentality_composure", "Compostura"),
    ]),
    ("Defensa", [
        ("defending_marking", "Marcaje"),
        ("defending_standing_tackle", "Entrada de pie"),
        ("defending_sliding_tackle", "Entrada en carrera"),
    ]),
    ("Portero", [
        ("goalkeeping_diving", "Estirada"),
        ("goalkeeping_handling", "Paradas"),
        ("goalkeeping_kicking", "Saque"),
        ("goalkeeping_positioning", "Colocación"),
        ("goalkeeping_reflexes", "Reflejos"),
    ]),
]

_POSITION_RATING_COLUMNS = [
    "ls", "st", "rs", "lw", "lf", "cf", "rf", "rw", "lam", "cam", "ram",
    "lm", "lcm", "cm", "rcm", "rm", "lwb", "ldm", "cdm", "rdm", "rwb",
    "lb", "lcb", "cb", "rcb", "rb",
]

_ATTR_NUMBER = re.compile(r"^\s*(\d+)\s*([+-]\s*\d+)?")


def _attr_value(raw, add_modifier: bool = False) -> int | None:
    """'84+2' -> 84 (el '+2' de los atributos es el cambio respecto a la versión anterior);
    con add_modifier=True -> 86 (en valoraciones por posición el '+N' es un bonus real)."""
    if raw is None or (not isinstance(raw, str) and pd.isna(raw)):
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    match = _ATTR_NUMBER.match(str(raw))
    if not match:
        return None
    base = int(match.group(1))
    if add_modifier and match.group(2):
        base += int(match.group(2).replace(" ", ""))
    return base


def _text(raw) -> str:
    if raw is None or (not isinstance(raw, str) and pd.isna(raw)):
        return ""
    if isinstance(raw, float) and raw.is_integer():
        return str(int(raw))
    return str(raw).strip()


def _split_list(raw, strip_hash: bool = False) -> list[str]:
    items = [item.strip() for item in _text(raw).split(",") if item.strip()]
    return [item.lstrip("#") for item in items] if strip_hash else items


def player_detail(edition: int, player_id: str) -> dict | None:
    """Ficha completa de un jugador del CSV de la edición (atributos, físico, contrato...).

    Media, potencial, edad, valor, sueldo y contrato salen del mercado que evoluciona con la
    partida; los atributos detallados son los de la base."""
    frame = market_frame(edition)
    id_col = player_columns()["id"]
    matches = frame[frame[id_col] == str(player_id).strip()]
    if matches.empty:
        return None
    row = matches.iloc[0]
    get = lambda col: row[col] if col in row.index else None  # noqa: E731

    positions = _split_list(get("player_positions"))
    is_gk = bool(positions) and positions[0] == "GK"

    def stat_list(pairs):
        return [{"key": key, "label": label, "value": _attr_value(get(key))} for key, label in pairs]

    main_stats = stat_list(_GK_MAIN_STATS if is_gk else _MAIN_STATS)
    groups = [{"label": label, "attributes": stat_list(pairs)} for label, pairs in _ATTRIBUTE_GROUPS]

    position_ratings = {}
    for col in _POSITION_RATING_COLUMNS:
        value = _attr_value(get(col), add_modifier=True)
        if value is not None:
            position_ratings[col.upper()] = value

    def as_int(col):
        value = _attr_value(get(col))
        return value if value is not None else None

    return {
        "edition": edition,
        "id": _text(get(id_col)),
        "name": _text(get("short_name")),
        "fullName": _text(get("long_name")),
        "age": as_int("age"),
        "dob": _text(get("dob")),
        "heightCm": as_int("height_cm"),
        "weightKg": as_int("weight_kg"),
        "nationality": _text(get("nationality")),
        "club": _text(get("club")),
        "overall": as_int("overall"),
        "potential": as_int("potential"),
        "value": as_int("value_eur"),
        "wage": as_int("wage_eur"),
        "releaseClause": as_int("release_clause_eur"),
        "positions": positions,
        "isGoalkeeper": is_gk,
        "preferredFoot": _text(get("preferred_foot")),
        "weakFoot": as_int("weak_foot"),
        "skillMoves": as_int("skill_moves"),
        "reputation": as_int("international_reputation"),
        "workRate": _text(get("work_rate")),
        "bodyType": _text(get("body_type")),
        "tags": _split_list(get("player_tags"), strip_hash=True),
        "traits": _split_list(get("player_traits")),
        "teamPosition": _text(get("team_position")),
        "jerseyNumber": _text(get("team_jersey_number")),
        "loanedFrom": _text(get("loaned_from")),
        "joined": _text(get("joined")),
        "contract": _text(get("contract_valid_until")),
        "nationPosition": _text(get("nation_position")),
        "mainStats": main_stats,
        "attributeGroups": groups,
        "positionRatings": position_ratings,
    }
