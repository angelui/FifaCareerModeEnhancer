import { escapeHtml, icon, nationalitiesToShow, positionTags, ratingBadge } from "../ui.js";

/*
 * Ficha de un club en una edición. «Selección aleatoria» y el pop-up del «Archivo de clubes» enseñan
 * los mismos bloques (nacionalidades, jugadores clave, promesas y veteranos): se pintan aquí una vez.
 */

const esc = (v) => escapeHtml(v ?? "");

function playerRows(players, { age = false, potential = false, empty = "" } = {}) {
  if (!players?.length) return `<p class="status status-muted">${esc(empty)}</p>`;
  const rows = players.map(
    (p) => `
      <li class="su-1">
        <span><strong>${esc(p.name)}</strong> <small class="su-2">${positionTags(p.positions)}${age ? ` <span class="club-row-fixed">(${esc(p.age)} años)</span>` : ""}</small></span>
        <span class="club-row-fixed"><span class="rating">${esc(p.overall)}</span> OVR${potential ? ` · ${ratingBadge(p.potential)} POT` : ""}</span>
      </li>`,
  );
  return `<ul class="su-13">${rows.join("")}</ul>`;
}

/** Bloques comunes: nacionalidades, jugadores clave, promesas y veteranos. */
export function renderClubBlocks({ nationalityCounts = {}, topPlayers = [], prospects = [], seniors = [] }) {
  const entries = Object.entries(nationalityCounts);
  const shown = nationalitiesToShow(entries, 8);
  const more = entries.length - shown.length;
  const block = (iconName, title, body) => `<div><h4 class="su-12">${icon(iconName, "icon-inline")} ${title}</h4>${body}</div>`;

  return `
    <div class="su-8">
      <h4 class="su-9">Nacionalidades (${entries.length})</h4>
      <div class="su-10">
        ${shown.map(([nation, count]) => `<span class="pill pill-muted">${esc(nation)} (${count})</span>`).join(" ")}
        ${more > 0 ? `<span class="pill pill-muted">+${more} más</span>` : ""}
      </div>
    </div>
    <div class="su-11">${block("shield", "Jugadores clave", playerRows(topPlayers, { empty: "Sin datos de jugadores." }))}</div>
    <div class="su-14">
      ${block("target", "Promesas (menos de 23 años)", playerRows(prospects, { age: true, potential: true, empty: "No hay más promesas sub-23." }))}
      ${block("users", "Veteranos", playerRows(seniors, { age: true, empty: "Sin veteranos." }))}
    </div>`;
}

/** Pop-up con todo lo de un club en una edición: los datos de su tarjeta más los bloques comunes. */
export function openClubSheet(club, { edition, league, summary, prospects, seniors }) {
  document.getElementById("club-sheet-overlay")?.remove();
  const previousFocus = document.activeElement;
  const stat = (label, value) => `<div><span class="stat-label">${label}</span><span class="stat-value">${esc(value ?? "—")}</span></div>`;

  const overlay = document.createElement("div");
  overlay.id = "club-sheet-overlay";
  overlay.className = "app-dialog-overlay";
  overlay.innerHTML = `<div class="app-dialog club-sheet" role="dialog" aria-modal="true" aria-labelledby="club-sheet-title">
      <div class="app-dialog-header">
        <h3 id="club-sheet-title">${esc(club)}</h3>
        <p class="small muted">FIFA ${esc(edition)} · ${esc(league ?? "Liga desconocida")}</p>
      </div>
      <div class="app-dialog-body">
        <div class="club-sheet-stats">
          ${stat("Media once ideal", summary.best11Overall)}
          ${stat("Media total", summary.avgOverall)}
          ${stat("Media suplentes", summary.subsOverall)}
          ${stat("Jugadores", summary.count)}
          ${stat("Menos de 23 años", summary.youngUnder23Count)}
          ${stat("Más de 32 años", summary.seniorOver32Count)}
        </div>
        ${renderClubBlocks({ nationalityCounts: summary.nationalityCounts, topPlayers: summary.topPlayers, prospects, seniors })}
        <div class="app-dialog-actions"><button type="button" class="btn btn-ghost" data-sheet-close>Cerrar</button></div>
      </div>
    </div>`;
  document.body.appendChild(overlay);
  document.body.classList.add("app-dialog-open");

  const close = () => {
    overlay.remove();
    document.body.classList.remove("app-dialog-open");
    document.removeEventListener("keydown", onKey);
    window.removeEventListener("hashchange", close);
    previousFocus?.focus?.({ preventScroll: true });
  };
  const onKey = (event) => {
    if (event.key === "Escape") close();
  };
  document.addEventListener("keydown", onKey);
  window.addEventListener("hashchange", close); // «Atrás» del navegador con la ficha abierta
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay || event.target.closest("[data-sheet-close]")) close();
  });
  overlay.querySelector("[data-sheet-close]").focus({ preventScroll: true });
}
