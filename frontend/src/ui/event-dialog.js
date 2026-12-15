import { fetchInbox, postInbox } from "../api.js";
import { escapeHtml } from "../ui.js";

/*
 * «Añadir suceso»: lo que la app no ve del FIFA (copa, derbis, lesiones, rachas…).
 * Formulario corto (máx. 3 campos). Al guardar, el motor mueve los medidores y manda
 * 1-2 mensajes a la Bandeja del despacho. Se usa desde la Bandeja y desde el Editor.
 */

let meta = null; // { eventTypes, squad, rivals, chosen } de la última carga
// Al cambiar la bandeja (p. ej. al elegir rivales) se vuelve a cargar al abrir el formulario.
window.addEventListener("inbox-changed", () => {
  meta = null;
});

function close() {
  document.getElementById("event-dialog-overlay")?.remove();
  document.body.classList.remove("app-dialog-open");
  document.removeEventListener("keydown", onKey);
}

function onKey(event) {
  if (event.key === "Escape") close();
}

function renderField(field, ctx) {
  const id = `ev-f-${field.key}`;
  const label = escapeHtml(field.label);
  if (field.type === "select") {
    const dep = field.dependsOn ? ` data-depends="${escapeHtml(field.dependsOn)}" data-by="${escapeHtml(JSON.stringify(field.byValue ?? {}))}"` : "";
    return `<label class="field-label">${label}<select id="${id}" data-field="${escapeHtml(field.key)}"${dep}>${field.options
      .map((o) => `<option value="${escapeHtml(o)}">${escapeHtml(o)}</option>`)
      .join("")}</select></label>`;
  }
  if (field.type === "multi") {
    // Opciones acumulables: cuantas más marques, más exaltación en los mensajes.
    return `<fieldset class="field-label ev-wide ev-multi" data-field="${escapeHtml(field.key)}" data-multi><legend>${label}</legend>${field.options
      .map((o, i) => `<label class="ev-check"><input type="checkbox" value="${escapeHtml(o)}" ${i === 0 ? "checked" : ""} /><span>${escapeHtml(o)}</span></label>`)
      .join("")}</fieldset>`;
  }
  if (field.type === "player") {
    return `<label class="field-label">${label}<select id="${id}" data-field="${escapeHtml(field.key)}" required><option value="">Elige un jugador…</option>${(ctx.squad ?? [])
      .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)} · ${escapeHtml(p.positions ?? "")} · ${escapeHtml(String(p.overall ?? ""))}</option>`)
      .join("")}</select></label>`;
  }
  if (field.type === "club") {
    return `<label class="field-label">${label}<input id="${id}" data-field="${escapeHtml(field.key)}" list="ev-rivals" autocomplete="off" placeholder="Escribe o elige un club" />
      <datalist id="ev-rivals">${(ctx.rivals ?? []).map((c) => `<option value="${escapeHtml(c)}"></option>`).join("")}</datalist></label>`;
  }
  if (field.type === "textarea") {
    return `<label class="field-label ev-wide">${label}<textarea id="${id}" data-field="${escapeHtml(field.key)}" rows="2" maxlength="300" required placeholder="${escapeHtml(field.placeholder ?? "")}"></textarea></label>`;
  }
  if (field.type === "number") {
    return `<label class="field-label">${label}<input id="${id}" data-field="${escapeHtml(field.key)}" type="number" inputmode="numeric" min="${field.min ?? ""}" max="${field.max ?? ""}" ${field.key === "gap" ? `placeholder="0"` : "required"} /></label>`;
  }
  return `<label class="field-label">${label}<input id="${id}" data-field="${escapeHtml(field.key)}" maxlength="80" placeholder="${escapeHtml(field.placeholder ?? "")}" /></label>`;
}

/**
 * Abre el formulario. onSaved(result) recibe la vista de la bandeja ya actualizada y el suceso.
 * @param {object} career
 * @param {{ onSaved?: (result: object) => void, type?: string }} [options]
 */
export async function openEventDialog(career, { onSaved, type, fields: preset } = {}) {
  close();
  const overlay = document.createElement("div");
  overlay.id = "event-dialog-overlay";
  overlay.className = "app-dialog-overlay";
  overlay.innerHTML = `<div class="app-dialog ev-dialog" role="dialog" aria-modal="true" aria-labelledby="ev-title">
      <div class="app-dialog-header"><h3 id="ev-title">Añadir suceso</h3>
        <p class="muted small">Apunta lo que ha pasado en el FIFA y la app no puede ver. Llegarán mensajes a la Bandeja del despacho.</p></div>
      <div class="app-dialog-body" id="ev-body"><p class="muted small">Cargando…</p></div>
    </div>`;
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay || event.target.closest("[data-ev-close]")) close();
  });
  document.body.appendChild(overlay);
  document.body.classList.add("app-dialog-open");
  document.addEventListener("keydown", onKey);
  const body = overlay.querySelector("#ev-body");

  try {
    if (!meta || meta.key !== `${career.edition}|${career.team}|${career.profileId}`) {
      const view = await fetchInbox(career, { sync: false });
      meta = { key: `${career.edition}|${career.team}|${career.profileId}`, eventTypes: view.eventTypes, squad: view.squad, rivals: view.rivals, chosen: view.chosenRivals?.clubs ?? [] };
    }
  } catch (error) {
    body.innerHTML = `<p class="status status-error">${escapeHtml(error.message || "No se pudo cargar el formulario.")}</p>`;
    return;
  }
  if (!document.body.contains(overlay)) return;
  const types = meta.eventTypes ?? [];
  let current = types.some((t) => t.id === type) ? type : types[0]?.id;

  const paint = () => {
    const t = types.find((x) => x.id === current) ?? types[0];
    body.innerHTML = `
      <div class="ev-types" role="radiogroup" aria-label="Tipo de suceso">${types
        .map((x) => `<button type="button" role="radio" aria-checked="${x.id === t.id}" class="ev-type${x.id === t.id ? " active" : ""}" data-ev-type="${escapeHtml(x.id)}">${escapeHtml(x.label)}</button>`)
        .join("")}</div>
      <form id="ev-form" class="ev-form">
        <div class="ev-fields">${t.fields.map((f) => renderField(f, meta)).join("")}</div>
        ${t.id === "derby" && meta.chosen?.length ? `<p class="muted small">Tus rivales: ${meta.chosen.map(escapeHtml).join(", ")}.</p>` : ""}
        <p class="ev-hint">${escapeHtml(t.hint ?? "")}</p>
        <p id="ev-status" class="small" aria-live="polite"></p>
        <div class="app-dialog-actions">
          <button type="button" class="btn btn-ghost" data-ev-close>Cancelar</button>
          <button type="submit" class="btn btn-primary" id="ev-save">Guardar suceso</button>
        </div>
      </form>`;
    body.querySelectorAll("[data-ev-type]").forEach((btn) =>
      btn.addEventListener("click", () => {
        current = btn.getAttribute("data-ev-type");
        paint();
      }),
    );
    // Campos que dependen de otro (momento de la competición según la competición elegida).
    body.querySelectorAll("select[data-depends]").forEach((sel) => {
      const parent = body.querySelector(`[data-field="${sel.dataset.depends}"]`);
      const by = JSON.parse(sel.dataset.by || "{}");
      const fill = () => {
        sel.innerHTML = (by[parent?.value] ?? []).map((o) => `<option value="${escapeHtml(o)}">${escapeHtml(o)}</option>`).join("");
      };
      parent?.addEventListener("change", fill);
    });
    // Derbi: se preselecciona tu primer rival elegido en la Bandeja.
    const rivalInput = body.querySelector('[data-field="rival"]');
    if (rivalInput && t.id === "derby" && meta.chosen?.length) rivalInput.value = meta.chosen[0];
    // Campos que llegan ya rellenos (p. ej. «Apuntar derbi vs …» desde la Historia de la carrera).
    if (preset && t.id === type) {
      Object.entries(preset).forEach(([key, value]) => {
        const el = body.querySelector(`[data-field="${key}"]`);
        if (el && value != null) el.value = value;
      });
    }
    body.querySelector("[data-field]")?.focus();
    const form = body.querySelector("#ev-form");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const fields = {};
      form.querySelectorAll("[data-field]").forEach((el) => {
        fields[el.getAttribute("data-field")] = el.hasAttribute("data-multi")
          ? [...el.querySelectorAll("input:checked")].map((i) => i.value).join("|")
          : el.value.trim();
      });
      const status = body.querySelector("#ev-status");
      const save = body.querySelector("#ev-save");
      save.disabled = true;
      status.className = "small muted";
      status.textContent = "Guardando…";
      try {
        const result = await postInbox(career, "event", { type: t.id, fields });
        // El impacto del suceso no se enseña aquí: se descubre al elegir respuesta en la bandeja.
        const count = result.event?.messages?.length ?? 0;
        status.className = "small status-success";
        status.textContent = `Guardado. ${count ? `Recibiendo ${count === 1 ? "mensaje" : `${count} mensajes`} en la bandeja…` : ""}`;
        onSaved?.(result);
        window.setTimeout(close, 1400);
      } catch (error) {
        status.className = "small status-error";
        status.textContent = error.message || "No se pudo guardar el suceso.";
        save.disabled = false;
      }
    });
  };
  paint();
}
