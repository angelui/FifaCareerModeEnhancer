import { fetchSaveCopies, postSaveCopy } from "../api.js";
import { forgetLocalCareerData } from "../career-data.js";
import { escapeHtml } from "../ui.js";
import { formatMoney } from "../views/section-shell.js";
import { emptyState, toast } from "./components.js";

/*
 * «Guardar partida» y «Cargar partida» (barra lateral). Guardar crea una copia completa en el PC;
 * cargar enseña las 3 más nuevas con su fecha y cómo estaba la partida, y las que la app hace sola antes
 * de abrir el invierno, pasar de temporada o restaurar la plantilla. Al cargar se recarga la app
 * entera: así ninguna sección se queda con datos de la partida que había antes.
 */

const LOADED_KEY = "fifa-cm-copy-loaded";
const esc = (v) => escapeHtml(v ?? "");

function when(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "Fecha desconocida";
  const time = date.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(new Date()) - midnight(date)) / 86400000);
  if (days === 0) return `Hoy, ${time}`;
  if (days === 1) return `Ayer, ${time}`;
  return `${date.toLocaleDateString("es-ES", { day: "numeric", month: "long", year: "numeric" })}, ${time}`;
}

function features(copy) {
  const squad = copy.players
    ? `${copy.players} jugadores${copy.average ? ` (media ${String(copy.average).replace(".", ",")})` : ""}`
    : "Plantilla original";
  const money = copy.transferBudget == null ? "" : copy.transferBudget > 0 ? `${formatMoney(copy.transferBudget)} para fichar` : "Sin dinero para fichar";
  const meters = (copy.meters ?? []).map((m) => `${m.label} ${m.value}`).join(" · ");
  return [[squad, money].filter(Boolean).join(" · "), meters, copy.lastMove ? `Último movimiento · ${copy.lastMove}` : ""].filter(Boolean);
}

function item(copy, autoLabel = "") {
  return `<li class="cp-item${autoLabel ? " cp-undo" : ""}">
      <div>
        <strong>${autoLabel ? `${esc(autoLabel)} · ` : ""}${esc(when(copy.createdAt))}</strong>
        <p>${esc(copy.moment)} · ${esc(copy.season)}</p>
        ${features(copy).map((line) => `<p class="small muted">${esc(line)}</p>`).join("")}
      </div>
      <button type="button" class="btn btn-ghost btn-sm" data-copy-load="${esc(copy.id)}">${autoLabel ? "Recuperar" : "Cargar"}</button>
    </li>`;
}

function list({ copies = [], undo = null, steps = [] }) {
  // Las automáticas van aparte, de la más nueva a la más antigua (el id empieza por la fecha).
  const auto = [...(undo ? [{ ...undo, stepLabel: "Antes de la última carga" }] : []), ...steps].sort((a, b) => b.id.localeCompare(a.id));
  return `
    ${copies.length ? `<ul class="cp-list">${copies.map((c) => item(c)).join("")}</ul>` : emptyState("Aún no has guardado ninguna copia. Pulsa «Guardar partida» para crear la primera.")}
    ${auto.length ? `<h4 class="cp-auto-title">Copias automáticas</h4><ul class="cp-list">${auto.map((c) => item(c, c.stepLabel)).join("")}</ul>` : ""}`;
}

function openLoadDialog(career) {
  document.getElementById("save-copies-overlay")?.remove();
  const previousFocus = document.activeElement;
  const overlay = document.createElement("div");
  overlay.id = "save-copies-overlay";
  overlay.className = "app-dialog-overlay";
  overlay.innerHTML = `<div class="app-dialog save-copies" role="dialog" aria-modal="true" aria-labelledby="cp-title">
      <div class="app-dialog-header">
        <h3 id="cp-title">Cargar partida</h3>
        <p class="small muted">Se conservan tus 3 copias más nuevas; al guardar otra, se borra la más antigua. La app también guarda sola la partida antes de cargar otra, abrir el invierno, pasar de temporada o restaurar la plantilla.</p>
      </div>
      <div class="app-dialog-body">
        <div data-copy-list><div class="skeleton skeleton-block"></div></div>
        <p class="small status-error" data-copy-status aria-live="polite" hidden></p>
        <div class="app-dialog-actions"><button type="button" class="btn btn-ghost" data-copy-close>Cerrar</button></div>
      </div>
    </div>`;
  document.body.appendChild(overlay);
  document.body.classList.add("app-dialog-open");

  const box = overlay.querySelector("[data-copy-list]");
  const status = overlay.querySelector("[data-copy-status]");
  let busy = false;
  const fail = (error, fallback) => {
    status.hidden = false;
    status.textContent = error.message || fallback;
  };
  const close = () => {
    if (busy) return; // a mitad de una carga no se puede cerrar
    overlay.remove();
    document.body.classList.remove("app-dialog-open");
    document.removeEventListener("keydown", onKey);
    previousFocus?.focus?.();
  };
  const onKey = (event) => {
    if (event.key === "Escape") close();
  };
  document.addEventListener("keydown", onKey);
  overlay.querySelector("[data-copy-close]").focus();

  overlay.addEventListener("click", async (event) => {
    if (event.target === overlay || event.target.closest("[data-copy-close]")) return close();
    const btn = event.target.closest("[data-copy-load]");
    if (!btn || busy) return;
    if (!btn.dataset.armed) {
      // Doble pulsación: cargar sustituye la partida actual.
      overlay.querySelectorAll("[data-armed]").forEach((other) => {
        delete other.dataset.armed;
        other.textContent = other.dataset.label;
      });
      btn.dataset.label = btn.textContent;
      btn.dataset.armed = "1";
      btn.textContent = "¿Seguro? Pulsa otra vez";
      return;
    }
    busy = true;
    status.hidden = true;
    overlay.querySelectorAll("button").forEach((b) => (b.disabled = true));
    btn.textContent = "Cargando…";
    try {
      const { loaded } = await postSaveCopy(career, "load", { copyId: btn.dataset.copyLoad });
      forgetLocalCareerData(career);
      sessionStorage.setItem(LOADED_KEY, when(loaded.createdAt));
      window.location.reload();
    } catch (error) {
      busy = false;
      overlay.querySelectorAll("button").forEach((b) => (b.disabled = false));
      delete btn.dataset.armed;
      btn.textContent = btn.dataset.label;
      fail(error, "No se pudo cargar la copia.");
    }
  });

  fetchSaveCopies(career)
    .then((payload) => {
      box.innerHTML = list(payload);
    })
    .catch((error) => {
      box.innerHTML = "";
      fail(error, "No se pudieron leer las copias.");
    });
}

export function initSaveCopies(career) {
  const loadedAt = sessionStorage.getItem(LOADED_KEY);
  if (loadedAt) {
    sessionStorage.removeItem(LOADED_KEY);
    toast(`Partida cargada: ${esc(loadedAt)}`);
  }
  const saveBtn = document.getElementById("save-game");
  saveBtn?.addEventListener("click", async () => {
    saveBtn.disabled = true;
    try {
      const { copy, unchanged } = await postSaveCopy(career, "save");
      toast(
        unchanged
          ? `No hay cambios desde la última copia (${esc(when(copy.createdAt))})`
          : `Partida guardada: ${esc(copy.moment)} · ${esc(copy.season)}`,
        unchanged ? "info" : "ok",
      );
    } catch (error) {
      toast(esc(error.message || "No se pudo guardar la partida."), "bad");
    } finally {
      saveBtn.disabled = false;
    }
  });
  document.getElementById("load-game")?.addEventListener("click", () => openLoadDialog(career));
}
