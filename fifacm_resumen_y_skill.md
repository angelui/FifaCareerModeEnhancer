# FIFA CM Enhancer: resumen de funcionamiento y base para skills

Resumen del código actual (backend FastAPI, frontend Vite en JS vanilla), de los CAMBIOS.md y de las cadenas de efectos tras cada acción. Parte 1: resumen. Parte 2: borrador de `SKILL.md`. Parte 3: skills adicionales recomendadas.

---

# Parte 1. Resumen

## 1. Estructura y arranque
- `backend/app/` (FastAPI, ~18.700 líneas). Los más grandes: `inbox.py`, `data.py`, `main.py`, `overlay.py`, `transfer_report.py`, `rules_engine.py`.
- `backend/tests/`: `test_inbox_rules.py`, `test_competitions.py`, `test_career_story.py`. Son scripts con `if __name__ == "__main__"`; se lanzan desde la raíz con `python -m backend.tests.<nombre>`. No tocan disco (estados en memoria).
- `frontend/`: Vite 6, JS vanilla. `src/` (router, api, ui, state…), `src/ui/` (componentes y pop-ups), `src/views/` (secciones), CSS (`styles.css`, `panels.css`, `season-path.css`, `map-menu.css`), `public/config/app.json` (secciones, ediciones, columnas, modelo Ollama).
- `data/`: CSV base (`players_15..20.csv`, nunca se tocan), `other_dataset_15_22/`, y `career_saves/<edición>/<club_slug>/<perfil_slug>/`.
- Arranque: backend `uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000` (con .venv); frontend `cd frontend && npm.cmd run dev` (puerto 5173, proxy `/api` → 8000). Ollama opcional (`qwen2.5:3b`).

## 2. Backend: módulos
| Módulo | Responsabilidad |
|---|---|
| `main.py` | Endpoints y orquestación del Editor (`squad_editor_post`); helpers `_adjust_budget`, `_adjust_wage`, `_record_transaction`, `_bump_saved_season`, `_inbox_sync_later`; middleware `SaveContextMiddleware` |
| `data.py` | CSV, búsqueda (`fold_text`), plantilla (`players_for_club`), sugerencias, viabilidad (`assess_record`, `annotate_feasibility`), `club_baseline`, `rules_state`, `club_realism` |
| `overlay.py` | Plantilla editada (`squad.json`) y contexto activo; todas las operaciones del Editor (add/remove/update, cantera, ventanas, `advance_season`, `open_winter`, movimientos, `season_balance`) |
| `realism.py` | Prestigio 1-10, `season_start_year`, roles de plantilla, objetivos de la junta, retos |
| `rules_engine.py` | 13 reglas con niveles Baja/Media/Alta; `evaluate`, `measures`, `risk_report`, `load/save_settings` |
| `stories.py` | Historias y sus reglas/objetivos, `budget_factor`, `tier_shift`, `snapshot`, `money()` |
| `foreign_rules.py`, `dataset_extra.py`, `club_relations.py` | Cupos de extranjeros, segundo dataset, ciudades/rivales |
| `narrative.py`, `event_voices.py`, `career_story.py` | Textos deterministas, voces y secuencias de sucesos, arcos y capítulos |
| `inbox.py` | Motor de la Bandeja: medidores, mensajes, sucesos, promesas, reglas temporales, restricciones, cierres, capítulos, redacción con IA |
| `season_log.py`, `season_path.py`, `season_close.py`, `season_review.py`, `competitions.py`, `ages.py`, `market_evolution.py` | Cierres apuntados, ruta de temporada, preguntas de cierre, resumen y celebración, copas oficiales y plaza continental, edades desde fecha de nacimiento, evolución del resto de clubes |
| `game_context.py` | Único constructor del contexto de partida (`build`, `compact` para IA) |
| `genai.py`, `ai_jobs.py`, `challenge_ai.py`, `career_chat.py`, `transfer_report.py`, `market_sim.py` | IA (Ollama), caché y huella de desactualizado, chat, informes de fichaje, simulación |
| `saves.py`, `bootstrap.py`, `config.py` | Rutas y CSV de la partida, precarga, `app.json` |

