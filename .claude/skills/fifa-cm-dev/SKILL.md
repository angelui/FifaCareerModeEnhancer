---
name: fifa-cm-dev
description: Guía de desarrollo de FIFA Career Companion (FifaCMEnhancer_v2, FastAPI + Vite vanilla). Úsala SIEMPRE antes de añadir o cambiar cualquier cosa de la app (backend/app, frontend/src, app.json, CAMBIOS.md) para respetar la arquitectura, el contexto de partida (ctx), los archivos de career_saves y las cadenas de efectos que dispara cada acción (presupuesto, salario disponible, diario, cupos por ventana, reglas, junta, Bandeja, promesas, IA desactualizada, «Actualizar datos», ruta de la temporada). También para dudas de «cómo funciona X» en esta app.
---

# FIFA Career Companion · guía de desarrollo

App offline que acompaña el modo carrera de FIFA 15-22. El jugador juega en su consola y apunta aquí lo que pasa; la app aplica realismo (reglas, junta, Bandeja con consecuencias, IA local con Ollama). Todo en **español de España**.

Skills hermanas (cárgalas cuando toque):
- `bandeja-mensajes`: mensajes, sucesos, promesas y voces de la Bandeja (`inbox.py`, `event_voices.py`).
- `nueva-regla-o-reto`: reglas de dificultad, retos de historia y objetivos de la junta.
- `ui-kit`: componentes y estilos compartidos del frontend, y normas para rediseñar.
- `probar-en-copia`: cómo probar sin tocar la partida real.

Referencias de esta skill (léelas cuando el cambio las toque):
- `references/cadenas-de-efectos.md`: **qué cambia en cascada con cada acción**. Obligatoria si tocas el Editor, el Mercado, el paso de temporada, la Bandeja, las reglas o el dinero.
- `references/archivos-partida.md`: cada archivo de `data/career_saves/<ed>/<club>/<perfil>/`, qué guarda y quién lo lee o escribe.
- `references/backend.md`: módulos, endpoints, contexto `ctx` y cachés.

## Arranque y tests

Instalación y descripción de la app en `README.md`; arranque y solución de problemas en `commands.txt`. Actualízalos si cambias cómo se arranca o una sección.
- Backend (desde la raíz, con `.venv` activado): `uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000`. Al arrancar se prepara el buscador de las ediciones con partidas.
- Frontend: `cd frontend` y `npm.cmd run dev` → http://localhost:5173 (strictPort, proxy de `/api` a 8000).
- IA opcional: Ollama con `qwen2.5:3b` (`frontend/public/config/app.json` → `ai.ollamaModel`, o `OLLAMA_MODEL`/`OLLAMA_BASE_URL`). **Todo debe funcionar sin Ollama** (texto de plantilla o evaluación automática).
- Tests: scripts en `backend/tests/` ejecutables con `python -m backend.tests.test_inbox_rules` (también `test_competitions`, `test_career_story`, `test_checkpoint_moment`, `test_season_goals`, `test_market_review`, `test_save_copies`; `test_career_story` puede fallar si Ollama está encendido, porque `narrate` usa la IA); valen con pytest. No tocan las partidas: construyen estados en memoria, sustituyen `inbox.load`/`inbox._store` o usan una carpeta temporal (`test_save_copies`).
- Para probar con datos reales sigue `probar-en-copia`: **nunca escribas en la partida `aur` del FC Ural** ni en otra partida real.

## Arquitectura en una pantalla

- Base de datos: `data/players_XX.csv` (+ `other_dataset_15_22/`). **Nunca se modifica.** Todo cambio de la partida va a `data/career_saves/<edición>/<club_slug>/<perfil_slug>/`.
- `overlay.py` es la plantilla editada (`squad.json`) y el **contexto activo**: el frontend manda `?ctx=edición|club|perfil` en cada petición (`api.js/apiFetch`, desde el localStorage `fifa-cm-career`); `SaveContextMiddleware` lo fija en un ContextVar y `data.players_for_club`, `club_baseline`, `rules_state`, `season_start_year`, `market_frame`… ven la partida. Los endpoints con `edition/team/profileId` en el body fijan el contexto a mano: `token = overlay.set_active((e, t, p))` + `try/finally overlay.reset_active(token)`, o `with _ActiveSave(key)`.
- Un solo constructor de contexto para narrativas, IA y chat: `game_context.build` (+ `compact` para la IA). Si añades un dato que la IA o el chat deban conocer, añádelo ahí.
- Regla de la Bandeja: **el motor decide los efectos, la IA solo redacta**.
- Temporadas: `seasonOffset` (0, 1, 2…) en `squad.json`; año de inicio = `2000 + edición − 1 + offset` (usa `realism.season_start_year(edition)` con el contexto activo o `ages.first_start_year(edition) + offset`; no inventes otra fórmula). Ventana `summer|winter` (`overlay.current_window`). La fase «end» solo existe en la ruta de la temporada (`season_path.json`); la ventana sigue en `winter` hasta pasar de temporada.
- **Revisión de octubre / marzo** (`action: "review"`, `overlay.run_review`, clave `reviews`): marca de mitad de periodo. No cambia ventana, medias ni contadores y no bloquea movimientos; después solo se avisa «Fuera de ventana: solo agentes libres». Para mostrar el momento de la temporada usa `overlay.moment_label`, no `window`.
- **Guardar y cargar partida** (`save_copies.py`): copias completas en `_backups/partidas/<ed>/<club>/<perfil>/<id>/`, fuera de git.
- Hay un segundo contador, `meta.csv season` (empieza en 1), que sube con `_bump_saved_season`. No los mezcles.

