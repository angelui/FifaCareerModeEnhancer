import { fetchSeasonReview, markSeasonReviewSeen, postInbox } from "../api.js";
import { openSeasonBudget } from "./season-budget.js";
import { escapeHtml, positionTags } from "../ui.js";
import { formatMoney } from "../views/section-shell.js";

/*
 * Pop-up de cierre de temporada. Sale una vez por cierre: al pasar de temporada en el Editor
 * y, si no se llegó a ver (recargas, otra pestaña…), la próxima vez que se abre la partida.
 * Al cerrarlo se marca como visto. Lo de la temporada cerrada se presenta como historia: la
 * parte «Lo que viene» es lo único que habla de la temporada nueva.
 */

const shownThisLoad = new Set();
let openKey = null;

const esc = (v) => escapeHtml(v ?? "");
const list = (items, fmt, empty = "Nadie") => (items?.length ? items.map(fmt).join(", ") : `<span class="muted">${empty}</span>`);
const signed = (n) => (n > 0 ? `+${n}` : String(n));
const toneOf = (state) => ({ ok: "up", done: "up", kept: "up", warn: "mid", bad: "down", failed: "down", broken: "down" })[state] ?? "mid";

function section(title, body, cls = "") {
  return body ? `<section class="sr-block ${cls}"><h4>${esc(title)}</h4>${body}</section>` : "";
}

function stateRow(text, label, state, detail) {
  return `<li class="sr-row sr-${toneOf(state)}"><span class="sr-dot" aria-hidden="true"></span><span class="sr-text">${esc(text)}${detail ? `<span class="muted small"> · ${esc(detail)}</span>` : ""}</span><span class="sr-state">${esc(label)}</span></li>`;
}

function renderStandings(r) {
  const st = r.standings ?? {};
  const bits = [];
  if (st.position) {
    const diff = st.predicted ? st.predicted - st.position : null;
    bits.push(`<p class="sr-big">${st.position}º <span class="muted small">${st.teams ? `de ${esc(st.teams)} ` : ""}en ${esc(r.league ?? "la liga")}</span></p>`);
    if (diff !== null) bits.push(`<p class="small">Previsto por la media del once: ${st.predicted}º (${diff > 0 ? `${diff} puestos por encima` : diff < 0 ? `${-diff} por debajo` : "lo esperado"}).${st.winterPosition ? ` En invierno ibas ${st.winterPosition}º.` : ""}</p>`);
    if (st.champion) bits.push(`<p class="small muted">Campeón: ${esc(st.champion)}</p>`);
  } else {
    bits.push(`<p class="small muted">No apuntaste la clasificación final. Puedes hacerlo en el cierre de la temporada siguiente para que quede en el historial.</p>`);
  }
  if (r.cups?.length) bits.push(`<ul class="sr-list">${r.cups.map((c) => `<li><strong>${esc(c.name)}</strong>: ${esc(c.result ?? "—")}</li>`).join("")}</ul>`);
  const m = r.matches;
  if (m?.played) bits.push(`<p class="small">Partidos apuntados: ${m.played} (${m.wins} G, ${m.draws} E, ${m.losses} P).</p>`);
  return bits.join("");
}

function renderStats(r) {
  const s = r.stats;
  if (!s || !(s.scorers?.length || s.assists?.length || s.appearances?.length)) return "";
  const col = (title, rows) => (rows?.length ? `<div><h5>${title}</h5><ol class="sr-list">${rows.slice(0, 3).map((x) => `<li>${esc(x.name)} <strong>${x.count}</strong></li>`).join("")}</ol></div>` : "");
  return `<div class="sr-cols">${col("Goles", s.scorers)}${col("Asistencias", s.assists)}${col("Partidos", s.appearances)}</div>`;
}

