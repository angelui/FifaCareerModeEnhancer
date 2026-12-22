# Archivos de una partida

Carpeta: `data/career_saves/<edición>/<club_slug>/<perfil_slug>/` (`saves.save_dir`, slugs con `_ascii_slug`; p. ej. `17/fc_ural_yekaterinburg/aur`).
Todo JSON se escribe de forma atómica (`.tmp` → `replace`). Claves nuevas siempre aditivas.
«Restaurar plantilla original» (`action: "reset"`) solo borra `squad.json`.
«Guardar partida» (`save_copies.py`) copia todos los archivos sueltos de esta carpeta a `_backups/partidas/<edición>/<club>/<perfil>/<id>/partida/`, con su ficha `info.json`. Las subcarpetas no se copian.

| Archivo | Qué guarda | Escribe | Lee |
|---|---|---|---|
| `meta.csv` | profileId, profileName, team, season (contador desde 1), updatedAt. Sin él, el perfil no sale en los listados | `saves.save_state` (POST career-saves/state, `_record_transaction`, `_bump_saved_season`, season_close «own») | saves, setup, ai_jobs (huella) |
| `objectives.csv` | Tus objetivos (id, text, done, season, gold; opcionales `source`, `category`) | saves; season_close (`own` → done); `season_goals` al pasar de temporada | Objetivos, season_close, season_review |
| `matches.csv` | Partidos (heredado) | saves | game_context, chat |
| `transactions.csv` | Diario de fichajes: id, playerName, type, details, fee, wage, season, movementId | `_record_transaction`, POST career-saves/state | Plantilla › Diario, game_context |
| `squad.json` | Plantilla editada y estado de temporada (detalle abajo) | `overlay.store` (Editor), `inbox._apply_budget` y `_overlay_budget_add` | casi todo el backend vía overlay |
| `rules.json` | `{global, custom, overrides, off, on, story, values}` | `rules_engine.save_settings` | rules_engine, data, ai_jobs (mtime), challenge_ai |
| `story_state.json` | Bandeja (detalle abajo) | inbox, season_close, career_story | inbox, game_context, career_story, season_review, chat |
| `season_log.json` | Cierres `[{id, seasonOffset, season, moment: winter\|end, standings, position, teams, scorers, appearances, assists, cups, league}]` (máx. 100) | Editor (winter, checkpoint, advance) | game_context, inbox, season_review, chat, Editor |
| `season_path.json` | `{marks: {"offset:hito": done\|visited\|skipped}, winterClosed: [offsets], hidden}` | season_path | ruta de la temporada |
| `season_close.json` | `{"offset": {answers: {key: {kind, text, verdict, applied, at}}}}` | season_close | season_close, season_review |
| `season_reviews.json` | Resúmenes de cierre (máx. 40) con `seen`, standings, cups, evolution, rollover, next, celebration | season_review | pop-up de cierre, historia para la IA |
| `ai_cache.json` | `{results: {tool: …}, meta: {tool: {fingerprint, generatedAt}}}` | ai_jobs | Mercado (Ojeador, Director), Resumen |
| `retos_ia.json` | `{summary, fingerprint, generatedAt}` | challenge_ai | Reglas, bienvenida de la Bandeja |
| `chat.json` | Conversación (máx. 40) | career_chat | chat |
| `shortlist.json` | `{players: [{id, addedAt, origin}]}` (máx. 40, solo ids) | transfer_report | Mercado › Preselección, Informe fichaje |
| `transfer_reports.json` | Informes (máx. 15) | transfer_report | Informe fichaje |
| `edades_por_periodo.json/.csv` | Edad de la plantilla por periodo (CSV con `;`) | `ages.record_period` en cada store | `/api/ages-history` |

## squad.json

- `edition`, `team`, `profile`, `seasonOffset` (desde 0), `window` (`summer`|`winter`), `updatedAt`.
- `players`: id, name, fullName, positions, age, dob, overall, potential, value, wage, contract, releaseClause, reputation, club, nationality, más:
  - origen: `joinedFrom`, `joinedAs`, `fromAcademy`, `promotionFee`;
  - cesiones: `onLoan`, `loanSeasonsLeft`;
  - rol y estado: `squadRole`, `squadStatus` (`transfer`|`loan`|`retire`);
  - `ageManual`, `winterDelta`.
- `budget`: `{maxTransfer, maxWage (salario disponible), wageBudget, wageBudgetFromZero}`, o null si no se ha fijado.
- Referencias: `seasonStart` (de `stories.snapshot`, base de objetivos de la junta, masa salarial y retos), `winterStart`.
- `released` (ids que ya no están en ningún club), `loanedOut` (jugadores cedidos fuera).
- `movements`: `[{mid, season, window, kind, id, name, fee, wage, extraSlot, budgetFee, budgetWage, verdict, estimatedFee}]`, el más reciente primero. `kind` puede ser signing, loan_in, free_in, sale, exit, release, loan_out o youth.
- `manualExtraSlots` (`{"0": n, "0w": n}`), `marketEvolution` (False = desactivado), `autoProgression` (False = medias a mano), `academy`.
- `reviews` (`{"offset:oct|mar": {at, refreshedAt, runs, arrivals, departures, shortlistChanges, risk}}`) y `shortlistRef` (`{label, at, players}`: foto de la preselección antes de cada cambio de mercado).
- `lastAdvance`, `lastWinter`, `log` (máx. 200).

## story_state.json (Bandeja)

- `meters` `{board, dressing, fans}` de 0 a 100.
- `messages`: `{id, key, kind, sender, senderLabel, subject, body, templateBody, facts, options:[{id, label, effects, stance, profile}], season, seasonOffset, window, status: pending|answered|expired, answer, text:{source, ai}, receiving, event, sequence, voice…}`.
- `events`, `promises` (open, asking, kept, broken, unknown, cancelled; `kind`, `due`, `onKept`, `onBroken`, `word`), `rules` (no_sell y restricciones), `objectives` (extra de la junta), `boardChecks`.
- `history`, `chapters` (con `chronicle`), `processed` (cierres hechos), `fired` (claves ya enviadas), `seenMids`, `snapshot`, `riskSnapshot`.
- Dinero: `budgetRef`, `budgetSeason`, `grants`.
- `moods`, `profile`, `scheduled`, `rivals`, `voiceUse`, `followedArcs`, `closingNotes`.
