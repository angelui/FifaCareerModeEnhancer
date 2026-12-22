---
name: ui-kit
description: Componentes, estilos, patrones y normas de rediseño compartidos del frontend de FIFA Career Companion (Vite + JS sin framework, frontend/src). Úsala al crear, cambiar o rediseñar una pantalla, panel, tabla, formulario, botón, aviso o pop-up para reutilizar las piezas comunes (ui/components.js, ui.js, section-shell, section-nav, section-loader, table-sort, position-filter, combobox, player-detail) y las variables de styles.css/panels.css, en lugar de copiar HTML o CSS.
---

# Kit de interfaz

Regla: **antes de escribir HTML o CSS nuevo, busca la pieza que ya existe.** Un mismo tipo de panel debe verse igual en todas las páginas. Lee también `fifa-cm-dev` (sección «Nueva sección del menú» y «Textos de la interfaz»).

## Qué se mantiene y qué puede cambiar

- **Cambio normal** (sección nueva, arreglo): sigue toda la skill, para que todo se vea igual.
- **Rediseño estético**: se mantienen las piezas en JS, la estructura, los datos, los textos y los «Requisitos de cualquier estilo». El apartado «Aspecto de hoy» es solo el punto de partida, no una norma: colores, formas, tipografías, sombras, densidad y tema oscuro se pueden cambiar. No descartes una propuesta porque no se parezca a lo actual.
- Cuando el usuario elija un estilo, actualiza «Aspecto de hoy» con él.

## Estructura de la app

- `router.js` pinta la barra lateral (`.app-sidebar`, con «Guardar partida», «Cargar partida» y «Cambiar de club» al pie), la ruta de la temporada arriba (`#season-path`) y el contenido (`#app-main`, lo único que cambia al navegar). Setup y lo abierto con `origin=setup` van sin ese marco.
- **Mapa del club** (`views/map-menu.js`): pestañas «Mapa global» (`#/map`) y «Resumen» (`#/map?tab=resumen`). Resumen ya no es una sección: `summary.js` exporta `renderSummaryContent` y `bindSummary`; `#/section?id=summary` redirige allí.
- **Plantilla** es la primera pestaña del Editor. `squad-info`, `ai-lab` y `journal` redirigen con `MOVED` (`views/section.js`).

## Piezas en JS

**`ui.js`**
- `escapeHtml(v)`: úsalo en **todo** dato que pintes.
- `icon(nombre, clase)` (iconos en `icons`), `button(label, {variant: primary|ghost|danger|link, className, attrs})`.
- `ratingBadge(valor)` y `ratingClass`: ≥85 elite, ≥78 gold, ≥70 silver, ≥60 bronze, <60 low (los tramos no cambian; sus colores sí pueden). `positionTag`/`positionTags`, `stars(n)`.
- `clubHue`/`clubInitials` (escudo genérico), `foldText` (búsqueda sin tildes), `nationalitiesToShow`.

**`ui/components.js`** (sistema de paneles; estilos en `panels.css`)
- `panel({title, sub, actions, body, foot, tone: ""|ok|warn|bad|accent, flush, cls, id})`.
- `section({title, sub, actions, body})`: sub-bloque dentro de un panel.
- `tag(texto, tone)`, `notice({tone: info|ok|warn|bad, title, body})`.
- `emptyState(texto, acción)`, `errorState(mensaje)`: trae «Reintentar», que relanza la sección.
- `setViewNotice(key, {tone, summary, body})`: aviso plegable en la cabecera de la vista.
- `toast(html, tone, {ms})`.

**Estructura de sección**
- `views/section-shell.js`:
  - `renderSectionShell({career, title, description, content | panes, defaultPane, navId, actions})`;
  - `formatMoney` («1,5 M€»), `renderStatus`;
  - `renderClubPicker`/`bindClubPicker`, `renderPlayerTable`.
- `ui/section-nav.js`: `renderSectionNav(panes, activo, navId)` y `bindSectionNav(root, {onActivate, defaultPane})`. Cada pestaña se pinta al abrirla por primera vez.
- `ui/section-loader.js`: `runSectionLoader(scope, root, task, {message, detail})`, `renderCareerRequiredPanel`, `assertCareerReady`.
- `ui/loading.js`: `renderLoadingPanel`, `runWithLoading`, `startLoadTimer`.
- `section-scope.js`: `beginSectionScope()` → `scope.isActive()` tras cada `await`.

