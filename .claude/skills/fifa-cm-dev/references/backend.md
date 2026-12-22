# Backend: módulos, endpoints, ctx y cachés

## Módulos (`backend/app`)

- `main.py`: endpoints y orquestación del Editor (`squad_editor_post`).
  - Helpers: `_adjust_budget`, `_adjust_wage`, `_record_transaction`, `_bump_saved_season`, `_inbox_sync_later`, `_squad_editor_view`, `_academy_view`, `_season_path_view`, `_save_key`.
  - Contexto: `_ActiveSave`, `SaveContextMiddleware`.
- `config.py`: app.json (ediciones, columnas, patrón de CSV).
- `data.py`: CSV, búsqueda (`fold_text`), plantilla (`players_for_club`), sugerencias, viabilidad (`assess_record`, `annotate_feasibility`), `club_baseline`, `rules_state`, `club_realism` (lo que sirve `/realism`), `league_rank`, `market_frame`.
- `overlay.py`: squad.json, contexto activo y todas las operaciones del Editor.
- `realism.py`: ligas, prestigio, `season_start_year`, `contract_status`, `assess_signing`, `squad_roles`, `board_objectives`, `market_rules`.
- `rules_engine.py`: 13 reglas con nivel, `measures`, `risk_report`, ajustes (`rules.json`).
- `stories.py`: historias y sus retos u objetivos; `money()`; `snapshot`.
- `foreign_rules.py`: cupos de extranjeros. `dataset_extra.py`: segundo dataset. `club_relations.py`: ciudades y distancias.
- `narrative.py`: textos deterministas (Inicio, Club, Resumen).
- `ages.py`: edades desde `dob`. `market_evolution.py`: los demás clubes evolucionan.
- `season_log.py`, `competitions.py`, `season_path.py`, `season_close.py`, `season_review.py`, `season_goals.py` (renueva los objetivos de la junta).
- `market_review.py`: revisión de octubre y marzo («Antes / Ahora» de la preselección, promesas cerca de vencer).
- `save_copies.py`: guardar y cargar partida.
- `inbox.py`, `event_voices.py`, `career_story.py`: Bandeja e Historia.
- `game_context.py`: contexto único (`build`, `compact`, `facts`, `storylines`, `wage_bill`).
- IA: `genai.py` (Ollama, `STYLE_RULES`, `clean_text`, `sanitize_result`), `ai_jobs.py`, `challenge_ai.py`, `career_chat.py`, `transfer_report.py`, `market_sim.py`.
- `saves.py` (CSV de la partida), `bootstrap.py` (precarga).

## Endpoints

**Datos**
- `GET /api/health`, `GET /api/bootstrap/status`, `POST /api/bootstrap/start`, `POST /api/editions/{e}/players/search/warmup`.
- `GET /api/editions/{e}/clubs`, `GET /api/clubs`, `GET /api/clubs/archive?club=`.
- `GET /api/editions/{e}/players/search?q&limit&club&nationality&position&position_mode` (con `club` añade `feasibility`).
- `GET /api/editions/{e}/nationalities?club=`, `GET /api/editions/{e}/players?club=`, `GET /api/editions/{e}/player-detail/{id}`.
- `GET /api/editions/{e}/signing-suggestions?club&max_value&max_wage&position&position_mode&limit&min_age&max_age&nat_min&nationality`.
- `GET /api/editions/{e}/fixture-hints`, `all-players`, `random-club`, `random-player`.

**Club y contexto**
- `GET /api/editions/{e}/narrative?club&variant`.
- `GET /api/editions/{e}/realism?club=`.
- `GET /api/game-context?edition&team&profileId`.

**Partida**
- `GET /api/career-saves`, `GET /api/career-saves/profiles`, `GET|POST /api/career-saves/state`, `POST /api/career-saves/renew-goals`.
- `GET /api/save-copies`, `POST /api/save-copies` (save, load con `copyId`).
- `GET|POST /api/squad-editor`. Acciones del POST: reset, update, remove, slots, add, fictional, budget, youth, academy_add, academy_update, academy_remove, academy_promote, winter, winter_preview, market, progression, review, checkpoint, checkpoint_delete, advance.
- `GET /api/academy`, `GET /api/ages-history`.
- `GET /api/season-review?reviewId`, `POST /api/season-review/seen`, `GET /api/season-close`, `POST /api/season-close/answer`.
- `GET|POST /api/rules-settings`.
- `GET|POST /api/season-path`: visit, done, skip, undo, close_winter, reopen_winter, hide, show.

**IA**
- `GET /api/genai/status`, `POST /api/genai/enhance`, `GET|POST /api/genai/background`.
- `GET|POST /api/challenge-summary`, `GET|POST /api/career-chat` (action clear).

**Mercado**
- `GET|POST /api/shortlist` (add, remove, clear), `POST /api/market-sim`, `GET|POST /api/transfer-reports` (create, evaluate, delete).

**Bandeja e historia**
- `GET /api/inbox/count` (solo lee), `GET /api/inbox?sync=true|false`.
- `POST /api/inbox`: answer, event, event_delete, promise_cancel, promise_close, rewrite, template, rivals_ask, rivals_pick.
- `GET /api/story`, `POST /api/story` (follow, unfollow, narrate).

**Endpoints nuevos:** valida con `_ensure_edition` o `_save_key`; payload con `BaseModel` (`edition`, `team`, `profileId`, `action`…); ValueError → 400; contexto con `_ActiveSave` o set/reset; devuelve la vista actualizada para que el front repinte sin otra petición.

## ctx

`?ctx=edición|club|perfil` lo añade `api.js/apiFetch` a toda petición (pasa `ctx: ""` para no mandarlo). `overlay.parse_ctx` → `set_active` (también reinicia el memo de la petición). `overlay.overlay_for(edition, club)` solo devuelve la plantilla editada si coinciden edición y club; si no, se usa la base. `data.rules_state` solo lee `rules.json` si el contexto es tuyo.

## Cachés

**Backend**
- Por petición: `overlay._REQUEST_MEMO`.
- Por proceso, con `lru_cache` (solo se limpian reiniciando uvicorn o con `data.clear_frame_cache()`): `load_players_frame`, `load_club_to_league_map`, `_evolved_frame(edition, steps)`, `_national_team_clubs_cached`, `_search_index`, `_folded_nationalities`, `_league_short`, `_best11_by_club_raw`, `list_all_clubs`, `config.load_app_config`, `saves._team_slug_map`, dataset_extra y dob de ages.
- `overlay._CACHE` se invalida por mtime y al guardar.
- No metas en `lru_cache` nada que dependa de la partida: usa el contexto o una clave con `steps`/`offset`.

**Frontend** (`api.js`)
- `memoized(clave)`, con prefijo `ctx#`: narrative, realism, signing-suggestions, fixture-hints, game-context, archive, players, player-detail. Se limpia con `clearApiMemo()`.
- Sin memo: squad-editor, inbox, story, academy, shortlist, season-*.
- `player-search-cache.js` (búsquedas) y `data-cache.js` (clubes).