## 3. Contexto de partida (`ctx`)
- Cada petición del frontend lleva `?ctx=edición|club|perfil` (`api.js/apiFetch`, desde `fifa-cm-career` en localStorage).
- `SaveContextMiddleware` lo fija con `overlay.set_active` (ContextVar) y lo restaura al terminar. `overlay.overlay_for(edición, club)` solo devuelve la plantilla editada si ctx coincide.
- En endpoints con body: `overlay.set_active(...)` con try/finally o `with _ActiveSave(key)`.
- Cachés: por petición (`overlay._REQUEST_MEMO`, tabla de once ideal), por proceso (`lru_cache` de data/config; `data.clear_frame_cache()`), por mtime (`overlay._CACHE`), y en el front `memo` de api.js (se vacía con `clearApiMemo()`).

## 4. Archivos de la partida (`data/career_saves/<ed>/<club>/<perfil>/`)
- CSV: `meta.csv` (season, sin él el perfil no se lista), `objectives.csv`, `matches.csv`, `transactions.csv` (diario con `movementId`).
- `squad.json`: plantilla, `budget` {maxTransfer, maxWage, wageBudget}, `seasonOffset`, `window` (summer/winter), `seasonStart`, `winterStart`, `released`, `loanedOut`, `movements`, `log`, `academy`, `manualExtraSlots`, `marketEvolution`…
- `rules.json`, `story_state.json` (Bandeja; «Restaurar» no lo borra), `season_log.json`, `season_path.json`, `season_close.json`, `season_reviews.json`, `ai_cache.json`, `retos_ia.json`, `chat.json`, `shortlist.json`, `transfer_reports.json`, `edades_por_periodo.json/.csv`.
- Escritura atómica (tmp → replace). Claves nuevas siempre aditivas (`setdefault`) para no romper partidas antiguas.

## 5. Cadenas de efectos (lo esencial)
Común a toda acción del Editor: `overlay.store` actualiza `updatedAt` → cambia la huella de la IA (Ojeador y Director salen «desactualizados»), recalcula edades y apunta periodo. El front (`postSquadEditor`) hace `clearApiMemo()`, lanza `career-data-changed` (enciende «Actualizar datos»), refresca insignia de Bandeja y ruta, y avisa a realism/transfer-report.

**Fichaje** (traspaso, cesión 1-2 años, libre; Editor «add» o Mercado «Ya lo he fichado»)
1. `overlay.add_player` (joinedFrom/joinedAs, onLoan/loanSeasonsLeft, sueldo, rol, quita de `released`, `_movement` con ventana abierta, log).
2. `_adjust_budget(−fee)` y `_adjust_wage(−wage)` (si `adjustBudget`); se guardan `budgetFee`/`budgetWage` en el movimiento para poder deshacer.
3. `assess_record` añade veredicto y precio estimado.
4. `_record_transaction` → diario (`movementId`).
5. Efectos derivados: cupo de ventanas (+extra), presupuesto usable, jerarquía salarial, estrella, extracomunitarios, rival, tamaño/edad, identidad, riesgo de retos, masa salarial, `taken_ids` en Mercado, hito de la ruta, saldo por temporada.
6. **No lanza `_inbox_sync_later`**: el mensaje llega en la siguiente sync (al abrir Bandeja/Inicio/Historia).
7. En la sync: `_check_restrictions` (no_signing/wage_cap/u23: Junta −6) y `_trigger_moves` (mensaje de prensa + capitán, promesa «Dar minutos a…»; si es menor, al «Cierre de operaciones menores»).

**Venta / cesión de salida / salida libre / rescisión / fin de cesión** (Editor «remove»)
1. Cedido a tu club: solo «fin de cesión» (400 si venta/cesión).
2. `overlay.remove_player` → `released` o `loanedOut`; movimiento con `extraSlot` (+1 fichaje si se va el titular).
3. Presupuesto +fee, salario disponible +wage; diario (exit / loan_out).
4. `_inbox_sync_later` (hilo; solo si existe `story_state.json`): `_check_rules_now` (venta de protegido por regla no_sell: Afición −10, Vestuario −6, Junta −3, promesa «keep» rota), `_clean_moods`, `_trigger_moves` (figura vendida: afición + capitán + promesa «Reinvertir…»).
5. Los `loanedOut` vuelven al pasar de temporada.

