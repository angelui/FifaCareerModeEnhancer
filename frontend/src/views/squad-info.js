import { clearApiMemo, fetchClubRealism, fetchPlayersByClub, fetchPlayerSearch, postSquadEditor } from "../api.js";
import { roleTag } from "./home.js";
import { mountCombobox, renderCombobox } from "../ui/combobox.js";
import { escapeHtml, nationalitiesToShow, ratingBadge, positionTags } from "../ui.js";
import { assertCareerReady, runSectionLoader } from "../ui/section-loader.js";
import { bindSectionNav, renderSectionNav } from "../ui/section-nav.js";
import { formatMoney, renderSectionShell } from "./section-shell.js";
import { createId, loadCareerData, updateCareerData } from "../career-data.js";
import { playerLink } from "../ui/player-detail.js";
import { loadStoryState, watchMoodTags } from "../ui/story-notices.js";
import { errorState, tag } from "../ui/components.js";
import { positionRank } from "../ui/table-sort.js";
import { getPitch, setPitch } from "../career-prefs.js";
import { DEFAULT_FORMATION, FORMATION_NAMES, autoAssign, layoutFormation, movePlayer, reconcile, renderPitch } from "./squad-pitch.js";

const SORT_COLUMNS = [
  { key: "name", label: "Jugador", type: "text" },
  { key: "positions", label: "Posición", type: "position" },
  { key: "overall", label: "MED", type: "number" },
  { key: "potential", label: "POT", type: "number" },
  { key: "value", label: "Valor", type: "number" },
  { key: "wage", label: "Sueldo", type: "number" },
  { key: "contract", label: "Contrato", type: "number" },
  { key: "nationality", label: "País", type: "text" },
];

function toNumber(value) {
  if (value === "" || value === null || value === undefined) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

const POSITION_ORDER = [
  "GK",
  "LWB", "LB", "LCB", "CB", "RCB", "RB", "RWB",
  "CDM", "LDM", "RDM", "LM", "LCM", "CM", "RCM", "RM", "CAM", "LAM", "RAM",
  "LW", "LF", "CF", "RF", "RW", "ST", "LS", "RS"
];

function getPositionWeight(player) {
  const posString = player.positions ?? "";
  const primary = posString.split(",")[0].trim().toUpperCase();
  const index = POSITION_ORDER.indexOf(primary);
  return index !== -1 ? index : 999;
}

function sortPlayers(players, sortKey, sortDir) {
  const column = SORT_COLUMNS.find((entry) => entry.key === sortKey) ?? SORT_COLUMNS[2];
  const multiplier = sortDir === "asc" ? 1 : -1;

  return [...players].sort((left, right) => {
    if (sortKey === "overall") {
      const leftWeight = getPositionWeight(left);
      const rightWeight = getPositionWeight(right);
      if (leftWeight !== rightWeight) {
        return (leftWeight - rightWeight) * -multiplier;
      }
      const leftOvr = toNumber(left.overall) ?? -1;
      const rightOvr = toNumber(right.overall) ?? -1;
      if (leftOvr !== rightOvr) return rightOvr - leftOvr;
      return String(left.name ?? "").localeCompare(String(right.name ?? ""), undefined, { sensitivity: "base" });
    }

    if (column.type === "position") {
      // Primer clic (descendente): de portero a delantero; segundo: de delantero a portero.
      const diff = (positionRank(right.positions) - positionRank(left.positions)) * multiplier;
      if (diff !== 0) return diff;
      return (toNumber(right.overall) ?? -1) - (toNumber(left.overall) ?? -1);
    }

    if (column.type === "number") {
      const leftValue = toNumber(left[sortKey]) ?? -1;
      const rightValue = toNumber(right[sortKey]) ?? -1;
      if (leftValue !== rightValue) return (leftValue - rightValue) * multiplier;
      return String(left.name ?? "").localeCompare(String(right.name ?? ""), undefined, { sensitivity: "base" });
    }

    const leftText = String(left[sortKey] ?? "").trim().toLowerCase();
    const rightText = String(right[sortKey] ?? "").trim().toLowerCase();
    const textCompare = leftText.localeCompare(rightText, undefined, { sensitivity: "base" });
    if (textCompare !== 0) return textCompare * multiplier;
    return (toNumber(right.overall) ?? -1) - (toNumber(left.overall) ?? -1);
  });
}

function computeSquadSummary(players, ownCountry = "") {
  if (!players.length) {
    return {
      count: 0,
      avgOverall: null,
      avgPotential: null,
      avgAge: null,
      totalValue: null,
      totalWage: null,
      best11Overall: null,
      youngUnder23Count: 0,
      seniorOver32Count: 0,
      nationalityCount: 0,
      topNationalities: [],
      ownCountry: "",
      ownCountryCount: 0,
      otherNationalities: [],
      topPlayers: [],
    };
  }

  const overalls = players.map((player) => toNumber(player.overall)).filter((value) => value !== null);
  const potentials = players.map((player) => toNumber(player.potential)).filter((value) => value !== null);
  const ages = players.map((player) => toNumber(player.age)).filter((value) => value !== null);
  const values = players.map((player) => toNumber(player.value)).filter((value) => value !== null);
  const wages = players.map((player) => toNumber(player.wage)).filter((value) => value !== null);

  const avg = (items) => (items.length ? Math.round(items.reduce((sum, value) => sum + value, 0) / items.length) : null);
  const sum = (items) => (items.length ? items.reduce((total, value) => total + value, 0) : null);

  const sortedByOverall = [...players].sort(
    (left, right) => (toNumber(right.overall) ?? -1) - (toNumber(left.overall) ?? -1),
  );
  const best11 = sortedByOverall
    .slice(0, 11)
    .map((player) => toNumber(player.overall))
    .filter((value) => value !== null);

  const nationalityCounts = new Map();
  for (const player of players) {
    const nationality = String(player.nationality ?? "").trim();
    if (!nationality) continue;
    nationalityCounts.set(nationality, (nationalityCounts.get(nationality) ?? 0) + 1);
  }

  const topNationalities = nationalitiesToShow([...nationalityCounts.entries()])
    .map(([nationality, count]) => `${nationality} (${count})`);

  const sameNation = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();
  const own = String(ownCountry ?? "").trim();
  const ownCountryCount = own
    ? [...nationalityCounts.entries()].filter(([name]) => sameNation(name, own)).reduce((t, [, c]) => t + c, 0)
    : 0;
  // Las 2 nacionalidades más abundantes distintas del propio país (empate: orden alfabético).
  const otherNationalities = [...nationalityCounts.entries()]
    .filter(([name]) => !own || !sameNation(name, own))
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], undefined, { sensitivity: "base" }))
    .slice(0, 2);

  return {
    ownCountry: own,
    ownCountryCount,
    otherNationalities,
    count: players.length,
    avgOverall: avg(overalls),
    avgPotential: avg(potentials),
    avgAge: avg(ages),
    totalValue: sum(values),
    totalWage: sum(wages),
    best11Overall: best11.length ? Math.round(best11.reduce((total, value) => total + value, 0) / best11.length) : null,
    youngUnder23Count: ages.filter((age) => age < 23).length,
    seniorOver32Count: ages.filter((age) => age > 32).length,
    nationalityCount: nationalityCounts.size,
    topNationalities,
    topPlayers: sortedByOverall.slice(0, 3),
  };
}

