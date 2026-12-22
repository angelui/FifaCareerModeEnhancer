# Cadenas de efectos

Qué pasa, en orden, con cada acción. Si cambias una acción, recorre su cadena entera; si añades una, decide eslabón a eslabón qué le toca.

## Lo común

**Cada `overlay.store(e, t, p, payload)`:**
- pone `updatedAt` → cambia `ai_jobs.fingerprint` → Ojeador y Director salen «Desactualizada»;
- recalcula edades desde `dob` (`ages.apply_to_payload`: 1 de agosto en verano, 1 de enero en invierno; respeta `ageManual` y los que no tienen `dob`);
- apunta el periodo en `edades_por_periodo.json/.csv` (`ages.record_period`);
- invalida `overlay._CACHE` y el memo de la petición.

**Cada `postSquadEditor` en el front** (`api.js`): `clearApiMemo()` + `career-data-changed`, que:
- enciende «Actualizar datos» y refresca el estado de la IA (`ui/ai-background.js`);
- refresca la insignia de la Bandeja ya y a los 4, 12 y 30 s (`ui/inbox-badge.js`);
- refresca la ruta de la temporada (`ui/season-path.js`);
- lo escuchan también `views/realism.js`, `views/transfer-report.js` y `views/squad-info.js` (repinta la plantilla).

«Actualizar datos» (`applyDataUpdate`): limpia el memo, lanza `career-refresh` (re-render de la sección) y, si cambiaron los retos, `runChallengeSummary` (retos_ia.json). No ejecuta otra IA.

**`_inbox_sync_later(e, t, p)`** (main.py): hilo que hace `inbox.sync`, **solo si `story_state.json` ya existe**. Lo lanzan las acciones del Editor `add`, `fictional`, `remove`, `update`, `budget`, `review`, `winter`, `checkpoint` y `advance`.

**`inbox.sync`**, en orden:
1. `_check_rules_now`: si un jugador protegido por `no_sell` ya no está → regla rota (Afición −10, Vestuario −6, Junta −3), promesa `keep` rota y mensaje de la prensa.
2. `_check_restrictions`: fichajes que incumplen `no_signing`, `wage_cap` o `u23` → Junta −6 y un mensaje del presidente.
3. `_clean_moods`: quita el ánimo de quien se fue.
4. Cierres alcanzados y no procesados (`_reached_closures` frente a `processed`), cada uno: `_expire_stale` → `_resolve` (promesas, objetivos extra, fin de reglas temporales, `_expire_grants`, `_cup_board_marks`, en el final `_season_board_marks` ±4) → `closingNotes` → `_mood_messages` → `_board_closure_message` (solo el último cierre) → capítulo → en el final `_drift_meters` (40 % hacia 50).
5. `_deliver_chains` (mensajes encadenados).
6. Disparadores de la ventana: revisión de octubre o marzo, movimientos, oferta, contratos, canterano, retos en peligro, venta obligada por la junta, perfil; después rivales y medidores.
7. Guardar y poner en cola la redacción con IA.

## A. Fichaje: traspaso, cesión, cesión de 2 años, libre

Origen: Editor «Añadir jugador» o Mercado «+ Ya lo he fichado» (`roster-tools.fixed.js`). `POST /api/squad-editor` con `action: "add"`, `{playerId, kind: signing|loan_in|free_in, loanSeasons: 1|2, fee, wage, squadRole, adjustBudget}`.

1. Si no hay `squad.json`: `overlay.materialize` (copia la plantilla base y `seasonStart`).
2. El jugador tal como está en el mercado de tu partida: `data._player_records_for_ids(..., steps=overlay.steps_for_payload(current))`, con ctx a None.
3. `data.assess_record` → `verdict` y `estimatedFee` en el movimiento.
4. `overlay.add_player`:
   - error si ya está en la plantilla;
   - pone `joinedFrom`, `joinedAs`; en cesiones, `onLoan` y `loanSeasonsLeft`; el `wage` y el `squadRole` indicados;
   - lo quita de `released`;
   - `_movement` con `{mid, season: offset, window, kind, id, name, fee, wage, verdict, estimatedFee}`;
   - `_log`.
