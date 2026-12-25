from __future__ import annotations

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .config import editions, load_app_config
from . import challenge_ai, club_challenges
from . import ai_jobs, bootstrap, career_chat, data, game_context, genai, market_sim, overlay, rules_engine, season_log, transfer_report
from . import inbox
from . import ages
from . import season_review
from . import season_close
from . import career_story
from . import competitions
from . import season_path
from . import season_goals
from . import market_review
from . import save_copies
from urllib.parse import parse_qs
from .saves import CareerSaveState, list_all_saves, list_profiles, load_state, save_state

app = FastAPI(
    title="FIFA Career Narrative Companion API",
    version="0.1.0",
    description="Offline backend for FIFA/FC career mode companion datasets.",
)

class SaveContextMiddleware:
    """Activa la plantilla editada de la partida si la petición trae ?ctx=edición|club|perfil."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        query = parse_qs(scope.get("query_string", b"").decode("utf-8", "ignore"))
        ctx = overlay.parse_ctx((query.get("ctx") or [None])[0])
        token = overlay.set_active(ctx)
        try:
            await self.app(scope, receive, send)
        finally:
            overlay.reset_active(token)


app.add_middleware(SaveContextMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/bootstrap/status")
def bootstrap_status() -> dict:
    return bootstrap.get_status()


@app.post("/api/bootstrap/start")
def bootstrap_start() -> dict:
    return bootstrap.start_warmup()


@app.on_event("startup")
def _warm_on_startup() -> None:
    # Con uvicorn --reload el proceso se reinicia y pierde las cachés: el buscador de jugadores
    # de las ediciones con partidas guardadas se vuelve a preparar en segundo plano.
    bootstrap.start_saved_editions_warmup()


@app.post("/api/editions/{edition}/players/search/warmup")
def search_warmup(edition: int) -> dict:
    """Prepara el buscador de jugadores de la edición en segundo plano (idempotente)."""
    _ensure_edition(edition)
    return bootstrap.start_search_warmup(edition)


@app.get("/api/health")
def health() -> dict:
    config = load_app_config()
    return {
        "status": "ok",
        "appName": config.get("appName"),
        "editions": editions(),
    }


@app.get("/api/editions/{edition}/clubs")
def edition_clubs(edition: int) -> dict:
    _ensure_edition(edition)
    try:
        clubs = data.list_clubs_for_edition(edition)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error

    return {"edition": edition, "count": len(clubs), "clubs": clubs}


@app.get("/api/clubs")
def all_clubs() -> dict:
    clubs = data.list_all_clubs()
    return {"count": len(clubs), "clubs": clubs}


@app.get("/api/editions/{edition}/players/search")
def search_players(
    edition: int,
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    club: str | None = Query(default=None, min_length=1),
    nationality: str | None = Query(default=None),
    position: str | None = Query(default=None),
    position_mode: str = Query(default="or"),
) -> dict:
    _ensure_edition(edition)
    has_filter = bool((nationality and nationality.strip()) or data.parse_positions(position))
    if len(q.strip()) < 2 and not has_filter:
        raise HTTPException(status_code=422, detail="Escribe al menos 2 letras o elige una nacionalidad o posición.")
    try:
        players = data.search_players(edition, q, limit, nationality=nationality, position=position, position_mode=position_mode)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error

    # Con ?club=, cada resultado lleva la viabilidad del fichaje para ese club (mismas reglas que el Mercado).
    if club and club.strip():
        try:
            data.annotate_feasibility(edition, club, players)
        except (FileNotFoundError, ValueError):
            pass

    return {
        "edition": edition,
        "query": q.strip(),
        "count": len(players),
        "players": players,
    }


def _nationality_names(edition: int) -> list[str]:
    """Nacionalidades válidas de la edición (para validar el alta de canteranos)."""
    return [n["name"] for n in data.list_nationalities(edition)]


@app.get("/api/editions/{edition}/nationalities")
def nationalities(edition: int, club: str | None = Query(default=None)) -> dict:
    """Nacionalidades de la edición; con ?club=, primero las que ya hay en tu plantilla."""
    _ensure_edition(edition)
    try:
        items = data.list_nationalities(edition, club)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    return {"edition": edition, "count": len(items), "nationalities": items}


@app.get("/api/editions/{edition}/players")
def players_by_club(
    edition: int,
    club: str = Query(min_length=1),
) -> dict:
    _ensure_edition(edition)
    try:
        players = data.players_for_club(edition, club)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error

    return {
        "edition": edition,
        "club": club.strip(),
        "count": len(players),
        "players": players,
    }


@app.get("/api/editions/{edition}/player-detail/{player_id}")
def player_detail(edition: int, player_id: str) -> dict:
    """Ficha completa (atributos, físico, contrato) de un jugador del CSV de la edición."""
    _ensure_edition(edition)
    try:
        detail = data.player_detail(edition, player_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    if detail is None:
        raise HTTPException(status_code=404, detail="Jugador no encontrado en el dataset de esta edición.")
    return detail


@app.get("/api/clubs/archive")
def archive(club: str = Query(min_length=1)) -> dict:
    timeline = data.club_archive(club.strip())
    present = sum(1 for entry in timeline if entry["summary"]["count"] > 0)
    return {
        "club": club.strip(),
        "presentInEditions": present,
        "totalEditions": len(timeline),
        "timeline": timeline,
    }


@app.get("/api/editions/{edition}/signing-suggestions")
def signing_suggestions(
    edition: int,
    club: str = Query(min_length=1),
    max_value: int | None = Query(default=None, ge=0),
    max_wage: int | None = Query(default=None, ge=0),
    position: str | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    min_age: int | None = Query(default=None, ge=14, le=50),
    max_age: int | None = Query(default=None, ge=14, le=50),
    nat_min: int = Query(default=0, ge=0, le=5),
    nationality: str | None = Query(default=None),
    position_mode: str = Query(default="or"),
) -> dict:
    _ensure_edition(edition)
    try:
        return data.signing_suggestions(
            edition, club.strip(), max_value, max_wage, limit, position,
            min_age=min_age, max_age=max_age, nat_min=nat_min, nationality=nationality, position_mode=position_mode,
        )
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.get("/api/club-location")
def club_location(club: str = Query(min_length=1)) -> dict:
    """Ciudad y coordenadas del club (ligero: sin calcular rivales). Lo usa el fondo del Mapa del club."""
    from .club_relations import infer_club_city, load_city_coords

    name = club.strip()
    city = infer_club_city(name)
    coords = load_city_coords().get(city.casefold()) if city else None
    return {"club": name, "city": city, "lat": coords[0] if coords else None, "lon": coords[1] if coords else None}


@app.get("/api/editions/{edition}/fixture-hints")
def fixture_hints(
    edition: int,
    club: str = Query(min_length=1),
    limit: int = Query(default=24, ge=1, le=100),
) -> dict:
    _ensure_edition(edition)
    try:
        return data.fixture_hints(edition, club.strip(), limit)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.get("/api/editions/{edition}/narrative")
def club_narrative(
    edition: int,
    club: str = Query(min_length=1),
    variant: int = Query(default=0, ge=0),
) -> dict:
    _ensure_edition(edition)
    try:
        result = data.club_narrative(edition, club.strip(), variant=variant)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error
    # Arcos de la partida (clasificación real, goleadores, progresión, retos en peligro) delante.
    ctx = overlay.active()
    if ctx and ctx[0] == edition and ctx[1].casefold() == club.strip().casefold():
        try:
            partida = game_context.storylines(game_context.build(edition, ctx[1], ctx[2]))
            result["storylines"] = partida + list(result.get("storylines") or [])
        except Exception:
            pass
    return result


@app.get("/api/game-context")
def game_context_get(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
) -> dict:
    """Contexto de la partida: clasificación en cada momento, cambios en la plantilla, goleadores,
    los que más juegan y progresan, y las reglas que dan contexto a la historia. Solo lectura."""
    _ensure_edition(edition)
    try:
        return game_context.build(edition, team.strip(), (profileId or "default").strip() or "default")
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/api/editions/{edition}/realism")
def club_realism(
    edition: int,
    club: str = Query(min_length=1),
) -> dict:
    _ensure_edition(edition)
    try:
        return data.club_realism(edition, club.strip())
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


def _ensure_edition(edition: int) -> None:
    if edition not in editions():
        raise HTTPException(status_code=404, detail=f"FIFA {edition} is not configured.")


class CareerSaveStatePayload(BaseModel):
    edition: int
    team: str
    profileId: str
    profileName: str | None = None
    season: int | None = None
    objectives: list[dict] = []
    matches: list[dict] = []
    transactions: list[dict] = []


@app.get("/api/career-saves")
def career_saves_list() -> dict:
    saves = list_all_saves()
    return {"count": len(saves), "saves": saves}


@app.get("/api/career-saves/profiles")
def career_save_profiles(
    edition: int,
    team: str = Query(min_length=1),
) -> dict:
    _ensure_edition(edition)
    profiles = list_profiles(edition, team.strip())
    return {
        "edition": edition,
        "team": team.strip(),
        "count": len(profiles),
        "profiles": profiles,
    }


@app.get("/api/career-saves/state")
def career_save_state(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query(min_length=1),
) -> dict:
    _ensure_edition(edition)
    state = season_goals.load_live_state(edition, team.strip(), profileId.strip())
    return {
        "edition": edition,
        "team": team.strip(),
        "profileId": profileId.strip(),
        "season": state.season,
        "objectives": state.objectives,
        "matches": state.matches,
        "transactions": state.transactions,
    }


class RenewGoalsPayload(BaseModel):
    edition: int
    team: str
    profileId: str


@app.post("/api/career-saves/renew-goals")
def career_save_renew_goals(payload: RenewGoalsPayload = Body(...)) -> dict:
    """Copia a «Mis objetivos» los objetivos de la junta de la temporada actual que falten."""
    _ensure_edition(int(payload.edition))
    try:
        return {"ok": True, **season_goals.renew_for_save(int(payload.edition), payload.team, payload.profileId)}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/career-saves/state")
def career_save_write(payload: CareerSaveStatePayload = Body(...)) -> dict:
    _ensure_edition(int(payload.edition))
    # Si borras del diario un apunte que vino del Editor, su movimiento deja de contar en las reglas.
    try:
        old = load_state(int(payload.edition), payload.team.strip(), payload.profileId.strip())
        kept = {str(t.get("movementId")) for t in payload.transactions or [] if t.get("movementId")}
        gone = {str(t.get("movementId")) for t in old.transactions if t.get("movementId")} - kept
        if gone:
            edited = overlay.load(int(payload.edition), payload.team.strip(), payload.profileId.strip())
            if edited and overlay.drop_movements(edited, gone):
                overlay.store(int(payload.edition), payload.team.strip(), payload.profileId.strip(), edited)
    except Exception:
        pass
    season = int(payload.season) if payload.season is not None else 1
    state = CareerSaveState(
        season=season,
        objectives=payload.objectives or [],
        matches=payload.matches or [],
        transactions=payload.transactions or [],
    )
    save_state(
        edition=int(payload.edition),
        team=payload.team.strip(),
        profile_id=payload.profileId.strip(),
        profile_name=payload.profileName or payload.profileId.strip(),
        state=state,
    )
    return {"ok": True}


class SaveCopyPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    action: str  # save | load
    copyId: str | None = None


@app.get("/api/save-copies")
def save_copies_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    """Las 3 copias más nuevas de la partida y las automáticas: la de la última carga y las previas a cada paso."""
    return save_copies.listing(*_save_key(edition, team, profileId))


@app.post("/api/save-copies")
def save_copies_post(payload: SaveCopyPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    try:
        if payload.action == "save":
            return save_copies.save(*key)
        if payload.action == "load":
            return save_copies.load(*key, payload.copyId or "")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    raise HTTPException(status_code=400, detail="Acción no válida (save o load).")


@app.get("/api/editions/{edition}/all-players")
def list_all_players(edition: int) -> list[dict]:
    _ensure_edition(edition)
    try:
        return data.list_all_players_in_edition(edition)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.get("/api/editions/{edition}/random-club")
def random_club(edition: int) -> dict:
    _ensure_edition(edition)
    try:
        return data.random_club(edition)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.get("/api/editions/{edition}/random-player")
def random_player(edition: int) -> dict:
    _ensure_edition(edition)
    try:
        return data.random_player(edition)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.get("/api/genai/status")
def genai_status() -> dict:
    return genai.check_status()


@app.post("/api/genai/model")
def genai_model(payload: dict = Body(...)) -> dict:
    """Cambia el modelo de Ollama que usan todas las funciones de IA y devuelve el estado nuevo."""
    try:
        return genai.set_model(str(payload.get("model") or ""))
    except ConnectionError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


class GenAiEnhancePayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    scope: str = "temporada"
    maxValue: int | None = None
    maxWage: int | None = None
    position: str | None = None
    playerId: str | None = None
    situation: str | None = None
    # Filtros del Mercado para el Director deportivo.
    positionMode: str | None = None
    nationality: str | None = None
    minAge: int | None = None
    maxAge: int | None = None
    natMin: int | None = None
    includeImprobable: bool = False
    excludeFree: bool = False
    useAi: bool = True  # Director deportivo: False = plan automático sin Ollama
    excludeIds: list[str] | None = None  # Director: jugadores ya mostrados («+ Generar más»)


@app.post("/api/genai/enhance")
def genai_enhance(payload: GenAiEnhancePayload = Body(...)) -> dict:
    _ensure_edition(int(payload.edition))
    token = None
    if overlay.active() is None:
        token = overlay.set_active((int(payload.edition), payload.team.strip(), (payload.profileId or "default").strip() or "default"))
    try:
        result = genai.enhance(
            edition=int(payload.edition),
            club=payload.team.strip(),
            profile_id=(payload.profileId or "").strip() or None,
            scope=(payload.scope or "temporada").strip().lower(),
            max_value=int(payload.maxValue) if payload.maxValue is not None else None,
            max_wage=int(payload.maxWage) if payload.maxWage is not None else None,
            position=(payload.position or "").strip() or None,
            player_id=(payload.playerId or "").strip() or None,
            situation=payload.situation,
            filters={
                "positionMode": payload.positionMode, "nationality": payload.nationality,
                "minAge": payload.minAge, "maxAge": payload.maxAge, "natMin": payload.natMin,
                "includeImprobable": payload.includeImprobable, "excludeFree": payload.excludeFree, "useAi": payload.useAi,
                "excludeIds": payload.excludeIds or [],
            },
        )
    except ConnectionError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    finally:
        if token is not None:
            overlay.reset_active(token)
    # Se guarda como última ejecución de esa parte (se ve al volver al Despacho IA).
    try:
        tool_key = "director_auto" if result.get("tool") == "director" and result.get("source") == "auto" else (payload.scope or "temporada").strip().lower()
        if payload.excludeIds and result.get("tool") == "director":
            # «Generar más»: se suman a los que ya había en el informe guardado.
            old = ai_jobs.load_cache(int(payload.edition), payload.team.strip(), (payload.profileId or "default").strip() or "default")["results"].get(tool_key) or {}
            have = {str(p.get("id")) for p in result.get("fichajes") or []}
            result["newCount"] = len(result.get("fichajes") or [])
            result["fichajes"] = [p for p in old.get("fichajes") or [] if str(p.get("id")) not in have] + list(result.get("fichajes") or [])
        ai_jobs.record_result(int(payload.edition), payload.team.strip(), payload.profileId, tool_key, result)
    except Exception:
        pass
    return result




# --------------------------------------------------------------------------------------
# Editor de plantilla (solo afecta a la partida guardada)
# --------------------------------------------------------------------------------------

class SquadEditorPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    action: str
    playerId: str | None = None
    changes: dict | None = None
    # «Guardar todo»: {id del jugador: cambios}.
    updates: dict[str, dict] | None = None
    reason: str | None = None
    maxTransfer: int | None = None
    maxWage: int | None = None
    renewIds: list[str] | None = None
    kind: str | None = None
    fee: int | None = None
    adjustBudget: bool = True
    boardMet: bool | None = None
    wage: int | None = None
    loanSeasons: int | None = None
    wageBudget: int | None = None
    youth: dict | None = None
    extraSlot: bool = False
    extraSlots: int | None = None
    squadRole: str | None = None
    # Años de contrato al fichar (el Editor lo convierte en el año en que acaba).
    contractYears: int | None = None
    # Mercado de invierno: "auto" (media temporada de progresión), "manual" (valor total a mano) o "none".
    valueMode: str | None = None
    squadValue: int | None = None
    # Cierre de ventana/temporada: clasificación y top 5 (opcional).
    checkpoint: dict | None = None
    checkpointId: str | None = None
    marketEvolution: bool | None = None
    # Vista previa de invierno corregida a mano: {id: {overall, value}}.
    playerValues: dict | None = None
    # Revisión de mercado entre ventanas: «repeat» refresca una revisión ya hecha (sin sucesos nuevos).
    repeat: bool = False
    # «Progresión automática» de medias al llegar a cada mercado (acción «progression»).
    autoProgression: bool | None = None


def _rules_summary(edition: int, team: str) -> dict:
    state = data.rules_state(edition, team)
    return {
        "activeCount": state["activeCount"],
        "violations": state["violations"],
        "warnings": state["warnings"],
        "global": state["settings"]["global"],
        "mode": state.get("modeLabel"),
        "board": next(
            (
                {"cut": r["levels"][r["level"]]["value"], "level": r["levelLabel"]}
                for r in state["rules"]
                if r["id"] == "junta" and r.get("active")
            ),
            None,
        ),
        "renewalAge": next(
            (r["levels"][r["level"]]["value"] for r in state["rules"] if r["id"] == "renovaciones" and r.get("active")),
            None,
        ),
        # Fichajes de la temporada con el mismo cálculo que la sección Reglas.
        "arrivals": state.get("market", {}).get("arrivals"),
        "maxArrivals": state.get("market", {}).get("maxArrivals"),
        "extraSlots": state.get("market", {}).get("extraSlots", 0),
        # «Vender a tus estrellas»: múltiplo del valor a partir del cual aceptas una oferta.
        "sellMult": next(
            (r["levels"][r["level"]]["value"] for r in state["rules"] if r["id"] == "vender" and r.get("active")),
            None,
        ),
    }


def _squad_editor_view(edition: int, team: str, profile: str) -> dict:
    token = overlay.set_active((edition, team, profile))
    try:
        edited = overlay.load(edition, team, profile)
        base = data.club_baseline(edition, team)
        from . import realism

        start = realism.season_start_year(edition)
        players = base["players"]
        for player in players:
            player["contractStatus"] = realism.contract_status(player, edition)
        checkpoints = season_log.load(edition, team, profile)
        # Retos en peligro y masa salarial (total frente a la máxima que permiten las reglas).
        try:
            real = data.club_realism(edition, team)
            risk = (real.get("rules") or {}).get("risk")
            wage = game_context.wage_bill(real, players)
        except Exception:
            risk, wage = None, None
        return {
            "edition": edition,
            "team": team,
            "profileId": profile,
            "edited": edited is not None,
            "season": f"{start}/{str(start + 1)[-2:]}",
            "seasonOffset": int((edited or {}).get("seasonOffset") or 0),
            "players": players,
            "best11": base["best11"],
            "prestige": base["prestige"],
            "budget": base["budget"],
            "customBudget": (edited or {}).get("budget"),
            "log": ((edited or {}).get("log") or [])[:40],
            "movements": overlay.season_movements(edited),
            "rules": _rules_summary(edition, team),
            "marketRules": realism.market_rules(base["prestige"], base["league"], base["budget"], base["topWage"]),
            "lastAdvance": (edited or {}).get("lastAdvance"),
            "updatedAt": (edited or {}).get("updatedAt"),
            # Ventana abierta (verano / invierno), mercado que evoluciona y cierres apuntados.
            "window": overlay.current_window(edited),
            "windowLabel": overlay.WINDOW_LABELS[overlay.current_window(edited)],
            # Con qué momento se guardará «Guardar solo el cierre» (mitad o final de temporada).
            "checkpointMoment": _checkpoint_moment(edition, team, profile, edited),
            "lastWinter": (edited or {}).get("lastWinter"),
            "marketEvolution": (edited or {}).get("marketEvolution") is not False,
            "marketSteps": overlay.steps_for_payload(edited),
            "squadValue": sum(int(p.get("value") or 0) for p in players),
            "checkpoints": checkpoints[:20],
            "leagueTable": _ordered_league_table(edition, team, checkpoints),
            # Copas y competición continental con su nombre oficial de esta temporada (cierre de temporada).
            "competitions": competitions.for_club(edition, team, start),
            "risk": risk,
            "wageBill": wage,
            # Revisión de mercado entre ventanas (octubre y marzo) y progresión automática de medias.
            "marketReview": market_review.review_view(edited, start, risk),
            "autoProgression": overlay.auto_progression(edited),
        }
    finally:
        overlay.reset_active(token)


def _ordered_league_table(edition: int, team: str, checkpoints: list[dict]) -> list[dict]:
    """Clubes de tu liga para ordenar la clasificación: en el último orden que apuntaste o, si no,
    en el previsto por media del once ideal. Los clubes nuevos van al final."""
    table = [{"club": club, "best11": ovr} for club, ovr in (data.league_rank(edition, team) or {}).get("table", [])]
    if not table:
        return []
    last = season_log.last_standings(checkpoints)
    if not last:
        return table
    order = {club.casefold(): i for i, club in enumerate(last)}
    return sorted(table, key=lambda row: order.get(row["club"].casefold(), len(order) + table.index(row)))


@app.get("/api/squad-editor")
def squad_editor_get(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
) -> dict:
    _ensure_edition(edition)
    return _squad_editor_view(edition, team.strip(), (profileId or "default").strip() or "default")


@app.get("/api/ages-history")
def ages_history_get(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
) -> dict:
    """Edad de la plantilla en cada periodo simulado (verano a 1 de agosto, invierno a 1 de enero).

    Incluye el periodo actual calculado al momento, aunque todavía no se haya guardado nada en él."""
    _ensure_edition(edition)
    team, profile = team.strip(), (profileId or "default").strip() or "default"
    history = ages.load_history(edition, team, profile)
    current = overlay.load(edition, team, profile)
    return {**history, "current": ages.current_period(current) if current else None}


@app.get("/api/season-review")
def season_review_get(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
    reviewId: str | None = Query(None),
) -> dict:
    """Resumen de cierre de temporada: el pendiente de ver (pop-up), uno concreto o el último."""
    key = _save_key(edition, team, profileId)
    return {
        "pending": season_review.pending(*key),
        "review": season_review.get(*key, reviewId) if reviewId else None,
        "latest": season_review.get(*key) if not reviewId else None,
        "index": season_review.index(*key),
    }


@app.get("/api/season-close")
def season_close_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    """Preguntas de cierre de temporada: lo que la app no puede comprobar (pop-ups antes del resumen)."""
    return season_close.questions(*_save_key(edition, team, profileId))


class SeasonCloseAnswerPayload(BaseModel):
    edition: int
    team: str
    profileId: str = "default"
    key: str
    verdict: str  # yes | partial | no


@app.post("/api/season-close/answer")
def season_close_answer(payload: SeasonCloseAnswerPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    try:
        return season_close.answer(*key, payload.key, payload.verdict)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


class SeasonReviewSeenPayload(BaseModel):
    edition: int
    team: str
    profileId: str = "default"
    reviewId: str


@app.post("/api/season-review/seen")
def season_review_seen(payload: SeasonReviewSeenPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    return {"ok": True, "marked": season_review.mark_seen(*key, payload.reviewId)}


def _bump_saved_season(edition: int, team: str, profile: str) -> None:
    try:
        state = load_state(edition, team, profile)
        name = next((p["profileName"] for p in list_profiles(edition, team) if p["profileId"] == profile), profile)
        save_state(
            edition, team, profile, name,
            CareerSaveState(season=state.season + 1, objectives=state.objectives, matches=state.matches, transactions=state.transactions),
        )
    except Exception:
        pass


def _adjust_wage(edition: int, team: str, profile: str, current: dict, delta: int) -> None:
    """Salario disponible (€/semana): fichar resta el sueldo y vender/ceder/dejar salir lo suma."""
    budget = dict(current.get("budget") or {})
    if budget.get("maxWage") is None:
        token = overlay.set_active((edition, team, profile))
        try:
            budget["maxWage"] = int(data.club_baseline(edition, team)["budget"]["maxWage"])
        finally:
            overlay.reset_active(token)
    budget["maxWage"] = int(budget["maxWage"]) + int(delta)
    budget.pop("wageBudget", None)
    budget.pop("wageBudgetFromZero", None)
    current["budget"] = budget


def _adjust_budget(edition: int, team: str, profile: str, current: dict, delta: int) -> None:
    """Fichar resta del presupuesto y vender suma, como en el modo carrera."""
    budget = dict(current.get("budget") or {})
    if budget.get("maxTransfer") is None:
        token = overlay.set_active((edition, team, profile))
        try:
            budget["maxTransfer"] = int(data.club_baseline(edition, team)["budget"]["maxTransfer"])
        finally:
            overlay.reset_active(token)
    # Sin tope en 0: así fichar y vender (o borrar un apunte) siempre cuadra con la suma de movimientos.
    budget["maxTransfer"] = int(budget["maxTransfer"]) + int(delta)
    current["budget"] = budget


def _contract_year(edition: int, team: str, profile: str, years) -> int | None:
    """Años de contrato desde ahora -> año en que acaba (None si no se indican)."""
    if years in (None, ""):
        return None
    token = overlay.set_active((edition, team, profile))
    try:
        from . import realism

        start = realism.season_start_year(edition)
    finally:
        overlay.reset_active(token)
    return start + max(1, min(6, int(years)))


def _record_transaction(edition: int, team: str, profile: str, action: str, payload, player: dict, movement_id: str | None = None) -> None:
    """Apunta el movimiento en el diario de fichajes de la partida (sección Plantilla)."""
    try:
        import uuid

        kind = "youth" if action == "academy_promote" else payload.kind or ("signing" if action in ("add", "fictional") else "exit")
        tx_type = {
            "signing": "signing", "free_in": "signing", "loan_in": "loan_in", "youth": "signing",
            "loan_out": "loan_out", "sale": "exit", "exit": "exit", "release": "exit",
        }.get(kind, "signing" if action in ("add", "fictional") else "exit")
        detail = {
            "signing": f"Llega desde {player.get('joinedFrom') or '?'}",
            "free_in": "Llega libre",
            "loan_in": f"Cedido por {player.get('joinedFrom') or '?'}",
            "sale": "Vendido",
            "exit": "Sale del club",
            "release": "Contrato rescindido",
            "loan_out": "Sale cedido",
            "youth": "Sube de la cantera al primer equipo",
        }.get(kind, "")
        fee_amount = int(player.get("promotionFee") or 0) if kind == "youth" else int(payload.fee or 0)
        fee = f"{fee_amount:,} €".replace(",", ".") if fee_amount else ""
        wage = f"{int(player.get('wage') or 0):,} €".replace(",", ".") if player.get("wage") else ""
        current = overlay.load(edition, team, profile)
        if overlay.current_window(current) == "winter":
            detail = f"{detail} · mercado de invierno" if detail else "Mercado de invierno"
        state = load_state(edition, team, profile)
        name = next((p["profileName"] for p in list_profiles(edition, team) if p["profileId"] == profile), profile)
        tx = {
            "id": f"tx-{uuid.uuid4().hex[:10]}",
            "playerName": player.get("name") or "",
            "type": tx_type,
            "details": detail,
            "fee": fee,
            "wage": wage,
            "season": state.season,
            **({"movementId": movement_id} if movement_id else {}),
        }
        save_state(
            edition, team, profile, name,
            CareerSaveState(season=state.season, objectives=state.objectives, matches=state.matches, transactions=[tx, *state.transactions]),
        )
    except Exception:
        pass


def _run_market_review(edition: int, team: str, profile: str, current: dict, repeat: bool) -> dict:
    """Marca la revisión del periodo con el contexto de la partida activo y devuelve su resumen."""
    token = overlay.set_active((edition, team, profile))
    try:
        try:
            players = transfer_report.shortlist(edition, team, profile)["players"]
        except Exception:
            players = []
        changes = market_review.shortlist_changes(current, players)
        try:
            risk = (data.club_realism(edition, team).get("rules") or {}).get("risk") or {}
        except Exception:
            risk = {}
    finally:
        overlay.reset_active(token)
    extra = {
        # Antes / Ahora de la preselección desde el último cambio de mercado (solo lo que cambió).
        "shortlistChanges": [
            {"id": c["id"], "name": c.get("name"), "since": c.get("since"),
             "fields": [{"label": f["label"], "before": f["before"], "now": f["now"]} for f in c["fields"]]}
            for c in changes
        ],
        "risk": {
            "failing": [{"id": r.get("id"), "title": r.get("title")} for r in risk.get("failing") or []],
            "atRisk": [{"id": r.get("id"), "title": r.get("title")} for r in risk.get("atRisk") or []],
        },
    }
    return overlay.run_review(current, extra, repeat=repeat)


@app.post("/api/squad-editor")
def squad_editor_post(payload: SquadEditorPayload = Body(...)) -> dict:
    edition = int(payload.edition)
    _ensure_edition(edition)
    team = payload.team.strip()
    profile = (payload.profileId or "default").strip() or "default"
    action = (payload.action or "").strip().lower()

    # Pasos sin vuelta atrás: antes se guarda sola una copia. Si no se puede, no se da el paso.
    step_copy = None
    if action in save_copies.STEP_LABEL:
        try:
            step_copy = save_copies.before_step(edition, team, profile, action)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    if action == "reset":
        overlay.delete(edition, team, profile)
        save_copies.step_done(edition, team, profile)
        return {"ok": True, "stepCopy": bool(step_copy), "view": _squad_editor_view(edition, team, profile)}

    current = overlay.load(edition, team, profile)
    if current is None:
        current = overlay.materialize(edition, team, profile, data.base_players_for_club(edition, team))
    current = {**current, "players": [dict(p) for p in current.get("players") or []]}

    result: dict = {}
    try:
        if action == "update":
            result["player"] = overlay.update_player(current, payload.playerId or "", payload.changes or {})
        elif action == "update_many":
            result["players"] = overlay.update_players(current, payload.updates or {})
        elif action == "remove":
            result["player"] = overlay.remove_player(
                current, payload.playerId or "", payload.reason or "", payload.kind or "exit", int(payload.fee or 0),
                extra_slot=bool(payload.extraSlot),
            )
        elif action == "slots":
            overlay.set_extra_slots(current, payload.extraSlots)
        elif action == "add":
            token = overlay.set_active(None)
            try:
                # El jugador tal como está en el mercado de tu partida (edad, media y valor de ahora).
                record = data._player_records_for_ids(
                    edition, {str(payload.playerId or "")}, steps=overlay.steps_for_payload(current),
                ).get(str(payload.playerId or ""))
            finally:
                overlay.reset_active(token)
            if not record:
                raise ValueError("Jugador no encontrado en esta edición")
            meta: dict = {}
            token = overlay.set_active((edition, team, profile))
            try:
                feas = data.assess_record(edition, team, record)
                meta = {"verdict": feas.get("verdict"), "estimatedFee": int(feas.get("estimatedFee") or 0)}
            except Exception:
                meta = {}
            finally:
                overlay.reset_active(token)
            result["player"] = overlay.add_player(
                current, record, team, payload.kind or "signing", int(payload.fee or 0), meta,
                wage=payload.wage, loan_seasons=payload.loanSeasons, role=payload.squadRole,
                contract=_contract_year(edition, team, profile, payload.contractYears),
            )
        elif action == "fictional":
            fict = overlay.check_youth_fields(payload.youth or {}, _nationality_names(edition), data.fold_text)
            fict["loanSeasons"] = payload.loanSeasons
            fict["squadRole"] = payload.squadRole or fict.get("squadRole")
            fict["contract"] = _contract_year(edition, team, profile, payload.contractYears)
            result["player"] = overlay.add_fictional(
                current, fict, team, data._estimate_value, payload.kind or "signing", int(payload.fee or 0),
            )
        elif action == "budget":
            overlay.set_budget(current, payload.maxTransfer, payload.maxWage, payload.wageBudget)
        elif action == "youth":
            youth = overlay.check_youth_fields(payload.youth or {}, _nationality_names(edition), data.fold_text)
            result["player"] = overlay.add_youth(current, youth, team, data._estimate_value)
        elif action == "academy_add":
            youth = overlay.check_youth_fields(payload.youth or {}, _nationality_names(edition), data.fold_text)
            result["academyPlayer"] = overlay.academy_add(current, youth)
        elif action == "academy_update":
            result["academyPlayer"] = overlay.academy_update(
                current, payload.playerId or "", payload.changes or {}, _nationality_names(edition), data.fold_text,
            )
        elif action == "academy_remove":
            result["academyPlayer"] = overlay.academy_remove(current, payload.playerId or "")
        elif action == "academy_promote":
            token = overlay.set_active((edition, team, profile))
            try:
                from . import realism

                start = realism.season_start_year(edition)
            finally:
                overlay.reset_active(token)
            years = int((payload.youth or {}).get("contractYears") or 3)
            result["player"] = overlay.promote_youth(
                current, payload.playerId or "", team, data._estimate_value,
                payload.fee, payload.wage, start + max(1, min(5, years)), payload.squadRole,
            )
        elif action == "winter":
            token = overlay.set_active((edition, team, profile))
            try:
                from . import realism

                start = realism.season_start_year(edition)
                squad_now = data.players_for_club(edition, team)
                market_review.capture_ref(edition, team, profile, current, "Antes del mercado de invierno")
            finally:
                overlay.reset_active(token)
            entry = season_log.clean(payload.checkpoint, team, squad_now, competitions.for_club(edition, team, start))
            result["summary"] = overlay.open_winter(
                current, start, data._estimate_value, (payload.valueMode or "auto").strip().lower(), payload.squadValue,
                player_values=payload.playerValues,
            )
            if payload.marketEvolution is not None:
                overlay.set_market_evolution(current, payload.marketEvolution)
            if entry:
                result["checkpoint"] = season_log.add(
                    edition, team, profile, entry, moment="winter",
                    season_offset=int(current.get("seasonOffset") or 0), season_label=result["summary"]["season"],
                )
        elif action == "winter_preview":
            # Solo calcula: no se guarda nada.
            token = overlay.set_active((edition, team, profile))
            try:
                from . import realism

                start = realism.season_start_year(edition)
            finally:
                overlay.reset_active(token)
            return {"ok": True, "preview": overlay.winter_preview(current, start, data._estimate_value)}
        elif action == "market":
            overlay.set_market_evolution(current, bool(payload.marketEvolution))
        elif action == "progression":
            overlay.set_auto_progression(current, True if payload.autoProgression is None else payload.autoProgression)
        elif action == "review":
            # Revisión de mediados de periodo (octubre / marzo): solo deja una marca. No cambia la ventana,
            # las medias ni los contadores de temporada, y no bloquea ningún movimiento.
            result["review"] = _run_market_review(edition, team, profile, current, bool(payload.repeat))
        elif action == "checkpoint":
            # Guardar (o corregir) el cierre de la ventana abierta sin cambiar de ventana.
            token = overlay.set_active((edition, team, profile))
            try:
                from . import realism

                start = realism.season_start_year(edition)
                squad_now = data.players_for_club(edition, team)
            finally:
                overlay.reset_active(token)
            entry = season_log.clean(payload.checkpoint, team, squad_now, competitions.for_club(edition, team, start))
            if not entry:
                raise ValueError("No hay nada que guardar: ordena la clasificación o apunta algún jugador")
            result["checkpoint"] = season_log.add(
                edition, team, profile, entry,
                moment=_checkpoint_moment(edition, team, profile, current),
                season_offset=int(current.get("seasonOffset") or 0), season_label=f"{start}/{str(start + 1)[-2:]}",
            )
        elif action == "checkpoint_delete":
            if not season_log.remove(edition, team, profile, str(payload.checkpointId or "")):
                raise ValueError("Ese cierre ya no existe")
        elif action == "advance":
            token = overlay.set_active((edition, team, profile))
            try:
                from . import realism

                ending = realism.season_start_year(edition)
                squad_now = data.players_for_club(edition, team)
                market_review.capture_ref(edition, team, profile, current, "Antes del mercado de verano")
            finally:
                overlay.reset_active(token)
            entry = season_log.clean(payload.checkpoint, team, squad_now, competitions.for_club(edition, team, ending))
            if entry:
                result["checkpoint"] = season_log.add(
                    edition, team, profile, entry, moment="end",
                    season_offset=int(current.get("seasonOffset") or 0), season_label=f"{ending}/{str(ending + 1)[-2:]}",
                )
            token = overlay.set_active((edition, team, profile))
            try:
                from . import realism

                start = realism.season_start_year(edition)
            finally:
                overlay.reset_active(token)
            settings = rules_engine.load_settings(edition, team, profile)
            # Foto de la temporada que se cierra (para el pop-up de cierre), antes de tocar la plantilla.
            try:
                season_goals.freeze_for_save(edition, team, profile)
            except Exception:  # nunca impide pasar de temporada
                pass
            closing = season_review.capture_closing(edition, team, profile, current)
            result["summary"] = overlay.advance_season(
                current, start, data._estimate_value, {str(i) for i in payload.renewIds or []},
                short_renewal_age=rules_engine.renewal_age_limit(settings),
            )
            overlay.age_academy(current)
            cut = rules_engine.board_cut(settings)
            if payload.boardMet is False and cut > 0:
                token = overlay.set_active((edition, team, profile))
                try:
                    now = int(data.club_baseline(edition, team)["budget"]["maxTransfer"])
                finally:
                    overlay.reset_active(token)
                budget = dict(current.get("budget") or {})
                new_budget = int(now * (1 - cut))
                budget["maxTransfer"] = new_budget
                current["budget"] = budget
                result["summary"]["boardPenalty"] = {"cut": cut, "from": now, "to": new_budget}
                overlay._log(current, f"La junta recorta el presupuesto un {int(cut * 100)}% por no cumplir objetivos")
            try:
                result["review"] = season_review.record(
                    edition, team, profile, closing, result["summary"], current, {"boardMet": payload.boardMet},
                )
            except Exception:  # el resumen nunca debe impedir pasar de temporada
                result["review"] = None
        else:
            raise ValueError(f"Acción desconocida: {action}")
    except ValueError as error:
        save_copies.step_failed(edition, team, profile, step_copy)
        raise HTTPException(status_code=400, detail=str(error)) from error

    # Fuera de ventana (ya hecha la revisión del periodo) solo se avisa: nunca se bloquea, porque la app no
    # puede saber si hay agentes libres. Fichajes, ventas y cesiones se registran igual.
    if action in ("add", "fictional", "remove") and overlay.outside_window(current):
        move_kind = payload.kind or ("signing" if action in ("add", "fictional") else "exit")
        if move_kind in ("signing", "loan_in", "sale", "loan_out"):
            result["warning"] = "Fuera de ventana: solo agentes libres"
    fee_delta = wage_delta = 0
    if action in ("add", "remove", "fictional") and payload.fee and payload.adjustBudget:
        fee_delta = -int(payload.fee) if action in ("add", "fictional") else int(payload.fee)
        _adjust_budget(edition, team, profile, current, fee_delta)
    # Subir un canterano cuesta lo que pongas (25.000 € por defecto) y se paga del presupuesto.
    if action == "academy_promote" and payload.adjustBudget:
        promo_fee = int((result.get("player") or {}).get("promotionFee") or 0)
        if promo_fee:
            fee_delta = -promo_fee
            _adjust_budget(edition, team, profile, current, fee_delta)
    # Salario disponible: el sueldo de quien llega se resta y el de quien se va se suma.
    if action in ("add", "remove", "youth", "fictional", "academy_promote") and payload.adjustBudget:
        wage = int((result.get("player") or {}).get("wage") or 0)
        if wage:
            wage_delta = -wage if action in ("add", "youth", "fictional", "academy_promote") else wage
            _adjust_wage(edition, team, profile, current, wage_delta)
    if action in ("add", "remove", "fictional", "academy_promote") and current.get("movements"):
        # Se apunta en el movimiento lo que tocó al presupuesto (0 si no lo tocó): así las reglas
        # reconstruyen el presupuesto inicial bien y se deshace si borras su apunte del diario.
        current["movements"][0]["budgetFee"] = fee_delta
        current["movements"][0]["budgetWage"] = wage_delta
    overlay.store(edition, team, profile, current)
    if step_copy:
        result["stepCopy"] = True
        save_copies.step_done(edition, team, profile)
    if action in ("add", "remove", "fictional", "academy_promote"):
        latest = (current.get("movements") or [{}])[0]
        _record_transaction(edition, team, profile, action, payload, result.get("player") or {}, latest.get("mid"))
    if action == "advance":
        _bump_saved_season(edition, team, profile)
        # Retos del club logrados en la temporada que se cierra (puntos de Junta y Afición, una sola vez).
        try:
            result["clubFeats"] = club_challenges.settle(edition, team, profile, int(current.get("seasonOffset") or 0) - 1)
        except Exception:  # nunca impide pasar de temporada
            result["clubFeats"] = []
        # Objetivos de la junta de la temporada nueva en «Mis objetivos» (los viejos quedan de historial).
        try:
            result["boardGoals"] = season_goals.renew_for_save(edition, team, profile)
        except Exception:  # nunca impide pasar de temporada
            result["boardGoals"] = None
    if action in ("winter", "advance", "checkpoint", "remove", "add", "fictional", "update", "update_many", "budget", "review"):
        # Bandeja del despacho: revisa cierres, promesas y ventas en segundo plano.
        _inbox_sync_later(edition, team, profile)
    if action.startswith("academy_"):
        return {"ok": True, **result, "academy": _academy_view(edition, team, profile)}
    return {"ok": True, **result, "view": _squad_editor_view(edition, team, profile)}


def _academy_view(edition: int, team: str, profile: str) -> dict:
    """Página de cantera: juveniles apuntados, sub-21 del primer equipo, la regla de cantera
    y el presupuesto/salario disponibles (los mismos que muestra el Editor)."""
    view = _squad_editor_view(edition, team, profile)
    edited = overlay.load(edition, team, profile)
    budget = dict(view.get("budget") or {})
    young = [p for p in view["players"] if 0 < int(p.get("age") or 0) <= overlay.ACADEMY_MAX_AGE]
    rule = None
    token = overlay.set_active((edition, team, profile))
    try:
        state = data.rules_state(edition, team)
        rule = next(
            (
                {
                    "active": bool(r.get("active")),
                    "level": r.get("levelLabel"),
                    "min": r["levels"][r["level"]]["value"],
                    "status": r.get("status"),
                }
                for r in state["rules"] if r["id"] == "cantera"
            ),
            None,
        )
    except Exception:
        rule = None
    finally:
        overlay.reset_active(token)
    moves = view.get("movements") or {}
    return {
        "edition": edition,
        "team": team,
        "profileId": profile,
        "season": view["season"],
        "window": view.get("window"),
        "windowLabel": view.get("windowLabel"),
        "academy": overlay.academy_players(edited),
        "maxAge": overlay.ACADEMY_MAX_AGE,
        "defaults": {"fee": overlay.PROMOTION_FEE, "wage": overlay.PROMOTION_WAGE, "contractYears": 3, "role": "Promesa"},
        "budget": {"maxTransfer": budget.get("maxTransfer"), "maxWage": budget.get("maxWage")},
        "firstTeamYoung": [
            {k: p.get(k) for k in ("id", "name", "positions", "age", "overall", "potential", "wage", "fromAcademy", "squadRole")}
            for p in sorted(young, key=lambda x: (int(x.get("age") or 0), -int(x.get("potential") or 0)))
        ],
        "rule": rule,
        "promotions": moves.get("promotions") or [],
        "promotionCost": moves.get("promotionCost") or 0,
    }


@app.get("/api/academy")
def academy_get(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
) -> dict:
    _ensure_edition(edition)
    return _academy_view(edition, team.strip(), (profileId or "default").strip() or "default")



# --------------------------------------------------------------------------------------
# IA en segundo plano
# --------------------------------------------------------------------------------------

class AiBackgroundPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    force: bool = False


@app.post("/api/genai/background")
def genai_background_start(payload: AiBackgroundPayload = Body(...)) -> dict:
    _ensure_edition(int(payload.edition))
    return ai_jobs.start(int(payload.edition), payload.team.strip(), payload.profileId or "default", force=payload.force)


@app.get("/api/genai/background")
def genai_background_status(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
) -> dict:
    _ensure_edition(edition)
    return ai_jobs.background_status(edition, team.strip(), profileId or "default")



# --------------------------------------------------------------------------------------
# Dificultad de las reglas
# --------------------------------------------------------------------------------------

class RulesSettingsPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    global_: str | None = None
    custom: bool | None = None
    overrides: dict | None = None
    off: list[str] | None = None


@app.get("/api/rules-settings")
def rules_settings_get(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
) -> dict:
    _ensure_edition(edition)
    return rules_engine.load_settings(edition, team.strip(), profileId or "default")


@app.post("/api/rules-settings")
def rules_settings_post(payload: dict = Body(...)) -> dict:
    edition = int(payload.get("edition"))
    _ensure_edition(edition)
    team = str(payload.get("team") or "").strip()
    profile = str(payload.get("profileId") or "default").strip() or "default"
    if not team:
        raise HTTPException(status_code=400, detail="Falta el club")
    current = rules_engine.load_settings(edition, team, profile)
    if payload.get("global") in rules_engine.LEVEL_LABEL:
        current["global"] = payload["global"]
    if "custom" in payload:
        current["custom"] = bool(payload["custom"])
    if "overrides" in payload and isinstance(payload["overrides"], dict):
        current["overrides"] = payload["overrides"]
    if "off" in payload and isinstance(payload["off"], list):
        current["off"] = [str(x) for x in payload["off"]]
    if "on" in payload and isinstance(payload["on"], list):
        current["on"] = [str(x) for x in payload["on"]]
    if "values" in payload and isinstance(payload["values"], dict):
        # {reto: {campo: número}} añade o cambia; {reto: null} vuelve al valor del nivel.
        values = dict(current.get("values") or {})
        for rule_id, fields in payload["values"].items():
            if fields:
                values[str(rule_id)] = fields
            else:
                values.pop(str(rule_id), None)
        current["values"] = values
    if "story" in payload:
        current["story"] = payload["story"] or None
    saved = rules_engine.save_settings(edition, team, profile, current)
    token = overlay.set_active((edition, team, profile))
    try:
        state = data.rules_state(edition, team)
    finally:
        overlay.reset_active(token)
    return {"settings": saved, "rules": state}


class ClubChallengesPayload(BaseModel):
    edition: int
    team: str
    profileId: str = "default"
    duty: bool | None = None  # activar o quitar el deber
    feat: str | None = None  # id de la hazaña
    active: bool = False


@app.get("/api/club-challenges")
def club_challenges_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    """Retos del club: estatus, deber y temporadas épicas según su historia real."""
    _ensure_edition(edition)
    return club_challenges.view(*_save_key(edition, team, profileId))


@app.post("/api/club-challenges")
def club_challenges_post(payload: ClubChallengesPayload = Body(...)) -> dict:
    _ensure_edition(payload.edition)
    key = _save_key(payload.edition, payload.team, payload.profileId)
    try:
        return club_challenges.update(*key, duty_on=payload.duty, feat=payload.feat, active=payload.active)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/challenge-summary")
def challenge_summary_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    _ensure_edition(edition)
    return challenge_ai.status(edition, team.strip(), profileId or "default")


@app.post("/api/challenge-summary")
def challenge_summary_post(payload: dict = Body(...)) -> dict:
    edition = int(payload.get("edition"))
    _ensure_edition(edition)
    team = str(payload.get("team") or "").strip()
    if not team:
        raise HTTPException(status_code=400, detail="Falta el club")
    profile = str(payload.get("profileId") or "default").strip() or "default"
    try:
        return challenge_ai.generate(edition, team, profile)
    except ConnectionError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


# --------------------------------------------------------------------------------------
# Chat de la carrera
# --------------------------------------------------------------------------------------

class CareerChatPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    question: str | None = None
    action: str | None = None  # "clear" borra la conversación


@app.get("/api/career-chat")
def career_chat_get(
    edition: int,
    team: str = Query(min_length=1),
    profileId: str = Query("default"),
) -> dict:
    _ensure_edition(edition)
    profile = (profileId or "default").strip() or "default"
    return {"messages": career_chat.load_messages(edition, team.strip(), profile)}


@app.post("/api/career-chat")
def career_chat_post(payload: CareerChatPayload = Body(...)) -> dict:
    edition = int(payload.edition)
    _ensure_edition(edition)
    team = payload.team.strip()
    profile = (payload.profileId or "default").strip() or "default"
    if (payload.action or "").strip().lower() == "clear":
        career_chat.clear(edition, team, profile)
        return {"messages": []}
    token = overlay.set_active((edition, team, profile))
    try:
        return career_chat.ask(edition, team, profile, payload.question or "")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    finally:
        overlay.reset_active(token)


# --------------------------------------------------------------------------------------
# Preselección de fichajes (Mercado) e Informe fichaje (Despacho IA)
# --------------------------------------------------------------------------------------

def _save_key(edition, team, profile) -> tuple[int, str, str]:
    edition = int(edition)
    _ensure_edition(edition)
    team = str(team or "").strip()
    if not team:
        raise HTTPException(status_code=400, detail="Falta el club")
    return edition, team, (str(profile or "default").strip() or "default")


class _ActiveSave:
    """Usa la plantilla editada de la partida aunque la petición no traiga ?ctx=."""

    def __init__(self, key):
        self.key = key
        self.token = None

    def __enter__(self):
        if overlay.active() is None:
            self.token = overlay.set_active(self.key)

    def __exit__(self, *exc):
        if self.token is not None:
            overlay.reset_active(self.token)


class ShortlistPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    action: str
    playerId: str | None = None
    origin: dict | None = None


@app.get("/api/shortlist")
def shortlist_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    key = _save_key(edition, team, profileId)
    with _ActiveSave(key):
        return transfer_report.shortlist(*key)


@app.post("/api/shortlist")
def shortlist_post(payload: ShortlistPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    with _ActiveSave(key):
        try:
            return transfer_report.update_shortlist(*key, payload.action, payload.playerId, payload.origin)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error


class TransferReportPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    action: str  # create | evaluate | delete
    playerIds: list[str] | None = None
    reportId: str | None = None
    playerId: str | None = None
    useAi: bool = True
    title: str | None = None
    terms: dict[str, dict] | None = None  # {id: {overall, fee, wage}} que pone el usuario


class MarketSimPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    signings: list[dict] | None = None  # [{id, overall, fee, wage, kind}]
    adjustBudget: bool = True


@app.post("/api/market-sim")
def market_sim_post(payload: MarketSimPayload = Body(...)) -> dict:
    """Simula fichar una combinación de la preselección y devuelve las reglas antes y después (no guarda nada)."""
    key = _save_key(payload.edition, payload.team, payload.profileId)
    try:
        return market_sim.simulate(*key, market_sim.payload_signings(payload.signings), payload.adjustBudget)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/transfer-reports")
def transfer_reports_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    key = _save_key(edition, team, profileId)
    return transfer_report.list_reports(*key)


@app.post("/api/transfer-reports")
def transfer_reports_post(payload: TransferReportPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    action = (payload.action or "").strip().lower()
    with _ActiveSave(key):
        try:
            if action == "create":
                return {"report": transfer_report.create_report(*key, payload.playerIds or [], payload.title, payload.terms)}
            if action == "evaluate":
                return {"report": transfer_report.evaluate_player(*key, payload.reportId or "", payload.playerId or "", payload.useAi)}
            if action == "delete":
                return transfer_report.delete_report(*key, payload.reportId or "")
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
    raise HTTPException(status_code=400, detail="Acción no válida (create, evaluate o delete).")


# --------------------------------------------------------------------------------------
# Bandeja del despacho (mensajes con consecuencias) y sucesos manuales
# --------------------------------------------------------------------------------------

def _inbox_sync_later(edition: int, team: str, profile: str) -> None:
    """Tras un cambio en el Editor: la bandeja revisa la partida sin frenar la respuesta."""
    import threading

    if inbox.load(edition, team, profile) is None:
        return  # la bandeja aún no se ha abierto en esta partida

    def run() -> None:
        try:
            inbox.sync(edition, team, profile)
        except Exception:
            pass

    threading.Thread(target=run, daemon=True).start()


class InboxPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    action: str  # answer | event | event_delete | promise_cancel | promise_close | rivals_ask | rivals_pick
    messageId: str | None = None
    optionId: str | None = None
    eventId: str | None = None
    promiseId: str | None = None
    status: str | None = None
    type: str | None = None
    fields: dict | None = None
    clubs: list[str] | None = None


def _checkpoint_moment(edition: int, team: str, profile: str, edited: dict | None) -> str:
    """Momento del cierre que se guarda sin cambiar de ventana. Con el mercado de invierno abierto
    es el de mitad de temporada, salvo que el invierno ya se haya cerrado en la ruta (fase «final»):
    la ventana sigue en invierno hasta pasar de temporada, pero lo que se apunta es el cierre final."""
    window = overlay.current_window(edited)
    if window != "winter":
        return "end"
    offset = int((edited or {}).get("seasonOffset") or 0)
    try:
        phase = season_path.current_phase(window, offset, season_path.load(edition, team, profile))
    except Exception:
        phase = "winter"
    return "end" if phase == "end" else "winter"


# ---------------------------------------------------------------------------------------
# Ruta de la temporada (walkthrough por hitos de verano, invierno y final de temporada)
# ---------------------------------------------------------------------------------------

def _season_path_view(edition: int, team: str, profile: str, data: dict | None = None) -> dict:
    edited = overlay.load(edition, team, profile)
    offset = int((edited or {}).get("seasonOffset") or 0)
    window = overlay.current_window(edited)
    moves = overlay.season_movements(edited)["byWindow"]
    checkpoints = [e for e in season_log.load(edition, team, profile) if int(e.get("seasonOffset") or 0) == offset]
    try:
        pending = inbox.pending_count(edition, team, profile)
    except Exception:
        pending = None
    facts = {
        "arrivals": len(moves["summer"]["arrivals"]) > 0,
        "departures": len(moves["summer"]["departures"]) > 0,
        "winter_moves": (len(moves["winter"]["arrivals"]) + len(moves["winter"]["departures"])) > 0,
        "checkpoint_winter": any(e.get("moment") == "winter" for e in checkpoints),
        "checkpoint_end": any(e.get("moment") == "end" for e in checkpoints),
        "inbox_clear": pending == 0,
        "review": overlay.review_done(edited),
        "inboxPending": pending,
        "summerArrivals": len(moves["summer"]["arrivals"]),
        "summerDepartures": len(moves["summer"]["departures"]),
        "winterArrivals": len(moves["winter"]["arrivals"]),
        "winterDepartures": len(moves["winter"]["departures"]),
    }
    start = 2000 + int(edition) - 1 + offset
    return season_path.view(
        data=data if data is not None else season_path.load(edition, team, profile),
        season=f"{start}/{str(start + 1)[-2:]}",
        offset=offset,
        window=window,
        facts=facts,
    )


@app.get("/api/season-path")
def season_path_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    return _season_path_view(*_save_key(edition, team, profileId))


class SeasonPathPayload(BaseModel):
    edition: int
    team: str
    profileId: str = "default"
    action: str  # visit | done | skip | undo | close_winter | reopen_winter | hide | show
    milestoneId: str | None = None
    section: str | None = None


@app.post("/api/season-path")
def season_path_post(payload: SeasonPathPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    action = (payload.action or "").strip().lower()
    current = _season_path_view(*key)
    offset, phase = current["seasonOffset"], current["phase"]
    data = season_path.load(*key)
    try:
        if action == "visit":
            if not season_path.visit(data, offset, phase, (payload.section or "").strip()):
                return current
        elif action in ("done", "skip", "undo"):
            mid = (payload.milestoneId or "").strip()
            if mid == "winter.close":
                if phase not in ("winter", "end"):
                    raise ValueError("El invierno no está abierto")
                season_path.set_winter_closed(data, offset, action != "undo")
            else:
                season_path.mark(data, offset, mid, {"done": "done", "skip": "skipped"}.get(action))
        elif action in ("close_winter", "reopen_winter"):
            if current["window"] != "winter":
                raise ValueError("El invierno no está abierto")
            season_path.set_winter_closed(data, offset, action == "close_winter")
        elif action in ("hide", "show"):
            data["hidden"] = action == "hide"
        else:
            raise ValueError("Acción desconocida")
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    season_path.save(*key, data)
    return _season_path_view(*key, data)


@app.get("/api/inbox/count")
def inbox_count(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    """Mensajes sin responder (solo lee el archivo: no revisa la partida ni crea mensajes)."""
    return {"pending": inbox.pending_count(*_save_key(edition, team, profileId))}


@app.get("/api/inbox")
def inbox_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default"), sync: bool = Query(True)) -> dict:
    key = _save_key(edition, team, profileId)
    state = inbox.sync(*key) if sync else None
    return inbox.view(*key, state)


@app.post("/api/inbox")
def inbox_post(payload: InboxPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    action = (payload.action or "").strip().lower()
    try:
        if action == "answer":
            state = inbox.answer(*key, payload.messageId or "", payload.optionId or "")
            return inbox.view(*key, state)
        if action == "event":
            result = inbox.add_event(*key, (payload.type or "").strip(), payload.fields or {})
            return {**inbox.view(*key, result["state"]), "event": result["event"]}
        if action == "event_delete":
            return inbox.view(*key, inbox.remove_event(*key, payload.eventId or ""))
        if action == "promise_cancel":
            return inbox.view(*key, inbox.cancel_promise(*key, payload.promiseId or ""))
        if action == "promise_close":
            return inbox.view(*key, inbox.close_promise(*key, payload.promiseId or "", payload.status or ""))
        if action == "rivals_ask":
            return inbox.view(*key, inbox.ask_rivals(*key))
        if action == "rivals_pick":
            return inbox.view(*key, inbox.pick_rivals(*key, payload.messageId or "", payload.clubs or []))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    raise HTTPException(status_code=400, detail="Acción no válida (answer, event, event_delete, promise_cancel, promise_close, rivals_ask o rivals_pick).")


class StoryPayload(BaseModel):
    edition: int
    team: str
    profileId: str | None = None
    action: str  # follow | unfollow | narrate
    arcId: str | None = None
    chapterId: str | None = None
    force: bool = False


@app.get("/api/story")
def story_get(edition: int, team: str = Query(min_length=1), profileId: str = Query("default")) -> dict:
    """Historia de la carrera: arcos vivos y capítulos (sale de la Bandeja y de la partida)."""
    key = _save_key(edition, team, profileId)
    if inbox.load(*key) is None:
        inbox.sync(*key)
    return career_story.view(*key)


@app.post("/api/story")
def story_post(payload: StoryPayload = Body(...)) -> dict:
    key = _save_key(payload.edition, payload.team, payload.profileId)
    action = (payload.action or "").strip().lower()
    try:
        if action in ("follow", "unfollow"):
            career_story.follow(*key, payload.arcId or "", action == "follow")
            return career_story.view(*key)
        if action == "narrate":
            chronicle = career_story.narrate(*key, payload.chapterId or "", payload.force)
            return {**career_story.view(*key), "chronicle": chronicle}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    raise HTTPException(status_code=400, detail="Acción no válida (follow, unfollow o narrate).")
