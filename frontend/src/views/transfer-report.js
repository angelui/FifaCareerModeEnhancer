/**
 * Despacho IA › Informe fichaje.
 *
 * Usa la preselección del Mercado (misma lista, guardada en la partida): eliges uno o varios
 * jugadores y cada actor del club (ojeador, director deportivo, cuerpo técnico, junta,
 * vestuario, afición y prensa) evalúa el fichaje. Con la IA local los textos los escribe el
 * modelo; sin ella, o si falla, se usa una evaluación automática con los datos de la partida
 * y se indica claramente. Los informes quedan guardados para comparar varias simulaciones.
 *
 * Al marcar un jugador se despliega debajo un formulario con su media actual, el precio del
 * traspaso y el sueldo con el que firmaría. El informe juzga ese precio y ese sueldo frente a
 * jugadores parecidos (posición, media, edad y nacionalidad), no frente al valor del propio jugador.
 */
import { fetchGenAiStatus, fetchPlayerSearch, fetchShortlist, fetchTransferReports, postTransferReport, updateShortlist } from "../api.js";
import { escapeHtml, icon, ratingBadge } from "../ui.js";
import { playerLink } from "../ui/player-detail.js";
import { emptyState, notice } from "../ui/components.js";
import { formatMoney, renderStatus } from "./section-shell.js";

const MAX_PICK = 6;
const DEFAULT_ACTORS = [
  { id: "ojeador", label: "Ojeador", focus: "Calidad y margen de mejora" },
  { id: "director", label: "Director deportivo", focus: "Viabilidad, precio y reglas" },
  { id: "tecnico", label: "Cuerpo técnico", focus: "Encaje táctico y minutos" },
  { id: "junta", label: "Junta directiva", focus: "Dinero, proyecto y objetivos" },
  { id: "vestuario", label: "Vestuario", focus: "Jerarquía, sueldos y grupo" },
  { id: "aficion", label: "Afición", focus: "Ilusión y sentimiento" },
  { id: "prensa", label: "Prensa", focus: "Expectativa y titulares" },
];
const POSTURE_CLASS = { "A favor": "ok", "Con dudas": "warn", "En contra": "bad" };
const SOURCE_LABEL = { ia: "IA local", mixto: "IA local + evaluación automática", auto: "Evaluación automática" };

// Estado por partida: sobrevive al cambiar de parte del Despacho y la generación sigue
// aunque salgas de la pestaña (el resultado se guarda en la partida).
const stores = new Map();
let mounted = null;

const keyOf = (career) => `${career.edition}|${career.team}|${career.profileId ?? "default"}`;

function store(career) {
  const key = keyOf(career);
  if (!stores.has(key)) {
    stores.set(key, { shortlist: null, reports: null, actors: DEFAULT_ACTORS, selected: new Set(), terms: {}, active: null, job: null, aiReady: null, useAi: true, error: "" });
  }
  return stores.get(key);
}

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" }) : "");
const nota = (value) => (value == null ? "—" : String(value).replace(".", ","));

/** «12,5M», «800k», «1.200.000» o «45000» -> euros (null si está vacío o no se entiende). */
function parseMoney(raw) {
  let text = String(raw ?? "").trim().toLowerCase().replace(/€|eur|\s/g, "");
  if (!text) return null;
  let mult = 1;
  if (/(m|mill|millones?)$/.test(text)) {
    mult = 1_000_000;
    text = text.replace(/(m|mill|millones?)$/, "");
  } else if (/(k|mil)$/.test(text)) {
    mult = 1_000;
    text = text.replace(/(k|mil)$/, "");
  }
  // Con sufijo, la coma o el punto son decimales; sin él, separadores de miles.
  text = mult > 1 ? text.replace(",", ".") : text.replace(/[.,](?=\d{3}(\D|$))/g, "").replace(",", ".");
  const value = Number(text);
  return Number.isFinite(value) && value >= 0 ? Math.round(value * mult) : null;
}