function renderSummaryPanel(summary, career) {
  const topPlayers = summary.topPlayers.length
    ? summary.topPlayers
        .map((player) => `${escapeHtml(player.name)} (${player.overall})`)
        .join(" · ")
    : "—";

  const nations = summary.topNationalities.length ? summary.topNationalities.map((entry) => escapeHtml(entry)).join(" · ") : "—";

  return `
    <section class="panel section-panel squad-summary-panel">
      <div class="panel-header-inline">
        <h3>Resumen de plantilla</h3>
        <p class="form-hint">${escapeHtml(career.team)} · FIFA ${escapeHtml(String(career.edition))}</p>
      </div>
      <div class="stat-grid">
        <div><span class="stat-label">Jugadores</span><span class="stat-value">${summary.count}</span></div>
        <div><span class="stat-label">Media</span><span class="stat-value">${summary.avgOverall ?? "—"}</span></div>
        <div><span class="stat-label">Potencial medio</span><span class="stat-value">${summary.avgPotential ?? "—"}</span></div>
        <div><span class="stat-label">Once ideal</span><span class="stat-value">${summary.best11Overall ?? "—"}</span></div>
        <div><span class="stat-label">Edad media</span><span class="stat-value">${summary.avgAge ?? "—"}</span></div>
        <div><span class="stat-label">Sub-23</span><span class="stat-value">${summary.youngUnder23Count}</span></div>
        <div><span class="stat-label">Mayores de 32</span><span class="stat-value">${summary.seniorOver32Count}</span></div>
        <div><span class="stat-label">${summary.ownCountry ? `Del país (${escapeHtml(summary.ownCountry)})` : "Del país"}</span><span class="stat-value">${summary.ownCountry ? `${summary.ownCountryCount} de ${summary.count}` : "—"}</span></div>
        <div><span class="stat-label">Países</span><span class="stat-value">${summary.nationalityCount}</span></div>
        <div><span class="stat-label">Valor plantilla</span><span class="stat-value">${summary.totalValue != null ? formatMoney(summary.totalValue) : "—"}</span></div>
      </div>
      <div class="squad-summary-meta">
        <p class="form-hint"><strong>Mejores:</strong> ${topPlayers}</p>
        <p class="form-hint"><strong>Del propio país${summary.ownCountry ? ` (${escapeHtml(summary.ownCountry)})` : ""}:</strong> ${summary.ownCountry ? `${summary.ownCountryCount} de ${summary.count} jugadores` : "—"}</p>
        <p class="form-hint"><strong>Países principales:</strong> ${nations}</p>
        <p class="form-hint"><strong>Masa salarial semanal:</strong> ${summary.totalWage != null ? formatMoney(summary.totalWage) : "—"}</p>
      </div>
    </section>
  `;
}

