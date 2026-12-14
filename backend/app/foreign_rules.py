"""Cupos de extranjeros / extracomunitarios por liga y temporada.

Cada liga define:
- quién cuenta como extranjero ("basis"):
    * "eu": cuenta quien no es de la UE/EEE/Suiza (y, si la liga lo aplica, de los países
      asimilados por acuerdos con la UE, como Cotonú en España y Francia).
    * "national": cuenta todo el que no tiene la nacionalidad del país de la liga
      (Turquía, Rusia, Arabia Saudí, MLS...), con excepciones si las hay.
- el cupo de cada temporada (año de inicio: 2016 = 2016/17, o 2016 en ligas de año natural)
  y su alcance ("scope"):
    * "plantilla": máximo de extranjeros en la plantilla/contratados -> se comprueba solo.
    * "fichajes": máximo de extracomunitarios fichados del extranjero en la temporada (Italia).
    * "convocatoria" / "campo": límite por partido. La plantilla puede tener más, así que
      solo se informa (no bloquea fichajes).
- "extra": plaza adicional reservada a ciertas nacionalidades (p. ej. 3+1 asiático).

La base de datos solo trae una nacionalidad por jugador: no se pueden ver pasaportes dobles
ni nacionalizaciones, que en la realidad liberan muchas plazas.
Fuentes de cada liga en "sources". Las temporadas se aplican desde el año indicado hasta el
siguiente cambio; más allá de la última entrada se mantiene la última conocida.
"""

from __future__ import annotations

from typing import Any

# --------------------------------------------------------------------------------------
# Grupos de nacionalidades (nombres tal como vienen en los CSV de FIFA)
# --------------------------------------------------------------------------------------

_UK = {"england", "scotland", "wales", "northern ireland"}

# UE (con Reino Unido hasta el Brexit) + EEE (Noruega, Islandia, Liechtenstein) + Suiza.
_EU_EEA_CH = {
    "austria", "belgium", "bulgaria", "croatia", "cyprus", "czech republic", "denmark", "estonia",
    "finland", "france", "germany", "greece", "hungary", "republic of ireland", "italy", "latvia",
    "lithuania", "luxembourg", "malta", "netherlands", "poland", "portugal", "romania", "slovakia",
    "slovenia", "spain", "sweden", "norway", "iceland", "liechtenstein", "switzerland",
} | _UK

# Países ACP firmantes del Acuerdo de Cotonú (los que aparecen en la base de datos y otros).
_COTONOU = {
    "angola", "antigua & barbuda", "bahamas", "barbados", "belize", "benin", "botswana",
    "burkina faso", "burundi", "cameroon", "cape verde", "central african rep.", "chad", "comoros",
    "congo", "dr congo", "ivory coast", "djibouti", "dominica", "dominican republic",
    "equatorial guinea", "eritrea", "ethiopia", "fiji", "gabon", "gambia", "ghana", "grenada",
    "guinea", "guinea bissau", "guyana", "haiti", "jamaica", "kenya", "lesotho", "liberia",
    "madagascar", "malawi", "mali", "mauritania", "mauritius", "mozambique", "namibia", "niger",
    "nigeria", "papua new guinea", "rwanda", "st kitts nevis", "st lucia", "st vincent grenadine",
    "samoa", "são tomé & príncipe", "senegal", "seychelles", "sierra leone", "solomon islands",
    "somalia", "south africa", "sudan", "suriname", "swaziland", "tanzania", "togo", "tonga",
    "trinidad & tobago", "uganda", "vanuatu", "zambia", "zimbabwe",
}

# Francia: además de Cotonú asimila a los países con acuerdo de asociación con la UE.
# Aquí van los del Magreb, que son los habituales; la lista oficial (Anexo 3 de la Charte)
# incluye más países.
_FR_ASSOCIATION = _COTONOU | {"algeria", "morocco", "tunisia"}

_AFC = {
    "afghanistan", "australia", "bahrain", "brunei darussalam", "cambodia", "china pr",
    "chinese taipei", "guam", "hong kong", "india", "indonesia", "iran", "iraq", "japan", "jordan",
    "korea dpr", "korea republic", "kuwait", "kyrgyzstan", "laos", "lebanon", "macau", "malaysia",
    "myanmar", "oman", "palestine", "philippines", "qatar", "saudi arabia", "singapore",
    "sri lanka", "syria", "tajikistan", "thailand", "turkmenistan", "united arab emirates",
    "uzbekistan", "vietnam", "yemen",
}