const moneyInput = (value) => {
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount <= 0) return "0";
  if (amount >= 1_000_000) return `${String(+(amount / 1_000_000).toFixed(2)).replace(".", ",")}M`;
  if (amount >= 1_000) return `${String(+(amount / 1_000).toFixed(1)).replace(".", ",")}k`;
  return String(amount);
};

/** Condiciones por defecto (datos de la base) la primera vez que se marca un jugador. */
function defaultTerms(p) {
  const f = p.feasibility ?? {};
  return { overall: String(p.overall ?? ""), fee: moneyInput(p.isFreeAgent ? 0 : f.estimatedFee ?? p.value), wage: moneyInput(p.wage) };
}

function termsPayload(st) {
  const out = {};
  for (const id of st.selected) {
    const t = st.terms[id];
    if (!t) continue;
    const overall = Number.parseInt(t.overall, 10);
    out[id] = { overall: Number.isFinite(overall) ? overall : null, fee: parseMoney(t.fee), wage: parseMoney(t.wage) };
  }
  return out;
}

function termsProblems(st) {
  const problems = [];
  for (const id of st.selected) {
    const t = st.terms[id] ?? {};
    const name = st.shortlist?.find((p) => String(p.id) === id)?.name ?? id;
    const overall = Number.parseInt(t.overall, 10);
    if (!Number.isFinite(overall) || overall < 1 || overall > 99) problems.push(`${name}: la media debe estar entre 1 y 99`);
    if (parseMoney(t.fee) == null) problems.push(`${name}: precio del traspaso no válido`);
    if (parseMoney(t.wage) == null) problems.push(`${name}: sueldo no válido`);
  }
  return problems;
}

function renderTermsRow(p, st) {
  const id = String(p.id);
  const t = st.terms[id] ?? defaultTerms(p);
  const f = p.feasibility ?? {};
  return `
    <tr class="tr-terms-row">
      <td></td>
      <td colspan="13">
        <div class="tr-terms" data-tr-terms="${escapeHtml(id)}">
          <span class="tr-terms-title">Condiciones del fichaje de ${escapeHtml(p.name ?? "")}</span>
          <label class="field-label">Media del jugador
            <input type="number" min="1" max="99" inputmode="numeric" data-tr-term="overall" value="${escapeHtml(t.overall)}" />
            <span class="table-sub">En la base: ${escapeHtml(String(p.overall ?? "—"))}</span>
          </label>
          <label class="field-label">Precio del traspaso (€)
            <input type="text" inputmode="decimal" data-tr-term="fee" value="${escapeHtml(t.fee)}" placeholder="p. ej. 12,5M o 800k" />
            <span class="table-sub">Estimado: ${formatMoney(p.isFreeAgent ? 0 : f.estimatedFee ?? p.value)}</span>
          </label>
          <label class="field-label">Sueldo semanal (€)
            <input type="text" inputmode="decimal" data-tr-term="wage" value="${escapeHtml(t.wage)}" placeholder="p. ej. 45k" />
            <span class="table-sub">Actual: ${formatMoney(p.wage)}/sem</span>
          </label>
          <span class="muted small tr-terms-help">El precio y el sueldo se comparan con lo que valen y cobran jugadores de media, edad, posición y nacionalidad parecidas.</span>
        </div>
      </td>
    </tr>`;
}

function verdictOf(player) {
  const f = player.feasibility ?? {};
  return f.verdict ? `<span class="verdict verdict-${escapeHtml(f.tone ?? "")}">${escapeHtml(f.verdict)}</span>` : `<span class="verdict">—</span>`;
}

// ------------------------------------------------------------------------------------------
// Pintado
// ------------------------------------------------------------------------------------------