**Subir canterano**: desde Cantera (`academy_promote`): `promote_youth` (fee 25.000, sueldo 500 por defecto, rol Promesa, movimiento «youth» que no ocupa plaza), presupuesto y salario, diario «Sube de la cantera…», mensaje del capitán si potencial ≥ 75. El alta manual en el Editor («youth») solo resta sueldo, sin movimiento ni diario (incoherencia, ver sección 8).

**Editar jugador** (`update`): rol, estado (Transferible/Cedible/Se retira), media, potencial, edad (`ageManual`; «auto» recalcula desde `dob`), valor, sueldo, contrato, posiciones. No crea movimiento ni toca presupuesto ni Bandeja. El rol fijado manda en Plantilla/Reglas; «retire» se ejecuta en `advance`.

**Preseleccionar**: solo `shortlist.json` (ids, máx. 40) + evento `shortlist-changed`. No marca datos cambiados.

**Abrir invierno**: `winter_preview` (solo calcula) → `winter` (valueMode auto/manual/none): `season_log.clean` del cierre, `overlay.open_winter` (media temporada de progresión con semilla, `winterDelta`, `winterStart`, `lastWinter`), evolución del mercado +1 paso, `season_log.add(moment=winter)`, edades a 1 de enero, `_inbox_sync_later` (procesa el cierre de verano), ruta a fase invierno.
**Cerrar invierno**: solo ruta (`close_winter`, fase → «end»); la ventana de `squad.json` sigue en winter hasta `advance`.
**Guardar cierre** (`checkpoint`): `season_log.add` (sustituye el de la misma temporada y momento), `_inbox_sync_later`, hito de ruta.

**Pasar de temporada** (orden exacto)
1. Front: `runSeasonClose` → preguntas de cierre pop-up a pop-up (promesas de palabra, encargos de Bandeja, retos «a tu criterio», objetivos de junta sin seguimiento, objetivos propios sin marcar). Cada respuesta se aplica al momento (`/season-close/answer`). «Ahora no» cancela el paso.
2. `advance`: cierre final en `season_log` → `season_review.capture_closing` (foto antes de tocar nada) → `overlay.advance_season` (vuelven cedidos, terminan cesiones, retiros, renovaciones/libres con sueldo ×1,1 o +1/+2 años según regla «renovaciones», retiro aleatorio ≥ 35, progresión, edad, valor) → `seasonStart` reiniciado (referencia de objetivos, masa salarial y retos), ventana a verano, `seasonOffset` +1 → `age_academy` → castigo de la junta si `boardMet` es False (`board_cut`) → `season_review.record` (evolución, próxima temporada, celebración con títulos y plaza continental) → `store` (edades desde `dob` a 1 de agosto) → `_bump_saved_season` (meta.csv +1) → `_inbox_sync_later` (cierres pendientes: caducar sin responder, resolver promesas, objetivos, grants, marcas de junta ±4, balance, capítulo, `_drift_meters` 40 % hacia 50) → mercado +2 pasos.
3. Front: resumen, luego celebración (una vez), ruta a verano, «Actualizar datos».

**Responder mensaje de Bandeja**: `inbox.answer` → `_apply_effects` (meter ±15, budget hasta ±10 % de `budgetRef` y ±25 % por temporada con grant hasta cierre, promesa, regla no_sell, objetivo extra, ánimo, restricción, cadena, prima) → perfil de entrenador → siguiente de la secuencia/IA → historial. El front lanza `inbox-changed` pero **no** limpia memo ni enciende «Actualizar datos» aunque cambie presupuesto.

**Sucesos**: `inbox.add_event` (sync primero, competición oficial, 1-2 mensajes con 3 respuestas por postura, `_mark_board`, IA con 40 s de límite). `event_delete` deshace medidores, promesas y boardChecks.