function renderRules(r) {
  const rules = r.rules ?? {};
  const rows = (rules.active ?? []).map((x) => stateRow(`${x.title}${x.limit ? `: ${x.limit}` : ""}`, x.stateLabel ?? "", x.state, x.text));
  const head = [rules.difficulty ? `Dificultad ${esc(rules.difficulty)}` : "", rules.story ? `Historia «${esc(rules.story)}»` : ""].filter(Boolean).join(" · ");
  if (!rows.length && !head) return "";
  const broken = (rules.failing ?? []).length;
  const verdict = rows.length ? `<p class="small"><strong>${broken ? `${broken} ${broken === 1 ? "reto roto" : "retos rotos"}` : "Todos los retos cumplidos"}</strong> al cerrar la temporada.</p>` : "";
  return `${head ? `<p class="small muted">${head}</p>` : ""}${verdict}${rows.length ? `<ul class="sr-states">${rows.join("")}</ul>` : ""}`;
}

function renderObjectives(r) {
  const parts = [];
  const board = r.rules?.board ?? [];
  if (board.length) {
    parts.push(`<h5>Junta directiva</h5><ul class="sr-states">${board.map((o) => stateRow(o.text, o.stateLabel, o.state, o.detail || o.importance)).join("")}</ul>`);
  }
  if (r.boardMet === true) parts.push(`<p class="small">Dijiste que <strong>cumpliste</strong> los objetivos de la junta.</p>`);
  if (r.boardMet === false) parts.push(`<p class="small">Dijiste que <strong>no cumpliste</strong> los objetivos de la junta.</p>`);
  if (r.boardPenalty) parts.push(`<p class="small sr-down">La junta recorta el presupuesto un ${Math.round(r.boardPenalty.cut * 100)}% (${esc(formatMoney(r.boardPenalty.from))} → ${esc(formatMoney(r.boardPenalty.to))}).</p>`);
  const own = r.objectives ?? [];
  if (own.length) {
    parts.push(`<h5>Tus objetivos</h5><ul class="sr-states">${own.map((o) => stateRow(o.text, o.done ? "Cumplido" : "No cumplido", o.done ? "done" : "failed", o.gold ? "dorado" : "")).join("")}</ul>`);
  }
  const ib = r.inbox;
  if (ib?.objectives?.length) parts.push(`<h5>Encargos de la bandeja</h5><ul class="sr-states">${ib.objectives.map((o) => stateRow(o.text, o.statusLabel, o.status)).join("")}</ul>`);
  return parts.join("");
}

function impact(p) {
  if (p.applied?.length) return `Impacto: ${p.applied.map(esc).join(", ")}`;
  if (p.status === "kept" && p.ifKept?.length) return `Impacto: ${p.ifKept.map(esc).join(", ")}`;
  if (p.status === "broken" && p.ifBroken?.length) return `Impacto: ${p.ifBroken.map(esc).join(", ")}`;
  if (p.status === "partial" && p.ifBroken?.length) return `Impacto: la mitad de ${p.ifBroken.map(esc).join(", ")}`;
  if (p.status === "asking" || p.status === "open") {
    const bits = [p.ifKept?.length ? `si cumples: ${p.ifKept.map(esc).join(", ")}` : "", p.ifBroken?.length ? `si no: ${p.ifBroken.map(esc).join(", ")}` : ""].filter(Boolean);
    return bits.join(" · ");
  }
  return p.note ? esc(p.note) : "";
}

function promiseRow(p) {
  const answer = p.status === "asking" && p.messageId
    ? `<div class="sr-answer" data-sr-message="${esc(p.messageId)}">
        <button type="button" class="btn sr-btn btn-primary" data-sr-answer="si">Sí, la cumplí</button>
        <button type="button" class="btn sr-btn btn-ghost" data-sr-answer="medias">A medias</button>
        <button type="button" class="btn sr-btn btn-ghost" data-sr-answer="no">No la cumplí</button>
      </div>`
    : "";
  const status = p.status === "partial" ? "mid" : p.status;
  return `<li class="sr-row sr-${toneOf(status)}"><span class="sr-dot" aria-hidden="true"></span>
    <span class="sr-text">${esc(p.text)}${p.madeIn ? `<span class="muted small"> · prometida en ${esc(p.madeIn)}</span>` : ""}
      ${impact(p) ? `<span class="sr-impact small">${impact(p)}</span>` : ""}${answer}</span>
    <span class="sr-state">${esc(p.statusLabel)}</span></li>`;
}

