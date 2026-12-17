import { apiFetchAcademy, postSquadEditor } from "../api.js";
import { escapeHtml, ratingBadge, ratingClass, positionTags } from "../ui.js";
import { emptyState, errorState, toast } from "../ui/components.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { formatMoney, renderSectionShell } from "./section-shell.js";
import {
  bindPositionPicker, mountNationalityPicker, renderNationalityPicker, renderPositionPicker, youthPickerError,
} from "../ui/youth-pickers.js";

/*
 * Cantera: juveniles que tienes en la cantera del juego y que aún no están en el primer equipo.
 * Subir a uno usa el mismo flujo que los fichajes del Editor: entra en la plantilla, se paga
 * el coste del presupuesto de fichajes, su sueldo sale del salario disponible y queda
 * apuntado en el diario de fichajes (si borras el apunte, se devuelve el dinero).
 */

const ROLES = ["Crucial", "Importante", "Rotación", "Promesa", "Suplente"];

export async function renderAcademy({ career }) {
  return renderSectionShell({
    career,
    title: "Cantera",
    description:
      "Apunta a los juveniles de tu cantera y súbelos al primer equipo cuando estén listos. Subir a uno cuesta 25.000 € y 500 €/semana de sueldo por defecto; puedes cambiar las cifras antes de confirmar.",
    content: `<div id="academy-root"><div class="skeleton skeleton-block"></div></div>`,
  });
}

function kpi(label, value, sub = "") {
  return `<div class="kpi"><span class="kpi-label">${escapeHtml(label)}</span><span class="kpi-value">${value}</span><span class="kpi-sub">${escapeHtml(sub)}</span></div>`;
}

function money(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return `${n.toLocaleString("es-ES")} €`;
}

function ruleKpi(view) {
  const rule = view.rule;
  const young = (view.firstTeamYoung ?? []).length;
  if (!rule || !rule.active) return kpi("Sub-21 en el primer equipo", String(young), "regla de cantera desactivada");
  const ok = young >= Number(rule.min || 0);
  return kpi(
    "Sub-21 en el primer equipo",
    `${young} <span class="muted small">/ mín. ${escapeHtml(String(rule.min))}</span>`,
    `${ok ? "Cumples" : "Te faltan " + (Number(rule.min) - young)} · Identidad de cantera (${rule.level ?? ""})`,
  );
}

function promoteForm(view, player) {
  const d = view.defaults ?? {};
  const roles = ROLES.map((r) => `<option value="${r}" ${r === (d.role ?? "Promesa") ? "selected" : ""}>${r}</option>`).join("");
  const id = escapeHtml(player.id);
  return `
    <tr class="academy-promote-row" data-promote-form="${id}" hidden>
      <td colspan="8">
        <div class="academy-promote">
          <label class="field"><span>Coste de la subida (€)</span><input class="form-control" type="number" min="0" step="1000" data-promo-fee value="${escapeHtml(String(d.fee ?? 25000))}" /></label>
          <label class="field"><span>Sueldo (€/semana)</span><input class="form-control" type="number" min="0" step="100" data-promo-wage value="${escapeHtml(String(d.wage ?? 500))}" /></label>
          <label class="field"><span>Rol en el equipo</span><select class="form-control" data-promo-role>${roles}</select></label>
          <label class="field"><span>Años de contrato</span><input class="form-control" type="number" min="1" max="5" step="1" data-promo-years value="${escapeHtml(String(d.contractYears ?? 3))}" /></label>
        </div>
        <label class="check-inline"><input type="checkbox" data-promo-budget checked /> Descontar el coste del presupuesto de fichajes y el sueldo del salario disponible</label>
        <div class="form-actions">
          <button type="button" class="btn btn-primary" data-promo-confirm="${id}">Confirmar subida al primer equipo</button>
          <button type="button" class="btn btn-ghost" data-promo-cancel="${id}">Cancelar</button>
        </div>
      </td>
    </tr>`;
}