function renderShell() {
  return `
    <div class="tr">
      <section class="tr-block">
        <div class="tr-block-head">
          <h3>Preselección <span id="tr-count" class="muted small"></span></h3>
          <span class="muted small">La misma lista que <a class="link-btn" href="#/section?id=roster-tools">Mercado › Preselección</a>. Lo que añadas o quites aquí cambia también allí.</span>
        </div>
        <label class="field-label tr-add">Añadir a la preselección
          <input id="tr-add-search" type="search" placeholder="Nombre, club o nacionalidad…" autocomplete="off" />
        </label>
        <div id="tr-add-results" class="pick-list"></div>
        <div id="tr-shortlist"><div class="skeleton skeleton-block"></div></div>
        <div class="tr-run">
          <label class="check"><input id="tr-use-ai" type="checkbox" /> <span id="tr-ai-label">Usar IA local</span></label>
          <button type="button" id="tr-generate" class="btn btn-primary" disabled>${icon("spark", "icon-inline")} Generar informe</button>
          <span id="tr-progress" class="muted small" aria-live="polite"></span>
        </div>
      </section>
      <section class="tr-block">
        <div class="tr-block-head"><h3>Informes guardados</h3><span class="muted small">Se guardan en la partida (los ${15} últimos). Puedes dejar varios simulados y compararlos.</span></div>
        <div id="tr-tabs"></div>
        <div id="tr-report"></div>
      </section>
    </div>`;
}

function renderShortlist(st) {
  if (!st.shortlist) return `<div class="skeleton skeleton-block"></div>`;
  if (!st.shortlist.length) {
    return emptyState("La preselección está vacía. Añade jugadores arriba o con «☆ Preseleccionar» en el Mercado.");
  }
  const rows = st.shortlist
    .map((p) => {
      const id = String(p.id);
      const own = Boolean(p.inMySquad);
      const f = p.feasibility ?? {};
      return `
        <tr class="${own ? "row-highlight" : st.selected.has(id) ? "row-picked" : ""}">
          <td><input type="checkbox" data-tr-pick="${escapeHtml(id)}" ${st.selected.has(id) ? "checked" : ""} ${own ? "disabled" : ""} aria-label="Incluir en el informe" /></td>
          <td class="cell-player">${playerLink(p)}${own ? `<span class="table-sub">Ya en tu plantilla</span>` : ""}</td>
          <td>${escapeHtml(p.nationality || "—")}</td>
          <td>${escapeHtml(p.isFreeAgent ? "Agente libre" : p.club)}</td>
          <td>${escapeHtml(p.leagueShort || "—")}</td>
          <td>${escapeHtml(p.positions || "—")}</td>
          <td>${escapeHtml(String(p.age ?? "—"))}</td>
          <td>${ratingBadge(p.overall)}</td>
          <td>${escapeHtml(String(p.potential ?? "—"))}</td>
          <td>${formatMoney(p.isFreeAgent ? 0 : f.estimatedFee ?? p.value)}</td>
          <td>${formatMoney(p.wage)}</td>
          <td>${escapeHtml(p.contract || "—")}</td>
          <td class="cell-verdict">${own ? `<span class="verdict">Fichado</span>` : verdictOf(p)}${f.expectedRole ? `<span class="table-sub">Rol: ${escapeHtml(f.expectedRole)}</span>` : ""}</td>
          <td><button type="button" class="icon-x" data-tr-remove="${escapeHtml(id)}" title="Quitar de la preselección">✕</button></td>
        </tr>${st.selected.has(id) && !own ? renderTermsRow(p, st) : ""}`;
    })
    .join("");
  return `
    <div class="table-wrap">
      <table class="data-table tr-pick-table">
        <thead><tr><th></th><th>Jugador</th><th>Nacionalidad</th><th>Club actual</th><th>Liga</th><th>Pos.</th><th>Edad</th><th>MED</th><th>POT</th><th>Precio est.</th><th>Sueldo</th><th>Contrato</th><th>Viabilidad</th><th></th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>`;
}

function renderTabs(st) {
  const reports = st.reports ?? [];
  if (!reports.length) return "";
  return `<div class="segmented tr-tabs">${reports
    .map(
      (r) => `<button type="button" class="${r.id === st.active ? "active" : ""}" data-tr-open="${escapeHtml(r.id)}" title="${escapeHtml(fmtDate(r.createdAt))}">${escapeHtml(r.title)}${r.stale ? ` <span class="ai-tool-flag is-stale"></span>` : ""}</button>`,
    )
    .join("")}</div>`;
}