_J_PARTNERS = {"thailand", "vietnam", "myanmar", "malaysia", "cambodia", "singapore", "indonesia", "qatar"}

# --------------------------------------------------------------------------------------
# Reglas por liga (clave = nombre corto de realism._LEAGUE_TABLE)
# --------------------------------------------------------------------------------------

_LEAGUES: dict[str, dict[str, Any]] = {
    "LaLiga": {
        "basis": "eu", "assimilated": _COTONOU,
        "condition": "Extracomunitario: no tiene pasaporte de la UE, del EEE o de Suiza. Los de países ACP (Acuerdo de Cotonú) cuentan como comunitarios.",
        "seasons": {2014: {"limit": 3, "scope": "plantilla"}},
        "sources": [
            "https://www.rfef.es/sites/default/files/images19/primera_y_segunda_division.pdf",
            "https://www.uefa.com/news-media/news/01c6-0f84b8e918c3-6a5d19c241e7-1000--spain-grants-african-players-eu-status",
        ],
    },
    "LaLiga 2": {
        "basis": "eu", "assimilated": _COTONOU,
        "condition": "Igual que en Primera: fuera de UE/EEE/Suiza y sin ser de un país de Cotonú.",
        "seasons": {2014: {"limit": 2, "scope": "plantilla"}},
        "sources": ["https://www.rfef.es/sites/default/files/images19/primera_y_segunda_division.pdf"],
    },
    "Serie A": {
        "basis": "eu",
        "condition": "Extracomunitario: no es ciudadano de la UE ni del EEE (Suiza cuenta como UE). Cotonú no exime.",
        "seasons": {2014: {"limit": 2, "scope": "fichajes", "note": "3 si el club tenía 0 o 1 extracomunitario; los ya inscritos en Italia no cuentan"}},
        "domesticLeagues": {"Italian Serie A", "Italian Serie B"},
        "sources": [
            "https://www.figc.it/media/86120/93-criteri-di-tesseramento-calciatori-extracomunitari.pdf",
            "https://figc.it/media/123378/33-criteri-di-tesseramento-calciatori-extracomunitari-20202021.pdf",
        ],
    },
    "Serie B": {
        "basis": "eu",
        "condition": "Extracomunitario: fuera de UE/EEE. No se pueden fichar del extranjero.",
        "seasons": {2014: {"limit": 0, "scope": "fichajes", "note": "solo extracomunitarios que ya estaban inscritos en Italia"}},
        "domesticLeagues": {"Italian Serie A", "Italian Serie B"},
        "sources": ["https://www.figc.it/media/86120/93-criteri-di-tesseramento-calciatori-extracomunitari.pdf"],
    },
    "Ligue 1": {
        "basis": "eu", "assimilated": _FR_ASSOCIATION,
        "condition": "Fuera de UE/EEE y de países con acuerdo de asociación o cooperación con la UE (Cotonú, Magreb...).",
        "seasons": {2014: {"limit": 4, "scope": "plantilla"}},
        "sources": ["https://ligue1.com/en/articles/l1_article_244-transfer-market-now-open-what-are-the-rules-for-french-clubs"],
    },
    "Ligue 2": {
        "basis": "eu", "assimilated": _FR_ASSOCIATION,
        "condition": "Igual que en Ligue 1.",
        "seasons": {2014: {"limit": 2, "scope": "plantilla"}},
        "sources": ["https://www.foot01.com/st-etienne/la-lfp-plombe-lasse"],
    },
    "Süper Lig": {
        "basis": "national", "home": {"turkey"},
        "condition": "Extranjero: no tiene nacionalidad turca.",
        "seasons": {
            2014: {"limit": 8, "scope": "plantilla", "note": "5 en el once"},
            2015: {"limit": 14, "scope": "plantilla", "note": "plantilla de 28 con 14 turcos; 11 extranjeros en la convocatoria de 18"},
            2017: {"limit": 14, "scope": "plantilla", "note": "hasta 12 en la convocatoria de 21"},
            2020: {"limit": 14, "scope": "plantilla", "note": "8 a la vez en el campo"},
        },
        "sources": [
            "https://www.goal.com/tr/galeri-listesi/tuerk-futbolunda-yabanci-sinirlamasinin-yillara-goere-dagilimi/1uribgsvp8e5c1tbz7lhhwhrm0",
            "https://www.goal.com/tr/haber/sueper-lig-ve-tff-1-ligde-yabanci-kurali-degisti/buvpvun01az41r3hji245uz56",
        ],
    },
    "Liga Premier rusa": {
        "basis": "national", "home": {"russia"},
        "condition": "Legionario: no puede jugar con la selección rusa (desde 2020/21 los bielorrusos no cuentan).",
        "seasons": {
            2014: {"limit": 7, "scope": "campo"},
            2015: {"limit": 6, "scope": "campo"},
            2020: {"limit": 8, "scope": "plantilla", "note": "8 en la lista de 25", "exempt": {"belarus"}},
        },
        "sources": [
            "https://www.sport-express.ru/football/rfpl/reviews/chempionat-rossii-kak-menyalsya-limit-na-legionerov-v-rossiyskom-futbole-1737194/",
            "https://www.sport-express.ru/football/rfpl/reviews/novyy-span-class-redcolor-limit-span-chto-ob-etom-nado-znat-1559163/",
        ],
    },
    "Liga saudí": {
        "basis": "national", "home": {"saudi arabia"},
        "condition": "Extranjero: no tiene nacionalidad saudí.",
        "seasons": {
            2014: {"limit": 3, "scope": "plantilla", "extra": {"nations": _AFC, "count": 1, "label": "asiático (AFC)"}},
            2017: {"limit": 6, "scope": "plantilla"},
            2018: {"limit": 8, "scope": "plantilla", "note": "7 en el once"},
            2019: {"limit": 7, "scope": "plantilla"},
        },
        "sources": [
            "https://www.goal.com/en/news/saudi-professional-league-increases-quota-for-foreign-players/ahvqmx4gxv9717uxbq76vwx3b",
            "https://www.goal.com/en-gb/news/eight-foreign-players-rule/1oyv4rjq9epv710xhg7ancvqf4",
        ],
    },
    "Superliga china": {
        "basis": "national", "home": {"china pr"},
        "condition": "Extranjero: no tiene nacionalidad china.",
        "seasons": {
            2014: {"limit": 3, "scope": "campo", "extra": {"nations": _AFC, "count": 1, "label": "asiático (AFC)"}},
            2017: {"limit": 3, "scope": "campo", "note": "el cupo asiático desaparece"},
            2019: {"limit": 4, "scope": "convocatoria", "note": "3 a la vez en el campo"},
        },
        "sources": [
            "https://global.espn.com/football/chinese-super-league/story/3039771/chinese-fa-confirms-limit-on-foreign-players-for-super-league-clubs",
            "https://www.scmp.com/sport/china/article/3015181/chinese-super-league-unveils-latest-rules-fa-looks-strengthen-youth",
        ],
    },
    "J1 League": {
        "basis": "national", "home": {"japan"}, "exempt": _J_PARTNERS,
        "condition": "Extranjero: no es japonés. Los de países socios de la J.League (Tailandia, Vietnam, Myanmar, Malasia, Camboya, Singapur, Indonesia, Catar) no cuentan.",
        "seasons": {
            2014: {"limit": 5, "scope": "plantilla", "note": "3 + 1 asiático por partido"},
            2019: {"limit": 5, "scope": "convocatoria", "note": "sin límite de inscritos"},
        },
        "sources": [
            "https://www.jleague.jp/sp/news/article/14489/",
            "https://web.archive.org/web/20181214164227/https://www.jleague.jp/release/post-56861/",
        ],
    },
    "K League 1": {
        "basis": "national", "home": {"korea republic"},
        "condition": "Extranjero: no es surcoreano. Una plaza extra para un jugador de la AFC.",
        "seasons": {
            2014: {"limit": 3, "scope": "plantilla", "extra": {"nations": _AFC, "count": 1, "label": "asiático (AFC)"}},
            2020: {"limit": 3, "scope": "plantilla", "extra": {"nations": _AFC, "count": 2, "label": "asiático o del sudeste asiático"}},
        },
        "sources": ["https://www.kleagueunited.com/2019/04/news-k-league-to-introduce-asean-quota.html"],
    },
    "MLS": {
        "basis": "national", "home": {"united states"},
        "homeByClub": {"toronto": {"canada", "united states"}, "vancouver": {"canada", "united states"}, "montreal": {"canada", "united states"}, "montréal": {"canada", "united states"}},
        "condition": "Internacional: no es estadounidense (ni tiene green card). En los clubes canadienses tampoco cuentan los canadienses.",
        "seasons": {2014: {"limit": 8, "scope": "plantilla", "note": "las plazas se pueden traspasar entre clubes"}},
        "sources": ["https://www.mlssoccer.com/news/2020-mls-roster-rules-and-regulations"],
    },
    "Liga MX": {
        "basis": "national", "home": {"mexico"},
        "condition": "Desde 2016 cuenta el «no formado en México» (inscrito por primera vez después de los 18), no el pasaporte. Aquí se aproxima con la nacionalidad.",
        "seasons": {
            2016: {"limit": 10, "scope": "convocatoria", "note": "regla 10/8: 8 formados en México en la convocatoria de 18"},
            2017: {"limit": 9, "scope": "convocatoria", "note": "regla 9/9"},
        },
        "sources": [
            "https://www.bbva.com/es/eliminan-el-limite-de-jugadores-extranjeros-en-la-liga-bancomer-mx/",
            "https://espndeportes.espn.com/futbol/mexico/nota/_/id/3402974/julio-gomez-no-ve-una-diferencia-real-entre-las-reglas-10-8-y-9-9",
        ],
    },
    "Superliga argentina": {
        "basis": "national", "home": {"argentina"},
        "condition": "Extranjero: no es argentino. No ocupan plaza los que llevan 30 meses seguidos en el club.",
        "seasons": {
            2014: {"limit": 4, "scope": "plantilla"},
            2017: {"limit": 5, "scope": "plantilla"},
            2018: {"limit": 6, "scope": "plantilla", "note": "5 en la planilla de cada partido"},
        },
        "sources": [
            "https://www.goal.com/es-ar/noticias/cuantos-extranjeros-puede-tener-cada-equipo-de-la-superliga/cho0xrplber11v18degfp0ngi",
            "https://www.infobae.com/deportes-2/2017/12/28/la-afa-confirmo-la-ampliacion-del-cupo-de-extranjeros/",
            "https://diariojornada.com.ar/194309/deportes/se_autorizo_la_contratacion_de_un_quinto_extranjero",
        ],
    },
    "Brasileirão": {
        "basis": "national", "home": {"brazil"},
        "condition": "Extranjero: no es brasileño.",
        "seasons": {2014: {"limit": 5, "scope": "convocatoria"}},
        "sources": ["https://www.lance.com.br/lancepedia/limite-de-estrangeiros-no-brasileirao.html"],
    },
    "Primera chilena": {
        "basis": "national", "home": {"chile"},
        "condition": "Extranjero: no es chileno.",
        "seasons": {
            2014: {"limit": 7, "scope": "plantilla", "note": "5 a la vez en el campo"},
            2016: {"limit": 5, "scope": "plantilla"},
        },
        "sources": [
            "https://www.encancha.cl/futbol-chileno/2016/7/1/colo-colo-afectado-por-nuevo-reglamento-de-los-cupos-extranjeros-1333/",
            "https://www.eldinamo.cl/deportes/2018/12/07/clubes-chilenos-buscarian-regreso-de-7-extranjeros-y-torneos-cortos-con-playoffs/",
        ],
    },
    "A-League": {
        "basis": "national", "home": {"australia"},
        "homeByClub": {"wellington": {"australia", "new zealand"}},
        "condition": "Jugador visado: no es australiano (en Wellington Phoenix tampoco cuentan los neozelandeses).",
        "seasons": {2014: {"limit": 5, "scope": "plantilla"}},
        "sources": ["https://www.sbs.com.au/sport/article/ffa-introduce-asian-import-quota/6nl8915ry"],
    },
    "Premier sudafricana": {
        "basis": "national", "home": {"south africa"},
        "condition": "Extranjero: no es sudafricano.",
        "seasons": {2014: {"limit": 5, "scope": "plantilla"}},
        "sources": ["https://www.soccerladuma.co.za/news/local/what-the-psls-rule-change-on-foreign-players-means-20170119"],
    },
    "Liga I rumana": {
        "basis": "eu",
        "condition": "Extracomunitario: fuera de UE/EEE/Suiza.",
        "seasons": {2015: {"limit": 3, "scope": "plantilla"}},
        "sources": ["https://www.bursa.ro/fotbal-si-bani-liga-1-a-inchis-portile-extracomunitarilor-89543629"],
    },
}