function academyTable(view) {
  const rows = view.academy ?? [];
  if (!rows.length) {
    return emptyState("No tienes juveniles apuntados. Añade abajo a los que te genere tu ojeador de cantera.");
  }
  const body = rows
    .map((p) => {
      const id = escapeHtml(p.id);
      const overAge = Number(p.age) > Number(view.maxAge ?? 21);
      return `
        <tr data-academy-row="${id}">
          <td class="ed-name">
            <input class="ed-input" data-ac-field="name" value="${escapeHtml(p.name)}" aria-label="Nombre" />
            <input class="ed-input table-sub" data-ac-field="nationality" value="${escapeHtml(p.nationality ?? "")}" placeholder="Nacionalidad" aria-label="Nacionalidad" />
          </td>
          <td><input class="ed-input ed-pos" data-ac-field="positions" value="${escapeHtml(p.positions ?? "")}" aria-label="Posiciones" /></td>
          <td><input class="ed-input ed-num" type="number" min="14" max="50" data-ac-field="age" value="${escapeHtml(String(p.age ?? ""))}" aria-label="Edad" />${overAge ? ` <span class="ed-tag">ya no es sub-21</span>` : ""}</td>
          <td><input class="ed-input ed-num ed-ovr ${ratingClass(p.overall)}" type="number" min="1" max="99" data-ac-field="overall" value="${escapeHtml(String(p.overall ?? ""))}" aria-label="Media" /></td>
          <td><input class="ed-input ed-num ed-ovr ${ratingClass(p.potential)}" type="number" min="1" max="99" data-ac-field="potential" value="${escapeHtml(String(p.potential ?? ""))}" aria-label="Potencial" /></td>
          <td><button type="button" class="btn btn-ghost btn-sm" data-academy-save="${id}" disabled>Guardar</button></td>
          <td><button type="button" class="btn btn-primary btn-sm" data-promote="${id}">Subir al primer equipo</button></td>
          <td><button type="button" class="btn btn-ghost btn-sm" data-academy-remove="${id}" title="Quitar de la cantera">Quitar</button></td>
        </tr>
        ${promoteForm(view, p)}`;
    })
    .join("");
  return `
    <div class="table-wrap">
      <table class="data-table academy-table">
        <thead><tr><th>Juvenil</th><th>Pos.</th><th>Edad</th><th>MED</th><th>POT</th><th></th><th></th><th></th></tr></thead>
        <tbody>${body}</tbody>
      </table>
    </div>`;
}

function firstTeamYoung(view) {
  const rows = view.firstTeamYoung ?? [];
  if (!rows.length) return `<p class="muted small">No hay sub-21 en el primer equipo.</p>`;
  return `
    <div class="table-wrap">
      <table class="data-table">
        <thead><tr><th>Jugador</th><th>Pos.</th><th>Edad</th><th>MED</th><th>POT</th><th>Sueldo</th></tr></thead>
        <tbody>${rows
          .map(
            (p) => `
          <tr>
            <td><strong>${escapeHtml(p.name)}</strong>${p.fromAcademy ? `<span class="ed-tag ed-tag-youth">Cantera</span>` : ""}</td>
            <td>${positionTags(p.positions)}</td>
            <td>${escapeHtml(String(p.age ?? ""))}</td>
            <td>${ratingBadge(p.overall)}</td>
            <td>${ratingBadge(p.potential)}</td>
            <td>${formatMoney(p.wage)}</td>
          </tr>`,
          )
          .join("")}</tbody>
      </table>
    </div>`;
}