## Lista de comprobación para cualquier cambio

1. **¿Qué archivo de partida toca?** Lee `references/archivos-partida.md`. Las claves nuevas son siempre **aditivas** (`setdefault`, valor por defecto vacío) para que las partidas antiguas sigan valiendo; dilo en CAMBIOS.md. Un dato nuevo debe ir en un archivo suelto de la carpeta de la partida (no en una subcarpeta) para entrar en las copias de «Guardar partida»; si un módulo nuevo escribe en segundo plano, añade su `_LOCK` a `save_copies._quiet()`.
2. **¿Qué cadena de efectos dispara?** Lee `references/cadenas-de-efectos.md` y repasa cada eslabón: presupuesto (`maxTransfer`), salario disponible (`maxWage`), movimiento con `mid`, `budgetFee`/`budgetWage`, apunte en el diario (`transactions.csv` con `movementId`), cupo de la ventana y fichajes extra, reglas y retos en peligro, objetivos de la junta (referencia `seasonStart`), Bandeja (`_inbox_sync_later` o la próxima `inbox.sync`), promesas y reglas temporales, huella de la IA (`ai_jobs.fingerprint`), «Actualizar datos» (`career-data-changed`), ruta de la temporada (hitos automáticos), resumen de cierre y celebración.
3. **Frontend tras escribir:** cualquier POST que cambie la partida debe acabar en `clearApiMemo()` + `window.dispatchEvent(new CustomEvent("career-data-changed"))` (ya lo hacen `postSquadEditor` y `saveRulesSettings`). Si cambia la Bandeja: `inbox-changed`. Preselección: `shortlist-changed`. Una vista abierta que deba refrescarse escucha `career-data-changed` (modelo: `views/squad-info.js`). Sin esto, «Actualizar datos» no se enciende y las secciones cacheadas siguen viejas.
4. **IA:** si la nueva información debe llegar a la IA, pásala por `game_context` y respeta `genai.STYLE_RULES`; limpia siempre la salida con `genai.clean_text`/`sanitize_result`; ten respaldo sin Ollama.
5. **Ruta de la temporada:** si la acción completa un hito, añade su `auto` en `season_path.MILESTONES` y el dato en `facts` de `main._season_path_view`.
6. **Contexto para todo:** si el dato debe verse en Resumen, Contexto de la partida, chat o Historia, revisa `views/summary.js`, `views/game-context.js`, `career_chat.snapshot` y `career_story`.
7. **Tests:** añade un `test_*` al script de `backend/tests` que corresponda y su llamada en el bloque `__main__`. Ejecútalo.
8. **CAMBIOS.md:** documenta (formato abajo).

## Convenciones de código

**Python (`backend/app`)**
- `from __future__ import annotations`; docstring del módulo en español con el qué y el porqué; comentarios en español.
- Constantes en MAYÚSCULAS con comentario; helpers privados con `_`.
- Persistencia por módulo: `_path(edition, team, profile) -> save_dir(...) / "archivo.json"`; `load` tolerante (devuelve `{}`/`[]` si falta o está roto); `_store` atómico: escribir `.tmp` y `tmp.replace(path)`, `json.dumps(..., ensure_ascii=False, indent=1)`.
- Errores para el usuario: `raise ValueError("texto en español")` → `main.py` lo convierte en HTTP 400 (`HTTPException(status_code=400, detail=str(error))`). Ollama caído → 503; respuesta rara de la IA → 502.
- Lo secundario (resúmenes, Bandeja, histórico de edades) va en `try/except Exception` para **no bloquear nunca** la acción principal.
- Trabajo lento o de IA en hilos daemon; estado compartido con lock (`inbox._LOCK` es `RLock`).
- Aleatoriedad reproducible: `random.Random(f"{edition}|{team}|{offset}|{id}")`.
- Dinero en texto: `stories.money()` («1,5 M€», «250 mil €»).
- Al editar `squad.json`: `current = overlay.load(...)` (o `materialize` si no existe), copia con `{**current, "players": [dict(p) for p in ...]}`, cambia, `overlay._log(current, "texto")`, `overlay.store(...)`.