**Reglas/dificultad/historia/retos**: `rules.json`; la historia cambia presupuesto (si no fijaste `maxTransfer`), exigencia y objetivos de Finanzas/Cantera/Marca; afecta a `renewal_age_limit` y `board_cut`; cambia la huella de la IA y `retos_ia`.

**Ejecutar IA / chat**: `genai.enhance` + `sanitize_result` + `ai_jobs.record_result`; el chat solo escribe `chat.json`.

**Borrar apunte del diario**: `drop_movements` deja de contar el movimiento y deshace `budgetFee/budgetWage`; la plantilla no cambia.

## 6. Bandeja, historias e IA
- Regla de oro: **el motor decide, la IA redacta.** Si Ollama no está o falla, queda el texto de plantilla.
- Mensaje: {id, key, kind, sender, subject, body, facts, options (3 respuestas), season, seasonOffset, window, status}. `_push` no repite claves (`state.fired`) y asegura que alguna respuesta mueva Junta/Vestuario/Afición. Límites: 12 pendientes, 4 nuevos por sync.
- Disparadores: bienvenida, movimientos, ofertas por estrella, contratos, cantera, riesgo, venta por junta, perfil, rivales, medidores. Claves con `offset:window` para «una por ventana».
- Validaciones de la IA: misma postura y nº de respuestas, 3-22 palabras, sin números con signo, conserva jugador/cifras y no inventa nombres.
- Limpieza: `genai.clean_text` (saca texto de dicts, quita markdown, corta texto roto con «…»), `sanitize_result` (también al leer `ai_cache`).
- Contexto de IA: `game_context.compact` + `STYLE_RULES` (español de España, solo datos del contexto) + `inbox.brief`/`memory_text`.

## 7. Frontend
- **Nueva sección** (4 pasos): entrada en `public/config/app.json → sections`; icono en `ui.js icons`; `views/<x>.js` con `renderX(ctx)` y `bindX(ctx)`; registrar en `views/section.js` (`sectionRenderers`, `sectionBinders`, `MOVED`). Si debe aparecer en Resumen/Mapa/Ruta: `summary.js`, `map-menu.js`, `season_path.MILESTONES`.
- Pestañas: `renderSectionShell({career,title,description,panes,…})`, `bindSectionNav`, `runSectionLoader`. Tras cada `await` comprobar `scope.isActive()`.
- `api.js`: `apiFetch` añade ctx y timeouts; `memoized()`/`clearApiMemo()`; escritores que avisan (`postSquadEditor`, `saveRulesSettings`, `updateShortlist`, `postInbox`).
- Datos cambiados: `window.dispatchEvent(new CustomEvent("career-data-changed"))`; «Actualizar datos» = `applyDataUpdate()`.
- Componentes: `panel`, `section`, `tag`, `notice`, `emptyState`, `errorState`, `setViewNotice`, `toast` (`ui/components.js`); `table-sort.js`; `position-filter.js`; `combobox.js`; `.filter-bar`; `.data-table` en `.table-wrap`; `ratingBadge`/`ratingClass` (≥85 elite, ≥78 gold, ≥70 silver, ≥60 bronze, <60 low gris pizarra); `playerLink`; pop-ups `.app-dialog-overlay > .app-dialog`; esqueletos `.skeleton*`.
- CSS: variables en `:root` (`--bg`, `--bg-card`, `--line`, `--text`, `--text-muted`, `--accent`, `--gold`, `--danger`, `--warn`, `--info`, `--radius`, `--club`) y `panels.css` (`--space-*`, `--r-*`, `--tag-*`). Tema oscuro, sin fuentes externas. Prefijos por vista: `ed-`, `sc-`, `sr-`, `sp-`, `sum-`, `gctx`, `ui-`.
- Textos: español de España, frases cortas; «» para botones, reglas y citas; dinero con `formatMoney` («1,5 M€», «250 mil €», «—»), sueldos «/sem», diario «1.500.000 €», decimales con coma, signo «−» (U+2212); estados «Cumples / En el límite / Te pasas / A tu criterio», «Cumplido / En curso», «Viable / Difícil / Improbable». Los remitentes tratan de usted al entrenador. Sin nombres reales de periodistas ni medios.

