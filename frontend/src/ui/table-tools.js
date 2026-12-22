// Ayudas comunes de las pantallas, añadidas sobre lo que pinta cada vista:
// - filtro rápido en las tablas largas,
// - «Plegar» en la cabecera de los paneles,
// - pulsar una fila abre la ficha del jugador y ↑/↓ pasan al siguiente.
// Las vistas no tienen que hacer nada: un observador revisa #app-main cuando cambia.
import { foldText } from "../ui.js";

const MIN_ROWS = 9;
const PANELS = "#app-main .card, #app-main .panel, #app-main .map-panel, #app-main .limit-bar";
const PANEL_HEADS = ["card-head", "panel-header-inline", "panel-header", "limit-bar-head"].map((c) => `:scope > .${c}`).concat(":scope > h2", ":scope > h3").join(", ");

const filterText = new Map(); // tabla -> texto, para no perderlo al repintar
const folded = new Set(); // títulos de los paneles plegados en esta visita

// Fila auxiliar (formulario de «Quitar», condiciones…): acompaña a la fila de arriba y no se cuenta.
const isAttached = (row) => Boolean(row.querySelector(":scope > td[colspan]")) || row.hidden;

function rowText(row) {
  const copy = row.cloneNode(true);
  copy.querySelectorAll("select, button:not(.player-link)").forEach((node) => node.remove());
  const chosen = [...row.querySelectorAll("select")].map((s) => s.selectedOptions[0]?.text ?? "");
  return foldText(`${copy.textContent} ${chosen.join(" ")}`);
}

function applyFilter(wrap, bar) {
  const words = foldText(bar.querySelector("input").value).split(/\s+/).filter(Boolean);
  let total = 0;
  let shown = 0;
  let visible = true;
  wrap.querySelectorAll("tbody tr").forEach((row) => {
    if (!isAttached(row)) {
      total += 1;
      const text = words.length ? rowText(row) : "";
      visible = words.every((word) => text.includes(word));
      if (visible) shown += 1;
    }
    row.classList.toggle("tf-off", !visible);
  });
  const label = words.length ? `${shown} de ${total}` : `${total} filas`;
  const count = bar.querySelector("span");
  if (count.textContent !== label) count.textContent = label;
}

function addFilters(main) {
  main.querySelectorAll(".table-wrap").forEach((wrap) => {
    let bar = wrap.previousElementSibling?.classList.contains("tf-bar") ? wrap.previousElementSibling : null;
    if (!bar) {
      if (wrap.querySelectorAll("tbody tr").length < MIN_ROWS) return;
      const key = `${window.location.hash}|${wrap.closest("[id]")?.id ?? ""}`;
      bar = document.createElement("div");
      bar.className = "tf-bar";
      bar.innerHTML = `<input type="search" placeholder="Filtrar esta tabla por nombre, puesto, país…" aria-label="Filtrar esta tabla" /><span aria-live="polite"></span>`;
      const input = bar.querySelector("input");
      input.value = filterText.get(key) ?? "";
      input.addEventListener("input", () => {
        filterText.set(key, input.value);
        applyFilter(wrap, bar);
      });
      wrap.before(bar);
    }
    applyFilter(wrap, bar);
  });
}

function addFolds(main) {
  main.querySelectorAll(PANELS).forEach((panel) => {
    if (panel.parentElement.closest(".card, .panel")) return;
    const head = panel.querySelector(PANEL_HEADS);
    if (!head || head.querySelector(".pf-toggle")) return;
    const key = head.textContent.replace(/\d+/g, "").trim().slice(0, 40);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pf-toggle";
    const paint = () => {
      const closed = folded.has(key);
      panel.classList.toggle("is-folded", closed);
      button.textContent = closed ? "Abrir panel" : "Plegar";
      button.setAttribute("aria-expanded", String(!closed));
    };
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!folded.delete(key)) folded.add(key);
      paint();
    });
    head.append(button);
    paint();
  });
}

function markRow(row) {
  document.querySelectorAll("tr.is-open-row").forEach((r) => r.classList.remove("is-open-row"));
  row?.classList.add("is-open-row");
}

function onClick(event) {
  const row = event.target.closest("#app-main .data-table tbody tr");
  const link = row?.querySelector("[data-player-detail]");
  if (!link) return;
  if (event.target.closest("[data-player-detail]")) {
    markRow(row);
    return;
  }
  if (event.target.closest("button, a, input, select, textarea, label, summary, [role=button]")) return;
  link.click();
}

function onKeydown(event) {
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  if (!document.getElementById("player-detail-overlay") || event.target.closest?.("input, select, textarea")) return;
  let row = document.querySelector("tr.is-open-row");
  if (!row) return;
  do row = event.key === "ArrowDown" ? row.nextElementSibling : row.previousElementSibling;
  while (row && (row.classList.contains("tf-off") || !row.querySelector("[data-player-detail]")));
  if (!row) return;
  event.preventDefault();
  row.querySelector("[data-player-detail]").click();
  row.scrollIntoView({ block: "nearest" });
}

/** Una vez por shell: vigila el contenido central y completa lo que pinten las vistas. */
export function initTableTools(main) {
  let queued = false;
  const update = () => {
    queued = false;
    addFilters(main);
    addFolds(main);
  };
  new MutationObserver(() => {
    if (queued) return;
    queued = true;
    window.setTimeout(update, 40);
  }).observe(main, { childList: true, subtree: true });
  update();
}

document.addEventListener("click", onClick);
document.addEventListener("keydown", onKeydown);