**JavaScript (`frontend/src`)**
- Módulos ES sin framework. Cada vista exporta `renderX(ctx)` (devuelve HTML, normalmente un esqueleto) y `bindX(ctx)`.
- Plantillas de cadena con `escapeHtml` en **todo** dato; eventos con atributos `data-*`; comunicación entre módulos con `CustomEvent` en `window`.
- Tras cada `await` en una vista: `if (!scope.isActive()) return;` (`beginSectionScope`).
- Llamadas al backend solo por `api.js` (añade funciones allí con `saveBody(career)` y el timeout adecuado).
- Componentes y estilos: skill `ui-kit`.

**Nueva sección del menú**
1. Entrada en `frontend/public/config/app.json → sections`: `{id, label, description, icon, group: "club"|"ai", hidden?}`.
2. Icono en `ui.js → icons` si hace falta.
3. `views/<id>.js` con `renderX`/`bindX`, usando `renderSectionShell({career, title, description, panes, defaultPane, navId})` + `bindSectionNav(navId, {onActivate})` + `runSectionLoader(scope, root, task, {message})`.
4. Registrar en `views/section.js` (`sectionRenderers`, `sectionBinders`); si sustituye a otra, redirección en `MOVED`.
5. Si debe salir en Resumen (pestaña del Mapa del club, `#/map?tab=resumen`), Mapa o Ruta: `views/summary.js`, `views/map-menu.js` (`PLACES`, `GLYPHS`), `season_path.MILESTONES`.

## Textos de la interfaz

- Español de España, frases cortas, verbos en imperativo en botones. Nombres de botones y reglas entre «comillas angulares».
- Dinero: `formatMoney` (`views/section-shell.js`): «1,5 M€», «250 mil €», «—» si es 0. Sueldos con «/sem». Decimales con coma («2,3 s»). En el diario, «1.500.000 €».
- Efectos: «Junta +5», «Afición −3» (signo menos U+2212). Nunca enseñes cifras de impacto en el formulario de sucesos.
- Estados ya establecidos (reutilízalos, no inventes sinónimos): reglas «Cumples / En el límite / Te pasas / A tu criterio»; objetivos «Cumplido / En curso / A tu criterio»; viabilidad «Viable / Difícil / Improbable»; roles «Crucial / Importante / Rotación / Promesa / Suplente»; estado «Transferible / Cedible / Se retira».
- Remitentes de la Bandeja tratan de usted al entrenador. No uses nombres reales de periodistas ni de medios.

## Cómo documentar en CAMBIOS.md

- Una sección `##` (o `###` si amplía otra) por funcionalidad, añadida al final.
- Viñetas en español llano pensadas para el usuario: qué cambia, dónde se ve, un ejemplo concreto (mejor con datos del FC Ural), qué pasa con las partidas que ya existen.
- Arreglos: **Fallo** (qué veía el usuario) → causa → **Arreglo**.
- Cierra con «Archivos:» (nuevos y cambiados) y, si aplica, «API:» con los endpoints. Funciones, archivos y constantes entre comillas invertidas.

## Huecos conocidos (no los copies; arréglalos si tocas esa zona)

- El alta manual de canterano (`action: "youth"`) no crea movimiento, ni apunte en el diario, ni cobra fee, ni genera mensaje; `academy_promote` sí.
- `postInbox` y las respuestas de cierre pueden cambiar el presupuesto (squad.json) pero el front no limpia el memo ni enciende «Actualizar datos».
- (Arreglado) El cierre guardado con `checkpoint` decide su momento con `main._checkpoint_moment`: `winter` solo si la ventana es invierno y el invierno no está cerrado en la ruta; si no, `end`. Si tocas cierres, usa ese helper y no la ventana a pelo.
- El canterano subido con `academy_promote` se apunta en el diario con tipo `signing` (detalle «Sube de la cantera…»), no con un tipo propio.
- El castigo de la junta (`boardMet=False`) fija `maxTransfer` = presupuesto base del juego × (1 − recorte): borra el presupuesto fijado a mano y el dinero de la Bandeja.
- `budgetRef` de la Bandeja no se recalcula por temporada.
- Lógica repetida: tipos de movimiento (`ARRIVAL_KINDS` en overlay y rules_engine, `MOVE_IN` en inbox y career_story, `KINDS` en market_sim), etiquetas (`STATE_LABEL` en game_context y career_chat), formateadores de dinero en el front, cálculo del año de temporada. Si añades un tipo o etiqueta, actualízalos todos o centraliza.
- `views/roster-tools.fixed.js` es el Mercado (no hay otro). `views/map-scene.js` no lo importa nadie. Hay reglas CSS duplicadas (lista en `ui-kit`).
- `data/career_saves` está versionado en git: no hagas commit de partidas de prueba.
