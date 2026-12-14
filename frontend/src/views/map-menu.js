/* Mapa del club: menú navegable ilustrado. Cada sección es un lugar de la ciudad deportiva. */
import { clubInitials, escapeHtml } from "../ui.js";
import { buildMapScene, PLACES } from "./map-scene.js";
import "../map-menu.css";
import { getSeasonPath, milestoneHref } from "../ui/season-path.js";

const HOME = { id: "home", label: "Inicio", description: "Panel principal de tu partida: junta, eventos y roles del vestuario." };

function mapSections(config) {
  // Se incluyen también las secciones ocultas del menú lateral (p. ej. Historias), porque siguen abiertas por enlace.
  return [HOME, ...(config.sections ?? [])].filter((s) => PLACES[s.id]);
}

export async function renderMapMenu({ config, career }) {
  const sections = mapSections(config);
  const svg = buildMapScene(sections, { initials: clubInitials(career.team) });
  return `
    <div class="view map-view">
      <header class="map-head">
        <div>
          <h1>Mapa del club</h1>
          <p class="muted">${escapeHtml(career.team)} · pulsa un lugar para entrar en su sección.</p>
        </div>
        <aside class="map-route" id="map-route" hidden aria-live="polite"></aside>
      </header>
      <div class="map-frame">
        ${svg}
        <aside class="map-caption" id="map-caption" aria-live="polite">
          <span class="map-caption-sub">Ciudad deportiva</span>
          <strong>Elige un lugar</strong>
          <p>Pasa el ratón o usa el tabulador para ver qué hay en cada edificio.</p>
        </aside>
      </div>
    </div>`;
}

// ---------------------------------------------------------------------------------------
// Ruta de la temporada sobre el mapa: número de cada hito encima de su edificio, bandera
// «Siguiente» en el del siguiente paso y una lista del periodo en la esquina.
// ---------------------------------------------------------------------------------------

const SVG_NS = "http://www.w3.org/2000/svg";
let routeListener = null;

function paintRoute(state) {
  const svg = document.querySelector(".map-view .mm-scene");
  const box = document.getElementById("map-route");
  if (!svg || !box) return;
  svg.querySelector(".mm-route")?.remove();
  svg.querySelectorAll(".mm-place.is-route-next").forEach((el) => el.classList.remove("is-route-next"));
  if (!state?.milestones?.length) {
    box.hidden = true;
    return;
  }

  // Hitos agrupados por edificio (una sección puede tener varios en el mismo periodo).
  const bySection = new Map();
  state.milestones.forEach((m, i) => {
    if (!m.section || !PLACES[m.section]) return;
    const list = bySection.get(m.section) ?? [];
    list.push({ ...m, n: i + 1 });
    bySection.set(m.section, list);
  });

  const layer = document.createElementNS(SVG_NS, "g");
  layer.setAttribute("class", "mm-route");
  let html = "";
  bySection.forEach((list, section) => {
    const place = PLACES[section];
    const x = place.x + place.hit[0] + place.hit[2] / 2;
    const y = place.y + place.hit[1] - 14;
    const current = list.some((m) => m.current);
    const pending = list.find((m) => m.status === "todo");
    const status = current ? "current" : pending ? "todo" : list.every((m) => m.status === "skipped") ? "skipped" : "done";
    const text = status === "done" ? "✓" : list.map((m) => m.n).join("·");
    const r = Math.max(22, 12 + text.length * 6);
    html += `<g class="mm-route-pin is-${status}" transform="translate(${x} ${y})"><g class="${current ? "mm-pin-bob" : ""}">
      ${current ? `<circle class="mm-pin-ring" r="${r}"/>` : ""}
      <circle class="mm-pin-bg" r="${r}"/>
      <text text-anchor="middle" dy="7">${escapeHtml(text)}</text>
      ${current ? `<g class="mm-pin-flag" transform="translate(${r + 8} -17)"><rect width="118" height="34" rx="17"/><text x="59" y="23" text-anchor="middle">Siguiente</text></g>` : ""}
    </g></g>`;
    if (current) svg.querySelector(`.mm-place[data-place="${CSS.escape(section)}"]`)?.classList.add("is-route-next");
  });
  layer.innerHTML = html;
  svg.appendChild(layer);

  const { done, total } = state.progress;
  const next = state.next;
  const nextHref = milestoneHref(next);
  box.hidden = false;
  box.innerHTML = `
    <span class="map-route-sub">Ruta ${escapeHtml(state.season)} · ${escapeHtml(state.phaseLabel)} · ${done}/${total}</span>
    ${
      next
        ? `<span class="map-route-next">Siguiente: ${
            nextHref ? `<a href="${nextHref}">${escapeHtml(next.label)}</a>` : `<strong>${escapeHtml(next.label)}</strong>`
          } <span class="muted">· sigue la bandera amarilla</span></span>`
        : `<span class="map-route-next">Periodo completo</span>`
    }`;
}

export function bindMapMenu({ config }) {
  const caption = document.getElementById("map-caption");
  if (!caption) return;
  if (routeListener) window.removeEventListener("season-path-changed", routeListener);
  routeListener = (event) => paintRoute(event.detail);
  window.addEventListener("season-path-changed", routeListener);
  paintRoute(getSeasonPath());
  const byId = Object.fromEntries(mapSections(config).map((s) => [s.id, s]));
  const show = (id) => {
    const s = byId[id];
    if (!s) return;
    caption.classList.add("is-active");
    caption.innerHTML = `
      <span class="map-caption-sub">${escapeHtml(PLACES[id].sub ?? "")}</span>
      <strong>${escapeHtml(s.label)}</strong>
      <p>${escapeHtml(s.description ?? "")}</p>`;
  };
  document.querySelectorAll(".mm-place").forEach((el) => {
    const id = el.getAttribute("data-place");
    el.addEventListener("mouseenter", () => show(id));
    el.addEventListener("focus", () => show(id));
  });
}
