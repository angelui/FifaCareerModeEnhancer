import { nextSort, orderRows, paintSortIndicators, SORT_TITLE } from "../ui/table-sort.js";
import { fetchPlayerSearch, fetchSquadEditor, postSquadEditor } from "../api.js";
import { escapeHtml, ratingBadge, ratingClass, positionTags } from "../ui.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { formatMoney, renderSectionShell, renderStatus } from "./section-shell.js";
import { bindSquadInfo, renderSquadInfoBody } from "./squad-info.js";
import { renderRiskList } from "./game-context.js";
import { getCheckpointDraft, setCheckpointDraft } from "../career-prefs.js";
import { openEventDialog } from "../ui/event-dialog.js";
import { playerLink } from "../ui/player-detail.js";
import { checkSeasonReview, openLatestSeasonReview } from "../ui/season-review.js";
import { runSeasonClose } from "../ui/season-close.js";
import { loadStoryState, protectedPlayers, storyNoticeParts, watchMoodTags } from "../ui/story-notices.js";
import { emptyState, errorState, setViewNotice, tag, toast } from "../ui/components.js";
import {
  bindPositionPicker, mountNationalityPicker, renderNationalityPicker, renderPositionPicker, youthPickerError,
} from "../ui/youth-pickers.js";

export async function renderSquadEditor({ career, params }) {
  // ?tab=season abre directamente «Temporada y ventanas» (enlaces de la ruta de la temporada).
  activeEditorTab = EDITOR_TABS.some((t) => t.id === params?.tab) ? params.tab : "plantilla"; // ?tab=squad (antiguo) = Plantilla
  return renderSectionShell({
    career,
    title: "Editor de plantilla y ventana",
    description:
      "Ajusta tu plantilla a lo que pasa en tu partida: altas, bajas, medias, sueldos, contratos, presupuesto y cambio de temporada. Solo afecta a esta partida guardada; la base de datos no se toca.",
    // Sucesos del FIFA que la app no ve (copa, derbis, lesiones…): van a la Bandeja del despacho.
    actions: `<button type="button" class="btn btn-ghost" id="editor-add-event" title="Apunta algo que ha pasado en el FIFA: llegarán mensajes a la Bandeja del despacho">Añadir suceso</button>`,
    content: `<div id="editor-root"><div class="skeleton skeleton-block"></div></div>`,
  });
}

const FIELDS = [
  { key: "age", label: "Edad", min: 14, max: 50, step: 1 },
  { key: "overall", label: "MED", min: 1, max: 99, step: 1 },
  { key: "potential", label: "POT", min: 1, max: 99, step: 1 },
  { key: "value", label: "Valor €", min: 0, step: 50000 },
  { key: "wage", label: "Sueldo €/sem", min: 0, step: 500 },
  { key: "contract", label: "Contrato", min: 2000, max: 2100, step: 1 },
];

// Marca de salida que el usuario pone a mano (se guarda en la partida).
const STATUSES = [
  { value: "", label: "—", tag: "" },
  { value: "transfer", label: "Transferible", tag: "Lista de traspasos" },
  { value: "loan", label: "Cedible", tag: "Lista de cesiones" },
  { value: "retire", label: "Se retira", tag: "Se retira a final de temporada" },
];
const STATUS_RANK = { transfer: 2, loan: 1, retire: 3 };
// Rol en el equipo según contrato (vacío = lo calcula la app).
const ROLES = ["Crucial", "Importante", "Rotación", "Promesa", "Suplente"];
const ROLE_RANK = { Crucial: 5, Importante: 4, Rotación: 3, Promesa: 2, Suplente: 1 };
const roleSelect = (attrs, current = "") =>
  `<select ${attrs}><option value="">Automático</option>${ROLES.map((r) => `<option value="${r}" ${r === current ? "selected" : ""}>${r}</option>`).join("")}</select>`;

// Columnas ordenables: clave del jugador y tipo de dato.
const SORT_COLUMNS = [
  { key: "name", label: "Jugador", type: "text" },
  { key: "positions", label: "Pos.", type: "position" },
  ...FIELDS.map((f) => ({ key: f.key, label: f.label, type: "number" })),
  { key: "squadStatus", label: "Estado", type: "status" },
  { key: "squadRole", label: "Rol", type: "role" },
];

function sortValue(player, column) {
  if (column.type === "status") return STATUS_RANK[player.squadStatus] ?? 0;
  if (column.type === "role") return ROLE_RANK[player.squadRole] ?? 0;
  if (column.type === "position") return String(player.positions ?? "");
  if (column.type === "number") {
    const n = Number(player[column.key]);
    return Number.isFinite(n) ? n : -Infinity;
  }
  return String(player[column.key] ?? "").trim().toLowerCase();
}

function statusTag(status) {
  const s = STATUSES.find((x) => x.value === status && x.value);
  return s ? `<span class="ed-tag ed-tag-${s.value}">${escapeHtml(s.tag)}</span>` : "";
}

function kpi(label, value, sub = "") {
  return `<div class="kpi"><span class="kpi-label">${escapeHtml(label)}</span><span class="kpi-value">${value}</span><span class="kpi-sub">${escapeHtml(sub)}</span></div>`;
}

function renderRulesBanner(view) {
  const rules = view.rules ?? {};
  const bad = rules.violations ?? [];
  const warn = rules.warnings ?? [];
  if (!bad.length && !warn.length) return "";
  const items = [...bad, ...warn];
  return `
    <div class="rules-banner ${bad.length ? "" : "is-warn"}">
      <strong>${bad.length ? `Con tus reglas de realismo te pasas en ${bad.length} ${bad.length === 1 ? "punto" : "puntos"}` : "Estás en el límite de alguna regla"}</strong>
      · <a href="#/section?id=realism">ver Reglas</a>
      <ul>${items.slice(0, 5).map((i) => `<li>${escapeHtml(i.title)}: ${escapeHtml(i.text)}</li>`).join("")}</ul>
    </div>`;
}

function windowKpi(view) {
  // Mismo cálculo que la sección Reglas (regla «Ventanas de fichajes» + fichajes extra).
  const mov = view.movements ?? {};
  const rules = view.rules ?? {};
  const max = rules.maxArrivals != null ? Number(rules.maxArrivals) : null;
  const count = rules.arrivals != null ? Number(rules.arrivals) : (mov.arrivals ?? []).length;
  const over = max != null && count > max;
  const sold = Number(mov.extraSlotsSold ?? 0);
  const manual = Number(mov.extraSlotsManual ?? 0);
  const extraText = [sold ? `+${sold} por titular vendido` : "", manual ? `+${manual} a mano` : ""].filter(Boolean).join(" · ");
  const sub = over
    ? "Te pasas del límite de la regla de ventanas"
    : max == null
      ? "Regla de ventanas desactivada"
      : `${Math.max(0, max - count)} disponibles${extraText ? ` (${extraText})` : ""}`;
  const windowName = view.window === "winter" ? "invierno" : "verano";
  return `<div class="kpi ${over ? "kpi-warn" : ""}"><span class="kpi-label">Fichajes en el mercado de ${windowName}</span><span class="kpi-value">${count}<small>/${max ?? "—"}</small></span><span class="kpi-sub">${escapeHtml(sub)}</span>
    <span class="ed-slots" title="Fichajes extra a mano para el mercado de ${windowName}">Extra a mano: <button type="button" class="btn btn-ghost btn-xs" data-slots="-1" ${manual ? "" : "disabled"}>−</button> ${manual} <button type="button" class="btn btn-ghost btn-xs" data-slots="1">+</button></span>
    <span class="kpi-sub">${escapeHtml(`${formatMoney(mov.spent ?? 0)} gastado · ${formatMoney(mov.earned ?? 0)} ingresado esta temporada`)}</span></div>`;
}

// ---------------------------------------------------------------------------------------
// Masa salarial (total de la plantilla frente a la máxima de las reglas) y retos en peligro
// ---------------------------------------------------------------------------------------

// Suma los sueldos tal como están en la tabla, con lo que hayas tocado aunque no lo guardes.
function liveWageTotal(root, view) {
  const inputs = [...root.querySelectorAll("[data-player-row] input[data-field='wage']")];
  if (!inputs.length) return Number(view.wageBill?.total ?? 0);
  return inputs.reduce((sum, input) => sum + (Number(input.value) || 0), 0);
}

function wageBillHtml(view, total) {
  const wage = view.wageBill ?? {};
  const pending = total !== Number(wage.total ?? total);
  // Todos los límites (regla y junta), del más estricto al menos estricto.
  const base = Array.isArray(wage.limits) && wage.limits.length
    ? wage.limits
    : wage.limit != null
      ? [{ source: wage.limitSource ?? "Límite", limit: Number(wage.limit), kind: "" }]
      : [];
  // Margen y color se calculan con el total actual (también mientras se edita sin guardar).
  const limits = base.map((l) => ({ ...l, margin: Number(l.limit) - total }));
  const stateOf = (l) => (l.margin < 0 ? "over" : l.margin <= Number(l.limit) * 0.1 ? "near" : "ok");
  // Semáforo: verde holgado, amarillo cerca del límite, rojo si se pasa.
  const SEM = { ok: "#3ee38f", near: "#ffb547", over: "#ff6b6b" };
  const worst = limits.reduce((acc, l) => {
    const st = stateOf(l);
    return st === "over" || (st === "near" && acc !== "over") ? st : acc;
  }, "ok");
  const cls = !limits.length ? "" : worst === "over" ? "kpi-bad" : worst === "near" ? "kpi-warn" : "";
  const semColor = SEM[worst] ?? "";
  const lines = limits.length
    ? limits
        .map((l) => {
          const st = stateOf(l);
          const color = SEM[st];
          const verb = l.margin >= 0 ? "Te quedan" : "Te pasas en";
          const label = l.kind === "rule" ? "Regla" : l.kind === "board" ? "Junta" : "Límite";
          return `<li><strong>${escapeHtml(label)}: <span style="color:${color}">${formatMoney(l.limit)}/sem</span></strong> · ${verb} <span style="color:${color}">${formatMoney(Math.abs(l.margin))}/sem</span><br><small>${escapeHtml(l.source ?? "")}</small></li>`;
        })
        .join("")
    : "";
  return `
    <div class="kpi ${cls}"><span class="kpi-label">Masa salarial total</span><span class="kpi-value">${formatMoney(total)}<small>/sem</small></span>
      <span class="kpi-sub">${escapeHtml(pending ? `con cambios sin guardar (guardado: ${formatMoney(wage.total)}/sem)` : wage.onLoan ? `incluye ${formatMoney(wage.onLoan)} de cedidos` : "suma de los sueldos de la plantilla")}</span></div>
    <div class="kpi ${cls}"><span class="kpi-label">Masa salarial máxima permitida</span><span class="kpi-value" style="${semColor ? `color:${semColor}` : ""}">${limits.length ? `${formatMoney(limits[0].limit)}<small>/sem</small>` : "—"}</span>
      ${lines ? `<ul class="wage-limits" style="list-style:none;margin:0.35rem 0 0;padding:0;font-size:0.85rem">${lines}</ul>` : `<span class="kpi-sub">Ninguna regla ni objetivo fija una masa salarial máxima</span>`}</div>`;
}