function renderPromises(r) {
  const ib = r.inbox;
  if (!ib) return "";
  const parts = [];
  if (ib.promises?.length) parts.push(`<h5>Promesas de la temporada</h5><ul class="sr-states">${ib.promises.map(promiseRow).join("")}</ul>`);
  else parts.push(`<p class="small muted">No había promesas que vencieran esta temporada.</p>`);
  if (ib.promises?.some((p) => p.status === "asking")) parts.push(`<p class="small muted">Las promesas de palabra no se pueden comprobar con los datos: responde aquí si las cumpliste y se aplica su premio o castigo.</p>`);
  if (ib.rules?.length) parts.push(`<h5>Reglas temporales</h5><ul class="sr-states">${ib.rules.map((x) => stateRow(x.text, x.statusLabel, x.status === "broken" ? "bad" : x.status === "expired" ? "ok" : "warn")).join("")}</ul>`);
  if (ib.moods?.length) parts.push(`<p class="small"><strong>Vestuario:</strong> ${ib.moods.map((m) => `${esc(m.name)} (${esc((m.label ?? "").toLowerCase())})`).join(", ")}.</p>`);
  const before = r.meters;
  const after = ib.meters;
  if (after && Object.keys(after).length) {
    const fmt = Object.entries(after).map(([k, v]) => (before?.[k] != null && before[k] !== v ? `${esc(k)} ${before[k]} → <strong>${v}</strong>` : `${esc(k)} <strong>${v}</strong>`));
    parts.push(`<p class="small">Medidores para la temporada nueva: ${fmt.join(" · ")}</p>`);
  }
  if (ib.drift) parts.push(`<p class="small muted">${esc(ib.drift)}.</p>`);
  if (ib.chapter) parts.push(`<p class="small sr-chapter">${esc(ib.chapter)}</p>`);
  return parts.join("");
}

function renderEvolution(r) {
  const e = r.evolution ?? {};
  const row = (x) => `<li><span>${esc(x.name)} <span class="muted small">${positionTags(x.positions)} · ${x.age} años</span></span><span class="sr-evo ${x.delta > 0 ? "sr-up" : "sr-down"}">${x.from}${x.winter ? ` → ${x.winter}` : ""} → <strong>${x.to}</strong> (${signed(x.delta)})</span></li>`;
  const nb = r.numbers ?? {};
  const b = nb.before ?? {};
  const a = nb.after ?? {};
  const nums = b.size != null
    ? `<p class="small">Media del once: ${b.best11 ?? "—"} → <strong>${a.best11 ?? "—"}</strong> · Edad media: ${b.avgAge ?? "—"} → <strong>${a.avgAge ?? "—"}</strong> · Plantilla: ${b.size} → <strong>${a.size}</strong> · Valor: ${esc(formatMoney(b.value))} → <strong>${esc(formatMoney(a.value))}</strong></p>`
    : "";
  if (!e.risers?.length && !e.fallers?.length) return nums;
  return `${nums}<p class="small muted">Media al empezar la temporada → (invierno) → media de la nueva temporada. ${e.same ? `${e.same} sin cambios.` : ""}</p>
    <div class="sr-cols sr-cols-2">
      <div><h5>Mejoran</h5><ul class="sr-evo-list">${(e.risers ?? []).map(row).join("") || `<li class="muted">Nadie</li>`}</ul></div>
      <div><h5>Bajan</h5><ul class="sr-evo-list">${(e.fallers ?? []).map(row).join("") || `<li class="muted">Nadie</li>`}</ul></div>
    </div>`;
}