function renderSortIndicator(sortKey, sortDir, columnKey) {
  if (sortKey !== columnKey) return `<span class="sort-dir sort-dir-muted">↕</span>`;
  return `<span class="sort-dir">${sortDir === "asc" ? "↑" : "↓"}</span>`;
}

function renderSquadTable(players, sortKey, sortDir) {
  if (!players.length) {
    return `<div class="empty-state">No hay jugadores de este club en esta edición.</div>`;
  }

  const sorted = sortPlayers(players, sortKey, sortDir);
  const header = SORT_COLUMNS.map(
    (column) => `
      <th>
        <button type="button" class="sort-btn" data-sort="${column.key}">
          ${escapeHtml(column.label)} ${renderSortIndicator(sortKey, sortDir, column.key)}
        </button>
      </th>
    `,
  ).join("");

  const rows = sorted
    .map(
      (player) => `
        <tr class="${player.onLoan ? "is-on-loan" : ""}">
          <td>
            ${playerLink(player)}${player.onLoan ? ` <span class="ed-tag ed-tag-onloan">Cedido</span>` : ""}
            <span class="table-sub">${escapeHtml(player.fullName ?? "")}</span>
          </td>
          <td>${positionTags(player.positions)}</td>
          <td>${ratingBadge(player.overall)}</td>
          <td>${ratingBadge(player.potential)}</td>
          <td>${formatMoney(player.value)}</td>
          <td>${formatMoney(player.wage)}</td>
          <td>${player.contract ? escapeHtml(String(player.contract)) : "—"}</td>
          <td>${escapeHtml(player.nationality ?? "—")}</td>
        </tr>
      `,
    )
    .join("");

  return `
    <div class="table-wrap squad-table-wrap">
      <table class="data-table squad-table">
        <thead><tr>${header}</tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

function formatSignedMoney(value, { invert = false } = {}) {
  const amount = Number(value) || 0;
  if (amount === 0) return `<span class="balance-zero">0 €</span>`;
  const good = invert ? amount < 0 : amount > 0;
  const sign = amount > 0 ? "+" : "−";
  return `<span class="${good ? "balance-pos" : "balance-neg"}">${sign}${escapeHtml(formatMoney(Math.abs(amount)))}</span>`;
}

// Reparto verano / invierno de una fila del saldo (solo si hubo algo en invierno).
function windowSplit(row, moneyKey, countKey) {
  const w = row.windows;
  if (!w || !(Number(w.winter?.[countKey]) > 0)) return "";
  return `<span class="table-sub">Verano ${escapeHtml(formatMoney(w.summer?.[moneyKey] ?? 0))} (${Number(w.summer?.[countKey] ?? 0)}) · invierno ${escapeHtml(formatMoney(w.winter?.[moneyKey] ?? 0))} (${Number(w.winter?.[countKey] ?? 0)})</span>`;
}

// Saldo por temporada: mismas cifras que Reglas y el Resumen (movimientos del Editor/Mercado).
function renderSeasonBalance(balance) {
  if (balance === null) {
    return `<section class="panel section-panel"><div class="skeleton skeleton-block"></div></section>`;
  }
  const rows = (balance ?? []).slice().reverse();
  const body = rows.length
    ? rows
        .map(
          (row) => `
            <tr${row.current ? ' class="balance-current"' : ""}>
              <td><strong>${escapeHtml(row.season)}</strong>${row.current ? ` <span class="muted small">(en curso · ${escapeHtml((row.momentLabel ?? "").toLowerCase())})</span>` : ""}</td>
              <td>${row.spent ? escapeHtml(formatMoney(row.spent)) : "0 €"} <span class="muted small">${row.arrivals} ${row.arrivals === 1 ? "llegada" : "llegadas"}</span>${windowSplit(row, "spent", "arrivals")}</td>
              <td>${row.earned ? escapeHtml(formatMoney(row.earned)) : "0 €"} <span class="muted small">${row.departures} ${row.departures === 1 ? "salida" : "salidas"}</span>${windowSplit(row, "earned", "departures")}</td>
              <td>${formatSignedMoney(row.net)}</td>
              <td>${formatSignedMoney(row.wageDelta, { invert: true })}<span class="muted small">/sem</span></td>
            </tr>`,
        )
        .join("")
    : `<tr><td colspan="5" class="table-empty">Aún no hay fichajes ni ventas hechos desde el Editor o el Mercado.</td></tr>`;
  const totals = (balance ?? []).reduce(
    (acc, row) => ({ spent: acc.spent + row.spent, earned: acc.earned + row.earned, net: acc.net + row.net, wage: acc.wage + row.wageDelta }),
    { spent: 0, earned: 0, net: 0, wage: 0 },
  );
  const foot = (balance ?? []).length > 1
    ? `<tfoot><tr class="balance-total"><td><strong>Total carrera</strong></td><td>${totals.spent ? escapeHtml(formatMoney(totals.spent)) : "0 €"}</td><td>${totals.earned ? escapeHtml(formatMoney(totals.earned)) : "0 €"}</td><td>${formatSignedMoney(totals.net)}</td><td>${formatSignedMoney(totals.wage, { invert: true })}<span class="muted small">/sem</span></td></tr></tfoot>`
    : "";
  return `
    <section class="panel section-panel season-balance">
      <div class="panel-header-inline">
        <h3>Saldo por temporada</h3>
        <p class="form-hint">Compras, ventas y cambio de masa salarial semanal con los movimientos del Editor y del Mercado (las mismas cifras que Reglas y el Resumen). Los apuntes a mano no cuentan.</p>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Temporada</th>
              <th>Compras</th>
              <th>Ventas</th>
              <th>Saldo (ventas − compras)</th>
              <th>Masa salarial</th>
            </tr>
          </thead>
          <tbody>${body}</tbody>
          ${foot}
        </table>
      </div>
    </section>`;
}

function renderRosterChangesContent(transactions, currentSeason, balance) {
  const options = [
    { value: "signing", label: "Fichaje" },
    { value: "loan_in", label: "Cedido (llega)" },
    { value: "loan_out", label: "Cedido (sale)" },
    { value: "exit", label: "Salida" },
  ];

  const optionsHtml = options
    .map((opt) => `<option value="${opt.value}">${opt.label}</option>`)
    .join("");

  const rows = transactions.length
    ? transactions
        .map((tx) => {
          const TX_TYPES = {
            signing: ["Fichaje", "ok"],
            loan_in: ["Cedido (llega)", "info"],
            loan_out: ["Cedido (sale)", "warn"],
            exit: ["Salida", "bad"],
          };
          const [typeLabel, typeTone] = TX_TYPES[tx.type] ?? TX_TYPES.signing;

          const feeCapsule = tx.fee && tx.fee !== "—"
            ? tag(tx.fee, "ok")
            : `<span class="muted">—</span>`;

          const wageCapsule = tx.wage && tx.wage !== "—"
            ? tag(tx.wage, "warn")
            : `<span class="muted">—</span>`;

          return `
            <tr>
              <td><strong>${escapeHtml(tx.playerName)}</strong></td>
              <td>${tag(typeLabel, typeTone)}</td>
              <td>${escapeHtml(tx.details || "—")}</td>
              <td>${feeCapsule}</td>
              <td>${wageCapsule}</td>
              <td>Temp. ${tx.season}</td>
              <td>
                <button type="button" class="btn btn-sm btn-danger delete-tx-btn" data-tx-id="${tx.id}">
                  Borrar
                </button>
              </td>
            </tr>
          `;
        })
        .join("")
    : `<tr><td colspan="7" class="table-empty">Aún no has apuntado movimientos en esta carrera.</td></tr>`;

  return `
    <div class="ui-stack">
        <div id="season-balance-root">${renderSeasonBalance(balance)}</div>

        <!-- Add Change Form -->
        <section class="panel section-panel">
          <div class="tx-auto-note">
            <p>Los fichajes, ventas y cesiones que hagas desde el <strong>Editor</strong> o con «Ya lo he fichado» en el <strong>Mercado</strong> se apuntan aquí solos y actualizan tu plantilla y tu presupuesto.</p>
            <a class="btn btn-ghost" href="#/section?id=squad-editor">Ir al Editor</a>
          </div>
          <details class="tx-manual">
          <summary>Apuntar un movimiento a mano (solo nota, no cambia la plantilla)</summary>
          <form id="add-tx-form" class="ui-form-grid tx-form">
            <div class="form-group tx-form-player">
              ${renderCombobox({
                idPrefix: "tx-player-name",
                label: "Jugador",
                placeholder: "p. ej. Lionel Messi",
                required: true,
              })}
            </div>
            <div class="form-group">
              <label for="tx-type">Tipo</label>
              <select id="tx-type" class="form-control">
                ${optionsHtml}
              </select>
            </div>
            <div class="form-group">
              <label for="tx-details">Detalles</label>
              <input type="text" id="tx-details" class="form-control" placeholder="p. ej. Llega del Barcelona" />
            </div>
            <div class="form-group">
              <label for="tx-fee">Traspaso</label>
              <input type="text" id="tx-fee" class="form-control" placeholder="p. ej. 80 M€" />
            </div>
            <div class="form-group">
              <label for="tx-wage">Sueldo semanal</label>
              <input type="text" id="tx-wage" class="form-control" placeholder="p. ej. 200 mil €" />
            </div>
            <div class="form-group tx-form-season">
              <label for="tx-season">Temporada</label>
              <input type="number" id="tx-season" class="form-control" value="${currentSeason}" min="1" required />
            </div>
            <div>
              <button type="submit" class="btn btn-primary">Apuntar</button>
            </div>
          </form>
          </details>
        </section>

        <!-- Logged Changes List -->
        <section class="panel section-panel">
          <div class="panel-header-inline">
            <h3>Movimientos apuntados</h3>
            <p class="form-hint">Fichajes, cesiones y salidas de esta carrera.</p>
          </div>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Jugador</th>
                  <th>Tipo</th>
                  <th>Detalles</th>
                  <th>Traspaso</th>
                  <th>Sueldo</th>
                  <th>Temp.</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                ${rows}
              </tbody>
            </table>
          </div>
        </section>

      </div>
    </div>
  `;
}

const SQUAD_INFO_PANES = [
  { id: "roles", label: "Roles", content: `<div id="squad-roles-root"><div class="skeleton skeleton-block"></div></div>` },
  { id: "roster", label: "Plantilla completa", content: `<div id="squad-roster-root"></div>` },
  {
    id: "summary",
    label: "Resumen",
    content: `
          <div id="squad-info-loading"></div>
          <div id="squad-summary-root" hidden></div>
        `,
  },
  { id: "changes", label: "Diario de fichajes", content: `<div id="squad-changes-root"></div>` },
];

/** Cuerpo de la página Plantilla (pestañas Roles, Plantilla completa, Resumen y Diario) para incrustarlo en el Editor. */
export function renderSquadInfoBody(navId = "squad-info-nav", { editorSlot = false } = {}) {
  const panes = editorSlot
    ? [{ id: "editor", label: "Editor de plantilla", content: `<div id="squad-editor-slot"></div>` }, ...SQUAD_INFO_PANES]
    : SQUAD_INFO_PANES;
  return renderSectionNav(panes, panes[0].id, navId);
}

export async function renderSquadInfo({ career }) {
  return renderSectionShell({
    career,
    title: "Plantilla",
    description: "Roles en el vestuario (como las promesas de FIFA), plantilla completa y resumen.",
    defaultPane: "roles",
    panes: SQUAD_INFO_PANES,
  });
}

export function bindSquadInfo({ career, scope }, navId = "section-nav") {
  if (!scope?.isActive()) return;

  const loading = document.getElementById("squad-info-loading");
  const summaryRoot = document.getElementById("squad-summary-root");
  const rosterRoot = document.getElementById("squad-roster-root");
  const changesRoot = document.getElementById("squad-changes-root");
  if (!assertCareerReady(career, loading)) return;
  // Bandeja del despacho: etiquetas de ánimo (descontento, pide salir, comprometido) junto al nombre.
  loadStoryState(career).then((story) => {
    if (scope.isActive() && story) watchMoodTags(rosterRoot, story, scope);
  });

  let players = [];
  let sortKey = "overall";
  let sortDir = "desc";
  let careerData = { transactions: [], season: 1 };
  let seasonBalance = null; // null = cargando
  let ownCountry = "";
  let txPlayerCombobox = null;
  let txPlayerLookup = new Map();
  let txSearchTimer = null;
  let txSearchSeq = 0;
  let txComboboxReady = false;
  let txInputBound = false;

  bindSectionNav(navId, {
    onActivate: (paneId) => {
      if (paneId === "changes" && !txComboboxReady) {
        txComboboxReady = true;
        setupTxPlayerCombobox();
      }
    },
  });

  function setupTxPlayerCombobox() {
    const inputEl = document.getElementById("tx-player-name-input");
    if (!inputEl) return;

    txPlayerCombobox?.destroy?.();
    txPlayerCombobox = mountCombobox("tx-player-name", {
      items: [],
      selectedValue: "",
      autoSelectSingle: false,
      onSelect: (playerId) => {
        const player = txPlayerLookup.get(playerId);
        if (!player) return;

        const detailsInput = document.getElementById("tx-details");
        const feeInput = document.getElementById("tx-fee");
        const wageInput = document.getElementById("tx-wage");

        if (detailsInput) detailsInput.value = `OVR ${player.overall} · ${player.positions} · ${player.nationality}`;
        if (feeInput) feeInput.value = formatMoney(player.value);
        if (wageInput) wageInput.value = formatMoney(player.wage);
      },
    });

    if (!txPlayerCombobox) return;

    txPlayerLookup = new Map();
    txPlayerCombobox.setStatus("Escribe al menos 2 letras…", "info");

    if (txInputBound) return;
    txInputBound = true;

    inputEl.addEventListener("input", () => {
      window.clearTimeout(txSearchTimer);
      txSearchTimer = window.setTimeout(async () => {
        const query = inputEl.value.trim();

        if (query.length < 2) {
          txSearchSeq++;
          txPlayerLookup = new Map();
          txPlayerCombobox.updateItems([], "", { renderList: true });
          txPlayerCombobox.setStatus("Escribe al menos 2 letras…", "info");
          return;
        }

        const seq = ++txSearchSeq;
        txPlayerCombobox.setStatus("Buscando…", "loading");

        try {
          const results = await fetchPlayerSearch(career.edition, query, 50);
          if (!scope.isActive() || seq !== txSearchSeq) return;

          const playersFound = Array.isArray(results) ? results : [];
          txPlayerLookup = new Map(playersFound.map((p) => [String(p.id), p]));

          const items = playersFound.map((p) => ({
            value: String(p.id),
            label: `${p.name} (${p.club})${p.nationality ? ` · ${p.nationality}` : ""}`,
          }));

          txPlayerCombobox.updateItems(items, "", { renderList: true });
        } catch (e) {
          if (!scope.isActive() || seq !== txSearchSeq) return;
          txPlayerCombobox.setStatus(e?.message ?? "La búsqueda ha fallado.", "error");
          txPlayerLookup = new Map();
          txPlayerCombobox.updateItems([], "", { renderList: true });
        }
      }, 220);
    });
  }

  const paintSummary = () => {
    if (!summaryRoot) return;
    summaryRoot.innerHTML = renderSummaryPanel(computeSquadSummary(players, ownCountry), career);
  };

  // Vista de campo (por defecto) o tabla.
  let rosterView = "pitch";
  let pitchFormation = FORMATION_NAMES.includes(getPitch(career)?.formation) ? getPitch(career).formation : DEFAULT_FORMATION;
  let pitchLists = null;
  const pitchExpanded = new Set();

  const ensurePitch = () => {
    const slots = layoutFormation(pitchFormation);
    const saved = getPitch(career);
    pitchLists = reconcile(players, slots, saved?.formation === pitchFormation ? saved.slots : null);
  };
  const savePitch = () => setPitch(career, { formation: pitchFormation, slots: pitchLists });

  const paintRoster = () => {
    if (!rosterRoot) return;
    const switcher = `<div class="segmented pt-view-switch" role="tablist">
        <button type="button" class="${rosterView === "pitch" ? "active" : ""}" data-roster-view="pitch">Campo</button>
        <button type="button" class="${rosterView === "table" ? "active" : ""}" data-roster-view="table">Tabla</button>
      </div>`;
    if (rosterView === "pitch" && players.length) {
      if (!pitchLists || pitchLists.length !== layoutFormation(pitchFormation).length) ensurePitch();
      rosterRoot.innerHTML = `
        <section class="panel section-panel">
          <div class="panel-header-inline"><h3>Plantilla</h3></div>
          ${switcher}
          ${renderPitch({ players, formation: pitchFormation, lists: pitchLists, expanded: pitchExpanded, playerLabel: (p) => playerLink(p) })}
        </section>`;
      return;
    }
    rosterRoot.innerHTML = `
      <section class="panel section-panel">
        <div class="panel-header-inline">
          <h3>Plantilla</h3>
          <p class="form-hint">${players.length} jugadores · pulsa una columna para ordenar</p>
        </div>
        ${switcher}
        ${renderSquadTable(players, sortKey, sortDir)}
      </section>
    `;
  };

  // Interacciones de la vista de campo (se montan una vez sobre el contenedor).
  rosterRoot?.addEventListener("click", (event) => {
    const view = event.target.closest("[data-roster-view]");
    if (view) {
      rosterView = view.getAttribute("data-roster-view");
      paintRoster();
      return;
    }
    if (event.target.closest("[data-pt-auto]")) {
      pitchLists = autoAssign(players, layoutFormation(pitchFormation));
      savePitch();
      paintRoster();
      return;
    }
    const more = event.target.closest("[data-pt-more]");
    if (more) {
      const idx = Number(more.getAttribute("data-pt-more"));
      if (pitchExpanded.has(idx)) pitchExpanded.delete(idx);
      else pitchExpanded.add(idx);
      paintRoster();
    }
  });
  rosterRoot?.addEventListener("change", (event) => {
    const select = event.target.closest("[data-pt-formation]");
    if (!select) return;
    pitchFormation = select.value;
    pitchExpanded.clear();
    pitchLists = autoAssign(players, layoutFormation(pitchFormation));
    savePitch();
    paintRoster();
  });
  let dragId = null;
  const clearDropMarks = () => {
    rosterRoot?.querySelectorAll(".is-over, .is-drop-before").forEach((el) => el.classList.remove("is-over", "is-drop-before"));
  };
  rosterRoot?.addEventListener("dragstart", (event) => {
    const li = event.target.closest?.(".pt-player");
    if (!li) return;
    dragId = li.getAttribute("data-pid");
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", dragId);
    window.setTimeout(() => li.classList.add("is-dragging"), 0);
  });
  rosterRoot?.addEventListener("dragover", (event) => {
    const slot = event.target.closest?.(".pt-slot");
    if (!slot || dragId == null) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    clearDropMarks();
    slot.classList.add("is-over");
    const over = event.target.closest(".pt-player");
    if (over && over.getAttribute("data-pid") !== dragId) over.classList.add("is-drop-before");
  });
  rosterRoot?.addEventListener("drop", (event) => {
    const slot = event.target.closest?.(".pt-slot");
    if (!slot || dragId == null) return;
    event.preventDefault();
    const over = event.target.closest(".pt-player");
    const before = over && over.getAttribute("data-pid") !== dragId ? over.getAttribute("data-pid") : null;
    pitchLists = movePlayer(pitchLists, dragId, Number(slot.getAttribute("data-slot")), before);
    dragId = null;
    savePitch();
    paintRoster();
  });
  rosterRoot?.addEventListener("dragend", () => {
    dragId = null;
    clearDropMarks();
    rosterRoot.querySelectorAll(".is-dragging").forEach((el) => el.classList.remove("is-dragging"));
  });

  const paintChanges = () => {
    if (!changesRoot) return;
    changesRoot.innerHTML = renderRosterChangesContent(
      careerData.transactions || [],
      careerData.season || 1,
      seasonBalance,
    );
  };

  // Solo el bloque del saldo: no rehace el formulario (ni el buscador de jugadores).
  const paintBalance = () => {
    const root = document.getElementById("season-balance-root");
    if (root) root.innerHTML = renderSeasonBalance(seasonBalance);
  };

  const refreshBalance = () =>
    fetchClubRealism(career.edition, career.team)
      .then((real) => {
        if (!scope.isActive()) return;
        seasonBalance = real.seasonBalance ?? [];
        paintBalance();
      })
      .catch(() => {});

  const paintAll = () => {
    paintSummary();
    paintRoster();
    paintChanges();
  };

  // Cualquier cambio de la partida (fichajes, bajas, cesiones, medias, ventanas…) hecho desde el Editor
  // o desde otra sección: vuelve a leer la plantilla y repinta campo/tabla, resumen y movimientos.
  let refreshSeq = 0;
  const onDataChanged = () => {
    if (!scope.isActive() || !rosterRoot?.isConnected) {
      window.removeEventListener("career-data-changed", onDataChanged);
      return;
    }
    const seq = ++refreshSeq;
    Promise.all([fetchPlayersByClub(career.edition, career.team), loadCareerData(career)])
      .then(([fresh, loaded]) => {
        if (!scope.isActive() || seq !== refreshSeq) return;
        players = fresh;
        careerData = loaded;
        // Conserva la colocación actual: se quitan los que ya no están y los nuevos se colocan solos.
        if (pitchLists) {
          pitchLists = reconcile(players, layoutFormation(pitchFormation), pitchLists);
          savePitch();
        }
        paintAll();
        refreshBalance();
      })
      .catch(() => {});
  };
  window.addEventListener("career-data-changed", onDataChanged);

  const navRoot = document.getElementById(navId);
  navRoot?.addEventListener("click", async (event) => {
    const sortButton = event.target.closest("[data-sort]");
    if (sortButton) {
      const nextKey = sortButton.getAttribute("data-sort");
      if (!nextKey) return;

      if (nextKey === sortKey) {
        sortDir = sortDir === "asc" ? "desc" : "asc";
      } else {
        sortKey = nextKey;
        const column = SORT_COLUMNS.find((entry) => entry.key === nextKey);
        sortDir = column?.type === "text" ? "asc" : "desc";
      }
      paintRoster();
      return;
    }

    const deleteBtn = event.target.closest(".delete-tx-btn");
    if (deleteBtn) {
      const txId = deleteBtn.getAttribute("data-tx-id");
      if (txId && confirm("¿Borrar este movimiento?")) {
        const removed = (careerData.transactions || []).find((tx) => tx.id === txId);
        careerData.transactions = (careerData.transactions || []).filter((tx) => tx.id !== txId);
        await updateCareerData(career, { transactions: careerData.transactions });
        paintChanges();
        // Si venía del Editor, deja de contar en las reglas: avisa al resto de secciones.
        if (removed?.movementId) {
          clearApiMemo();
          window.dispatchEvent(new CustomEvent("career-data-changed"));
          refreshBalance();
        }
      }
    }
  });

  navRoot?.addEventListener("submit", async (event) => {
    const form = event.target.closest("#add-tx-form");
    if (!form) return;
    event.preventDefault();

    const playerName = document.getElementById("tx-player-name-input")?.value?.trim();
    const type = document.getElementById("tx-type")?.value;
    const details = document.getElementById("tx-details")?.value?.trim();
    const fee = document.getElementById("tx-fee")?.value?.trim();
    const wage = document.getElementById("tx-wage")?.value?.trim();
    const season = Number(document.getElementById("tx-season")?.value || careerData.season || 1);

    if (!playerName) return;

    const newTx = {
      id: createId("tx"),
      playerName,
      type,
      details: details || "—",
      fee: fee || "—",
      wage: wage || "—",
      season,
    };

    careerData.transactions = [...(careerData.transactions || []), newTx];
    await updateCareerData(career, { transactions: careerData.transactions });

    const nameInput = document.getElementById("tx-player-name-input");
    if (nameInput) nameInput.value = "";
    const hiddenValue = document.getElementById("tx-player-name-value");
    if (hiddenValue) hiddenValue.value = "";
    const detailsInput = document.getElementById("tx-details");
    if (detailsInput) detailsInput.value = "";
    const feeInput = document.getElementById("tx-fee");
    if (feeInput) feeInput.value = "";
    const wageInput = document.getElementById("tx-wage");
    if (wageInput) wageInput.value = "";

    paintChanges();
  });

  const rolesRoot = document.getElementById("squad-roles-root");
  const MANUAL_ROLES = ["Crucial", "Importante", "Rotación", "Promesa", "Suplente"];
  const roleSelect = (r) =>
    `<select class="role-edit" data-role-player="${escapeHtml(String(r.id))}" aria-label="Cambiar el rol de ${escapeHtml(r.name ?? "")}" title="Cambiar su rol en el equipo. «Automático»: lo calcula la app"><option value="">Automático</option>${MANUAL_ROLES.map((x) => `<option value="${x}" ${x === r.squadRole ? "selected" : ""}>${x}</option>`).join("")}</select>`;

  const paintRoles = (real) => {
    if (!rolesRoot) return;
    const groups = ["Crucial", "Importante", "Rotación", "Promesa", "Suplente", "Transferible"];
    const roles = real.roles ?? [];
    rolesRoot.innerHTML = `
        <p class="muted small">Rol que tendría cada jugador según su media dentro de su línea (portero, defensa, medio, delantero). Úsalo para las promesas de minutos. Puedes cambiar el rol de cualquiera con el desplegable de la derecha.</p>
        <div class="role-columns">${groups
          .map((g) => {
            const list = roles.filter((r) => r.role === g);
            if (!list.length) return "";
            return `<section class="role-col"><h3>${roleTag(g)} <span class="muted small">${list.length}</span></h3><ul class="role-list">${list
              .map(
                (r) => `<li>${ratingBadge(r.overall)}<div class="role-main">${playerLink(r)}${positionTags(r.positions)}</div><span class="role-age muted small">${escapeHtml(String(r.age))} años</span><span class="role-pot" title="Potencial"><span class="muted small">POT</span> ${ratingBadge(r.potential)}</span>${roleSelect(r)}<div class="role-flags">${(r.flags ?? []).map((f) => `<span class="flag">${escapeHtml(f)}</span>`).join("")}</div></li>`,
              )
              .join("")}</ul></section>`;
          })
          .join("")}</div>`;
  };

  fetchClubRealism(career.edition, career.team)
    .then((real) => {
      if (!scope.isActive()) return;
      seasonBalance = real.seasonBalance ?? [];
      ownCountry = real.country ?? "";
      paintBalance();
      paintRoles(real);
      if (players.length) paintSummary();
    })
    .catch((error) => {
      if (scope.isActive() && seasonBalance === null) {
        seasonBalance = [];
        paintBalance();
      }
      if (rolesRoot && scope.isActive()) rolesRoot.innerHTML = errorState(error.message);
    });

  // Cambiar el rol de un jugador desde Roles (se guarda en la partida, igual que en la tabla del Editor).
  rolesRoot?.addEventListener("change", async (event) => {
    const select = event.target.closest?.("select[data-role-player]");
    if (!select) return;
    select.disabled = true;
    try {
      await postSquadEditor(career, "update", {
        playerId: select.getAttribute("data-role-player"),
        changes: { squadRole: select.value },
      });
      const real = await fetchClubRealism(career.edition, career.team);
      if (scope.isActive()) paintRoles(real);
    } catch (error) {
      select.disabled = false;
      select.value = select.querySelector("option[selected]")?.value ?? "";
      window.alert?.(`No se pudo cambiar el rol: ${error.message || error}`);
    }
  });

  runSectionLoader(
    scope,
    loading,
    async ({ setStep }) => {
      setStep(`Cargando la plantilla de ${career.team}…`);

      const [fetchedPlayers, loadedCareerData] = await Promise.all([
        fetchPlayersByClub(career.edition, career.team),
        loadCareerData(career),
      ]);

      players = fetchedPlayers;
      careerData = loadedCareerData;

      if (!scope.isActive()) return null;

      if (summaryRoot) summaryRoot.hidden = false;
      loading.style.display = "none";
      paintAll();
      return { count: players.length };
    },
    {
      message: "Cargando plantilla…",
      detail: "Leyendo la base de datos.",
      step: "Empezando…",
    },
  );
}