function renderWageAndRisk(view) {
  const risk = view.risk;
  const count = (risk?.failing?.length ?? 0) + (risk?.atRisk?.length ?? 0);
  return `
    <section class="kpi-row" id="ed-wagebill">${wageBillHtml(view, Number(view.wageBill?.total ?? 0))}</section>
    <section class="card">
      <header class="card-head"><h2>Retos en peligro ${count ? `<span class="count-pill">${count}</span>` : ""}</h2><a href="#/section?id=game-context" class="small">Contexto de la partida</a></header>
      <p class="muted small">Retos activos que ya no cumples y los que cumples por poco, con el valor actual frente al límite. ${escapeHtml(risk?.margin?.text ?? "")} Se recalcula al guardar.</p>
      ${risk ? renderRiskList(risk) : `<p class="muted small">No se pudieron calcular los retos.</p>`}
    </section>`;
}

// ¿Es el mejor de la plantilla en su posición principal? (titular a reemplazar)
function isStarter(view, player) {
  const main = String(player.positions ?? "").split(",")[0].trim().toUpperCase();
  if (!main) return false;
  const best = Math.max(
    ...(view.players ?? [])
      .filter((p) => String(p.positions ?? "").split(",")[0].trim().toUpperCase() === main)
      .map((p) => Number(p.overall) || 0),
  );
  return (Number(player.overall) || 0) >= best;
}

const ADD_KINDS = [
  { value: "signing", label: "Traspaso" },
  { value: "loan_in", label: "Cesión de un año (vuelve a su club al acabar la temporada)" },
  { value: "loan_in_2", label: "Cesión de dos años (vuelve al acabar la temporada siguiente)" },
  { value: "free_in", label: "Libre / precontrato" },
];

const REMOVE_KINDS = [
  { value: "sale", label: "Venta" },
  { value: "loan_out", label: "Cesión (vuelve al acabar la temporada)" },
  { value: "exit", label: "Sale libre" },
  { value: "release", label: "Rescisión" },
];

function renderPending(player) {
  return `
    <div class="ed-pending" data-pending="${escapeHtml(player.id)}">
      <div class="ed-pending-head">${ratingBadge(player.overall)}<span><strong>${escapeHtml(player.name)}</strong><small>${positionTags(player.positions)} · ${escapeHtml(String(player.age))} años · ${escapeHtml(player.club || "")}</small></span></div>
      <div class="ed-pending-grid">
        <label class="field"><span>Tipo</span><select class="form-control" id="ed-add-kind">${ADD_KINDS.map((k) => `<option value="${k.value}">${escapeHtml(k.label)}</option>`).join("")}</select></label>
        <label class="field"><span>Traspaso pagado (€)</span><input class="form-control" type="number" min="0" step="50000" id="ed-add-fee" value="${escapeHtml(String(player.value ?? 0))}" /></label>
        <label class="field"><span>Sueldo (€/semana)</span><input class="form-control" type="number" min="0" step="500" id="ed-add-wage" value="${escapeHtml(String(player.wage ?? 0))}" /></label>
        <label class="field"><span>Años de contrato</span><input class="form-control" type="number" min="1" max="6" id="ed-add-years" value="3" /></label>
        <label class="field"><span>Rol en el equipo</span>${roleSelect(`class="form-control" id="ed-add-role"`)}</label>
      </div>
      <label class="check-inline"><input type="checkbox" id="ed-add-budget" checked /> Descontar el traspaso del presupuesto de fichajes y el sueldo del salario disponible</label>
      <div class="form-actions">
        <button type="button" class="btn btn-primary" id="ed-add-confirm">Confirmar llegada</button>
        <button type="button" class="btn btn-ghost" id="ed-add-cancel">Cancelar</button>
      </div>
    </div>`;
}

function renderRemoveForm(player, starter = false) {
  if (player.onLoan) {
    // Un cedido no se puede vender ni ceder: solo terminar la cesión.
    return `
    <div class="ed-remove-form">
      <select class="ed-input" data-remove-kind><option value="exit">Fin de cesión (vuelve a su club)</option></select>
      <input type="hidden" data-remove-fee value="0" />
      <input type="checkbox" data-remove-slot hidden />
      <label class="ed-extra-slot" title="Su sueldo vuelve al salario disponible"><input type="checkbox" data-remove-budget checked /> Liberar sueldo</label>
      <button type="button" class="btn btn-primary btn-xs" data-remove-ok>OK</button>
      <button type="button" class="btn btn-ghost btn-xs" data-remove-cancel>✕</button>
    </div>`;
  }
  return `
    <div class="ed-remove-form">
      <label class="ed-extra-slot" title="${starter ? "Es el mejor de la plantilla en su posición: al venderlo tienes un fichaje más para reemplazarlo" : "Márcalo si era titular y quieres un fichaje más para reemplazarlo"}"><input type="checkbox" data-remove-slot ${starter ? "checked" : ""} /> Titular: +1 fichaje</label>
      <select class="ed-input" data-remove-kind>${REMOVE_KINDS.map((k) => `<option value="${k.value}">${escapeHtml(k.label)}</option>`).join("")}</select>
      <input class="ed-input ed-money" type="number" min="0" step="50000" data-remove-fee value="${escapeHtml(String(player.value ?? 0))}" title="Importe de la venta (€); se suma al presupuesto" />
      <label class="ed-extra-slot" title="La venta se suma al presupuesto de fichajes y su sueldo vuelve al salario disponible"><input type="checkbox" data-remove-budget checked /> Ajustar presupuesto</label>
      <button type="button" class="btn btn-primary btn-xs" data-remove-ok>OK</button>
      <button type="button" class="btn btn-ghost btn-xs" data-remove-cancel>✕</button>
    </div>`;
}

function expiring(view) {
  return (view.players ?? []).filter((p) => p.contractStatus && p.contractStatus.yearsLeft <= 1);
}

/** Cantidad legible bajo los campos de dinero (el campo sigue siendo el número exacto). */
function moneyHint(value, perWeek = false) {
  const text = formatMoney(value);
  return `<span class="ed-money-hint" data-money-hint>${escapeHtml(text === "—" ? "" : `${text}${perWeek ? "/sem" : ""}`)}</span>`;
}

function sellPrice(view, p) {
  const mult = Number(view.rules?.sellMult);
  const value = Number(p.value);
  if (!mult || !value || p.onLoan) return "";
  return `<span class="ed-sell" title="Regla «Vender a tus estrellas»: si llega una oferta de ${escapeHtml(String(mult).replace(".", ","))}× su valor o más, aceptas vender">Se vende desde ${escapeHtml(formatMoney(Math.round(value * mult)))}</span>`;
}

function renderPlayerRows(view) {
  return (view.players ?? [])
    .map((p) => {
      const ends = p.contractStatus && p.contractStatus.yearsLeft <= 1;
      const status = STATUSES.some((s) => s.value && s.value === p.squadStatus) ? p.squadStatus : "";
      return `
      <tr data-player-row="${escapeHtml(p.id)}" class="${[status ? `st-${status}` : "", p.onLoan ? "is-on-loan" : ""].join(" ").trim()}">
        <td class="ed-name">
          <strong>${playerLink(p)}</strong>${p.onLoan ? `<span class="ed-tag ed-tag-onloan">Cedido</span>` : ""}${p.fromAcademy ? `<span class="ed-tag ed-tag-youth">Cantera</span>` : ""}${statusTag(status)}
          <span class="table-sub">${escapeHtml(p.nationality || "")}${p.onLoan ? ` · cedido por ${escapeHtml(p.joinedFrom || "?")}${Number(p.loanSeasonsLeft) > 1 ? ` (${escapeHtml(String(p.loanSeasonsLeft))} temporadas)` : ""}` : p.joinedFrom ? ` · llegó de ${escapeHtml(p.joinedFrom)}` : ""}</span>
        </td>
        <td class="ed-pos-cell"><span class="ed-pos-view" data-pos-view tabindex="0" role="button" title="Clic para editar las posiciones (separadas por comas)">${positionTags(p.positions)}</span><input class="ed-input ed-pos" hidden data-field="positions" value="${escapeHtml(p.positions || "")}" aria-label="Posiciones" /></td>
        ${FIELDS.map(
          (f) => `<td><input class="ed-input ${f.key === "value" || f.key === "wage" ? "ed-money" : "ed-num"}${f.key === "contract" && ends ? " ed-warn" : ""}${f.key === "overall" ? ` ed-ovr ${ratingClass(p.overall)}` : f.key === "potential" ? ` ed-ovr ed-pot ${ratingClass(p.potential)}` : ""}" type="number" data-field="${f.key}" value="${escapeHtml(String(p[f.key] ?? ""))}" min="${f.min}" ${f.max ? `max="${f.max}"` : ""} step="${f.step}" aria-label="${escapeHtml(f.label)}" />${f.key === "value" || f.key === "wage" ? moneyHint(p[f.key], f.key === "wage") : ""}${f.key === "value" ? sellPrice(view, p) : ""}</td>`,
        ).join("")}
        <td><select class="ed-input ed-status" data-field="squadStatus" aria-label="Estado" title="Marca si está en lista de traspasos, de cesiones o si se retira al acabar la temporada">${STATUSES.map((s) => `<option value="${s.value}" ${s.value === status ? "selected" : ""}>${escapeHtml(s.label)}</option>`).join("")}</select></td>
        <td>${roleSelect(`class="ed-input ed-role" data-field="squadRole" aria-label="Rol en el equipo" title="Rol en el equipo según su contrato. «Automático»: lo calcula la app"`, p.squadRole ?? "")}</td>
        <td class="ed-actions">
          <button type="button" class="btn btn-primary btn-xs" data-save="${escapeHtml(p.id)}" disabled>Guardar</button>
          <button type="button" class="btn btn-ghost btn-xs ed-remove" data-remove="${escapeHtml(p.id)}" title="Quitar de la plantilla">Quitar</button>
        </td>
      </tr>`;
    })
    .join("");
}

// ---------------------------------------------------------------------------------------
// Temporada y ventanas: cierre (clasificación y top 5), mercado de invierno y nueva temporada
// ---------------------------------------------------------------------------------------

const STAT_BLOCKS = [
  { key: "scorers", label: "Máximos goleadores", unit: "goles" },
  { key: "appearances", label: "Más partidos", unit: "partidos" },
  { key: "assists", label: "Más asistencias", unit: "asist." },
];

function playerOptions(view, selected = "") {
  const players = [...(view.players ?? [])].sort((a, b) => String(a.name).localeCompare(String(b.name)));
  return `<option value="">—</option>${players
    .map((p) => `<option value="${escapeHtml(p.id)}" ${String(p.id) === String(selected) ? "selected" : ""}>${escapeHtml(p.name)}</option>`)
    .join("")}`;
}

// Última configuración del cierre: lo que dejaste escrito (borrador) o, si no, el último cierre
// guardado. Así se edita en vez de volver a apuntarlo todo.
function checkpointPreset(view, career) {
  const draft = getCheckpointDraft(career);
  if (draft) return { ...draft, source: "draft" };
  const last = (view.checkpoints ?? [])[0];
  if (!last) return null;
  return {
    useTable: Boolean(last.standings?.length),
    standings: last.standings ?? [],
    position: last.position ?? null,
    scorers: last.scorers ?? [],
    appearances: last.appearances ?? [],
    assists: last.assists ?? [],
    // Las copas son de cada temporada: solo se rellenan si el último cierre es de la temporada abierta.
    cups: Number(last.seasonOffset ?? -1) === Number(view.seasonOffset ?? 0) ? last.cups ?? [] : [],
    source: "saved",
    label: `${last.momentLabel ?? ""} ${last.season ?? ""}`.trim(),
  };
}