**Tablas, filtros y jugadores**
- `ui/table-sort.js`:
  - `nextSort`, `orderRows(items, state, columns, valueOf)`;
  - `sortButton(column, state)`, `paintSortIndicators`;
  - `positionRank`, `SORT_TITLE` (descendente → ascendente → original).
- `ui/position-filter.js`: `renderPositionFilter(id)` + `bindPositionFilter(scope, id, onChange)` (`POSITION_OPTIONS`).
- `ui/combobox.js`: `renderCombobox` + `mountCombobox(idPrefix, opciones)` para buscar clubes o jugadores; `formatLoadError`.
- `ui/player-detail.js`: `playerLink(player)` abre la ficha; llama a `rememberPlayers(lista)` al pintar.
- `ui/youth-pickers.js`: nacionalidad y posiciones de canteranos. `views/squad-pitch.js`: campo con arrastrar y soltar. `views/rival-map.js`: mapa de rivales.
- `ui/genai.js`: `bindGenAiButton({btn, statusRoot, career, scope, onSuccess})` para botones de IA, y `renderGenAiStatus`.

**Diálogos ya hechos (no dupliques):**
- `ui/event-dialog.js`: sucesos;
- `ui/season-close.js`: preguntas de cierre;
- `ui/season-review.js`: resumen de temporada;
- `ui/season-budget.js`: presupuesto de la temporada nueva;
- `ui/save-copies.js`: cargar partida (el mejor modelo para un pop-up nuevo: cierra con Escape, devuelve el foco y se bloquea mientras trabaja);
- `ui/career-chat.js`: chat;
- `ui/story-notices.js`;
- `ui/season-path.js`: ruta de la temporada.

**Datos cambiados**
- `postSquadEditor` y `saveRulesSettings` ya limpian el memo y lanzan `career-data-changed`. Si escribes por otra vía, hazlo tú.
- Una vista abierta que deba refrescarse sola escucha `career-data-changed` y se da de baja cuando `scope.isActive()` es falso (modelo: `onDataChanged` en `views/squad-info.js`).
- «Cargar partida» recarga la app entera; no refresques por partes.
- Tras la revisión de octubre o marzo no digas que el mercado está abierto: usa la etiqueta del backend (`overlay.moment_label`, `phaseLabel`), no la deduzcas de `window`.

## Requisitos de cualquier estilo

- 100 % offline: nada de CDN ni fuentes remotas. Si el estilo pide otra tipografía, el archivo va dentro del proyecto y con licencia que lo permita.
- Tablas largas legibles, y uso correcto en escritorio (1280 px) y móvil (375 px).
- Foco visible con teclado, contraste suficiente, `prefers-reduced-motion` respetado, y ningún estado que se distinga solo por el color.
- El color del club (`--club-hue`) cambia según el equipo: el diseño debe aguantar cualquier tono.

## Aspecto de hoy (22 de diciembre de 2026; se puede cambiar en un rediseño)

- Tema oscuro, acento verde, dorado para lo destacado, tarjetas con borde fino y radio de 16 px, fuentes del sistema (Segoe UI y Bahnschrift).
- Archivos: `styles.css` (general y vistas) y `panels.css` (paneles comunes, se carga después y manda) se importan en `main.js`; `season-path.css` en `router.js`; `map-menu.css` en `map-menu.js`; `squad-pitch.css` en `squad-pitch.js`.

- Variables en `styles.css :root`:
  - fondos: `--bg`, `--bg-elevated`, `--bg-card`, `--bg-soft`;
  - líneas y texto: `--line`, `--line-strong`, `--text`, `--text-muted`;
  - colores: `--accent` (verde), `--gold`, `--danger`, `--warn`, `--info`;
  - color del club: `--club-hue`, `--club`, `--club-soft`;
  - texto sobre el acento: `--accent-ink`; sombra: `--shadow`;
  - radios: `--radius`, `--radius-sm`; fuentes: `--font-sans`, `--font-display`.
