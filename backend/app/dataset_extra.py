"""Datos complementarios de `data/other_dataset_15_22/`.

La base raíz (`data/players_{N}.csv`, FIFA 15-20) sigue siendo la fuente principal. De este
dataset secundario se toma solo lo que la base no tiene:

* la liga y el nivel de liga de cada jugador (`league_name`, `league_level`);
* valor, sueldo y cláusula reales cuando la base los trae a 0 o vacíos (sobre todo FIFA 15);
* el sueldo de las ediciones en las que el de la base está mal (FIFA 17, ver `wage_fixes`);
* las ediciones que la base no cubre (FIFA 21 y 22), convertidas al esquema de la base.

Para que todo el ecosistema (ciudades de `teams_15_20.csv`, partidas guardadas, reglas de
extranjeros...) siga funcionando, las filas que vienen del dataset secundario se normalizan:
nombres de nacionalidad y de club al estilo de la base y agentes libres con la misma
convención que la base (club = su país, que `data._compute_national_team_clubs` marca como libre).
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .config import DATA_DIR, players_csv_path
from .wage_fixes import WAGE_FROM_OTHER

OTHER_DIR = DATA_DIR / "other_dataset_15_22"

# Nombre en el dataset secundario -> nombre que usa la base raíz (y foreign_rules, partidas...).
NATIONALITY_ALIASES: dict[str, str] = {
    "Antigua and Barbuda": "Antigua & Barbuda",
    "Bosnia and Herzegovina": "Bosnia Herzegovina",
    "Cape Verde Islands": "Cape Verde",
    "Central African Republic": "Central African Rep.",
    "Congo DR": "DR Congo",
    "Côte d'Ivoire": "Ivory Coast",
    "North Macedonia": "FYR Macedonia",
    "Saint Kitts and Nevis": "St Kitts Nevis",
    "Saint Lucia": "St Lucia",
    "Saint Vincent and the Grenadines": "St Vincent Grenadine",
    "São Tomé e Príncipe": "São Tomé & Príncipe",
    "Trinidad and Tobago": "Trinidad & Tobago",
}

# Columnas del dataset secundario -> columnas de la base raíz.
COLUMN_RENAMES: dict[str, str] = {
    "club_name": "club",
    "nationality_name": "nationality",
    "club_contract_valid_until": "contract_valid_until",
    "club_joined": "joined",
    "club_loaned_from": "loaned_from",
    "club_position": "team_position",
    "club_jersey_number": "team_jersey_number",
    "defending_marking_awareness": "defending_marking",
}

_FILL_IF_EMPTY = ("value_eur", "wage_eur", "release_clause_eur")


def other_path(edition: int) -> Path:
    return OTHER_DIR / f"players_{int(edition)}.csv"


def has_base(edition: int) -> bool:
    return players_csv_path(edition).is_file()


def has_other(edition: int) -> bool:
    return other_path(edition).is_file()


def _read_other(edition: int, usecols: list[str] | None = None) -> pd.DataFrame:
    frame = pd.read_csv(other_path(edition), usecols=usecols, low_memory=False)
    frame["sofifa_id"] = pd.to_numeric(frame["sofifa_id"], errors="coerce").astype("Int64")
    return frame


def _clean(value) -> str:
    return "" if value is None or pd.isna(value) else str(value).strip()


@lru_cache(maxsize=1)
def club_name_aliases() -> dict[str, str]:
    """Nombre de club del dataset secundario -> nombre en la base raíz.

    Se calcula cruzando por sofifa_id en las ediciones que tienen ambos ficheros: cada club del
    secundario recibe el nombre de club mayoritario de sus jugadores en la base. Así "Real Madrid CF"
    pasa a "Real Madrid" o "Aytemiz Alanyaspor" a "Alanyaspor" y no se pierden ciudades ni partidas.
    """
    votes: dict[str, Counter] = {}
    for edition in range(15, 30):
        if not (has_base(edition) and has_other(edition)):
            continue
        try:
            base = pd.read_csv(players_csv_path(edition), usecols=["sofifa_id", "club"], low_memory=False)
            other = _read_other(edition, ["sofifa_id", "club_name"])
        except (ValueError, OSError):
            continue
        base["sofifa_id"] = pd.to_numeric(base["sofifa_id"], errors="coerce").astype("Int64")
        merged = other.dropna(subset=["club_name"]).merge(base.dropna(subset=["club"]), on="sofifa_id")
        for row in merged.itertuples(index=False):
            votes.setdefault(_clean(row.club_name), Counter())[_clean(row.club)] += 1
    aliases: dict[str, str] = {}
    for other_name, counter in votes.items():
        best, count = counter.most_common(1)[0]
        # Exige mayoría clara para no confundir clubes con pocos jugadores en común.
        if best and best != other_name and count >= 3 and count / sum(counter.values()) >= 0.5:
            aliases[other_name] = best
    return aliases


@lru_cache(maxsize=1)
def league_levels() -> dict[str, int]:
    """Nombre de liga -> nivel (1 = primera división), según el dataset secundario."""
    counter: dict[str, Counter] = {}
    for edition in range(15, 30):
        if not has_other(edition):
            continue
        try:
            frame = pd.read_csv(other_path(edition), usecols=["league_name", "league_level"], low_memory=False)
        except (ValueError, OSError):
            continue
        frame = frame.dropna()
        for (league, level), count in frame.value_counts().items():
            counter.setdefault(_clean(league), Counter())[int(level)] += int(count)
    return {league: c.most_common(1)[0][0] for league, c in counter.items() if league}


def league_level(league: str | None) -> int | None:
    return league_levels().get(_clean(league)) if league else None


def enrich_base(frame: pd.DataFrame, edition: int) -> pd.DataFrame:
    """Añade liga/nivel y rellena valor, sueldo y cláusula vacíos desde el dataset secundario.

    En las ediciones de `WAGE_FROM_OTHER` el sueldo del secundario manda aunque la base traiga uno.
    """
    if not has_other(edition) or "sofifa_id" not in frame.columns:
        return frame
    try:
        wanted = ["sofifa_id", "league_name", "league_level", *_FILL_IF_EMPTY]
        other = _read_other(edition, wanted).dropna(subset=["sofifa_id"]).drop_duplicates("sofifa_id")
    except (ValueError, OSError):
        return frame
    ids = pd.to_numeric(frame["sofifa_id"], errors="coerce").astype("Int64")
    other = other.set_index("sofifa_id")
    frame["league_name"] = ids.map(other["league_name"])
    frame["league_level"] = pd.to_numeric(ids.map(other["league_level"]), errors="coerce").astype("Int64")
    for col in _FILL_IF_EMPTY:
        extra = pd.to_numeric(ids.map(other[col]), errors="coerce")
        if col not in frame.columns:
            frame[col] = extra
            continue
        current = pd.to_numeric(frame[col], errors="coerce").astype("float64")
        extra = extra.astype("float64")
        replace = current.isna() | (current <= 0)
        if col == "wage_eur" and int(edition) in WAGE_FROM_OTHER:
            replace[:] = True
        usable = extra.notna() & (extra > 0)
        frame[col] = extra.where(replace & usable, current)
    return frame


def from_other(edition: int) -> pd.DataFrame:
    """Edición que solo existe en el dataset secundario, convertida al esquema de la base raíz."""
    frame = pd.read_csv(other_path(edition), low_memory=False)
    frame = frame.rename(columns=COLUMN_RENAMES)
    frame["nationality"] = frame["nationality"].map(lambda v: NATIONALITY_ALIASES.get(_clean(v), _clean(v)) or pd.NA)
    aliases = club_name_aliases()
    frame["club"] = frame["club"].map(lambda v: aliases.get(_clean(v), _clean(v)) or pd.NA)
    # Misma convención que la base: los libres figuran con su país como club.
    free = frame["club"].isna()
    frame.loc[free, "club"] = frame.loc[free, "nationality"]
    frame.loc[free, "league_name"] = pd.NA
    frame.loc[free, "league_level"] = pd.NA
    # Stats de carta de portero con el nombre de la base (player_detail las busca así).
    for name in ("diving", "handling", "kicking", "positioning", "reflexes", "speed"):
        source = f"goalkeeping_{name}"
        if f"gk_{name}" not in frame.columns and source in frame.columns:
            frame[f"gk_{name}"] = frame[source]
    return frame


def clear_cache() -> None:
    club_name_aliases.cache_clear()
    league_levels.cache_clear()