function paint(root, view, flash = "", flashError = false) {
  const budget = view.budget ?? {};
  const promos = view.promotions ?? [];
  // Los mensajes de «subido», «guardado» o error salen abajo y no empujan la página.
  if (flash) toast(flash, flashError ? "bad" : "ok");
  root.innerHTML = `
    <section class="kpi-row">
      ${kpi("Juveniles en la cantera", String((view.academy ?? []).length), `temporada ${view.season ?? ""}`)}
      ${ruleKpi(view)}
      ${kpi("Presupuesto fichajes", money(budget.maxTransfer), "disponible")}
      ${kpi("Salario disponible", money(budget.maxWage), "/semana")}
    </section>

    <section class="card">
      <header class="card-head"><h2>Juveniles de la cantera</h2></header>
      <p class="muted small">Al pulsar «Subir al primer equipo» puedes ajustar el coste (${money(view.defaults?.fee ?? 25000)} por defecto) y el sueldo (${money(view.defaults?.wage ?? 500)}/semana por defecto) antes de confirmar. La subida no cuenta como fichaje en las ventanas, pero sí en el presupuesto, la masa salarial y el diario de fichajes.</p>
      ${academyTable(view)}
    </section>

    <section class="card">
      <header class="card-head"><h2>Apuntar un juvenil</h2></header>
      <p class="muted small">Los juveniles que genera tu ojeador no están en la base de datos: apúntalos con los datos que ves en el juego. Solo sub-${escapeHtml(String(view.maxAge ?? 21))}.</p>
      <div class="ed-youth-grid">
        <label class="field ed-youth-name"><span>Nombre</span><input class="form-control" id="ac-name" placeholder="Ej.: Pablo Gómez" /></label>
        ${renderPositionPicker("ac-pos")}
        <label class="field"><span>Edad</span><input class="form-control" type="number" id="ac-age" min="14" max="${escapeHtml(String(view.maxAge ?? 21))}" value="17" /></label>
        <label class="field"><span>Media</span><input class="form-control" type="number" id="ac-ovr" min="1" max="99" value="55" /></label>
        <label class="field"><span>Potencial</span><input class="form-control" type="number" id="ac-pot" min="1" max="99" value="75" /></label>
        ${renderNationalityPicker("ac-nat")}
      </div>
      <div class="form-actions"><button type="button" class="btn btn-primary" id="ac-add">Apuntar en la cantera</button></div>
    </section>

    <section class="card">
      <header class="card-head"><h2>Sub-21 del primer equipo</h2></header>
      <p class="muted small">Son los que cuentan para la regla «Identidad de cantera».${
        promos.length ? ` Esta temporada has subido a ${promos.length} canterano(s) por ${money(view.promotionCost)} en total.` : ""
      }</p>
      ${firstTeamYoung(view)}
    </section>`;
}