5. `fee` y `adjustBudget` → `_adjust_budget(−fee)` sobre `budget.maxTransfer` (si no existía, parte de `club_baseline`; puede bajar de 0).
6. `adjustBudget` y sueldo → `_adjust_wage(−wage)` sobre `budget.maxWage` (**salario disponible**); borra `wageBudget`.
7. `movements[0].budgetFee` y `budgetWage` = lo que se tocó (0 si nada).
8. `overlay.store`.
9. `_record_transaction` → apunte en `transactions.csv`: tipo `signing`/`loan_in`, detalle «Llega desde…», «Cedido por…» o «Llega libre» (+ «· mercado de invierno»), fee y sueldo, `movementId`, `season` de meta.
10. `_inbox_sync_later`. En esa `inbox.sync`:
    - restricciones de la junta;
    - `_trigger_moves`: importante (media ≥ media del once − 1, o ≥ 1,5 M€) → prensa y después capitán, con promesa «Dar minutos a…» si encaja; si no, entra en «Cierre de operaciones menores» de la ventana.
11. Lo que ya cambia en las pantallas:
    - Reglas: cupo de la ventana (verano o invierno, más extras), presupuesto usable, jerarquía salarial, estrella, extracomunitarios, rival, tamaño y edad, identidad; retos de historia.
    - Retos en peligro (`risk_report`), masa salarial (`game_context.wage_bill`), saldo por temporada (`season_balance`).
    - Mercado: el jugador sale de su club (`taken_ids`); en Preselección, «Ya en tu plantilla».
    - Ruta: `summer.signings` (o `winter.moves`) se marca solo.
    - Grants de la junta: lo gastado se descuenta al cerrar el mercado.
12. Si la revisión del periodo ya está hecha, la respuesta trae `warning` «Fuera de ventana: solo agentes libres» en traspasos y cesiones (también en ventas). Solo avisa.

**Traspaso ficticio** (`action: "fictional"`, datos en `youth`): `overlay.add_fictional` crea el jugador (`fictional: true`) y sigue la misma cadena desde el paso 5. Si añades un paso a `add`, añádelo también aquí.

## B. Venta, cesión de salida, salida libre, rescisión, fin de cesión

`action: "remove"`, `{playerId, kind: sale|loan_out|exit|release, fee, extraSlot, reason, adjustBudget}`. El front marca `extraSlot` si sale el titular de su posición y pide confirmación si hay una regla `no_sell` de la Bandeja.

1. `overlay.remove_player`: si está cedido a tu club, solo vale el fin de cesión (venta o cesión → error 400).
2. Lo saca de `players`:
   - fin de cesión: no entra en `released`;
   - `loan_out`: va a `loanedOut`;
   - resto: va a `released`.
3. `_movement` con `wage` y `extraSlot` (+1 fichaje en esta ventana); `_log`.
4. `_adjust_budget(+fee)` y `_adjust_wage(+wage)` si `adjustBudget`; `budgetFee`/`budgetWage`; store.
5. `_record_transaction`: tipo `exit` o `loan_out`; detalle «Vendido», «Sale del club», «Contrato rescindido» o «Sale cedido».
6. `_inbox_sync_later`:
   - regla `no_sell` rota si estaba protegido;
   - ánimo borrado;
   - `_trigger_moves`: venta de figura → afición y después capitán (promesa «Reinvertir al menos…»); cesión de salida → prensa («Ceder a…»); menores agrupados;
   - las promesas `sell`, `keep` y `loan` se comprueban en el cierre.
7. Al pasar de temporada, `loanedOut` vuelve a la plantilla (pierde `squadStatus: "loan"`) y progresa.

## C. Canteranos

- **Página Cantera** `academy_promote`, `{playerId, fee, wage, squadRole, youth: {contractYears}, adjustBudget}`:
  - `overlay.promote_youth` → `add_youth` (id `youth-…`, `fromAcademy`, etiqueta Cantera), fee `PROMOTION_FEE` 25.000 y sueldo `PROMOTION_WAGE` 500 por defecto, contrato inicio + años (1-5), rol «Promesa»;
  - movimiento `youth` (no ocupa plaza de fichaje);
  - presupuesto −fee y salario −wage (solo con `adjustBudget`); `budgetFee`/`budgetWage`; apunte «Sube de la cantera…» con tipo `signing` en el diario;
  - respuesta con `academy`;
  - en la siguiente sync, si el potencial es ≥ 75, mensaje del capitán.
- `academy_add` / `academy_remove`: solo `academy` y log.
- Editor `youth` (alta manual): `add_youth` y salario −wage. **Sin movimiento, diario, fee ni mensaje** (hueco conocido).
- Al pasar de temporada: `overlay.age_academy` (cumplen un año y progresan).