// Copas y competición continental: nombre oficial de la temporada y hasta dónde llegó el equipo.
function renderCupsBlock(view, preset) {
  const cat = view.competitions;
  if (!cat) return "";
  const comps = [...(cat.cups ?? []), ...(cat.continental ?? [])];
  if (!comps.length) return "";
  const saved = new Map((preset?.cups ?? []).map((c) => [c.id, c]));
  const row = (c) => {
    const prev = saved.get(c.id);
    const nameInput = c.id === "copa_nacional"
      ? `<input class="ed-input" data-cup-name maxlength="60" placeholder="Nombre de la copa" value="${escapeHtml(prev?.name && prev.name !== c.name ? prev.name : "")}" />`
      : "";
    return `<div class="ed-cp-cup" data-cup="${escapeHtml(c.id)}">
      <span class="ed-cp-cup-name">${escapeHtml(c.name)}${c.kind === "continental" ? ` <span class="muted small">(continental)</span>` : ""}</span>${nameInput}
      <select class="ed-input" data-cup-result><option value="">No participó / sin apuntar</option>${c.rounds
        .map((r) => `<option value="${escapeHtml(r)}" ${prev?.result === r ? "selected" : ""}>${escapeHtml(r === "Final" ? "Final (perdida)" : r)}</option>`)
        .join("")}</select></div>`;
  };
  return `<div class="ed-cp-cups">
      <h4>Copas ${escapeHtml(cat.season ?? "")}</h4>
      <p class="muted small">${escapeHtml(cat.league?.name ?? "")}${cat.countryLabel ? ` (${escapeHtml(cat.countryLabel)})` : ""}. Hasta dónde llegaste en cada una; deja vacío lo que no jugaste. Marca los objetivos de copa de la junta.</p>
      ${comps.map(row).join("")}
    </div>`;
}

function renderCheckpointForm(view) {
  const preset = view.cpPreset ?? null;
  let table = view.leagueTable ?? [];
  if (preset?.standings?.length) {
    // Mismo orden que la última clasificación que dejaste; los clubes nuevos al final.
    const order = new Map(preset.standings.map((c, i) => [String(c).toLowerCase(), i]));
    table = [...table].sort((a, b) => (order.get(a.club.toLowerCase()) ?? 999) - (order.get(b.club.toLowerCase()) ?? 999));
  }
  const mine = String(view.team ?? "").toLowerCase();
  const presetNote = preset
    ? `<p class="muted small ed-cp-preset">${preset.source === "draft" ? "Recuperado lo último que apuntaste (sin guardar todavía)." : `Rellenado con tu último cierre guardado (${escapeHtml(preset.label)}).`} Cámbialo y guarda. <button type="button" class="btn btn-ghost btn-xs" id="ed-cp-clear">Vaciar</button></p>`
    : "";
  return `
    <details class="ed-checkpoint" open>
      <summary>Cómo va la temporada en tu partida <span class="muted small">(opcional, se guarda al abrir el invierno o al pasar de temporada)</span></summary>
      ${presetNote}
      <div class="ed-cp-grid">
        <div class="ed-cp-standings">
          <h4>Clasificación</h4>
          ${
            table.length
              ? `<p class="muted small">Ordénala como va en el juego con ↑ ↓. Empieza en el último orden que apuntaste o en el previsto.</p>
                 <label class="check-inline"><input type="checkbox" id="ed-cp-use-table" ${preset?.useTable ? "checked" : ""} /> Guardar la clasificación</label>
                 <ol class="ed-standings" id="ed-standings">${table
                   .map(
                     (row, i) => `<li data-club="${escapeHtml(row.club)}" class="${row.club.toLowerCase() === mine ? "is-mine" : ""}">
                       <span class="ed-st-grip" draggable="true" title="Arrastra para cambiar su posición" aria-label="Arrastrar ${escapeHtml(row.club)}">⠿</span>
                       <span class="ed-st-pos">${i + 1}.</span><span class="ed-st-name">${escapeHtml(row.club)}</span>
                       <span class="ed-st-move">
                         <button type="button" class="btn btn-ghost btn-xs" data-move="-1" aria-label="Subir">↑</button>
                         <button type="button" class="btn btn-ghost btn-xs" data-move="1" aria-label="Bajar">↓</button>
                       </span>
                     </li>`,
                   )
                   .join("")}</ol>`
              : `<label class="field"><span>Tu posición en liga</span><input class="form-control" type="number" min="1" max="40" id="ed-cp-position" value="${escapeHtml(String(preset?.position ?? ""))}" /></label>`
          }
        </div>
        <div class="ed-cp-stats">
          ${STAT_BLOCKS.map(
            (b) => `
            <div class="ed-cp-block" data-stat="${b.key}">
              <h4>${escapeHtml(b.label)}</h4>
              ${[0, 1, 2, 3, 4]
                .map((i) => {
                  const row = (preset?.[b.key] ?? [])[i];
                  const known = row && (view.players ?? []).some((p) => String(p.id) === String(row.id));
                  return `<div class="ed-cp-row"><select class="ed-input" data-cp-player>${playerOptions(view, known ? row.id : "")}</select><input class="ed-input ed-num" type="number" min="0" max="999" placeholder="${escapeHtml(b.unit)}" data-cp-count value="${known && row.count != null ? escapeHtml(String(row.count)) : ""}" /></div>`;
                })
                .join("")}
            </div>`,
          ).join("")}
          <p class="muted small">Deja vacío lo que no tengas. Cada lista guarda hasta 5 jugadores, ordenados de más a menos.</p>
        </div>
        ${renderCupsBlock(view, preset)}
      </div>
      <div class="form-actions"><button type="button" class="btn btn-ghost" id="ed-cp-save">${view.checkpointMoment === "winter" ? "Guardar solo el cierre de mitad de temporada" : "Guardar solo el cierre de final de temporada"} (sin cambiar de ventana)</button></div>
    </details>`;
}

function renderCheckpointHistory(view) {
  const list = view.checkpoints ?? [];
  if (!list.length) return "";
  const top = (rows) => (rows?.length ? rows.map((r) => `${r.name} ${r.count}`).join(", ") : "—");
  return `
    <details class="ed-cp-history">
      <summary>Cierres apuntados (${list.length})</summary>
      <ul>${list
        .map(
          (e) => `<li>
            <strong>${escapeHtml(e.season)} · ${escapeHtml(e.moment === "winter" ? "mitad de temporada" : "final de temporada")}</strong>
            ${e.position ? ` · ${escapeHtml(String(e.position))}º${e.teams ? ` de ${escapeHtml(String(e.teams))}` : ""}` : ""}
            <button type="button" class="btn btn-ghost btn-xs" data-cp-delete="${escapeHtml(e.id)}" title="Borrar este cierre">Borrar</button>
            <div class="muted small">Goles: ${escapeHtml(top(e.scorers))} · Partidos: ${escapeHtml(top(e.appearances))} · Asistencias: ${escapeHtml(top(e.assists))}</div>
            ${e.cups?.length ? `<div class="muted small">${e.league ? `${escapeHtml(e.league)} · ` : ""}${e.cups.map((c) => `${escapeHtml(c.name)}: ${escapeHtml(c.result === "Final" ? "subcampeón" : c.result.toLowerCase())}`).join(" · ")}</div>` : ""}
          </li>`,
        )
        .join("")}</ul>
    </details>`;
}

// Revisión de mitad de periodo (octubre / marzo): solo una marca. No abre ventana ni cambia medias.
function renderMarketReview(view) {
  const r = view.marketReview;
  if (!r) return "";
  const risks = [...(r.risk?.failing ?? []).map((x) => `${x.title} (incumplido)`), ...(r.risk?.atRisk ?? []).map((x) => `${x.title} (en peligro)`)];
  return `
    <div class="ed-winter ed-review">
      <h3>${escapeHtml(r.label)} ${r.done ? tag("Hecha", "ok") : tag(`Hacia el ${escapeHtml(r.date)}`, "info")}</h3>
      <p class="muted small">Parada a mitad de periodo: avisa de retos en peligro y promesas que vencen, y en la preselección muestra «Antes / Ahora». <strong>No abre una ventana nueva</strong> ni cambia medias, y no bloquea nada: los fichajes, ventas y cesiones se pueden apuntar siempre. Cuenta una vez por temporada y periodo; lo que apuntes seguirá contando en la ventana de ${escapeHtml(r.window === "winter" ? "invierno" : "verano")}.</p>
      ${r.done ? `<p class="muted small"><strong>${escapeHtml(r.advice)}</strong>. Próximo mercado: ${escapeHtml(r.nextWindowLabel)}.</p>` : ""}
      ${r.promisesNearDue?.length ? `<p class="muted small">Vencen en el próximo mercado: ${r.promisesNearDue.map((p) => escapeHtml(p.text)).join(" · ")}</p>` : ""}
      ${risks.length ? `<p class="muted small">Retos a vigilar: ${risks.map(escapeHtml).join(" · ")}</p>` : ""}
      <div class="form-actions"><button type="button" class="btn ${r.done ? "btn-ghost" : "btn-primary"}" id="ed-review">${r.done ? "Actualizar la revisión" : `Hacer la ${escapeHtml(r.label.toLowerCase())}`}</button></div>
    </div>`;
}

function renderWinterBlock(view) {
  if (view.window === "winter") {
    return `<p class="muted small ed-window-note">${view.marketReview?.done ? "La revisión de marzo está hecha" : "El mercado de invierno está abierto"}: los fichajes y salidas que hagas cuentan para el cupo de invierno. Se cierra al pasar de temporada.</p>${renderWinterProgression(view.lastWinter)}`;
  }
  return `
    <div class="ed-winter">
      <h3>Abrir mercado de invierno</h3>
      <p class="muted small">Cierra el verano: lo que fiches desde ahora cuenta para el cupo de invierno. Elige cómo se actualiza la plantilla a mitad de temporada.</p>
      <label class="ed-switch" ${view.autoProgression === false ? 'hidden style="display:none"' : ""}>
        <input type="checkbox" id="ed-winter-auto" />
        <span class="ed-switch-track" aria-hidden="true"></span>
        <span><strong>Progresión automática</strong> <span class="muted small">media temporada de progresión (plantilla y Cantera): verás la media y el valor nuevos de cada jugador y podrás cambiarlos antes de abrir el invierno</span></span>
      </label>
      <div id="ed-winter-preview"></div>
      <fieldset class="ed-board" id="ed-winter-manual-modes">
        <legend>Sin progresión automática</legend>
        <label><input type="radio" name="ed-winter-mode" value="none" checked /> Mantener los valores actuales</label>
        <label><input type="radio" name="ed-winter-mode" value="manual" /> Lo pongo yo: valor total que marca el juego</label>
      </fieldset>
      <label class="field ed-winter-value" hidden><span>Valor total de la plantilla (€) · ahora ${escapeHtml(formatMoney(view.squadValue ?? 0))}</span><input class="form-control" type="number" min="0" step="100000" id="ed-winter-value" value="${escapeHtml(String(view.squadValue ?? ""))}" /></label>
      <div class="form-actions"><button type="button" class="btn btn-primary" id="ed-winter">Abrir mercado de invierno</button></div>
    </div>`;
}