export function bindAcademy({ career, scope }) {
  const root = document.getElementById("academy-root");
  if (!assertCareerReady(career, root)) return;

  let view = null;
  let busy = false;
  // Buscador de nacionalidad y desplegable de posiciones: se vuelven a montar en cada repintado.
  let natPicker = null;
  let posPicker = null;
  const paintView = (...args) => {
    natPicker?.destroy();
    paint(...args);
    natPicker = mountNationalityPicker("ac-nat", career, { selected: "top" });
    posPicker = bindPositionPicker(root, "ac-pos");
  };

  const load = async (flash = "", flashError = false) => {
    try {
      view = await apiFetchAcademy(career);
      if (!scope.isActive()) return;
      paintView(root, view, flash, flashError);
    } catch (error) {
      if (!scope.isActive()) return;
      root.innerHTML = errorState(error.message);
    }
  };

  const run = async (action, extra, flashFn) => {
    if (busy) return;
    busy = true;
    root.classList.add("is-busy");
    try {
      const result = await postSquadEditor(career, action, extra);
      if (!scope.isActive()) return;
      view = result.academy;
      paintView(root, view, flashFn ? flashFn(result) : "");
    } catch (error) {
      if (!scope.isActive()) return;
      paintView(root, view, escapeHtml(error.message), true);
    } finally {
      busy = false;
      root.classList.remove("is-busy");
    }
  };

  // Edición en línea de los juveniles: «Guardar» se activa al tocar un campo de la fila.
  root.addEventListener("input", (event) => {
    const input = event.target.closest?.("[data-ac-field]");
    if (!input) return;
    const row = input.closest("[data-academy-row]");
    const save = row?.querySelector("[data-academy-save]");
    if (save) save.disabled = false;
  });
  root.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !event.target.closest?.("[data-ac-field]")) return;
    event.preventDefault();
    event.target.closest("[data-academy-row]")?.querySelector("[data-academy-save]")?.click();
  });

  // Un solo listener en la raíz: la vista se repinta entera tras cada acción.
  root.addEventListener("click", (event) => {
    const target = event.target.closest("button");
    if (!target || !view) return;

    if (target.dataset.academySave) {
      const id = target.dataset.academySave;
      const row = root.querySelector(`[data-academy-row="${CSS.escape(id)}"]`);
      const original = (view.academy ?? []).find((p) => String(p.id) === id) ?? {};
      const changes = {};
      row?.querySelectorAll("[data-ac-field]").forEach((input) => {
        const key = input.getAttribute("data-ac-field");
        if (String(original[key] ?? "") !== String(input.value)) changes[key] = input.value;
      });
      if (!Object.keys(changes).length) {
        target.disabled = true;
        return;
      }
      run("academy_update", { playerId: id, changes }, () => `${escapeHtml(changes.name ?? original.name ?? "El juvenil")} actualizado.`);
      return;
    }

    if (target.dataset.promote) {
      const form = root.querySelector(`[data-promote-form="${CSS.escape(target.dataset.promote)}"]`);
      if (form) form.hidden = !form.hidden;
      return;
    }
    if (target.dataset.promoCancel) {
      const form = root.querySelector(`[data-promote-form="${CSS.escape(target.dataset.promoCancel)}"]`);
      if (form) form.hidden = true;
      return;
    }
    if (target.dataset.promoConfirm) {
      const id = target.dataset.promoConfirm;
      const form = root.querySelector(`[data-promote-form="${CSS.escape(id)}"]`);
      const player = (view.academy ?? []).find((p) => String(p.id) === id);
      if (!form || !player) return;
      const fee = Math.max(0, Number(form.querySelector("[data-promo-fee]").value || 0));
      const wage = Math.max(0, Number(form.querySelector("[data-promo-wage]").value || 0));
      const role = form.querySelector("[data-promo-role]").value || null;
      const years = Number(form.querySelector("[data-promo-years]").value || 3);
      const adjust = form.querySelector("[data-promo-budget]").checked;
      run(
        "academy_promote",
        { playerId: id, fee, wage, squadRole: role, adjustBudget: adjust, youth: { contractYears: years } },
        () =>
          `${escapeHtml(player.name)} sube al primer equipo` +
          (adjust ? ` (${escapeHtml(money(fee))} de coste y ${escapeHtml(money(wage))}/semana de sueldo).` : " (sin tocar el presupuesto)."),
      );
      return;
    }
    if (target.dataset.academyRemove) {
      const id = target.dataset.academyRemove;
      const player = (view.academy ?? []).find((p) => String(p.id) === id);
      if (target.dataset.confirm !== "1") {
        target.dataset.confirm = "1";
        target.textContent = "¿Seguro?";
        return;
      }
      run("academy_remove", { playerId: id }, () => `${escapeHtml(player?.name ?? "El juvenil")} deja la cantera.`);
      return;
    }
    if (target.id === "ac-add") {
      const val = (key) => document.getElementById(key)?.value ?? "";
      const problem = val("ac-name").trim() ? youthPickerError(natPicker, posPicker) : "";
      if (problem) {
        toast(escapeHtml(problem), "bad");
        return;
      }
      const youth = {
        name: val("ac-name").trim(),
        positions: posPicker.get(),
        age: Number(val("ac-age")) || 17,
        overall: Number(val("ac-ovr")) || 55,
        potential: Number(val("ac-pot")) || 0,
        nationality: natPicker.get(),
      };
      run("academy_add", { youth }, () => `${escapeHtml(youth.name)} queda apuntado en la cantera.`);
    }
  });

  load();
}