function renderActor(actor, meta) {
  const cls = POSTURE_CLASS[actor.postura] ?? "warn";
  return `
    <article class="tr-actor tr-${cls}">
      <header>
        <strong>${escapeHtml(meta.label)}</strong>
        <span class="tr-score">${nota(actor.nota)}</span>
      </header>
      <div class="tr-actor-sub"><span class="verdict verdict-${cls}">${escapeHtml(actor.postura ?? "—")}</span><span class="muted small">${escapeHtml(meta.focus)}</span></div>
      <p>${escapeHtml(actor.texto ?? "")}</p>
      <span class="tr-src">${actor.source === "ia" ? "Escrito por la IA" : "Evaluación automática"}</span>
    </article>`;
}

function renderMarket(entry) {
  const m = entry.market;
  const p = entry.player ?? {};
  const t = entry.terms ?? p.terms;
  const terms = t
    ? `<p class="small tr-terms-used"><strong>Condiciones:</strong> media ${escapeHtml(String(p.overall ?? "—"))}${
        p.datasetOverall != null && p.datasetOverall !== p.overall ? ` <span class="muted">(base ${escapeHtml(String(p.datasetOverall))})</span>` : ""
      } · traspaso ${p.agreedFee ? formatMoney(p.agreedFee) : "0 € (libre)"} · sueldo ${formatMoney(p.wage)}/sem</p>`
    : "";
  if (!m) return terms;
  const who = m.basis === "nacionalidad" ? `jugadores de ${escapeHtml(m.nationality)} parecidos` : "jugadores parecidos";
  const ratio = (r) => (r == null ? "" : ` <span class="muted">(×${String(r).replace(".", ",")})</span>`);
  const examples = (m.examples ?? [])
    .map((e) => `<li>${escapeHtml(e.name)} <span class="muted small">${escapeHtml(e.club ?? "")} · ${escapeHtml(e.nationality ?? "")} · ${e.overall} · ${e.age} años</span> <span>${formatMoney(e.value)} · ${formatMoney(e.wage)}/sem</span></li>`)
    .join("");
  return `
    ${terms}
    <div class="tr-market">
      <h4>Precio frente a ${who}</h4>
      <p class="muted small">${escapeHtml(m.scope ?? "")} · ${m.sample} jugadores de referencia${
        m.basis === "nacionalidad" ? ` de ${escapeHtml(m.nationality)} (de ${m.count} en total)` : m.natCount ? ` (solo ${m.natCount} de ${escapeHtml(m.nationality)}, pocos para comparar)` : ""
      }</p>
      <ul class="tr-impact">
        <li class="tr-${escapeHtml(m.feeTone)}"><strong>Traspaso ${m.fee ? formatMoney(m.fee) : "0 €"}</strong>: ${escapeHtml(m.feeLabel)}${ratio(m.feeRatio)}. Valen ${formatMoney(m.valueMedian)} de mediana (de ${formatMoney(m.valueLow)} a ${formatMoney(m.valueHigh)}).</li>
        <li class="tr-${escapeHtml(m.wageTone)}"><strong>Sueldo ${formatMoney(m.wage)}/sem</strong>: ${escapeHtml(m.wageLabel)}${ratio(m.wageRatio)}. Cobran ${formatMoney(m.wageMedian)}/sem de mediana (de ${formatMoney(m.wageLow)} a ${formatMoney(m.wageHigh)}).</li>
      </ul>
      ${examples ? `<details class="tr-market-examples"><summary class="small">Jugadores más parecidos</summary><ul>${examples}</ul></details>` : ""}
    </div>`;
}

