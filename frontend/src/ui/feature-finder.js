// Buscador de funciones y jugadores (Ctrl + K o el botón del menú).
// FEATURES dice dónde está cada función: ruta, pestañas que hay que abrir (de fuera a dentro) y elemento
// que se señala. Si mueves o añades una función, actualiza su línea.
import { fetchPlayerSearch } from "../api.js";
import { isCareerReady, loadCareer } from "../state.js";
import { escapeHtml, foldText } from "../ui.js";
import { toast } from "./components.js";
import { openPlayerDetail, rememberPlayers } from "./player-detail.js";

const MAP = "#/map";
const EDITOR = "#/section?id=squad-editor";
const MARKET = "#/section?id=roster-tools";
const AI = "#/section?id=ai-tools";

// here: está siempre a la vista, no hace falta cambiar de pantalla. key: para abrirla desde otros módulos.
const FEATURES = [
  { group: "Resumen", label: "Objetivos cumplidos de la junta", hash: MAP, tabs: ["global"], target: ".mm-kpi" },
  { group: "Resumen", label: "Mapa con todas las secciones", hash: MAP, tabs: ["global"], target: ".map-canvas" },
  { group: "Resumen", label: "Qué toca ahora", hash: MAP, tabs: ["global"], target: ".map-todo" },
  { group: "Resumen", label: "Ánimo de junta, vestuario y afición", hash: MAP, tabs: ["global"], target: ".mm-mood" },
  { group: "Resumen", label: "Tarjeta de Inicio: prestigio, once y presupuesto", hash: MAP, tabs: ["resumen"], target: "#sum-inicio" },
  { group: "Resumen", label: "Tarjeta del Club: proyecto, edades y valor", hash: MAP, tabs: ["resumen"], target: "#sum-club" },
  { group: "Resumen", label: "Tarjeta de Plantilla: roles y avisos", hash: MAP, tabs: ["resumen"], target: "#sum-plantilla" },
  { group: "Resumen", label: "Tarjeta del Editor: gastos, revisión y últimos movimientos", hash: MAP, tabs: ["resumen"], target: "#sum-editor" },
  { group: "Resumen", label: "Tarjeta del Diario de fichajes", hash: MAP, tabs: ["resumen"], target: "#sum-diario" },
  { group: "Resumen", label: "Tarjeta del Mercado: mejores opciones", hash: MAP, tabs: ["resumen"], target: "#sum-mercado" },
  { group: "Resumen", label: "Tarjeta del Director deportivo", hash: MAP, tabs: ["resumen"], target: "#sum-director" },
  { group: "Resumen", label: "Tarjeta de Informes de fichaje", hash: MAP, tabs: ["resumen"], target: "#sum-informe" },
  { group: "Resumen", label: "Tarjeta de Junta y rivales: objetivos y tabla", hash: MAP, tabs: ["resumen"], target: "#sum-junta" },
  { group: "Resumen", label: "Tarjeta de Reglas: rotas y dificultad", hash: MAP, tabs: ["resumen"], target: "#sum-reglas" },
  { group: "Resumen", label: "Tarjeta de Historia: arcos y último capítulo", hash: MAP, tabs: ["resumen"], target: "#sum-historias" },
  { group: "Resumen", label: "Tarjeta del Archivo de clubes", hash: MAP, tabs: ["resumen"], target: "#sum-archivo" },
  { group: "Resumen", label: "Abrir cada sección desde su tarjeta", hash: MAP, tabs: ["resumen"], target: "#sum-club [data-goto]" },
  { group: "Plantilla", label: "Avisos de la Bandeja para el Editor", hash: EDITOR, tabs: [], target: ".ui-view-notice" },
  { group: "Plantilla", label: "Añadir suceso", hash: EDITOR, tabs: [], target: "#editor-add-event" },
  { group: "Plantilla", label: "Añadir jugador (traspasado, cedido o libre)", hash: EDITOR, tabs: ["plantilla", "editor"], target: "#ed-search" },
  { group: "Plantilla", label: "Añadir jugador ficticio", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-youth summary" },
  { group: "Plantilla", label: "Editar edad, media y potencial", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-ovr", key: "squad" },
  { group: "Plantilla", label: "Editar valor, sueldo y contrato", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-money" },
  { group: "Plantilla", label: "Ver el precio desde el que se vende", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-sell" },
  { group: "Plantilla", label: "Marcar transferible, cedible o retirada", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-status" },
  { group: "Plantilla", label: "Cambiar el rol de un jugador", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-role" },
  { group: "Plantilla", label: "Guardar los cambios de un jugador", hash: EDITOR, tabs: ["plantilla", "editor"], target: "[data-save]" },
  { group: "Plantilla", label: "Guardar todos los cambios de la plantilla a la vez", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-savebar" },
  { group: "Plantilla", label: "Vender, ceder o dejar salir (Quitar)", hash: EDITOR, tabs: ["plantilla", "editor"], target: "[data-remove]" },
  { group: "Plantilla", label: "Ordenar la plantilla por cualquier columna", hash: EDITOR, tabs: ["plantilla", "editor"], target: ".ed-table .sort-btn" },
  { group: "Plantilla", label: "Ficha del jugador con sus atributos", hash: EDITOR, tabs: ["plantilla", "roster"], target: "[data-player-detail]" },
  { group: "Plantilla", label: "Roles del vestuario y avisos", hash: EDITOR, tabs: ["plantilla", "roles"], target: "#squad-roles-root" },
  { group: "Plantilla", label: "Plantilla en el campo, arrastrando jugadores", hash: EDITOR, tabs: ["plantilla", "roster"], target: ".pt-pitch" },
  { group: "Plantilla", label: "Cambiar de formación", hash: EDITOR, tabs: ["plantilla", "roster"], target: "[data-pt-formation]", key: "lineup" },
  { group: "Plantilla", label: "Colocar el once automáticamente", hash: EDITOR, tabs: ["plantilla", "roster"], target: "[data-pt-auto]" },
  { group: "Plantilla", label: "Plantilla completa en tabla", hash: EDITOR, tabs: ["plantilla", "roster"], target: "[data-roster-view=\"table\"]" },
  { group: "Plantilla", label: "Resumen: medias, edades, países y valor", hash: EDITOR, tabs: ["plantilla", "summary"], target: ".squad-summary-panel" },
  { group: "Plantilla", label: "Saldo por temporada", hash: EDITOR, tabs: ["plantilla", "changes"], target: ".season-balance" },
  { group: "Plantilla", label: "Apuntar un movimiento a mano", hash: EDITOR, tabs: ["plantilla", "changes"], target: ".tx-manual summary" },
  { group: "Plantilla", label: "Movimientos apuntados, con borrar", hash: EDITOR, tabs: ["plantilla", "changes"], target: ".delete-tx-btn" },
  { group: "Plantilla", label: "El mercado evoluciona con tu partida", hash: EDITOR, tabs: ["season"], target: "label:has(#ed-market-evo)" },
  { group: "Plantilla", label: "Progresión automática de medias", hash: EDITOR, tabs: ["season"], target: "label:has(#ed-auto-progression)" },
  { group: "Plantilla", label: "Revisión de octubre", hash: EDITOR, tabs: ["season"], target: "#ed-review" },
  { group: "Plantilla", label: "Apuntar cómo va la temporada", hash: EDITOR, tabs: ["season"], target: ".ed-checkpoint summary" },
  { group: "Plantilla", label: "Abrir el mercado de invierno", hash: EDITOR, tabs: ["season"], target: "#ed-winter" },
  { group: "Plantilla", label: "Pasar a la temporada siguiente", hash: EDITOR, tabs: ["season"], target: "#ed-advance" },
  { group: "Plantilla", label: "Ver el resumen de la última temporada", hash: EDITOR, tabs: ["season"], target: "#ed-season-review" },
  { group: "Plantilla", label: "Cierres apuntados", hash: EDITOR, tabs: ["season"], target: ".ed-cp-history summary" },
  { group: "Plantilla", label: "Reglas que rompes ahora", hash: EDITOR, tabs: ["info"], target: ".rules-banner" },
  { group: "Plantilla", label: "Indicadores: once, presupuesto y salario", hash: EDITOR, tabs: ["info"], target: ".kpi-row" },
  { group: "Plantilla", label: "Fichajes extra a mano", hash: EDITOR, tabs: ["info"], target: ".ed-slots" },
  { group: "Plantilla", label: "Masa salarial frente a junta y regla", hash: EDITOR, tabs: ["info"], target: ".wage-limits", key: "wages" },
  { group: "Plantilla", label: "Retos en peligro", hash: EDITOR, tabs: ["info"], target: ".risk-list, [class*=risk]" },
  { group: "Plantilla", label: "Cambiar presupuesto y salario disponible", hash: EDITOR, tabs: ["info"], target: "#ed-budget-save", key: "budget" },
  { group: "Plantilla", label: "Historial de cambios", hash: EDITOR, tabs: ["info"], target: ".ed-log" },
  { group: "Mercado", label: "Avisos de la Bandeja para el Mercado", hash: MARKET, tabs: [], target: ".ui-view-notice" },
  { group: "Mercado", label: "Limitaciones activas de tus reglas", hash: MARKET, tabs: [], target: ".gauges", key: "limits" },
  { group: "Mercado", label: "Cambiar reglas", hash: MARKET, tabs: [], target: ".limit-bar-head .link-btn" },
  { group: "Mercado", label: "Buscar por presupuesto y sueldo", hash: MARKET, tabs: ["suggestions"], target: "#suggestion-budget" },
  { group: "Mercado", label: "Buscar por posición", hash: MARKET, tabs: ["suggestions"], target: "#market-filters .pos-filter select, #market-filters select" },
  { group: "Mercado", label: "Buscar por nacionalidad", hash: MARKET, tabs: ["suggestions"], target: "#suggestion-nationality" },
  { group: "Mercado", label: "Buscar por edad", hash: MARKET, tabs: ["suggestions"], target: "#suggestion-min-age" },
  { group: "Mercado", label: "Priorizar nacionalidades del club", hash: MARKET, tabs: ["suggestions"], target: ".nat-priority" },
  { group: "Mercado", label: "Ocultar improbables", hash: MARKET, tabs: ["suggestions"], target: "label:has(#hide-improbable)" },
  { group: "Mercado", label: "Sin agentes libres", hash: MARKET, tabs: ["suggestions"], target: "label:has(#exclude-free-agents)" },
  { group: "Mercado", label: "Exjugadores, fichajes futuros y mercado", hash: MARKET, tabs: ["suggestions"], target: "#source-tabs" },
  { group: "Mercado", label: "Viabilidad y motivos de cada fichaje", hash: MARKET, tabs: ["suggestions"], target: "#suggestions-root .cell-verdict" },
  { group: "Mercado", label: "Preseleccionar", hash: MARKET, tabs: ["suggestions"], target: "#suggestions-root [data-shortlist]" },
  { group: "Mercado", label: "Ya lo he fichado", hash: MARKET, tabs: ["suggestions"], target: "#suggestions-root .signed-btn" },
  { group: "Mercado", label: "Recomendados", hash: MARKET, tabs: ["special"], target: "#special-root" },
  { group: "Mercado", label: "Tu preselección", hash: MARKET, tabs: ["shortlist"], target: "#shortlist-root" },
  { group: "Mercado", label: "Vaciar la preselección", hash: MARKET, tabs: ["shortlist"], target: "#shortlist-clear" },
  { group: "Mercado", label: "Simular fichajes", hash: MARKET, tabs: ["shortlist"], target: "#sim-root" },
  { group: "Mercado", label: "Buscar cualquier jugador", hash: MARKET, tabs: ["search"], target: "#roster-search" },
  { group: "Mercado", label: "Informes guardados y compararlos", hash: MARKET, tabs: ["ai-informe"], target: "#tr-tabs" },
  { group: "Reglas", label: "Retos del club: su deber y sus temporadas épicas", hash: "#/section?id=realism", tabs: ["club"], target: "[data-club-challenges]" },
  { group: "Herramientas de IA", label: "Ojeador (IA): informe de un jugador", hash: MARKET, tabs: ["ai-ojeador"], target: "#market-ai-host", key: "ai-ojeador" },
  { group: "Herramientas de IA", label: "Director deportivo (IA): fichajes y salidas", hash: MARKET, tabs: ["ai-director"], target: "#market-ai-host", key: "ai-director" },
  { group: "Herramientas de IA", label: "Informe de fichaje (IA)", hash: MARKET, tabs: ["ai-informe"], target: "#tr-generate", key: "ai-informe" },
  { group: "Herramientas de IA", label: "Resumen de tu reto (IA)", hash: "#/section?id=realism", tabs: ["setup"], target: "#challenge-summary-slot", key: "ai-reto" },
  { group: "Herramientas de IA", label: "Narrar un capítulo (IA)", hash: "#/section?id=game-context", tabs: ["gctx-story", "chapters"], target: "[data-cs-narrate], .cs-chapter.is-current:only-child", key: "ai-capitulo" },
  { group: "Herramientas de IA", label: "Preguntar a la IA", hash: MARKET, tabs: [], target: ".chat-launcher", here: true },
  { group: "Herramientas de IA", label: "Cambiar el modelo de IA", hash: AI, tabs: [], target: "#ai-model" },
  { group: "Herramientas de IA", label: "Comprobar la conexión con Ollama", hash: AI, tabs: [], target: "[data-ai-check]" },
  { group: "Toda la app", label: "Menú con todas las secciones", hash: MARKET, tabs: [], target: ".app-nav", here: true },
  { group: "Toda la app", label: "Ruta de la temporada y siguiente paso", hash: MARKET, tabs: [], target: "#season-path", here: true },
  { group: "Toda la app", label: "Guardar partida", hash: MARKET, tabs: [], target: "#save-game", here: true },
  { group: "Toda la app", label: "Cargar partida", hash: MARKET, tabs: [], target: "#load-game", here: true },
  { group: "Toda la app", label: "Cambiar de club", hash: MARKET, tabs: [], target: "#change-career", here: true },
];

const visible = (node) => node.getClientRects().length > 0;
const wait = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

async function until(find, timeoutMs = 8000) {
  const end = Date.now() + timeoutMs;
  for (;;) {
    const found = find();
    if (found) return found;
    if (Date.now() > end) return null;
    await wait(60);
  }
}

let goSeq = 0;

/** Abre la pantalla y las pestañas de una función y la señala un momento. */
async function goTo(feature) {
  const mine = ++goSeq;
  const main = document.getElementById("app-main");
  if (!feature.here) {
    if (window.location.hash !== feature.hash) {
      window.location.hash = feature.hash.slice(1);
      await wait(80);
    }
    await until(() => !main?.classList.contains("is-loading"), 20000);
    for (const id of feature.tabs) {
      const tab = await until(() => main?.querySelector(`[data-ed-tab="${id}"], [data-section-pane="${id}"], [data-realism-tab="${id}"], [data-cs-tab="${id}"]`), 20000);
      if (mine !== goSeq) return;
      tab?.click();
      await wait(60);
    }
  }
  const target = await until(() => [...document.querySelectorAll(feature.target)].find(visible));
  if (mine !== goSeq) return;
  if (!target) {
    toast(`«${escapeHtml(feature.label)}» no está disponible ahora mismo en tu partida.`, "warn");
    return;
  }
  for (let node = target.parentElement; node; node = node.parentElement) {
    if (node.tagName === "DETAILS") node.open = true;
    if (node.classList.contains("is-folded")) node.querySelector(".pf-toggle")?.click();
  }
  await wait(120);
  target.scrollIntoView({ block: target.offsetHeight > window.innerHeight * 0.55 ? "start" : "center", inline: "center" });
  target.classList.add("is-found");
  window.setTimeout(() => target.classList.remove("is-found"), 2600);
}

export function openFeature(key) {
  const feature = FEATURES.find((f) => f.key === key);
  if (feature) goTo(feature);
}

/** Secciones del menú, para poder ir a cualquiera desde el buscador. */
function menuSections() {
  return [...document.querySelectorAll("#app-shell .nav-item[data-nav-key]")].map((button) => ({
    group: "Secciones",
    label: button.querySelector("span:last-child, .nav-icon + span")?.textContent.trim() ?? "",
    open: () => button.click(),
  }));
}

function close() {
  const overlay = document.getElementById("feature-finder");
  if (!overlay) return;
  overlay.remove();
  overlay.returnFocus?.focus?.();
}

export function openFeatureFinder() {
  if (document.getElementById("feature-finder")) {
    close();
    return;
  }
  const career = loadCareer();
  if (!isCareerReady(career) || !document.getElementById("app-shell")) return;
  const overlay = document.createElement("div");
  overlay.id = "feature-finder";
  overlay.returnFocus = document.activeElement;
  overlay.innerHTML = `
    <div class="ff-box" role="dialog" aria-modal="true" aria-label="Buscar función o jugador">
      <input type="search" placeholder="Busca una función o un jugador, por ejemplo «simular» o «Jović»" aria-label="Buscar función o jugador" autocomplete="off" />
      <div class="ff-list"></div>
    </div>`;
  document.body.appendChild(overlay);
  const input = overlay.querySelector("input");
  const list = overlay.querySelector(".ff-list");
  const all = [...menuSections(), ...FEATURES];
  let shown = [];
  let players = [];
  let searching = false;
  let playerSeq = 0;
  let timer = 0;

  const paint = () => {
    const text = foldText(input.value.trim());
    shown = all.filter((f) => !text || foldText(`${f.group} ${f.label}`).includes(text));
    let group = "";
    const features = shown
      .map((f, i) => {
        const title = f.group === group ? "" : `<h4>${escapeHtml(f.group)}</h4>`;
        group = f.group;
        return `${title}<button type="button" data-ff="${i}">${escapeHtml(f.label)}</button>`;
      })
      .join("");
    const found = players.length
      ? `<h4>Jugadores</h4>${players.map((p) => `<button type="button" data-ff-player="${escapeHtml(String(p.id))}">${escapeHtml(p.name)}<small>${escapeHtml(p.isFreeAgent ? "Agente libre" : p.club ?? "")}</small></button>`).join("")}`
      : searching
        ? `<p>Buscando jugadores…</p>`
        : "";
    list.innerHTML = features + found || `<p>No hay ninguna función ni jugador con ese nombre.</p>`;
  };

  const searchPlayers = () => {
    window.clearTimeout(timer);
    const mine = ++playerSeq;
    const text = input.value.trim();
    players = [];
    searching = text.length > 2;
    paint();
    if (!searching) return;
    timer = window.setTimeout(async () => {
      try {
        const result = await fetchPlayerSearch(career.edition, text, 8, career.team);
        if (mine === playerSeq) players = result.slice(0, 8);
      } catch {
        // Sin buscador de jugadores siguen valiendo las funciones.
      }
      if (mine !== playerSeq || !overlay.isConnected) return;
      searching = false;
      paint();
    }, 250);
  };

  input.addEventListener("input", searchPlayers);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) {
      close();
      return;
    }
    const player = event.target.closest("[data-ff-player]");
    const item = event.target.closest("[data-ff]");
    if (!player && !item) return;
    close();
    if (player) {
      rememberPlayers(players.filter((p) => String(p.id) === player.dataset.ffPlayer));
      openPlayerDetail(player.dataset.ffPlayer);
      return;
    }
    const feature = shown[Number(item.dataset.ff)];
    if (feature.open) feature.open();
    else goTo(feature);
  });
  overlay.addEventListener("keydown", (event) => {
    const buttons = [...list.querySelectorAll("button")];
    const at = buttons.indexOf(document.activeElement);
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close();
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      (buttons[at + 1] ?? buttons[0])?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      (buttons[at - 1] ?? input).focus();
    } else if (event.key === "Enter" && document.activeElement === input) {
      event.preventDefault();
      buttons[0]?.click();
    } else if (event.key === "Tab") {
      const stops = [input, ...buttons];
      const edge = event.shiftKey ? stops[0] : stops[stops.length - 1];
      if (document.activeElement === edge) {
        event.preventDefault();
        (event.shiftKey ? stops[stops.length - 1] : stops[0]).focus();
      }
    }
  });
  paint();
  input.focus();
}

document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && !event.shiftKey && !event.altKey && event.key.toLowerCase() === "k") {
    event.preventDefault();
    openFeatureFinder();
  }
});