function renderRollover(r) {
  const roll = r.rollover ?? {};
  const rows = [
    ["Renuevan", list(roll.renewed, (x) => `${esc(x.name)} (hasta ${esc(x.until)}${x.short ? ", 1 año por veteranía" : ""})`)],
    ["Se van libres", list(roll.leaving, (x) => `${esc(x.name)} (${x.overall})`)],
    ["Se retiran", list(roll.retiring, (x) => `${esc(x.name)} (${x.age} años)`)],
  ];
  if (roll.loansEnded?.length) rows.push(["Fin de cesión", list(roll.loansEnded, (x) => esc(x.name))]);
  if (roll.loansBack?.length) rows.push(["Vuelven de cesión", list(roll.loansBack, (x) => esc(x.name))]);
  const market = r.market ?? {};
  const windows = (market.windows ?? []).map((w) => `<li><strong>${esc(w.label)}</strong>: ${w.arrivals.length} llegadas, ${w.departures.length} salidas · ${esc(formatMoney(w.spent))} gastado, ${esc(formatMoney(w.earned))} ingresado</li>`).join("");
  return `<dl class="sr-dl">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>${windows ? `<h5>Mercado de la temporada</h5><ul class="sr-list">${windows}</ul>` : ""}`;
}

function renderNext(r) {
  const n = r.next ?? {};
  const bits = [];
  bits.push(`<p class="small">Se abre el <strong>mercado de verano</strong> de la ${esc(n.season ?? r.newSeason)}. Las reglas y retos vuelven a contar desde cero con la plantilla de ahora.</p>`);
  const money = [n.budget != null ? `Presupuesto de fichajes: <strong>${esc(formatMoney(n.budget))}</strong>` : "", n.wageBudget != null ? `Salario disponible: <strong>${esc(formatMoney(n.wageBudget))}/sem</strong>` : ""].filter(Boolean);
  if (money.length) bits.push(`<p class="small">${money.join(" · ")}</p>`);
  if (n.expiring?.length) bits.push(`<p class="small"><strong>Último año de contrato</strong> (acaban en ${esc(n.expiringUntil)}): ${list(n.expiring, (x) => `${esc(x.name)} (${x.overall}, ${x.age})`)}</p>`);
  if (n.turning30?.length) bits.push(`<p class="small">Cumplen 30: ${n.turning30.map(esc).join(", ")}.</p>`);
  const carried = r.inbox?.carried ?? [];
  if (carried.length) bits.push(`<h5>Promesas que pasan a esta temporada</h5><ul class="sr-states">${carried.map((p) => promiseRow({ ...p, note: `vence en el ${p.due}` })).join("")}</ul>`);
  return bits.join("");
}

function renderReview(r) {
  return `
    <div class="app-dialog-header sr-header">
      <p class="sr-kicker">Temporada cerrada</p>
      <h3 id="sr-title">Resumen de la ${esc(r.closedSeason ?? "temporada")}</h3>
      <p class="muted small">Esto ya es historia de tu partida: la app lo recuerda como contexto, pero lo que cuenta ahora es la ${esc(r.newSeason ?? "temporada nueva")}.</p>
    </div>
    <div class="app-dialog-body sr-body">
      ${r.note ? `<p class="status status-error small">${esc(r.note)}</p>` : ""}
      <div class="sr-grid">
        ${section("Clasificación y copas", renderStandings(r))}
        ${section("Estadísticas", renderStats(r))}
      </div>
      ${section("Resolución de reglas y retos", renderRules(r))}
      ${section("Objetivos", renderObjectives(r))}
      ${section("Promesas y su impacto", renderPromises(r))}
      ${section("Evolución de las medias", renderEvolution(r))}
      ${section("Cambio de año en la plantilla", renderRollover(r))}
      ${section(`Lo que viene: ${r.newSeason ?? ""}`, renderNext(r), "sr-next")}
      <div class="app-dialog-actions"><button type="button" class="btn btn-primary" data-sr-close>Empezar la ${esc(r.newSeason ?? "temporada")}</button></div>
    </div>`;
}