// Tarjeta de la progresión automática ya aplicada: se queda con el invierno abierto.
function renderWinterProgression(last) {
  if (!last || last.mode !== "auto" || !Array.isArray(last.progression)) return "";
  const rows = [
    ...last.progression,
    ...(last.academyProgression ?? []).map((r) => ({ ...r, academy: true })),
  ];
  const body = rows.length
    ? `<div class="table-wrap ed-wp-wrap"><table class="data-table ed-wp-table">
        <thead><tr><th>Jugador</th><th>MED antes</th><th>MED ahora</th><th>Valor antes</th><th>Valor ahora</th></tr></thead>
        <tbody>${rows
          .map((r) => {
            const diff = r.to - r.from;
            return `<tr><td><strong>${escapeHtml(r.name)}</strong>${r.academy ? ` <span class="ed-tag ed-tag-youth">Cantera</span>` : ""}<span class="table-sub">${positionTags(r.positions)} · ${escapeHtml(String(r.age ?? ""))} años</span></td>
              <td>${ratingBadge(r.from)}</td>
              <td>${ratingBadge(r.to)} <span class="ed-wp-diff ${diff > 0 ? "is-up" : diff < 0 ? "is-down" : ""}">${diff > 0 ? `+${diff}` : diff < 0 ? diff : "="}</span></td>
              ${r.academy ? `<td class="muted small">—</td><td class="muted small">—</td>` : `<td>${escapeHtml(formatMoney(r.valueFrom))}</td><td>${escapeHtml(formatMoney(r.valueTo))}</td>`}</tr>`;
          })
          .join("")}</tbody></table></div>`
    : `<p class="muted small">La progresión automática no cambió ninguna media.</p>`;
  return `<div class="ed-winter ed-winter-done">
      <h3>Progresión automática de invierno</h3>
      <p class="muted small">Media temporada de progresión aplicada al abrir el invierno${last.edited ? `, con ${last.edited} ${last.edited === 1 ? "valor corregido" : "valores corregidos"} a mano` : ""}. Incluye a los juveniles de la Cantera. Al pasar de temporada solo se aplica la otra mitad.</p>
      ${body}
    </div>`;
}

// Vista previa editable de la progresión de invierno (media y valor nuevos de cada jugador).
function renderWinterPreview(rows) {
  if (!rows?.length) return emptyState("No hay jugadores en la plantilla.");
  const sorted = [...rows].sort((a, b) => b.newOverall - b.overall - (a.newOverall - a.overall) || b.newOverall - a.newOverall);
  return `
    <div class="table-wrap ed-wp-wrap">
      <table class="data-table ed-wp-table">
        <thead><tr><th>Jugador</th><th>MED ahora</th><th>MED nueva</th><th>Valor ahora</th><th>Valor nuevo (€)</th></tr></thead>
        <tbody>${sorted
          .map((r) => {
            const diff = r.newOverall - r.overall;
            return `<tr data-wp="${escapeHtml(r.id)}">
              <td><strong>${escapeHtml(r.name)}</strong>${r.academy ? ` <span class="ed-tag ed-tag-youth">Cantera</span>` : ""}<span class="table-sub">${positionTags(r.positions)} · ${escapeHtml(String(r.age ?? ""))} años</span></td>
              <td>${ratingBadge(r.overall)}</td>
              <td><input class="ed-input ed-num" type="number" min="1" max="99" data-wp-ovr value="${escapeHtml(String(r.newOverall))}" data-auto="${escapeHtml(String(r.newOverall))}" /> <span class="ed-wp-diff ${diff > 0 ? "is-up" : diff < 0 ? "is-down" : ""}">${diff > 0 ? `+${diff}` : diff < 0 ? diff : "="}</span></td>
              ${r.academy
                ? `<td class="muted small">—</td><td class="muted small">—</td>`
                : `<td>${escapeHtml(formatMoney(r.value))}</td>
              <td><input class="ed-input ed-money" type="number" min="0" step="50000" data-wp-value value="${escapeHtml(String(r.newValue))}" data-auto="${escapeHtml(String(r.newValue))}" /></td>`}
            </tr>`;
          })
          .join("")}</tbody>
      </table>
    </div>
    <p class="muted small">Cambia lo que no cuadre con tu juego. Si desactivas la progresión automática, la plantilla sigue con los valores que ya tenía.</p>`;
}

function renderAdvanceCard(view) {
  const list = expiring(view);
  const best11 = Number(view.best11 || 70);
  const winter = view.window === "winter";
  return `
    <section class="card">
      <header class="card-head">
        <h2>Temporada y ventanas</h2>
        ${view.marketReview?.done ? tag(`Fuera de ventana · tras la ${view.marketReview.label.toLowerCase()}`, "info") : tag(`Mercado de ${winter ? "invierno" : "verano"} abierto`, winter ? "info" : "ok")}
      </header>
      <label class="check-inline" title="Los jugadores de los demás clubes cumplen años, progresan y cambian de valor al avanzar tu partida (invierno y temporadas siguientes)">
        <input type="checkbox" id="ed-market-evo" ${view.marketEvolution !== false ? "checked" : ""} /> El mercado evoluciona con tu partida (edad, media, valor y contrato de los jugadores de otros clubes)
      </label>
      <label class="check-inline" title="Las medias se actualizan al llegar a cada mercado (invierno y paso de temporada). Si lo desactivas, ninguna media se mueve sola.">
        <input type="checkbox" id="ed-auto-progression" ${view.autoProgression !== false ? "checked" : ""} /> Progresión automática de medias al llegar a cada mercado
      </label>
      ${renderMarketReview(view)}
      ${renderCheckpointForm(view)}
      ${renderWinterBlock(view)}
      <div id="ed-winter-result">${winter && view.lastWinter ? renderWinterSummary(view.lastWinter) : ""}</div>
      <h3>Pasar a la temporada siguiente</h3>
      <p class="muted small">Todos cumplen un año y progresan o bajan según edad y potencial (si ya pasaste por el invierno, solo la otra media temporada), y se recalculan los valores. Los contratos que terminan esta temporada se van libres salvo que marques renovar (2 años más, +10% de sueldo).</p>
      ${
        list.length
          ? `<div class="ed-renew-grid">${list
              .map((p) => {
                const keep = Number(p.overall) >= best11 - 3 || Number(p.age) <= 23;
                return `<label class="ed-renew"><input type="checkbox" data-renew="${escapeHtml(p.id)}" ${keep ? "checked" : ""} /> <span>${ratingBadge(p.overall)} ${escapeHtml(p.name)} <small class="muted">${escapeHtml(String(p.age))} años · hasta ${escapeHtml(String(p.contract || "?"))}</small></span></label>`;
              })
              .join("")}</div>`
          : `<p class="muted small">Nadie termina contrato esta temporada.</p>`
      }
      ${
        view.rules?.board
          ? `<fieldset class="ed-board"><legend>¿Cumpliste los objetivos críticos de la junta esta temporada?</legend>
              <label><input type="radio" name="ed-board" value="yes" checked /> Sí</label>
              <label><input type="radio" name="ed-board" value="no" /> No (recorte del ${Math.round(view.rules.board.cut * 100)}% del presupuesto)</label>
            </fieldset>`
          : ""
      }
      ${view.rules?.renewalAge ? `<p class="muted small">Regla de veteranos: a partir de ${view.rules.renewalAge} años, las renovaciones son de 1 año.</p>` : ""}
      <div class="form-actions"><button type="button" class="btn btn-primary" id="ed-advance">Pasar a la temporada siguiente</button>${view.lastAdvance ? `<button type="button" class="btn btn-ghost" id="ed-season-review">Ver el resumen de la última temporada</button>` : ""}</div>
      <div id="ed-advance-result"></div>
    </section>`;
}


function renderWinterSummary(summary) {
  if (!summary) return "";
  const names = (items, fmt) => (items?.length ? items.map(fmt).join(", ") : "nadie");
  let mode = { auto: "media temporada de progresión", manual: "valor puesto a mano", none: "sin cambios de valor" }[summary.mode] ?? "";
  if (summary.edited) mode += `, ${summary.edited} ${summary.edited === 1 ? "valor corregido" : "valores corregidos"} a mano`;
  return `
    <div class="ed-summary">
      <h3>Mercado de invierno ${escapeHtml(summary.season)}</h3>
      <p><strong>Verano:</strong> ${escapeHtml(String(summary.summer?.arrivals?.length ?? 0))} llegadas, ${escapeHtml(String(summary.summer?.departures?.length ?? 0))} salidas · ${escapeHtml(formatMoney(summary.summer?.spent ?? 0))} gastado y ${escapeHtml(formatMoney(summary.summer?.earned ?? 0))} ingresado.</p>
      <p><strong>Valor de la plantilla:</strong> ${escapeHtml(formatMoney(summary.valueBefore))} → ${escapeHtml(formatMoney(summary.valueAfter))} (${escapeHtml(mode)}).</p>
      ${summary.risers?.length ? `<p><strong>Mejoran:</strong> ${escapeHtml(names(summary.risers, (x) => `${x.name} ${x.from}→${x.to}`))}</p>` : ""}
      ${summary.fallers?.length ? `<p><strong>Bajan:</strong> ${escapeHtml(names(summary.fallers, (x) => `${x.name} ${x.from}→${x.to}`))}</p>` : ""}
      ${summary.expiring?.length ? `<p><strong>Último año de contrato:</strong> ${escapeHtml(names(summary.expiring, (x) => `${x.name} (${x.until})`))}. Ya pueden negociar con otros clubes.</p>` : ""}
    </div>`;
}

function renderAdvanceSummary(summary) {
  if (!summary) return "";
  const names = (items, fmt) => (items?.length ? items.map(fmt).join(", ") : "nadie");
  return `
    <div class="ed-summary">
      <h3>Temporada ${escapeHtml(summary.season)}</h3>
      <p><strong>Renuevan:</strong> ${escapeHtml(names(summary.renewed, (x) => `${x.name} (hasta ${x.until}${x.short ? ", 1 año por la regla de veteranos" : ""})`))}</p>
      <p><strong>Se van libres:</strong> ${escapeHtml(names(summary.leaving, (x) => x.name))}</p>
      ${summary.loansEnded?.length ? `<p><strong>Fin de cesión (vuelven a su club):</strong> ${escapeHtml(names(summary.loansEnded, (x) => x.name))}</p>` : ""}
      ${summary.loansBack?.length ? `<p><strong>Vuelven de cesión:</strong> ${escapeHtml(names(summary.loansBack, (x) => x.name))}</p>` : ""}
      ${summary.boardPenalty ? `<p><strong>Junta:</strong> recorta el presupuesto un ${Math.round(summary.boardPenalty.cut * 100)}% (${escapeHtml(formatMoney(summary.boardPenalty.from))} → ${escapeHtml(formatMoney(summary.boardPenalty.to))}).</p>` : ""}
      <p><strong>Se retiran:</strong> ${escapeHtml(names(summary.retiring, (x) => `${x.name} (${x.age})`))}</p>
      <p><strong>Mejoran:</strong> ${escapeHtml(names(summary.risers, (x) => `${x.name} ${x.from}→${x.to}`))}</p>
      <p><strong>Bajan:</strong> ${escapeHtml(names(summary.fallers, (x) => `${x.name} ${x.from}→${x.to}`))}</p>
    </div>`;
}