## D. Editor: editar un jugador, presupuesto y fichajes extra

- `action: "update"`, `{playerId, changes}` → `overlay.update_player`:
  - `squadRole` (o «Automático» = sin rol fijo); `squadStatus`: transfer, loan, retire o vacío;
  - `age` numérica pone `ageManual`; `"auto"` vuelve a la fecha de nacimiento;
  - límites en `EDITABLE_FIELDS`; el potencial nunca queda por debajo de la media; log; store.
  - Sin movimiento ni dinero; lanza `_inbox_sync_later`.
  - Efectos: el rol manda en `realism.squad_roles` (Plantilla, Reglas); `retire` → se retira al pasar de temporada; `loan` se borra al volver de cesión; media y valor cambian viabilidad, once ideal, prestigio y tabla prevista.
- `budget`, `{maxTransfer, maxWage, wageBudget}` → `set_budget`. Un presupuesto fijado anula el factor de la historia.
- `slots`, `{extraSlots}` → `set_extra_slots` (0-10, ventana abierta; clave `offset` o `offsetw`).
- `market`, `{marketEvolution}` → mercado que evoluciona sí o no.
- `progression`, `{autoProgression}` → progresión automática de medias sí o no.
- `reset` → borra `squad.json` (no toca `story_state`, `season_log` ni `season_path`).

## E. Preseleccionar

`POST /api/shortlist` add, remove o clear → `shortlist.json` (solo ids, máximo 40) → evento `shortlist-changed`. No marca datos cambiados ni toca la IA. La viabilidad se recalcula al abrir.

Antes de abrir el invierno y de pasar de temporada se guarda la foto `shortlistRef`; después la lista enseña «Antes / Ahora» (`market_review.shortlist_changes`).

## E2. Revisión de octubre o marzo

`action: "review"`, `{repeat}` → `_run_market_review` → `overlay.run_review`:
- guarda `reviews["offset:oct|mar"]` con movimientos, cambios de la preselección y retos en peligro; log y store. Una vez por periodo (`repeat` la refresca);
- **no** cambia ventana, medias ni contadores, ni resuelve promesas;
- `_inbox_sync_later` → mensaje del presidente (`_trigger_review`, una vez por periodo), que avisa de las promesas de venta o cesión que vencen en el próximo mercado;
- hitos `summer.review`/`winter.review`; cambian los textos del momento (`overlay.moment_label`) en ruta, Editor, copias y chat; aviso en Mapa y Resumen.

## F. Abrir el mercado de invierno

Front: `winter_preview` (solo calcula) → `winter`, `{valueMode: auto|manual|none, squadValue, playerValues, marketEvolution, checkpoint}`.

1. Foto de la preselección (`market_review.capture_ref`) y `season_log.clean` del cierre (con `competitions.for_club`).
2. `overlay.open_winter`:
   - `auto`: media temporada con la misma semilla que `advance_season`; guarda `winterDelta`; reescala valor y cláusula; no progresan los cedidos que se van ni los que se retiran; `playerValues` corrige media y valor; también progresan los juveniles de `academy`; con `autoProgression` en False no progresa nadie;
   - `manual`: reparte `squadValue` en proporción al valor;
   - `none`: no cambia valores;
   - después: `window = "winter"`, `winterStart`, `lastWinter`, log.
3. `season_log.add(moment="winter")`.
4. Store: edades a 1 de enero (cumplen los nacidos de agosto a diciembre).
5. `market_steps` +1: el resto de clubes evoluciona.
6. `_inbox_sync_later` → cierre `{offset, winter}`: caducan las preguntas del tramo, se resuelven promesas y objetivos, terminan reglas temporales y restricciones, se retira el dinero extra no gastado, se marcan copas, ánimos, «Reunión de mitad de temporada» y capítulo.
7. Ruta → fase invierno.

## G. Cerrar el invierno

Solo en la ruta: `POST /api/season-path` con `close_winter` (o `done` en `winter.close`) → `winterClosed` incluye el offset → fase «end». **No cambia la ventana ni procesa nada en la Bandeja.**

## H. Apuntar clasificación, top 5 y copas sin cambiar de ventana