function renderPlayerEntry(entry, st, report) {
  const p = entry.player ?? {};
  const f = p.feasibility ?? {};
  const v = entry.verdict ?? {};
  const job = st.job;
  const busy = job && job.reportId === report.id && job.currentId === String(p.id);
  const pending = entry.status !== "done";
  const note = busy
    ? `<div class="ai-thinking"><span class="spinner"></span> Evaluando… ${job.useAi ? "con la IA local puede tardar 1-3 minutos." : ""}</div>`
    : `<p class="tr-note tr-src-${escapeHtml(entry.source ?? "auto")}">${pending ? "Pendiente de evaluar. De momento se muestra la evaluación automática." : `${escapeHtml(SOURCE_LABEL[entry.source] ?? "")}${entry.evaluatedAt ? ` · ${escapeHtml(fmtDate(entry.evaluatedAt))}` : ""}. ${escapeHtml(entry.note ?? "")}`}</p>`;
  return `
    <section class="tr-player">
      <div class="scout-head">${ratingBadge(p.overall, { size: "lg" })}
        <div>
          <h3>${playerLink(p)}</h3>
          <p class="muted small">${escapeHtml(p.isFreeAgent ? "Agente libre" : p.club ?? "")} · ${escapeHtml(p.positions ?? "")} · ${escapeHtml(String(p.age ?? "—"))} años · POT ${escapeHtml(String(p.potential ?? "—"))} · ${escapeHtml(p.nationality ?? "")}</p>
          <p class="muted small">${p.agreedFee != null ? `Traspaso ${p.agreedFee ? formatMoney(p.agreedFee) : "0 €"}` : `Precio est. ${formatMoney(p.isFreeAgent ? 0 : f.estimatedFee ?? p.value)}`} · Sueldo ${formatMoney(p.wage)}/sem · Viabilidad ${escapeHtml(f.verdict ?? "—")}${f.expectedRole ? ` · Rol ${escapeHtml(f.expectedRole)}` : ""}</p>
        </div>
        <div class="tr-final">
          <span class="verdict verdict-${escapeHtml(v.tone ?? "")}">${escapeHtml(v.veredicto ?? "—")}</span>
          <strong>${nota(v.nota)}<small>/10</small></strong>
        </div>
      </div>
      ${note}
      ${renderMarket(entry)}
      ${entry.dictamen ? `<p class="paper-lead"><strong>Dictamen:</strong> ${escapeHtml(entry.dictamen)}</p>` : ""}
      ${v.enContra?.length ? `<p class="small"><strong>En contra:</strong> ${escapeHtml(v.enContra.join(", "))}</p>` : ""}
      <div class="tr-actors">${(st.actors ?? DEFAULT_ACTORS)
        .filter((a) => entry.actors?.[a.id])
        .map((a) => renderActor(entry.actors[a.id], a))
        .join("")}</div>
    </section>`;
}

function renderReport(st) {
  const report = (st.reports ?? []).find((r) => r.id === st.active);
  if (!st.reports) return `<div class="skeleton skeleton-block"></div>`;
  if (!report) return emptyState("Aún no hay informes. Marca uno o varios jugadores de la preselección y pulsa «Generar informe».");
  const busy = st.job && st.job.reportId === report.id;
  const multi = (report.players ?? []).length > 1;
  return `
    <article class="ai-paper tr-report">
      <header class="tr-report-head">
        <div><p class="eyebrow">Informe fichaje · ${escapeHtml(fmtDate(report.createdAt))}</p><h2>${escapeHtml(report.title)}</h2></div>
        <div class="tr-report-actions">
          <button type="button" class="btn btn-ghost btn-xs" data-tr-rerun="${escapeHtml(report.id)}" ${st.job ? "disabled" : ""}>Volver a evaluar</button>
          <button type="button" class="btn btn-ghost btn-xs" data-tr-delete="${escapeHtml(report.id)}" ${busy ? "disabled" : ""}>Borrar</button>
        </div>
      </header>
      ${report.stale ? `<p class="ai-stale-note">Has cambiado datos de la partida desde este informe (plantilla, fichajes, reglas o temporada). Pulsa «Volver a evaluar» para actualizarlo.</p>` : ""}
      ${
        multi
          ? `<h3>Comparativa</h3><ol class="tr-ranking">${(report.ranking ?? [])
              .map((r) => `<li><strong>${escapeHtml(r.name ?? "")}</strong><span class="verdict verdict-${escapeHtml(r.tone ?? "")}">${escapeHtml(r.veredicto ?? "")}</span><span class="tr-score">${nota(r.nota)}</span></li>`)
              .join("")}</ol>`
          : ""
      }
      ${
        report.combined?.lines?.length
          ? `<h3>${multi ? "Si los fichas a todos" : "Impacto en tus límites"}</h3><ul class="tr-impact">${report.combined.lines
              .map((l) => `<li class="tr-${escapeHtml(l.state)}">${escapeHtml(l.text)}</li>`)
              .join("")}</ul>`
          : ""
      }
      ${(report.players ?? []).map((e) => renderPlayerEntry(e, st, report)).join("")}
    </article>`;
}