function topNationality(view) {
  const counts = new Map();
  for (const p of view.players ?? []) if (p.nationality) counts.set(p.nationality, (counts.get(p.nationality) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? "";
}

// Pestañas del Editor: «Plantilla» (jugadores y altas), «Temporada y ventanas» (cierres,
// mercado de invierno y paso de temporada) e «Info general» (datos, reglas, retos y
// presupuesto). Se recuerda la última al repintar.
const EDITOR_TABS = [
  { id: "plantilla", label: "Plantilla" },
  { id: "season", label: "Temporada y ventanas" },
  { id: "info", label: "Info general y presupuesto" },
];
// Al abrir el Editor se empieza siempre por «Plantilla».
let activeEditorTab = "plantilla";
// Página Plantilla incrustada (se conserva entre repintados del Editor).
let infoHost = null;
let infoHostScopeId = null;
let lastSquadHtml = "";

// Cambios de la tabla sin guardar, por partida: id del jugador -> { campo: { from, to } }. Viven fuera de la
// vista para que no se pierdan al repintar (guardar otra fila, vender…) ni al ir a otra sección y volver.
const unsavedByCareer = new Map();

function unsavedFor(career) {
  const key = `${career.edition}|${career.team}|${career.profileId ?? "default"}`;
  if (!unsavedByCareer.has(key)) unsavedByCareer.set(key, new Map());
  return unsavedByCareer.get(key);
}

const changesOf = (fields) => Object.fromEntries(Object.entries(fields).map(([key, { to }]) => [key, to]));
const playersText = (n) => `${n} ${n === 1 ? "jugador" : "jugadores"}`;

function tabBar() {
  return `<nav class="subtabs ed-tabs" role="tablist">${EDITOR_TABS.map(
    (t) => `<button type="button" role="tab" class="subtab${t.id === activeEditorTab ? " active" : ""}" data-ed-tab="${t.id}" aria-current="${t.id === activeEditorTab ? "page" : "false"}">${escapeHtml(t.label)}</button>`,
  ).join("")}</nav>`;
}

function showEditorTab(root, id) {
  activeEditorTab = id;
  root.querySelectorAll("[data-ed-tab]").forEach((b) => {
    const on = b.getAttribute("data-ed-tab") === id;
    b.classList.toggle("active", on);
    b.setAttribute("aria-current", on ? "page" : "false");
  });
  root.querySelectorAll("[data-ed-pane]").forEach((p) => {
    p.hidden = p.getAttribute("data-ed-pane") !== id;
  });
}

function paint(root, view, flash = "") {
  const budget = view.budget ?? {};
  const custom = view.customBudget ?? {};
  // «Editor de plantilla»: primera subsección dentro de Plantilla.
  const squadHtml = `
    <div class="ed-squad-sub">
    <div class="ed-top-grid">
      <section class="card">
        <header class="card-head"><h2>Añadir jugador</h2></header>
        <p class="muted small">Busca por nombre y elige si llega traspasado, cedido o libre. Lo que pagues se descuenta del presupuesto y queda apuntado en el diario de fichajes.</p>
        <div class="ed-search">
          <input class="form-control" type="search" id="ed-search" placeholder="Ej.: Griezmann" autocomplete="off" />
          <ul class="ed-suggest" id="ed-suggest" hidden></ul>
        </div>
        <div id="ed-pending-slot"></div>
        <details class="ed-youth">
          <summary>Añadir traspaso de jugador ficticio</summary>
          <p class="muted small">Para un jugador que no está en la base de datos (creado por el juego o inventado): dalo de alta con los datos del traspaso. Se apunta en el diario de fichajes y descuenta el traspaso y el sueldo si lo marcas.</p>
          <div class="ed-youth-grid">
            <label class="field ed-youth-name"><span>Nombre</span><input class="form-control" id="ed-y-name" placeholder="Ej.: Pablo Gómez" /></label>
            ${renderPositionPicker("ed-y-pos")}
            <label class="field"><span>Edad</span><input class="form-control" type="number" id="ed-y-age" min="14" max="50" value="22" /></label>
            <label class="field"><span>Media</span><input class="form-control" type="number" id="ed-y-ovr" min="1" max="99" value="65" /></label>
            <label class="field"><span>Potencial</span><input class="form-control" type="number" id="ed-y-pot" min="1" max="99" value="70" /></label>
            ${renderNationalityPicker("ed-y-nat")}
            <label class="field"><span>Club de origen</span><input class="form-control" id="ed-y-club" placeholder="Opcional" /></label>
            <label class="field"><span>Tipo</span><select class="form-control" id="ed-y-kind">${ADD_KINDS.map((k) => `<option value="${k.value}">${escapeHtml(k.label)}</option>`).join("")}</select></label>
            <label class="field"><span>Traspaso pagado (€)</span><input class="form-control" type="number" id="ed-y-fee" min="0" step="50000" value="0" /></label>
            <label class="field"><span>Sueldo (€/semana)</span><input class="form-control" type="number" id="ed-y-wage" min="0" step="500" value="5000" /></label>
            <label class="field"><span>Años de contrato</span><input class="form-control" type="number" id="ed-y-years" min="1" max="6" value="3" /></label>
            <label class="field"><span>Rol en el equipo</span>${roleSelect(`class="form-control" id="ed-y-role"`, "")}</label>
          </div>
          <label class="check-inline"><input type="checkbox" id="ed-y-budget" checked /> Descontar el traspaso del presupuesto de fichajes y el sueldo del salario disponible</label>
          <div class="form-actions"><button type="button" class="btn btn-primary" id="ed-y-add">Añadir traspaso ficticio</button></div>
        </details>
        ${
          (view.movements?.loanedOut ?? []).length
            ? `<p class="muted small">Cedidos fuera: ${escapeHtml(view.movements.loanedOut.map((p) => p.name).join(", "))}. Vuelven al pasar de temporada.</p>`
            : ""
        }
      </section>
    </div>

    <section class="card">
      <header class="card-head">
        <h2>Plantilla <span class="count-pill">${(view.players ?? []).length}</span></h2>
        ${view.edited ? tag("Plantilla editada", "warn") : tag("Datos originales")}
      </header>
      ${view.rules?.sellMult ? `<p class="muted small">Regla «Vender a tus estrellas» activa: aceptas cualquier oferta de ${escapeHtml(String(view.rules.sellMult).replace(".", ","))}× su valor o más. Debajo del valor de cada jugador tienes ese precio.</p>` : ""}
      <div class="table-wrap ed-table-wrap">
        <table class="data-table ed-table">
          <thead><tr>${SORT_COLUMNS.map((c) => `<th><button type="button" class="sort-btn" data-sort="${c.key}" title="Clic: descendente · otro clic: ascendente · otro clic: orden original">${escapeHtml(c.label)} <span class="sort-dir sort-dir-muted">↕</span></button></th>`).join("")}<th></th></tr></thead>
          <tbody>${renderPlayerRows(view)}</tbody>
        </table>
      </div>
      <div class="ed-savebar">
        <span id="ed-unsaved" role="status"></span>
        <button type="button" class="btn btn-ghost btn-sm" id="ed-discard-all">Descartar</button>
        <button type="button" class="btn btn-primary btn-sm" id="ed-save-all">Guardar todo</button>
      </div>
    </section>
    </div>`;
  root.innerHTML = `
    ${flash ? `<div class="ed-flash">${flash}</div>` : ""}
    ${tabBar()}
    <div class="ed-pane" data-ed-pane="plantilla" ${activeEditorTab === "plantilla" ? "" : "hidden"}><div id="squad-info-slot"></div></div>
    <div class="ed-pane" data-ed-pane="info" ${activeEditorTab === "info" ? "" : "hidden"}>
    ${renderRulesBanner(view)}
    <section class="kpi-row">
      ${kpi("Temporada", escapeHtml(view.season), view.seasonOffset ? `${view.seasonOffset} avanzada(s) en esta partida` : "inicial")}
      ${kpi("Media once ideal", ratingBadge(view.best11, { size: "lg" }), `${(view.players ?? []).length} jugadores`)}
      ${kpi("Presupuesto fichajes", formatMoney(budget.maxTransfer), custom.maxTransfer != null ? "fijado por ti" : "calculado")}
      ${kpi("Salario disponible", formatMoney(budget.maxWage), custom.maxWage != null ? "/semana · fijado por ti" : "/semana · calculado")}
      ${windowKpi(view)}
    </section>
    ${renderWageAndRisk(view)}

      <section class="card">
        <header class="card-head"><h2>Presupuesto y sueldos</h2></header>
        <p class="muted small">Pon lo que te marca el juego. Lo usan el Mercado, las Reglas, la Junta y la IA. Al fichar se resta el traspaso del presupuesto de fichajes y el sueldo del salario disponible; al vender, ceder o dejar salir a alguien, su sueldo se suma al salario disponible.</p>
        <div class="ed-budget">
          <label class="field"><span>Presupuesto de fichajes (€)</span><input class="form-control" type="number" id="ed-transfer" min="0" step="100000" value="${escapeHtml(String(budget.maxTransfer ?? ""))}" /></label>
          <label class="field"><span>Salario disponible (€/semana)</span><input class="form-control" type="number" id="ed-wage" min="0" step="500" value="${escapeHtml(String(budget.maxWage ?? ""))}" /></label>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-primary" id="ed-budget-save">Guardar presupuesto</button>
        </div>
      </section>
    ${renderLogCard(view)}
    </div>

    <div class="ed-pane" data-ed-pane="season" ${activeEditorTab === "season" ? "" : "hidden"}>
    ${renderAdvanceCard(view)}
    ${renderCheckpointHistory(view)}
    </div>`;
  // La página Plantilla vive fuera del HTML que se repinta, para no perder su estado.
  if (!infoHost) {
    infoHost = document.createElement("div");
    infoHost.id = "squad-info-host";
  }
  root.querySelector("#squad-info-slot")?.replaceWith(infoHost);
  const editorSlot = infoHost.querySelector("#squad-editor-slot");
  lastSquadHtml = squadHtml;
  if (editorSlot) editorSlot.innerHTML = squadHtml;
}

function renderLogCard(view) {
  return `
    <section class="card">
      <header class="card-head"><h2>Historial de cambios</h2></header>
      ${
        (view.log ?? []).length
          ? `<ul class="ed-log">${view.log.map((l) => `<li>${escapeHtml(l.text)}</li>`).join("")}</ul>`
          : `<p class="muted small">Aún no has cambiado nada en esta partida.</p>`
      }
      <div class="form-actions">
        <button type="button" class="btn btn-ghost" id="ed-reset" ${view.edited ? "" : "disabled"}>Restaurar plantilla original</button>
      </div>
    </section>`;
}

// Lee el formulario de cierre. null si no hay nada apuntado.
function collectCheckpoint(root) {
  const form = root.querySelector(".ed-checkpoint");
  if (!form) return null;
  const out = {};
  const useTable = form.querySelector("#ed-cp-use-table")?.checked;
  if (useTable) out.standings = [...form.querySelectorAll("#ed-standings [data-club]")].map((li) => li.getAttribute("data-club"));
  const pos = form.querySelector("#ed-cp-position")?.value;
  if (pos) out.position = Number(pos);
  for (const block of form.querySelectorAll("[data-stat]")) {
    const rows = [...block.querySelectorAll(".ed-cp-row")]
      .map((row) => {
        const select = row.querySelector("[data-cp-player]");
        const count = row.querySelector("[data-cp-count]").value;
        if (!select.value || count === "") return null;
        return { id: select.value, name: select.selectedOptions[0]?.textContent ?? "", count: Number(count) };
      })
      .filter(Boolean);
    if (rows.length) out[block.getAttribute("data-stat")] = rows;
  }
  const cups = readCups(form);
  if (cups.length) out.cups = cups;
  return Object.keys(out).length ? out : null;
}

function readCups(form) {
  return [...form.querySelectorAll("[data-cup]")]
    .map((row) => {
      const result = row.querySelector("[data-cup-result]")?.value ?? "";
      if (!result) return null;
      const name = row.querySelector("[data-cup-name]")?.value.trim();
      return { id: row.getAttribute("data-cup"), result, ...(name ? { name } : {}) };
    })
    .filter(Boolean);
}

// Borrador del cierre tal como está en pantalla (aunque no marques «Guardar la clasificación»).
function collectCheckpointDraft(root) {
  const form = root.querySelector(".ed-checkpoint");
  if (!form) return null;
  const draft = {
    useTable: Boolean(form.querySelector("#ed-cp-use-table")?.checked),
    standings: [...form.querySelectorAll("#ed-standings [data-club]")].map((li) => li.getAttribute("data-club")),
    position: Number(form.querySelector("#ed-cp-position")?.value) || null,
    cups: readCups(form),
  };
  for (const block of form.querySelectorAll("[data-stat]")) {
    draft[block.getAttribute("data-stat")] = [...block.querySelectorAll(".ed-cp-row")]
      .map((row) => {
        const select = row.querySelector("[data-cp-player]");
        const count = row.querySelector("[data-cp-count]").value;
        return select.value ? { id: select.value, name: select.selectedOptions[0]?.textContent ?? "", count: count === "" ? null : Number(count) } : null;
      })
      .filter(Boolean);
  }
  return draft;
}

function numberStandings(root) {
  root.querySelectorAll("#ed-standings [data-club]").forEach((li, i) => {
    const pos = li.querySelector(".ed-st-pos");
    if (pos) pos.textContent = `${i + 1}.`;
  });
}


export function bindSquadEditor({ career, scope }) {
  const root = document.getElementById("editor-root");
  if (!assertCareerReady(career, root)) return;
  // Clasificación: arrastrar un club (por su ⠿) para cambiarlo de sitio. Delegado en la raíz, se engancha una vez.
  let dragLi = null;
  root.addEventListener("dragstart", (event) => {
    const grip = event.target.closest?.(".ed-st-grip");
    if (!grip) return;
    dragLi = grip.closest("[data-club]");
    dragLi.classList.add("is-dragging");
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", dragLi.getAttribute("data-club") ?? "");
    event.dataTransfer.setDragImage(dragLi, 12, 12);
  });
  root.addEventListener("dragover", (event) => {
    const over = event.target.closest?.("#ed-standings [data-club]");
    if (!over || !dragLi || over === dragLi) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    const r = over.getBoundingClientRect();
    const after = event.clientY > r.top + r.height / 2;
    const ref = after ? over.nextElementSibling : over;
    if (ref !== dragLi) over.parentNode.insertBefore(dragLi, ref);
  });
  root.addEventListener("dragend", () => {
    if (!dragLi) return;
    dragLi.classList.remove("is-dragging");
    dragLi = null;
    const use = document.getElementById("ed-cp-use-table");
    if (use) use.checked = true;
    numberStandings(root);
    setCheckpointDraft(career, collectCheckpointDraft(root));
  });
  document.getElementById("editor-add-event")?.addEventListener("click", () => openEventDialog(career));
  // Bandeja del despacho: reglas «No puedes vender a X» y dinero extra que dura solo este mercado.
  let storyProtected = new Map();
  loadStoryState(career).then((story) => {
    if (!scope.isActive() || !story) return;
    storyProtected = protectedPlayers(story);
    watchMoodTags(root, story, scope);
    const parts = storyNoticeParts(story, { where: "Editor" });
    if (parts) setViewNotice("story", { tone: "warn", summary: parts.summary, body: parts.body });
  });

  let view = null;
  let busy = false;
  const unsaved = unsavedFor(career);
  // Orden de la tabla: null = orden original; se mantiene al guardar cambios.
  let sortKey = null;
  let sortDir = "desc";
  // Posiciones: se ven como etiquetas (igual que Plantilla y Mercado); clic o Enter para editar el texto.
  const openPosEditor = (view) => {
    const input = view.parentElement.querySelector("input.ed-pos");
    if (!input) return;
    view.hidden = true;
    input.hidden = false;
    input.focus();
    input.select();
  };
  root.addEventListener("click", (event) => {
    const view = event.target.closest?.("[data-pos-view]");
    if (view) openPosEditor(view);
  });
  root.addEventListener("keydown", (event) => {
    const view = event.target.closest?.("[data-pos-view]");
    if (view && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      openPosEditor(view);
    }
    const inp = event.target.closest?.("input.ed-pos");
    if (inp && (event.key === "Enter" || event.key === "Escape")) inp.blur();
  });
  root.addEventListener("focusout", (event) => {
    const inp = event.target.closest?.("input.ed-pos");
    if (!inp) return;
    inp.hidden = true;
    const view = inp.parentElement.querySelector("[data-pos-view]");
    if (view) view.hidden = false;
  });
  // Al teclear un valor o un sueldo, la cantidad legible de debajo se actualiza.
  root.addEventListener("input", (event) => {
    const posInput = event.target.closest?.("input.ed-pos");
    if (posInput) {
      const view = posInput.parentElement.querySelector("[data-pos-view]");
      if (view) view.innerHTML = positionTags(posInput.value);
    }
    const input = event.target.closest?.("input.ed-money[data-field]");
    const hint = input?.parentElement?.querySelector("[data-money-hint]");
    if (!hint) return;
    const text = formatMoney(input.value);
    hint.textContent = text === "—" ? "" : `${text}${input.getAttribute("data-field") === "wage" ? "/sem" : ""}`;
  });

  // Reordena las filas sin repintar (así no se pierden ediciones sin guardar).
  const applySort = () => {
    const tbody = root.querySelector(".ed-table tbody");
    if (!tbody || !view) return;
    const players = view.players ?? [];
    const index = new Map(players.map((p, i) => [String(p.id), i]));
    const byId = new Map(players.map((p) => [String(p.id), p]));
    // Orden original = orden de la vista; luego se aplica la columna elegida.
    const rows = [...tbody.querySelectorAll("[data-player-row]")].sort(
      (a, b) => (index.get(a.getAttribute("data-player-row")) ?? 0) - (index.get(b.getAttribute("data-player-row")) ?? 0),
    );
    const ordered = orderRows(rows, { key: sortKey, dir: sortDir }, SORT_COLUMNS, (row, column) =>
      sortValue(byId.get(row.getAttribute("data-player-row")) ?? {}, column),
    );
    ordered.forEach((row) => tbody.appendChild(row));
    paintSortIndicators(root, ".ed-table [data-sort]", { key: sortKey, dir: sortDir });
  };

  const originalValue = (id, field) => String((view.players ?? []).find((p) => String(p.id) === id)?.[field] ?? "");

  const showUnsaved = () => {
    const count = unsaved.size;
    root.querySelectorAll("[data-player-row]").forEach((row) => {
      const dirty = unsaved.has(row.getAttribute("data-player-row"));
      row.classList.toggle("row-dirty", dirty);
      row.querySelector("[data-save]").disabled = !dirty;
    });
    const label = document.getElementById("ed-unsaved");
    if (label) label.textContent = count ? `${playersText(count)} con cambios sin guardar` : "Todo guardado";
    label?.parentElement.classList.toggle("has-changes", count > 0);
    for (const id of ["ed-save-all", "ed-discard-all"]) {
      const btn = document.getElementById(id);
      if (btn) btn.disabled = !count;
    }
  };

  const noteChange = (id, field, value) => {
    const fields = { ...unsaved.get(id) };
    const from = originalValue(id, field);
    if (value === from) delete fields[field];
    else fields[field] = { from, to: value };
    if (Object.keys(fields).length) unsaved.set(id, fields);
    else unsaved.delete(id);
    showUnsaved();
  };

  // Tras guardar, deja de estar pendiente lo enviado (no lo que se haya tecleado mientras tanto).
  const settleUnsaved = (action, extra) => {
    if (action === "reset") unsaved.clear();
    const sent = action === "update" ? { [extra.playerId]: extra.changes } : action === "update_many" ? extra.updates : {};
    for (const [id, changes] of Object.entries(sent)) {
      const fields = Object.fromEntries(Object.entries(unsaved.get(id) ?? {}).filter(([key, edit]) => changes[key] !== edit.to));
      // Lo tecleado durante el guardado parte ya del valor recién guardado.
      for (const [key, edit] of Object.entries(fields)) if (key in changes) fields[key] = { ...edit, from: changes[key] };
      if (Object.keys(fields).length) unsaved.set(id, fields);
      else unsaved.delete(id);
    }
  };

  // Vuelve a poner en la tabla recién pintada lo que estaba sin guardar. Si el dato de debajo ha cambiado
  // por otra vía (o el jugador ya no está), esa edición se descarta: ya no parte de lo que se veía.
  const restoreUnsaved = () => {
    const rows = new Map([...root.querySelectorAll("[data-player-row]")].map((row) => [row.getAttribute("data-player-row"), row]));
    for (const [id, fields] of [...unsaved]) {
      unsaved.delete(id);
      for (const [field, { from, to }] of Object.entries(fields)) {
        const input = rows.get(id)?.querySelector(`[data-field="${field}"]`);
        if (!input || originalValue(id, field) !== from) continue;
        input.value = to;
        input.dispatchEvent(new Event("input", { bubbles: true })); // color de la media, importes y masa salarial
      }
    }
    showUnsaved();
  };

  /** Con cambios a medias no se cambia de ventana ni de temporada: cambiarían los valores de debajo. */
  const blockedByUnsaved = () => {
    if (!unsaved.size) return false;
    toast(`Tienes ${playersText(unsaved.size)} con cambios sin guardar. Guárdalos o descártalos antes en la pestaña «Plantilla».`, "warn");
    return true;
  };

  const run = async (action, extra, flashFn) => {
    if (busy) return;
    busy = true;
    root.classList.add("is-busy");
    try {
      const result = await postSquadEditor(career, action, extra);
      settleUnsaved(action, extra);
      if (!scope.isActive()) return;
      view = result.view;
      view.cpPreset = checkpointPreset(view, career);
      paint(root, view);
      const message = flashFn ? flashFn(result) : "";
      if (message) toast(message, "ok");
      if (result.warning) toast(escapeHtml(result.warning), "info");
      if (result.stepCopy) toast("Antes se ha guardado una copia. Si quieres volver atrás, está en «Cargar partida».", "info");
      bind();
      applySort();
      if (action === "advance") {
        const box = document.getElementById("ed-advance-result");
        if (box) box.innerHTML = renderAdvanceSummary(result.summary);
        // Pop-up de cierre de temporada (una vez por cierre; al cerrarlo queda como visto).
        // Encadena, la primera vez, la celebración y el último pop-up de presupuesto; si lo
        // guarda ahí, se repinta el Editor con la vista ya actualizada.
        checkSeasonReview(career, {
          onBudgetSaved: (budgetResult) => {
            if (!scope.isActive()) return;
            view = budgetResult.view;
            view.cpPreset = checkpointPreset(view, career);
            paint(root, view);
            bind();
            applySort();
          },
        });
      }
      if (action === "winter") {
        const box = document.getElementById("ed-winter-result");
        if (box) box.innerHTML = renderWinterSummary(result.summary);
      }
    } catch (error) {
      if (!scope.isActive()) return;
      toast(escapeHtml(error.message || "No se pudo guardar."), "bad");
    } finally {
      busy = false;
      root.classList.remove("is-busy");
    }
  };

  // Clic en el título: descendente → ascendente → orden original.
  // Un solo listener en la raíz: bind() se llama varias veces y no debe duplicarlo.
  root.addEventListener("click", (event) => {
    const btn = event.target.closest(".ed-table [data-sort]");
    if (!btn) return;
    const key = btn.getAttribute("data-sort");
    const next = nextSort({ key: sortKey, dir: sortDir }, key);
    sortKey = next.key;
    sortDir = next.dir;
    applySort();
  });

  const saveDraft = () => setCheckpointDraft(career, collectCheckpointDraft(root));

  // Buscador de nacionalidad y desplegable de posiciones del alta de canterano (se montan en cada bind).
  let youthNat = null;
  let youthPos = null;

  const bind = () => {
    // Si se vuelve al Editor desde otra sección, la página incrustada quedó ligada a un ámbito ya cerrado: se monta de nuevo.
    if (infoHost?.dataset.mounted && infoHostScopeId !== null && infoHostScopeId !== scope.id) delete infoHost.dataset.mounted;
    if (infoHost && !infoHost.dataset.mounted) {
      infoHost.dataset.mounted = "1";
      infoHostScopeId = scope?.id ?? null;
      infoHost.innerHTML = renderSquadInfoBody("squad-info-nav", { editorSlot: true });
      const slot = infoHost.querySelector("#squad-editor-slot");
      if (slot) slot.innerHTML = lastSquadHtml;
      bindSquadInfo({ career, scope }, "squad-info-nav");
    }
    youthNat?.destroy();
    youthNat = mountNationalityPicker("ed-y-nat", career, { selected: view ? topNationality(view) : "" });
    youthPos = bindPositionPicker(root, "ed-y-pos");
    root.querySelectorAll("[data-ed-tab]").forEach((btn) =>
      btn.addEventListener("click", () => showEditorTab(root, btn.getAttribute("data-ed-tab"))),
    );
    const cpForm = root.querySelector(".ed-checkpoint");
    cpForm?.addEventListener("input", saveDraft);
    cpForm?.addEventListener("change", saveDraft);
    document.getElementById("ed-cp-clear")?.addEventListener("click", () => {
      setCheckpointDraft(career, null);
      cpForm?.querySelectorAll("[data-cp-player]").forEach((s) => { s.value = ""; });
      cpForm?.querySelectorAll("[data-cp-count]").forEach((i) => { i.value = ""; });
      const pos = cpForm?.querySelector("#ed-cp-position");
      if (pos) pos.value = "";
      const use = cpForm?.querySelector("#ed-cp-use-table");
      if (use) use.checked = false;
      cpForm?.querySelector(".ed-cp-preset")?.remove();
    });
    // Edición en línea: se activa "Guardar" al tocar un campo de la fila.
    root.querySelectorAll("[data-player-row]").forEach((row) => {
      const id = row.getAttribute("data-player-row");
      const saveBtn = row.querySelector("[data-save]");
      row.querySelectorAll("[data-field]").forEach((input) => {
        input.addEventListener("input", () => {
          noteChange(id, input.getAttribute("data-field"), input.value);
          if (input.getAttribute("data-field") === "wage") {
            const box = document.getElementById("ed-wagebill");
            if (box) box.innerHTML = wageBillHtml(view, liveWageTotal(root, view));
          }
          if (input.classList.contains("ed-ovr")) {
            input.classList.remove("rt-elite", "rt-gold", "rt-silver", "rt-bronze", "rt-low", "rt-none");
            input.classList.add(ratingClass(input.value));
          }
        });
        input.addEventListener("keydown", (event) => {
          if (event.key === "Enter") saveBtn.click();
        });
      });
      saveBtn.addEventListener("click", () => {
        const changes = changesOf(unsaved.get(id) ?? {});
        const name = row.querySelector(".ed-name strong")?.textContent ?? "";
        run("update", { playerId: id, changes }, () => `${escapeHtml(name)} actualizado.`);
      });
      const removeBtn = row.querySelector("[data-remove]");
      removeBtn.addEventListener("click", () => {
        const player = (view.players ?? []).find((p) => String(p.id) === id) ?? {};
        // El formulario va en su propia fila debajo del jugador: así no se amontona en la columna de acciones.
        if (row.nextElementSibling?.classList.contains("ed-remove-row")) {
          row.nextElementSibling.remove();
          return;
        }
        const starter = isStarter(view, player);
        const cell = document.createElement("tr");
        cell.className = "ed-remove-row";
        cell.innerHTML = `<td colspan="${row.cells.length}">${renderRemoveForm(player, starter)}</td>`;
        row.after(cell);
        const slotBox = cell.querySelector("[data-remove-slot]");
        const kindSel = cell.querySelector("[data-remove-kind]");
        const feeInput = cell.querySelector("[data-remove-fee]");
        kindSel.addEventListener("change", () => {
          feeInput.disabled = kindSel.value !== "sale";
          slotBox.checked = starter && kindSel.value === "sale";
          if (feeInput.disabled) feeInput.value = 0;
          else feeInput.value = player.value ?? 0;
        });
        cell.querySelector("[data-remove-cancel]").addEventListener("click", () => cell.remove());
        cell.querySelector("[data-remove-ok]").addEventListener("click", () => {
          const rule = storyProtected.get(String(id));
          if (rule && !window.confirm(`${rule}.\n\nSi sale ahora rompes la regla de la Bandeja del despacho (Afición −10, Vestuario −6, Junta −3). ¿Seguir?`)) return;
          const kind = kindSel.value;
          const fee = kind === "sale" ? Number(feeInput.value) || 0 : 0;
          const label = player.onLoan ? "termina la cesión y vuelve a su club" : { sale: "vendido", loan_out: "cedido", exit: "sale libre", release: "rescinde" }[kind];
          const extraSlot = Boolean(slotBox?.checked);
          const adjustBudget = cell.querySelector("[data-remove-budget]")?.checked ?? true;
          run("remove", { playerId: id, kind, fee, extraSlot, adjustBudget }, () => `${escapeHtml(player.name ?? "")}: ${label}${fee ? ` por ${formatMoney(fee)}${adjustBudget ? " (sumado al presupuesto)" : ""}` : ""}${extraSlot ? ". Tienes un fichaje más para reemplazarlo" : ""}.`);
        });
      });
    });

    document.getElementById("ed-save-all")?.addEventListener("click", () => {
      const updates = Object.fromEntries([...unsaved].map(([id, fields]) => [id, changesOf(fields)]));
      run("update_many", { updates }, () => `Guardados los cambios de ${playersText(Object.keys(updates).length)}.`);
    });
    const discardBtn = document.getElementById("ed-discard-all");
    discardBtn?.addEventListener("click", () => {
      if (discardBtn.dataset.confirm !== "1") {
        discardBtn.dataset.confirm = "1";
        discardBtn.textContent = "Pulsa otra vez para descartar";
        window.setTimeout(() => {
          discardBtn.dataset.confirm = "";
          discardBtn.textContent = "Descartar";
        }, 4000);
        return;
      }
      unsaved.clear();
      paint(root, view);
      bind();
      applySort();
      toast("Cambios descartados.", "info");
    });

    root.querySelectorAll("[data-slots]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const manual = Number(view.movements?.extraSlotsManual ?? 0);
        const next = Math.max(0, manual + Number(btn.getAttribute("data-slots")));
        run("slots", { extraSlots: next }, () => `Fichajes extra a mano esta temporada: ${next}.`);
      }),
    );

    document.getElementById("ed-budget-save")?.addEventListener("click", () => {
      run(
        "budget",
        {
          maxTransfer: Number(document.getElementById("ed-transfer").value || 0),
          maxWage: Number(document.getElementById("ed-wage").value || 0),
        },
        () => "Presupuesto guardado.",
      );
    });

    document.getElementById("ed-y-add")?.addEventListener("click", () => {
      const val = (id) => document.getElementById(id)?.value ?? "";
      const problem = val("ed-y-name").trim() ? youthPickerError(youthNat, youthPos) : "";
      if (problem) {
        toast(escapeHtml(problem), "bad");
        return;
      }
      const kindValue = val("ed-y-kind") || "signing";
      const twoYears = kindValue === "loan_in_2";
      const player = {
        name: val("ed-y-name").trim(),
        positions: youthPos.get(),
        age: Number(val("ed-y-age")) || 22,
        overall: Number(val("ed-y-ovr")) || 60,
        potential: Number(val("ed-y-pot")) || 0,
        nationality: youthNat.get(),
        club: val("ed-y-club").trim(),
        wage: Number(val("ed-y-wage")) || 0,
      };
      const fee = Math.max(0, Number(val("ed-y-fee")) || 0);
      const adjust = document.getElementById("ed-y-budget")?.checked ?? true;
      run(
        "fictional",
        {
          youth: player,
          kind: twoYears ? "loan_in" : kindValue,
          loanSeasons: twoYears ? 2 : kindValue === "loan_in" ? 1 : null,
          fee,
          contractYears: Number(val("ed-y-years")) || null,
          squadRole: val("ed-y-role") || null,
          adjustBudget: adjust,
        },
        () => `${escapeHtml(player.name)} llega a tu plantilla${fee ? ` por ${formatMoney(fee)}${adjust ? " (descontado del presupuesto)" : ""}` : ""}.`,
      );
    });

    document.getElementById("ed-season-review")?.addEventListener("click", async () => {
      try {
        if (!(await openLatestSeasonReview(career))) toast("Todavía no hay resúmenes: se crean al pasar de temporada.", "info");
      } catch (error) {
        toast(escapeHtml(error.message || "No se pudo cargar el resumen."), "bad");
      }
    });

    const advanceBtn = document.getElementById("ed-advance");
    advanceBtn?.addEventListener("click", async () => {
      if (blockedByUnsaved()) return;
      if (advanceBtn.dataset.confirm !== "1") {
        advanceBtn.dataset.confirm = "1";
        advanceBtn.textContent = "Confirmar: pasar de temporada";
        window.setTimeout(() => {
          advanceBtn.dataset.confirm = "";
          advanceBtn.textContent = "Pasar a la temporada siguiente";
        }, 4000);
        return;
      }
      const renewIds = [...root.querySelectorAll("[data-renew]:checked")].map((input) => input.getAttribute("data-renew"));
      const board = root.querySelector("[name=ed-board]:checked")?.value;
      const checkpoint = collectCheckpoint(root);
      advanceBtn.dataset.confirm = "";
      advanceBtn.textContent = "Pasar a la temporada siguiente";
      // Antes de pasar: pop-ups seguidos con lo que la app no puede comprobar.
      const closed = await runSeasonClose(career);
      if (!closed || !scope.isActive()) {
        if (!closed) toast("No has pasado de temporada. Lo que ya contestaste queda guardado.", "info");
        return;
      }
      run(
        "advance",
        { renewIds, boardMet: board ? board === "yes" : null, checkpoint },
        (result) => `Nueva temporada: ${escapeHtml(result.summary?.season ?? "")}.${result.checkpoint ? " Cierre de temporada guardado." : ""} Se abre el mercado de verano.${result.clubFeats?.length ? ` Retos del club logrados: ${result.clubFeats.map((f) => escapeHtml(f.goal)).join("; ")}.` : ""}`,
      );
    });

    // Clasificación: subir / bajar clubes sin repintar.
    numberStandings(root);
    root.querySelectorAll("#ed-standings [data-move]").forEach((btn) =>
      btn.addEventListener("click", () => {
        const li = btn.closest("li");
        const dir = Number(btn.getAttribute("data-move"));
        if (dir < 0 && li.previousElementSibling) li.parentNode.insertBefore(li, li.previousElementSibling);
        if (dir > 0 && li.nextElementSibling) li.parentNode.insertBefore(li.nextElementSibling, li);
        const use = document.getElementById("ed-cp-use-table");
        if (use) use.checked = true;
        numberStandings(root);
        saveDraft();
      }),
    );

    document.getElementById("ed-cp-save")?.addEventListener("click", () => {
      const checkpoint = collectCheckpoint(root);
      if (!checkpoint) {
        toast("No hay nada que guardar: ordena la clasificación (y marca «Guardar la clasificación») o apunta algún jugador.", "bad");
        return;
      }
      run("checkpoint", { checkpoint }, () => "Cierre guardado.");
    });

    root.querySelectorAll("[data-cp-delete]").forEach((btn) =>
      btn.addEventListener("click", () => {
        if (btn.dataset.confirm !== "1") {
          btn.dataset.confirm = "1";
          btn.textContent = "¿Seguro?";
          return;
        }
        run("checkpoint_delete", { checkpointId: btn.getAttribute("data-cp-delete") }, () => "Cierre borrado.");
      }),
    );

    document.getElementById("ed-auto-progression")?.addEventListener("change", (event) => {
      const on = event.target.checked;
      run("progression", { autoProgression: on }, () =>
        on ? "Las medias se actualizan al llegar a cada mercado." : "Las medias no se moverán solas al llegar a cada mercado.",
      );
    });
    document.getElementById("ed-review")?.addEventListener("click", () => {
      const done = view.marketReview?.done;
      run("review", { repeat: Boolean(done) }, (result) => {
        const changed = result.review?.shortlistChanges?.length ?? 0;
        return `${escapeHtml(view.marketReview?.label ?? "Revisión")} hecha.${changed ? ` ${changed} jugador${changed === 1 ? "" : "es"} de tu preselección ha${changed === 1 ? "" : "n"} cambiado (mira «Antes / Ahora»).` : ""}`;
      });
    });

    document.getElementById("ed-market-evo")?.addEventListener("change", (event) => {
      const on = event.target.checked;
      run("market", { marketEvolution: on }, () =>
        on ? "El mercado evoluciona con tu partida." : "El mercado vuelve a los datos de la base (sin evolución).",
      );
    });

    const winterValue = root.querySelector(".ed-winter-value");
    const winterAuto = document.getElementById("ed-winter-auto");
    const previewBox = document.getElementById("ed-winter-preview");
    const manualModes = document.getElementById("ed-winter-manual-modes");
    const syncWinterInputs = () => {
      const auto = Boolean(winterAuto?.checked);
      // style.display: las clases .ed-board y .field fijan su display y anulan el atributo hidden.
      if (manualModes) manualModes.style.display = auto ? "none" : "";
      if (winterValue) {
        const show = !auto && root.querySelector("[name=ed-winter-mode]:checked")?.value === "manual";
        winterValue.hidden = !show;
        winterValue.style.display = show ? "" : "none";
      }
    };
    root.querySelectorAll("[name=ed-winter-mode]").forEach((radio) => radio.addEventListener("change", syncWinterInputs));
    syncWinterInputs();
    // Al activar: se calcula la progresión (sin guardar) y se muestra editable.
    // Al desactivar: se descarta la vista previa y la plantilla sigue con sus valores de antes.
    // La página no debe moverse al pulsar el interruptor: se guarda el scroll y se restaura
    // tras pintar la vista previa (la causa era el checkbox oculto con position:absolute, que
    // el navegador llevaba a la vista al enfocarlo; ver .ed-switch en styles.css).
    const main = document.getElementById("app-main");
    const keepScroll = (fn) => {
      const top = main?.scrollTop ?? window.scrollY;
      fn();
      if (main) main.scrollTop = top;
      else window.scrollTo(0, top);
    };
    winterAuto?.addEventListener("change", async () => {
      keepScroll(syncWinterInputs);
      if (!previewBox) return;
      if (!winterAuto.checked) {
        previewBox.innerHTML = "";
        return;
      }
      keepScroll(() => { previewBox.innerHTML = `<div class="skeleton skeleton-block"></div>`; });
      try {
        const result = await postSquadEditor(career, "winter_preview", {});
        if (!scope.isActive() || !winterAuto.checked) return;
        keepScroll(() => { previewBox.innerHTML = renderWinterPreview(result.preview); });
        // La diferencia (+2, -1...) se actualiza al corregir la media.
        const nowById = new Map((result.preview ?? []).map((r) => [String(r.id), Number(r.overall)]));
        previewBox.querySelectorAll("[data-wp]").forEach((row) => {
          const input = row.querySelector("[data-wp-ovr]");
          const label = row.querySelector(".ed-wp-diff");
          input?.addEventListener("input", () => {
            const diff = (Number(input.value) || 0) - (nowById.get(row.getAttribute("data-wp")) ?? 0);
            label.textContent = diff > 0 ? `+${diff}` : diff < 0 ? String(diff) : "=";
            label.className = `ed-wp-diff ${diff > 0 ? "is-up" : diff < 0 ? "is-down" : ""}`;
          });
        });
      } catch (error) {
        previewBox.innerHTML = `<p class="muted small">${escapeHtml(error.message)}</p>`;
        winterAuto.checked = false;
        syncWinterInputs();
      }
    });
    const winterBtn = document.getElementById("ed-winter");
    winterBtn?.addEventListener("click", () => {
      if (blockedByUnsaved()) return;
      if (winterBtn.dataset.confirm !== "1") {
        winterBtn.dataset.confirm = "1";
        winterBtn.textContent = "Confirmar: cerrar el verano y abrir el invierno";
        window.setTimeout(() => {
          winterBtn.dataset.confirm = "";
          winterBtn.textContent = "Abrir mercado de invierno";
        }, 4000);
        return;
      }
      const auto = Boolean(winterAuto?.checked);
      const valueMode = auto ? "auto" : root.querySelector("[name=ed-winter-mode]:checked")?.value ?? "none";
      const squadValue = valueMode === "manual" ? Number(document.getElementById("ed-winter-value")?.value || 0) : null;
      // Solo se mandan las filas que has cambiado respecto a la propuesta automática.
      let playerValues = null;
      if (auto) {
        playerValues = {};
        root.querySelectorAll("[data-wp]").forEach((row) => {
          const ovr = row.querySelector("[data-wp-ovr]");
          const val = row.querySelector("[data-wp-value]");
          const fields = {};
          if (ovr && ovr.value !== ovr.dataset.auto && ovr.value !== "") fields.overall = Number(ovr.value);
          if (val && val.value !== val.dataset.auto && val.value !== "") fields.value = Number(val.value);
          if (Object.keys(fields).length) playerValues[row.getAttribute("data-wp")] = fields;
        });
      }
      const checkpoint = collectCheckpoint(root);
      run(
        "winter",
        { valueMode, squadValue, checkpoint, playerValues },
        (result) => `Mercado de invierno abierto.${result.checkpoint ? " Cierre de mitad de temporada guardado." : ""}`,
      );
    });

    const resetBtn = document.getElementById("ed-reset");
    resetBtn?.addEventListener("click", () => {
      if (resetBtn.dataset.confirm !== "1") {
        resetBtn.dataset.confirm = "1";
        resetBtn.textContent = "Pulsa otra vez para restaurar";
        return;
      }
      run("reset", {}, () => "Plantilla restaurada a los datos originales.");
    });

    // Autocompletar para añadir jugadores.
    const search = document.getElementById("ed-search");
    const list = document.getElementById("ed-suggest");
    let timer = null;
    let seq = 0;
    const close = () => {
      list.hidden = true;
      list.innerHTML = "";
    };
    search?.addEventListener("input", () => {
      window.clearTimeout(timer);
      const query = search.value.trim();
      if (query.length < 2) return close();
      timer = window.setTimeout(async () => {
        const mine = ++seq;
        list.hidden = false;
        list.innerHTML = `<li class="muted">Buscando…</li>`;
        try {
          const players = await fetchPlayerSearch(career.edition, query, 12);
          if (mine !== seq || !scope.isActive()) return;
          if (!players.length) {
            list.innerHTML = `<li class="muted">Sin resultados</li>`;
            return;
          }
          list.innerHTML = players
            .map(
              (p) => `<li><button type="button" data-add="${escapeHtml(p.id)}" ${p.inMySquad ? "disabled" : ""}>
                ${ratingBadge(p.overall)}
                <span class="ed-suggest-main"><strong>${escapeHtml(p.name)}</strong><small>${positionTags(p.positions)} · ${escapeHtml(String(p.age))} años · ${escapeHtml(p.nationality)}</small></span>
                <span class="ed-suggest-club">${p.inMySquad ? "Ya en tu plantilla" : escapeHtml(p.club || "")}<small>${formatMoney(p.value)} · ${formatMoney(p.wage)}/sem</small></span>
              </button></li>`,
            )
            .join("");
          list.querySelectorAll("[data-add]").forEach((btn) =>
            btn.addEventListener("click", () => {
              const player = players.find((p) => String(p.id) === btn.getAttribute("data-add"));
              close();
              search.value = "";
              showPending(player);
            }),
          );
        } catch (error) {
          if (mine === seq) list.innerHTML = `<li class="muted">${escapeHtml(error.message)}</li>`;
        }
      }, 250);
    });
    const showPending = (player) => {
      const slot = document.getElementById("ed-pending-slot");
      if (!slot || !player) return;
      slot.innerHTML = renderPending(player);
      const kind = document.getElementById("ed-add-kind");
      const fee = document.getElementById("ed-add-fee");
      if (player.isFreeAgent) {
        kind.value = "free_in";
        fee.value = 0;
      }
      kind.addEventListener("change", () => {
        fee.value = kind.value === "signing" ? player.value ?? 0 : 0;
      });
      document.getElementById("ed-add-cancel").addEventListener("click", () => (slot.innerHTML = ""));
      document.getElementById("ed-add-confirm").addEventListener("click", () => {
        const amount = Number(fee.value) || 0;
        const adjust = document.getElementById("ed-add-budget").checked;
        const wageInput = document.getElementById("ed-add-wage");
        const wage = wageInput && wageInput.value !== "" ? Math.max(0, Number(wageInput.value) || 0) : null;
        const twoYears = kind.value === "loan_in_2";
        run(
          "add",
          {
            playerId: player.id,
            kind: twoYears ? "loan_in" : kind.value,
            loanSeasons: twoYears ? 2 : kind.value === "loan_in" ? 1 : null,
            fee: amount,
            wage,
            squadRole: document.getElementById("ed-add-role")?.value || null,
            contractYears: Number(document.getElementById("ed-add-years")?.value) || null,
            adjustBudget: adjust,
          },
          () => `${escapeHtml(player.name)} añadido a tu plantilla${amount ? ` por ${formatMoney(amount)}${adjust ? " (descontado del presupuesto)" : ""}` : ""}.`,
        );
      });
    };

    search?.addEventListener("keydown", (event) => {
      if (event.key === "Escape") close();
    });
    restoreUnsaved();
  };

  fetchSquadEditor(career.edition, career.team, career.profileId)
    .then((payload) => {
      if (!scope.isActive()) return;
      view = payload;
      view.cpPreset = checkpointPreset(view, career);
      paint(root, view);
      bind();
      applySort();
    })
    .catch((error) => {
      if (!scope.isActive()) return;
      root.innerHTML = errorState(error.message);
    });
}