## 8. Convenciones de código
- Python: `from __future__ import annotations`, docstring de módulo en español con el qué y el porqué, constantes en MAYÚSCULAS, helpers `_privados`, `load` tolerante y `_store` atómico, claves aditivas con `setdefault`, `ValueError` en español → 400, lo secundario en `try/except` para no bloquear la acción principal, aleatoriedad con semilla de texto, contexto activo con try/finally.
- JS: módulos ES, `escapeHtml` en todo dato, `data-*` para eventos, `CustomEvent` entre módulos, toast tras cada acción, doble pulsación para lo peligroso.
- `CAMBIOS.md`: una sección `##` por funcionalidad, viñetas en español llano (qué cambia, dónde se ve, ejemplo del Ural), cierre con «Archivos:» y «API:»; arreglos como «Fallo / Causa / Arreglo»; decir si las partidas antiguas siguen valiendo.
- Pruebas: nunca sobre `aur`. Copiar a `zz_prueba_<tema>` sin `meta.csv` (no sale en Setup) y usar ese `profileId`. Ojo: `data/career_saves` está versionado en git.

## 9. Huecos e incoherencias detectados
1. `roster-tools.fixed.js` es el único archivo del Mercado; conviene renombrarlo.
2. Restos: `_backup_antes_rediseno/`, `_tmp_summary.css.part`, `.patch`, `src/` en la raíz, dos entornos (`.ven`, `.venv`); README y `commands.txt` desfasados.
3. «add» (fichaje) no lanza `_inbox_sync_later` (venta sí).
4. Alta manual de canterano («youth») sin movimiento, fee, diario ni mensaje; «academy_promote» sí.
5. Cambios de dinero desde la Bandeja y respuestas de cierre escriben `squad.json` sin `clearApiMemo` ni `career-data-changed`.
6. «Cerrar el invierno» solo cambia la fase de la ruta; un `checkpoint` guardado en fase final se guarda como `winter` y puede sobrescribir el de mitad de temporada. A verificar.
7. `_inbox_sync_later` no hace nada si `story_state.json` aún no existe.
8. `budgetRef` no se recalcula por temporada.
9. Dos contadores de temporada (`meta.csv season` desde 1, `seasonOffset` desde 0).
10. Año de inicio calculado en varios sitios; tipos de movimiento, etiquetas y formateadores de dinero duplicados (back y front).
11. CSS: `.btn-primary`, `.data-table`, `.rating`, `.pill` definidos dos veces; `panels.css` pisa estilos y no todas las vistas están migradas.
12. Partes de IA retiradas (temporada, prensa, junta) siguen en `genai.TOOLS`/`ai_jobs.TOOLS`.
13. Borrar en el diario manda la lista en memoria del front; si está vieja, `drop_movements` puede descontar movimientos nuevos.
14. `fc_ural_yekaterinburg/default/` se crea al visitar con el perfil por defecto.
15. Sin tests de `main`, `overlay` ni `rules_engine`: las cadenas de efectos no están cubiertas.

---

# Parte 2. Borrador de `SKILL.md` (skill principal)

Nombre sugerido: `fifa-cm-dev`. Ubicación: `.claude/skills/fifa-cm-dev/SKILL.md`.