SCOPE_TEXT = {
    "plantilla": "en la plantilla",
    "fichajes": "fichados del extranjero por temporada",
    "convocatoria": "por convocatoria",
    "campo": "a la vez en el campo",
}


def _norm(value: Any) -> str:
    return str(value or "").strip().casefold()


def rule_for(short: str | None, season: int | None, club: str | None = None) -> dict[str, Any] | None:
    """Regla vigente para la liga en la temporada (año de inicio). None si la liga no tiene cupo."""
    spec = _LEAGUES.get(str(short or ""))
    if not spec:
        return None
    years = sorted(spec["seasons"])
    year = int(season) if season else years[-1]
    chosen = None
    for y in years:
        if y <= year:
            chosen = y
    if chosen is None:
        return None  # temporada anterior a la primera regla conocida
    entry = spec["seasons"][chosen]
    home = set(spec.get("home") or ())
    club_key = _norm(club)
    for fragment, nations in (spec.get("homeByClub") or {}).items():
        if fragment in club_key:
            home = set(nations)
    eu = set(_EU_EEA_CH)
    if year >= 2021:  # Brexit: desde el 1-1-2021 los británicos son extracomunitarios
        eu -= _UK
    rule = {
        "league": short,
        "season": year,
        "basis": spec["basis"],
        "label": "extracomunitarios" if spec["basis"] == "eu" else "extranjeros",
        "limit": int(entry["limit"]),
        "scope": entry["scope"],
        "scopeText": SCOPE_TEXT[entry["scope"]],
        "note": entry.get("note", ""),
        "condition": spec["condition"],
        "sources": list(spec.get("sources") or []),
        "domesticLeagues": sorted(spec.get("domesticLeagues") or []),
        "_home": home,
        "_eu": eu | set(spec.get("assimilated") or ()),
        "_exempt": set(spec.get("exempt") or ()) | set(entry.get("exempt") or ()),
        "_extra": entry.get("extra"),
    }
    extra = entry.get("extra")
    rule["extraSlots"] = int(extra["count"]) if extra else 0
    rule["extraLabel"] = extra["label"] if extra else ""
    return rule