function close() {
  document.getElementById("season-review-overlay")?.remove();
  document.body.classList.remove("app-dialog-open");
  document.removeEventListener("keydown", onKey);
  openKey = null;
}

function onKey(event) {
  if (event.key === "Escape") document.querySelector("#season-review-overlay [data-sr-close]")?.click();
}

/** Abre el resumen. Al cerrarlo se marca visto (si no lo estaba). */
export function openSeasonReview(career, review, opts = {}) {
  if (!review) return;
  close();
  openKey = review.id;
  shownThisLoad.add(review.id);
  const overlay = document.createElement("div");
  overlay.id = "season-review-overlay";
  overlay.className = "app-dialog-overlay";
  overlay.innerHTML = `<div class="app-dialog season-review" role="dialog" aria-modal="true" aria-labelledby="sr-title">${renderReview(review)}</div>`;
  const done = () => {
    close();
    const first = !review.seen;
    if (first) markSeasonReviewSeen(career, review.id).catch(() => {});
    review.seen = true;
    if (!first) return; // reabierto a mano: ni celebración ni presupuesto otra vez
    // Después del resumen: celebración de títulos, posición y plaza continental (si la hay) y,
    // al cerrarla, el último pop-up para fijar el presupuesto de la temporada nueva.
    const afterCelebration = () => openSeasonBudget(career, review, { onSaved: opts?.onBudgetSaved });
    if (review.celebration) openCelebration(review, afterCelebration);
    else afterCelebration();
  };
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay || event.target.closest("[data-sr-close]")) done();
  });
  overlay.addEventListener("click", async (event) => {
    const btn = event.target.closest("[data-sr-answer]");
    if (!btn) return;
    const box = btn.closest("[data-sr-message]");
    box.querySelectorAll("button").forEach((b) => (b.disabled = true));
    try {
      await postInbox(career, "answer", { messageId: box.getAttribute("data-sr-message"), optionId: btn.getAttribute("data-sr-answer") });
      const { review: fresh } = await fetchSeasonReview(career, review.id);
      if (fresh && document.body.contains(overlay)) {
        Object.assign(review, fresh, { seen: review.seen });
        const scroll = overlay.querySelector(".season-review")?.scrollTop ?? 0;
        overlay.querySelector(".season-review").innerHTML = renderReview(review);
        overlay.querySelector(".season-review").scrollTop = scroll;
      }
    } catch (error) {
      box.querySelectorAll("button").forEach((b) => (b.disabled = false));
      box.insertAdjacentHTML("beforeend", `<span class="small status-error"> ${esc(error.message || "No se pudo guardar.")}</span>`);
    }
  });
  document.body.appendChild(overlay);
  document.body.classList.add("app-dialog-open");
  document.addEventListener("keydown", onKey);
  overlay.querySelector("[data-sr-close]")?.focus();
}

/** Si hay un cierre sin ver en esta partida, lo enseña (una vez). */
export async function checkSeasonReview(career, opts = {}) {
  if (!career?.team || openKey) return;
  try {
    const { pending } = await fetchSeasonReview(career);
    if (pending && !shownThisLoad.has(pending.id) && !openKey) openSeasonReview(career, pending, opts);
  } catch {
    /* sin backend o partida sin cierres: nada que enseñar */
  }
}

/** Vuelve a abrir el último resumen (botón del Editor), visto o no. */
export async function openLatestSeasonReview(career) {
  const { pending, latest } = await fetchSeasonReview(career);
  const review = pending ?? latest;
  if (review) openSeasonReview(career, review);
  return Boolean(review);
}


// ---------------------------------------------------------------------------------------
// Celebración (después del resumen)
// ---------------------------------------------------------------------------------------