function paint(part) {
  if (!mounted) return;
  const { root, career } = mounted;
  // Otra parte del Despacho ha ocupado el panel: se deja de pintar (la evaluación sigue).
  if (!root.isConnected || !root.querySelector(".tr")) {
    mounted = null;
    return;
  }
  const st = store(career);
  const q = (sel) => root.querySelector(sel);
  if (!part || part === "shortlist") {
    q("#tr-shortlist").innerHTML = st.error ? notice({ tone: "bad", title: "No se pudo cargar la preselección", body: `<p>${escapeHtml(st.error)}</p>` }) : renderShortlist(st);
    q("#tr-count").textContent = st.shortlist ? `(${st.shortlist.length})` : "";
  }
  if (!part || part === "run") {
    const n = st.selected.size;
    const btn = q("#tr-generate");
    btn.disabled = !n || Boolean(st.job);
    btn.innerHTML = `${icon("spark", "icon-inline")} ${n > 1 ? `Generar informe de ${n} jugadores` : "Generar informe"}`;
    const useAi = q("#tr-use-ai");
    useAi.disabled = st.aiReady === false;
    useAi.checked = st.aiReady !== false && st.useAi;
    q("#tr-ai-label").textContent =
      st.aiReady === false
        ? "IA local no disponible: se usará la evaluación automática con los datos de la partida"
        : st.aiReady == null
          ? "Usar IA local (comprobando…)"
          : "Usar IA local (sin ella, evaluación automática al momento)";
    const progress = q("#tr-progress");
    if (st.job) progress.textContent = `Evaluando ${st.job.done + 1} de ${st.job.total}: ${st.job.current}…`;
    else if (st.lastRun) progress.textContent = st.lastRun;
    else progress.textContent = n ? "" : `Marca hasta ${MAX_PICK} jugadores de la preselección.`;
  }
  if (!part || part === "reports") {
    q("#tr-tabs").innerHTML = renderTabs(st);
    q("#tr-report").innerHTML = renderReport(st);
  }
}

// ------------------------------------------------------------------------------------------
// Acciones
// ------------------------------------------------------------------------------------------

function upsertReport(st, report) {
  const list = st.reports ?? [];
  const index = list.findIndex((r) => r.id === report.id);
  if (index >= 0) list[index] = report;
  else list.unshift(report);
  st.reports = list;
}

async function evaluateAll(career, report) {
  const st = store(career);
  // Sin IA disponible se pide igual: el servidor lo comprueba y explica por qué usa la evaluación automática.
  const useAi = st.aiReady === false ? true : st.useAi;
  const entries = report.players ?? [];
  st.job = { reportId: report.id, total: entries.length, done: 0, current: "", currentId: null, useAi: st.aiReady !== false && st.useAi };
  const failed = [];
  for (const entry of entries) {
    st.job.current = entry.player?.name ?? "";
    st.job.currentId = String(entry.player?.id);
    paint("run");
    paint("reports");
    try {
      const result = await postTransferReport(career, "evaluate", { reportId: report.id, playerId: entry.player?.id, useAi });
      upsertReport(st, result.report);
    } catch (error) {
      failed.push(`${entry.player?.name}: ${error.message}`);
    }
    st.job.done += 1;
  }
  st.job = null;
  const latest = (st.reports ?? []).find((r) => r.id === report.id);
  const sources = new Set((latest?.players ?? []).map((e) => e.source));
  st.lastRun = failed.length
    ? `Terminado con errores: ${failed.join(" · ")}`
    : `Informe listo${sources.has("ia") || sources.has("mixto") ? " (IA local)" : " (evaluación automática)"}.`;
  paint();
}