`checkpoint`, `{checkpoint: {standings, position, scorers, appearances, assists, cups}}`:
- `season_log.add` con el momento de `_checkpoint_moment`: `winter` con el mercado de invierno abierto y el invierno sin cerrar en la ruta; `end` en verano o con el invierno cerrado (fase «end»). Sustituye el de la misma temporada y momento;
- `_inbox_sync_later`;
- cambia la posición actual y la tendencia (Contexto), `_trigger_meters`, arcos, IA y chat;
- hitos `checkpoint_winter`/`checkpoint_end`.

El cierre `end` guardado en la fase «end» marca solo el hito «Cierre final» (`checkpoint_end`) y lo usan las promesas y objetivos al pasar de temporada. Si `advance` trae `checkpoint`, sustituye ese cierre final.

`checkpoint_delete` lo borra. El front guarda un borrador del formulario en localStorage.

## I. Pasar de temporada (orden exacto)

**1. Front, preguntas de cierre.** Botón con doble confirmación en `squad-editor.js` → `runSeasonClose` (`ui/season-close.js`) → `GET /api/season-close` (`season_close.questions`):
- promesas de palabra que vencen o están preguntándose;
- encargos de la Bandeja sin comprobación;
- retos «a tu criterio» (menos `junta`);
- objetivos de la junta sin seguimiento (copa, continental y liga salen del cierre);
- tus objetivos de la temporada sin marcar.

Cada respuesta (`POST /api/season-close/answer`, `yes|partial|no`) se aplica al momento:
- promesa → `inbox._resolve_word` (a medias = la mitad del castigo);
- encargo → `onKept`/`onBroken`;
- reto → `RULE_EFFECTS` (sí Junta +1; a medias −1; no Junta −3 y Afición −1);
- junta → `boardChecks` ±4, que cuentan en el balance;
- propio → `done` en `objectives.csv`.

La nota va a `story_state.closingNotes` y al historial; la respuesta, a `season_close.json`. Si se cierra el pop-up, no se pasa de temporada.

**2. `POST /api/squad-editor` con `advance`**, `{renewIds, boardMet, checkpoint}`:
1. Foto de la preselección (`market_review.capture_ref`) y cierre final con `season_log.add(moment="end")` y la etiqueta de la temporada que termina.
2. `rules_engine.load_settings`.
3. `season_review.capture_closing`: foto **antes** de tocar nada (jugadores con `winterDelta`, números, `seasonStart`, invierno, objetivos, `game_context`: clasificación, copas, stats, reglas, mercado, medidores, respuestas de cierre).
4. `overlay.advance_season(start, _estimate_value, renewIds, short_renewal_age=renewal_age_limit)`, por jugador:
   - vuelven los de `loanedOut`;
   - cedidos a tu club: `loanSeasonsLeft ≤ 1` se van (`loansEnded`); si no, −1;
   - `squadStatus: "retire"` → se retiran;
   - contrato que vence: en `renewIds` renueva +1 año (veterano según la regla «renovaciones») o +2, sueldo ×1,1; si no, sale libre;
   - con 35 años o más, retirada aleatoria con semilla;
   - progresión = delta del año − `winterDelta`; edad +1; potencial; valor y cláusula reescalados.
5. Después: **`seasonStart = snapshot(...)`** (se reinicia la referencia de objetivos de la junta, masa salarial y retos), `window = "summer"`, sin `winterStart`, `released` += salidas, `seasonOffset` +1, `lastAdvance`, log.
6. `overlay.age_academy`.
7. **Castigo de la junta**: si `boardMet` es False y `board_cut(settings)` > 0 → `maxTransfer` = presupuesto base × (1 − cut), `boardPenalty` y log.
8. `season_review.record`: evolución de medias, rollover, temporada siguiente, `_celebration` (títulos, 1.º en liga, **plaza continental** con `competitions.continental_spot`, quedar 3 o más puestos por encima de lo previsto); `seen = false`.
9. Store: **edades a 1 de agosto** (cumplen los nacidos de enero a julio).
10. `_bump_saved_season` (`meta.csv season` +1) y `season_goals.renew_for_save`: copia a «Mis objetivos» los de la junta de la temporada nueva (`boardGoals`).
11. `_inbox_sync_later`: cierres pendientes (invierno y final si no se abrió el invierno; solo el último trae balance), resolución, balance de final de temporada, capítulo, medidores un 40 % hacia 50, tope de presupuesto ±25 % reiniciado (clave nueva en `budgetSeason`); disparadores del verano nuevo (contratos, oferta, canterano…); los rivales pasan a la temporada nueva (`renew_rivals`).
12. Mercado que evoluciona: +2 pasos.