def public(rule: dict | None) -> dict | None:
    """Versión serializable (sin los conjuntos internos)."""
    if not rule:
        return None
    return {k: v for k, v in rule.items() if not k.startswith("_")}


def is_foreign(player: dict, rule: dict | None) -> bool:
    if not rule:
        return False
    nat = _norm(player.get("nationality"))
    if not nat or nat in rule["_exempt"]:
        return False
    if rule["basis"] == "eu":
        return nat not in rule["_eu"]
    return nat not in rule["_home"]


def is_extra(player: dict, rule: dict | None) -> bool:
    """Puede ocupar la plaza adicional (p. ej. el asiático del 3+1)."""
    extra = (rule or {}).get("_extra")
    return bool(extra) and _norm(player.get("nationality")) in extra["nations"]


def count(players: list[dict], rule: dict | None) -> dict[str, int]:
    """Extranjeros que ocupan plaza: los de la plaza extra la llenan primero."""
    foreign = [p for p in players if is_foreign(p, rule)]
    extra_cap = (rule or {}).get("extraSlots", 0)
    extra_used = min(extra_cap, sum(1 for p in foreign if is_extra(p, rule)))
    return {"total": len(foreign), "counted": len(foreign) - extra_used, "extraUsed": extra_used, "extraFree": extra_cap - extra_used}


def describe(rule: dict | None, limit: int | None = None) -> str:
    if not rule:
        return "Sin cupo de extranjeros en tu liga."
    n = rule["limit"] if limit is None else limit
    text = f"Máximo {n} {rule['label']} {rule['scopeText']}"
    if rule.get("extraSlots"):
        text += f" + {rule['extraSlots']} {rule['extraLabel']}"
    if rule.get("note"):
        text += f" ({rule['note']})"
    return text + "."