- En `panels.css`: espacios `--space-1…6`, panel `--panel-pad-*` y `--panel-gap`, radios `--r-sm|md|lg`, etiquetas `--tag-*`, posiciones `--pos-gk|def|mid|att`.
- **No pongas colores ni medidas a mano**: usa las variables. Tonos: ok = `--accent`, warn = `--warn`, bad = `--danger`, info = `--info`.
- Clases existentes:
  - botones: `.btn` + `.btn-primary|ghost|danger|link`, tamaños `.btn-sm|xs`, `.btn-icon`;
  - `.ui-tag`, `.pill`, `.segmented` / `.seg-group`, `.form-group`, `.form-control`, `.filter-bar`, `.data-table`, `.empty-state`.
- CSS de una vista: añade al final de `styles.css` un bloque con comentario `/* ── Nombre de la vista ── */` y prefijo propio (`.ib-` Bandeja, `.ed-` Editor, `.gctx-` Contexto…). Si es grande, crea un `.css` y lo importas en el módulo que lo usa (como `squad-pitch.css`).
- Hay reglas definidas más de una vez: `.btn`, `.btn-primary`, `.btn-ghost`, `.data-table`, `.rating`, `.card` y `.pill` (las dos últimas también en `panels.css`). En el rediseño, deja una sola. Al tocar una, busca todas sus definiciones (`grep -n "^\.btn-primary" frontend/src/*.css`) antes de cambiarla.

**Trampas al rediseñar**
- Cambiar las variables **no basta**: hay cientos de colores escritos a mano en los CSS, sobre todo en `styles.css`. `squad-pitch.css` no usa ninguna variable.
- También hay colores en JavaScript: `rival-map.js`, `journal.js`, `setup.js`, `squad-editor.js`, `club-context.js` y `ui/season-review.js`. Pásalos a variables.
- `views/map-scene.js` (mapa ilustrado antiguo) no lo importa nadie: no lo rediseñes.

**Orden recomendado**
1. Propuestas de estilo sin tocar el código; el usuario elige.
2. Actualizar «Aspecto de hoy» con el estilo elegido.
3. Base común: variables, paneles, botones, tablas, menú y ruta de la temporada.
4. Sección a sección, con capturas de antes y después y el visto bueno del usuario. Sin cambiar funciones ni textos en el mismo paso.
5. Al final, borrar el CSS que ya no se use.

## Patrón de vista

```js
import { escapeHtml } from "../ui.js";
import { panel, emptyState } from "../ui/components.js";
import { renderSectionShell } from "./section-shell.js";
import { bindSectionNav } from "../ui/section-nav.js";
import { runSectionLoader } from "../ui/section-loader.js";
import { beginSectionScope } from "../section-scope.js";

export function renderMiVista({ career }) {
  return renderSectionShell({ career, title: "Mi vista", description: "Qué ves aquí, en una frase.",
    panes: [{ id: "uno", label: "Uno" }, { id: "dos", label: "Dos" }], defaultPane: "uno", navId: "mi-nav" });
}

export function bindMiVista({ career }) {
  const scope = beginSectionScope();
  bindSectionNav("mi-nav", {
    onActivate: async (paneId) => {           // se llama una vez por pestaña, al abrirla
      const root = document.querySelector(`[data-pane-panel="${paneId}"]`);
      const data = await runSectionLoader(scope, root, () => fetchAlgo(career), { message: "Cargando…" });
      if (!data || !scope.isActive()) return;   // runSectionLoader pinta la carga y el error; el resultado lo pintas tú
      root.innerHTML = data.items.length ? panel({ title: "…", body: "…" }) : emptyState("Aún no hay nada.");
    },
  });
}
```

`bindSectionNav` acepta el id o el elemento y llama a `onActivate(paneId)` solo la primera vez que se abre cada pestaña. `runSectionLoader` devuelve el resultado de la tarea (o `null` si cambiaste de sección) y, si falla, pinta `errorState`. Mira una vista parecida (`views/academy.js`, `views/realism.js`) antes de copiar el patrón.

## Comprobar en el navegador

- Arranca el front y el backend si no lo están, o usa los que ya corren; no pares lo que no arrancaste. Usa una copia de la partida (`probar-en-copia`).
- Mira la vista a 1280 px y a 375 px (móvil), con la consola sin errores.
- Prueba el estado vacío, el de error (backend parado o 400) y el de carga.