**3. Front:** resumen del avance, `checkSeasonReview` (pop-up del resumen con la celebración y marca de visto), ruta de nuevo en verano, «Actualizar datos», insignia e IA desactualizada.

## J. Responder un mensaje de la Bandeja

`POST /api/inbox` con `answer`, `{messageId, optionId}` → `inbox.answer`:
1. Error si no está pendiente o se está «recibiendo».
2. `_apply_effects`:
   - `meter`: ±15 por efecto, de 0 a 100;
   - `budget`: `_apply_budget` hasta ±10 % de `budgetRef` por efecto y ±25 % por temporada; escribe `squad.json` con log y crea un *grant* que dura hasta el cierre del mercado;
   - `promise`, `rule` (no_sell), `objective`, `mood`, `restriction`, `chain`, `bonus` (prima con cargo al presupuesto), `resolve`.
3. Perfil de entrenador (calm, ambitious o controversial).
4. Siguiente de la secuencia (`_next_in_sequence`) o reacción a un `word_check`.
5. Historial y guardado.

Front: `inbox-changed` → insignia, ruta (`inbox_clear`), diálogos. Ojo: si el efecto toca dinero, el front **no** enciende «Actualizar datos» (hueco conocido; si lo tocas, añade `clearApiMemo` y `career-data-changed`).

## K. Sucesos y rivales

- `event`, `{type, fields}` → `inbox.add_event`:
  - `sync` primero; mensajes «Recibiendo mensaje…» con 3 respuestas;
  - el impacto del suceso se suma a cada respuesta (`_fold_meters`, `eventBase`);
  - promesas en algunas respuestas; marca de objetivos de copa, liga o continental (`_mark_board`);
  - la IA tiene 40 s; si no, plantilla.
- `event_delete`: deshace `eventBase`, quita los mensajes pendientes, las promesas abiertas que nacieron de él y los `boardChecks`.
- `promise_cancel`: queda «Cancelada» sin efectos. `promise_close`: la cierras a mano con un resultado.
- `rivals_ask`/`rivals_pick` → `state.rivals` → regla «No se ficha al rival» (`data._rivals_for_rules`) y derbis.

## L. Dificultad, historia y retos

`POST /api/rules-settings` → `rules.json` → devuelve `{settings, rules}`:
- límites de las reglas;
- historia: `budget_factor` sobre el presupuesto (solo sin presupuesto fijado), `tier_shift` en la exigencia, objetivos de Finanzas, Cantera y Marca sustituidos;
- `renewal_age_limit` y `board_cut` cambian el paso de temporada;
- huella de la IA (mtime de rules.json) y `retos_ia.json` desactualizados.

Front: `saveRulesSettings` → memo + `career-data-changed`.

## M. IA, chat, informes

- Ejecutar IA: `POST /api/genai/enhance` (`ojeador`, `director`) → `genai.enhance` (contexto del club + `game_context.compact`) → `sanitize_result` → `ai_jobs.record_result` (`ai_cache.json` con huella).
- Chat: `career_chat.ask` (snapshot de la partida, últimas 6 vueltas, `_offline_facts` sin Ollama) → `chat.json`. No cambia nada más.
- Informe fichaje: `transfer_report.create_report`/`evaluate_player` → `transfer_reports.json` (máximo 15).
- `market-sim`: simula sin guardar.

## N. Borrar un apunte del diario

`POST /api/career-saves/state` sin un apunte que tenía `movementId` → `overlay.drop_movements`: el movimiento deja de contar en las reglas y se deshacen `budgetFee` y `budgetWage`; la plantilla no cambia. Front: memo + `career-data-changed`. Los apuntes a mano no tocan nada.

## O. Guardar y cargar la partida

- `POST /api/save-copies` con `save` → `save_copies.save`: copia completa de la carpeta; si no hay cambios desde la última, no la duplica. Conserva las 3 más nuevas.
- `load`, `{copyId}`: guarda sola la partida actual (`kind: "auto"`, «Antes de la última carga»), sustituye todos los archivos y limpia `overlay._CACHE`. Si falla, la partida queda como estaba.
- `_quiet()` espera a los `_LOCK` de Bandeja, chat, informes, IA y overlay.
- Front (`ui/save-copies.js`): doble pulsación, `forgetLocalCareerData` y recarga de la app entera. El borrador del cierre y la formación (`career-prefs.js`, en localStorage) no forman parte de la copia.