function confetti(n = 70) {
  const colors = ["#f5c542", "#3ddc97", "#4aa3ff", "#ff6b6b", "#ffffff"];
  return Array.from({ length: n }, (_, i) => {
    const left = Math.round(Math.random() * 100);
    const delay = (Math.random() * 1.2).toFixed(2);
    const dur = (2.4 + Math.random() * 1.8).toFixed(2);
    const rot = Math.round(Math.random() * 360);
    return `<i class="cel-confetti" style="left:${left}%;background:${colors[i % colors.length]};animation-delay:${delay}s;animation-duration:${dur}s;transform:rotate(${rot}deg)"></i>`;
  }).join("");
}

export function openCelebration(review, onClose) {
  const c = review.celebration;
  if (!c) return onClose?.();
  document.getElementById("celebration-overlay")?.remove();
  const items = [];
  for (const t of c.titles ?? []) {
    items.push(`<div class="cel-item cel-title"><span class="cel-icon" aria-hidden="true">🏆</span><div><p class="cel-kicker">${t.kind === "league" ? "Campeón de liga" : t.kind === "continental" ? "Campeón continental" : t.kind === "super" ? "Supercopa" : "Campeón de copa"}</p><p class="cel-name">${esc(t.name)}</p></div></div>`);
  }
  if (c.position && !(c.titles ?? []).some((t) => t.kind === "league")) {
    items.push(`<div class="cel-item"><span class="cel-icon cel-pos" aria-hidden="true">${c.position}º</span><div><p class="cel-kicker">Posición final</p><p class="cel-name">${c.position}º en ${esc(c.league)}</p>${c.overPerformed ? `<p class="small">Por encima de lo previsto (${c.predicted}º)</p>` : ""}</div></div>`);
  }
  if (c.continental) {
    items.push(`<div class="cel-item cel-cont"><span class="cel-icon" aria-hidden="true">⭐</span><div><p class="cel-kicker">Plaza continental ${esc(c.continental.season)}</p><p class="cel-name">${esc(c.continental.name)}</p><p class="small">Por ${esc(c.continental.reason)}${c.continental.also?.length ? ` (también: ${c.continental.also.map(esc).join(", ")})` : ""}</p>${c.continental.via === "liga" ? `<p class="small muted">Orientativo: el reparto por posición cambia cada año con el coeficiente</p>` : ""}</div></div>`);
  }
  for (const f of c.finals ?? []) {
    items.push(`<div class="cel-item"><span class="cel-icon" aria-hidden="true">🥈</span><div><p class="cel-kicker">Finalista</p><p class="cel-name">${esc(f.name)}</p></div></div>`);
  }
  if (!items.length) return onClose?.();
  const big = (c.titles ?? []).length > 0;
  const overlay = document.createElement("div");
  overlay.id = "celebration-overlay";
  overlay.className = "cel-overlay";
  overlay.innerHTML = `
    <div class="cel-confetti-layer" aria-hidden="true">${big || c.continental ? confetti() : confetti(30)}</div>
    <div class="cel-card" role="dialog" aria-modal="true" aria-labelledby="cel-title">
      <p class="cel-season">${esc(review.closedSeason ?? "")}</p>
      <h2 id="cel-title">${big ? "¡Temporada de títulos!" : c.continental ? "¡Plaza continental!" : "¡Gran temporada!"}</h2>
      <div class="cel-items">${items.map((html, i) => html.replace('class="cel-item', `style="animation-delay:${0.35 + i * 0.35}s" class="cel-item`)).join("")}</div>
      <button type="button" class="btn btn-primary cel-close" data-cel-close>Seguir</button>
    </div>`;
  const close = () => {
    overlay.classList.add("is-leaving");
    window.setTimeout(() => {
      overlay.remove();
      onClose?.();
    }, 300);
    document.removeEventListener("keydown", onEsc);
  };
  const onEsc = (e) => {
    if (e.key === "Escape") close();
  };
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay || e.target.closest("[data-cel-close]")) close();
  });
  document.addEventListener("keydown", onEsc);
  document.body.appendChild(overlay);
  overlay.querySelector("[data-cel-close]")?.focus();
}