async function generate(career) {
  const st = store(career);
  const ids = [...st.selected];
  if (!ids.length || st.job) return;
  const problems = termsProblems(st);
  if (problems.length) {
    st.lastRun = `Revisa las condiciones: ${problems.join(" · ")}`;
    paint("run");
    return;
  }
  st.lastRun = "";
  try {
    const { report } = await postTransferReport(career, "create", { playerIds: ids, terms: termsPayload(st) });
    upsertReport(st, report);
    st.active = report.id;
    paint("reports");
    await evaluateAll(career, report);
  } catch (error) {
    st.lastRun = error.message;
    paint("run");
  }
}

function applyShortlist(st, result) {
  st.shortlist = result.players ?? [];
  const valid = new Set(st.shortlist.filter((p) => !p.inMySquad).map((p) => String(p.id)));
  st.selected = new Set([...st.selected].filter((id) => valid.has(id)));
  st.error = "";
}

function bindEvents(root, career) {
  const st = () => store(career);

  root.addEventListener("change", (event) => {
    const pick = event.target.closest("[data-tr-pick]");
    if (pick) {
      const s = st();
      const id = pick.getAttribute("data-tr-pick");
      if (pick.checked) {
        if (s.selected.size >= MAX_PICK) {
          pick.checked = false;
          s.lastRun = `Como mucho ${MAX_PICK} jugadores por informe.`;
          paint("run");
          return;
        }
        s.selected.add(id);
        if (!s.terms[id]) {
          const player = s.shortlist?.find((p) => String(p.id) === id);
          if (player) s.terms[id] = defaultTerms(player);
        }
      } else {
        s.selected.delete(id);
      }
      s.lastRun = "";
      // Se repinta la tabla para desplegar (o recoger) las condiciones del fichaje debajo.
      paint("shortlist");
      paint("run");
      if (pick.checked) root.querySelector(`[data-tr-terms="${CSS.escape(id)}"] input`)?.focus();
      return;
    }
    if (event.target.id === "tr-use-ai") {
      st().useAi = event.target.checked;
      paint("run");
    }
  });

  // Lo que se escribe en las condiciones se guarda sin repintar (no se pierde el foco).
  root.addEventListener("input", (event) => {
    const field = event.target.closest("[data-tr-term]");
    if (!field) return;
    const id = field.closest("[data-tr-terms]")?.getAttribute("data-tr-terms");
    if (!id) return;
    const s = st();
    s.terms[id] = { ...(s.terms[id] ?? {}), [field.getAttribute("data-tr-term")]: field.value };
  });

  root.addEventListener("click", (event) => {
    const s = st();
    const remove = event.target.closest("[data-tr-remove]");
    if (remove) {
      remove.disabled = true;
      updateShortlist(career, "remove", remove.getAttribute("data-tr-remove"))
        .then((result) => {
          applyShortlist(s, result);
          paint("shortlist");
          paint("run");
        })
        .catch((error) => {
          remove.disabled = false;
          s.lastRun = error.message;
          paint("run");
        });
      return;
    }
    if (event.target.closest("#tr-generate")) {
      generate(career);
      return;
    }
    const open = event.target.closest("[data-tr-open]");
    if (open) {
      s.active = open.getAttribute("data-tr-open");
      paint("reports");
      return;
    }
    const rerun = event.target.closest("[data-tr-rerun]");
    if (rerun && !s.job) {
      const report = (s.reports ?? []).find((r) => r.id === rerun.getAttribute("data-tr-rerun"));
      if (report) evaluateAll(career, report);
      return;
    }
    const del = event.target.closest("[data-tr-delete]");
    if (del) {
      // Segunda pulsación para confirmar (sin diálogos del navegador).
      if (!del.dataset.armed) {
        del.dataset.armed = "1";
        del.textContent = "¿Seguro? Pulsa otra vez";
        window.setTimeout(() => {
          if (del.isConnected) {
            delete del.dataset.armed;
            del.textContent = "Borrar";
          }
        }, 4000);
        return;
      }
      del.disabled = true;
      postTransferReport(career, "delete", { reportId: del.getAttribute("data-tr-delete") })
        .then((result) => {
          s.reports = result.reports ?? [];
          s.active = s.reports[0]?.id ?? null;
          paint("reports");
        })
        .catch((error) => {
          del.disabled = false;
          s.lastRun = error.message;
          paint("run");
        });
      return;
    }
    const add = event.target.closest("[data-tr-add]");
    if (add) {
      add.disabled = true;
      updateShortlist(career, "add", add.getAttribute("data-tr-add"))
        .then((result) => {
          applyShortlist(s, result);
          const id = add.getAttribute("data-tr-add");
          const player = s.shortlist.find((p) => String(p.id) === id);
          if (player && !player.inMySquad && s.selected.size < MAX_PICK) {
            s.selected.add(id);
            if (!s.terms[id]) s.terms[id] = defaultTerms(player);
          }
          root.querySelector("#tr-add-results").innerHTML = "";
          root.querySelector("#tr-add-search").value = "";
          paint("shortlist");
          paint("run");
        })
        .catch((error) => {
          add.disabled = false;
          add.insertAdjacentHTML("afterend", `<span class="table-sub broken">${escapeHtml(error.message)}</span>`);
        });
    }
  });

  // Buscador para añadir a la preselección desde aquí (mismo buscador que el Mercado).
  const input = root.querySelector("#tr-add-search");
  const out = root.querySelector("#tr-add-results");
  let timer = null;
  input.addEventListener("input", () => {
    window.clearTimeout(timer);
    timer = window.setTimeout(async () => {
      const q = input.value.trim();
      if (q.length < 2) {
        out.innerHTML = "";
        return;
      }
      const players = await fetchPlayerSearch(career.edition, q, 8, career.team).catch(() => []);
      if (input.value.trim() !== q) return;
      const ids = new Set((store(career).shortlist ?? []).map((p) => String(p.id)));
      out.innerHTML = players.length
        ? players
            .map((p) => {
              const inList = ids.has(String(p.id));
              const label = p.inMySquad ? "Ya en tu plantilla" : inList ? "Ya preseleccionado" : `${p.feasibility?.verdict ?? ""}`;
              return `<button type="button" class="pick" data-tr-add="${escapeHtml(p.id)}" ${p.inMySquad || inList ? "disabled" : ""}>${ratingBadge(p.overall)} <span><strong>${escapeHtml(p.name)}</strong> <span class="muted small">${escapeHtml(p.club)} · ${escapeHtml(p.positions)} · ${escapeHtml(String(p.age))} años${label ? ` · ${escapeHtml(label)}` : ""}</span></span></button>`;
            })
            .join("")
        : `<p class="muted small">Sin resultados.</p>`;
    }, 200);
  });
}