```markdown
---
name: fifa-cm-dev
description: Úsala al añadir o cambiar cualquier funcionalidad de FIFA CM Enhancer (backend FastAPI, frontend Vite, partidas en data/career_saves). Garantiza el mismo formato, respeta ctx y repasa los efectos en cascada de fichajes, ventas, cantera, invierno, cierre de temporada, Bandeja, reglas, objetivos, edades e IA.
---

# FIFA CM Enhancer: guía de desarrollo

## Antes de escribir código
1. Identifica qué evento o acción toca tu cambio y repasa la tabla «Si tocas X, revisa Y».
2. Lee el módulo vecino más parecido y copia su estructura.
3. Todo lo que cambie datos de partida debe pasar por `overlay` y respetar `ctx` (edición|club|perfil).

## Arquitectura en una pantalla
- Backend `backend/app/`: `main.py` (endpoints, Editor), `overlay.py` (squad.json y operaciones), `data.py` (CSV, mercado, viabilidad), `rules_engine.py` + `stories.py` (reglas, historias), `realism.py`, `inbox.py` (Bandeja), `season_*.py`, `game_context.py`, `genai.py`.
- Frontend `frontend/src/`: `router.js`, `api.js`, `ui.js`, `ui/*` (componentes), `views/*` (secciones), `public/config/app.json` (secciones).
- Partida: `data/career_saves/<ed>/<club>/<perfil>/` (squad.json, rules.json, story_state.json, season_log.json, season_path.json, season_close.json, season_reviews.json, ai_cache.json, chat.json, shortlist.json, transfer_reports.json y CSV). Nunca tocar `data/*.csv` base.

## Reglas de oro
- **El motor decide, la IA redacta.** La IA solo da texto; toda cifra y efecto sale del backend. Siempre debe existir texto de plantilla si no hay Ollama.
- Contexto: lee la partida con `overlay`/`data`, no abras `squad.json` a mano. En endpoints con body fija `overlay.set_active(...)` con try/finally o usa `_ActiveSave`.
- Claves nuevas en JSON: aditivas, con `setdefault`; las partidas antiguas deben seguir valiendo.
- Escritura atómica (tmp → replace). Lo secundario en `try/except` para no bloquear la acción principal. Errores de usuario: `ValueError` en español.
- **Nunca pruebes sobre `aur`.** Copia a `zz_prueba_<tema>` sin `meta.csv` y usa ese `profileId`.

## Si tocas X, revisa Y
- **Fichaje / llegada**: presupuesto (`_adjust_budget`), salario disponible (`_adjust_wage`), `budgetFee/budgetWage` en el movimiento, diario (`_record_transaction` con `movementId`), ventana y cupo (+extra), reglas (ventanas, presupuesto, jerarquía, estrella, extracomunitarios, rival, plantilla, identidad), Mercado (`taken_ids`, «Ya en tu plantilla»), Bandeja (`_check_restrictions`, `_trigger_moves`; decide si lanzar `_inbox_sync_later`), ruta de temporada, saldo por temporada.
- **Venta / cesión / salida / rescisión / fin de cesión**: lo anterior con signo contrario, `extraSlot` si es titular, cedidos a tu club solo fin de cesión, `loanedOut` vuelve en `advance`, regla `no_sell` de la Bandeja, ánimos.
- **Cantera / canterano**: `promote_youth`, movimiento «youth» sin plaza, fee/sueldo, diario, `age_academy` en `advance`.
- **Editar jugador**: `update_player` (rol, estado, edad con `ageManual`), viabilidad, once ideal y prestigio.
- **Edades**: siempre desde `dob` (1 agosto en verano, 1 enero en invierno); `ageManual` manda; `ages.record_period`.
- **Invierno**: `open_winter` (winterDelta, winterStart), `season_log`, evolución de mercado, edades de enero, sync de Bandeja, ruta.
- **Cierre / pasar de temporada**: preguntas de cierre → `advance_season` → reinicio de `seasonStart` → castigo de junta → `season_review` → edades → `meta.csv` → sync de Bandeja → mercado +2. Orden exacto en `main.squad_editor_post`.
- **Reglas / historias / retos**: `rules_engine` (niveles, `measures`, `risk_report`), `stories`, qué es «a tu criterio» (acaba en `season_close`), reflejo en Mercado (rojo), Editor, Reglas y contexto de IA. Cambia la huella de la IA.
- **Objetivos de la junta**: `realism.board_objectives`, referencia `seasonStart`, marcas ±4 en el cierre, objetivos sin seguimiento → preguntas de cierre.
- **Bandeja / sucesos / promesas**: ver skill `bandeja-mensajes`.
- **IA**: `game_context.compact`, `STYLE_RULES`, `sanitize_result`, huella en `ai_jobs`, aviso de «desactualizada».

## Dinero y datos cambiados
Toda acción que cambie datos de partida en el front debe terminar en `clearApiMemo()` y `career-data-changed` (usa `postSquadEditor`/`saveRulesSettings`/`postInbox`). Si el cambio sale de la Bandeja o del cierre y toca presupuesto, hazlo igual.

## Frontend: añadir una sección
1. Entrada en `public/config/app.json → sections`.
2. Icono en `ui.js icons` si hace falta.
3. `views/<x>.js` con `renderX(ctx)` y `bindX(ctx)`; comprueba `scope.isActive()` tras cada `await`.
4. Registrar en `views/section.js`; si sale en Resumen/Mapa/Ruta: `summary.js`, `map-menu.js`, `season_path.MILESTONES`.

## Formato y estilo
- Componentes compartidos: `panel`, `tag`, `notice`, `emptyState`, `errorState`, `toast`, `table-sort`, `position-filter`, `combobox`, `.filter-bar`, `.data-table` en `.table-wrap`, pop-ups `.app-dialog-overlay > .app-dialog`, esqueletos `.skeleton*`. No copies código: reutiliza.
- Color de media: ≥85 elite, ≥78 gold, ≥70 silver, ≥60 bronze, <60 low. Usa `ratingBadge`.
- CSS: solo variables de `:root` y `panels.css`; sin fuentes externas; prefijo propio por vista.
- Textos: español de España, frases cortas, «» para botones/reglas/citas, dinero «1,5 M€» / «250 mil €» / «—», sueldos «/sem», signo «−», decimales con coma, estados «Cumples / En el límite / Te pasas / A tu criterio». Remitentes de la Bandeja tratan de usted. Sin nombres reales de periodistas ni medios.
- Python: docstring de módulo en español, `from __future__ import annotations`, constantes en MAYÚSCULAS, helpers `_privados`.

## Pruebas y documentación
- Tests: scripts `python -m backend.tests.<nombre>` (sin tocar disco). Añade un `test_*` al módulo más cercano y enlázalo en su `__main__`.
- Prueba de extremo a extremo sobre una copia `zz_prueba_*` del Ural (FIFA 17).
- Documenta en `CAMBIOS.md`: sección `##`, viñetas en español llano con ejemplo, cierre con «Archivos:» y «API:»; arreglos como «Fallo / Causa / Arreglo»; indica si las partidas antiguas siguen valiendo.

## Trampas conocidas
- «add» no lanza `_inbox_sync_later` (venta sí).
- Alta manual de canterano («youth») no genera movimiento ni diario.
- Cerrar el invierno solo cambia la fase de la ruta; la ventana de `squad.json` sigue en winter hasta `advance`.
- Dos contadores de temporada (`meta.csv season` desde 1, `seasonOffset` desde 0).
- `data/career_saves` está versionado en git: no incluir partidas de prueba en commits.
```

---

# Parte 3. Skills adicionales recomendadas

| Nombre | Cuándo se usaría |
|---|---|
| `bandeja-mensajes` | Al añadir un disparador, suceso, voz o secuencia (`event_voices`), promesa o restricción. Reglas fijas: 3 respuestas, una que mueva medidores, motor decide / IA redacta, validaciones de IA, claves `offset:window`, test en `test_inbox_rules`. |
| `nueva-regla-o-reto` | Al crear o modificar una regla o historia (`rules_engine`, `stories`): niveles, `measures`, riesgo, qué es «a tu criterio» (acaba en `season_close`), y su reflejo en Mercado, Editor, Reglas e IA. |
| `probar-en-copia` | Siempre que haya que verificar algo con datos reales: crear `zz_prueba_*` sin `meta.csv`, ejecutar tests, llamar a endpoints con `profileId`, comparar `squad.json`/`story_state.json`/`season_log` antes y después, no versionar. |
| `ui-kit` (opcional) | Al construir una pantalla nueva: componentes compartidos, franjas de color, pop-ups, esqueletos y textos, para no duplicar código ni CSS. |
| `limpieza-tecnica` (opcional) | Para saldar la deuda de la sección 9: renombrar `roster-tools.fixed.js`, unificar año de inicio, tipos de movimiento, formateadores de dinero y CSS duplicado, y añadir tests de efectos de `overlay` y `rules_engine`. |