/** Monta la parte «Informe fichaje» dentro del panel del Despacho IA. */
export function mountTransferReport(root, { career }) {
  root.innerHTML = renderShell();
  mounted = { root, career };
  const st = store(career);
  bindEvents(root, career);
  paint();

  fetchShortlist(career)
    .then((result) => {
      applyShortlist(st, result);
      paint("shortlist");
      paint("run");
    })
    .catch((error) => {
      st.error = error.message;
      paint("shortlist");
    });

  fetchTransferReports(career)
    .then((result) => {
      // Si hay una evaluación en marcha, se conservan sus datos más recientes.
      if (!st.job) st.reports = result.reports ?? [];
      st.actors = result.actors?.length ? result.actors : DEFAULT_ACTORS;
      if (!st.active || !st.reports?.some((r) => r.id === st.active)) st.active = st.reports?.[0]?.id ?? null;
      paint("reports");
    })
    .catch(() => {
      st.reports = st.reports ?? [];
      paint("reports");
    });

  fetchGenAiStatus()
    .then((status) => {
      st.aiReady = Boolean(status.available && status.modelReady);
      paint("run");
    })
    .catch(() => {
      st.aiReady = false;
      paint("run");
    });
}

// Si la preselección cambia en otra parte (p. ej. al fichar), se vuelve a pedir al abrir.
window.addEventListener("career-data-changed", () => {
  stores.forEach((st) => {
    st.shortlist = null;
  });
});
