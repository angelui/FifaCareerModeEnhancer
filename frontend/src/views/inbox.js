import { fetchInbox, postInbox } from "../api.js";
import { errorState, tag } from "../ui/components.js";
import { escapeHtml, icon } from "../ui.js";
import { openEventDialog } from "../ui/event-dialog.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { renderCoachProfile } from "../ui/story-notices.js";
import { renderSectionShell, renderStatus } from "./section-shell.js";

/*
 * Bandeja del despacho: mensajes que llegan solos cuando pasa algo en la partida, con 2-3
 * respuestas cuyo efecto se ve ANTES de elegir. El motor decide los efectos; la IA local solo
 * redacta el texto (si no está, se usa texto de plantilla). Debajo: medidores, promesas,
 * reglas temporales, objetivos extra, sucesos manuales y capítulos (memoria de la partida).
 */

const SENDER_INITIAL = { president: "P", press: "Pr", agent: "Ag", captain: "C", fans: "Af" };
const PROMISE_STATUS = { open: "Abierta", kept: "Cumplida", broken: "Incumplida", unknown: "Sin comprobar", cancelled: "Cancelada", asking: "Te preguntan", partial: "A medias" };
const OBJECTIVE_STATUS = { open: "En curso", done: "Cumplido", failed: "Fallado", unknown: "Sin comprobar" };
const RULE_STATUS = { active: "Activa", expired: "Terminada", broken: "Rota" };
const STATUS_TONE = { open: "info", active: "info", kept: "ok", done: "ok", broken: "bad", failed: "bad", unknown: "muted", expired: "muted", cancelled: "muted", asking: "warn", partial: "warn" };

const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" }) : "");

function meterTone(value) {
  if (value <= 25) return "bad";
  if (value <= 40) return "warn";
  if (value >= 70) return "ok";
  return "mid";
}

function renderMeters(view) {
  return `<div class="ib-meters">${view.meters
    .map(
      (m) => `<div class="ib-meter ib-meter-${meterTone(m.value)}">
        <div class="ib-meter-head"><span>${escapeHtml(m.label)}</span><strong>${m.value}</strong></div>
        <div class="ib-meter-bar" role="meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${m.value}" aria-label="${escapeHtml(m.label)}"><span style="width:${m.value}%"></span></div>
      </div>`,
    )
    .join("")}</div>`;
}

function effectChip(effect) {
  const tone = effect.tone ?? "info";
  const title = effect.detail ? ` title="${escapeHtml(effect.detail)}"` : "";
  return `<span class="ib-fx ib-fx-${escapeHtml(tone)}"${title}>${escapeHtml(effect.label)}</span>`;
}

function renderOption(msg, opt) {
  const details = (opt.effects ?? []).filter((e) => e.detail && (e.t === "promise" || e.t === "objective"));
  return `<button type="button" class="ib-option" data-answer="${escapeHtml(msg.id)}" data-option="${escapeHtml(opt.id)}">
      <span class="ib-option-label">${escapeHtml(opt.label)}</span>
      <span class="ib-fx-row">${(opt.effects ?? []).map(effectChip).join("") || `<span class="ib-fx ib-fx-muted">Sin efecto</span>`}</span>
      ${details.map((e) => `<span class="ib-fx-detail">${escapeHtml(e.detail)}</span>`).join("")}
    </button>`;
}

/** «Elige a vuestros rivales»: selección múltiple (uno o varios) y Confirmar. */
function renderRivalPick(msg) {
  const selected = new Set(msg.pick.selected ?? []);
  const fx = (msg.options[0]?.effects ?? []).map(effectChip).join("");
  return `<div class="ib-options ib-pick" data-pick="${escapeHtml(msg.id)}">
      <p class="ib-options-label">Marca uno o varios. Los 3 primeros son los más cercanos; los 2 últimos, los más potentes entre los cercanos.</p>
      ${msg.pick.clubs
        .map(
          (c) => `<label class="ib-pick-row">
            <input type="checkbox" value="${escapeHtml(c.club)}" ${selected.has(c.club) ? "checked" : ""} />
            <span><strong>${escapeHtml(c.club)}</strong> ${c.group === "top" ? `<span class="ib-word-tag">Potente</span>` : ""}
              <span class="muted small">${escapeHtml(c.reason)}</span></span>
          </label>`,
        )
        .join("")}
      <div class="ib-pick-actions">
        <button type="button" class="btn btn-primary" data-pick-confirm="${escapeHtml(msg.id)}">Confirmar rivales</button>
        <span class="ib-fx-row">${fx}</span>
      </div>
    </div>`;
}

function textBadge(msg) {
  const ai = msg.text?.ai;
  if (ai === "running") return `<span class="ib-text-badge"><span class="spinner"></span> La IA está redactando…</span>`;
  if (ai === "queued") return `<span class="ib-text-badge">En cola para la IA · texto de plantilla</span>`;
  if (msg.text?.source === "ai") return `<span class="ib-text-badge is-ai">${icon("spark", "icon-inline")} Redactado por la IA</span>`;
  if (ai === "failed") return `<span class="ib-text-badge is-warn" title="${escapeHtml(msg.text?.error ?? "")}">La IA falló · texto de plantilla</span>`;
  return `<span class="ib-text-badge">Texto de plantilla</span>`;
}

function renderReceiving(msg) {
  return `<article class="ib-msg is-pending is-receiving ib-sender-${escapeHtml(msg.sender)}" id="ib-${escapeHtml(msg.id)}" aria-busy="true">
      <header class="ib-msg-head">
        <span class="ib-avatar" aria-hidden="true">${escapeHtml(SENDER_INITIAL[msg.sender] ?? "?")}</span>
        <div class="ib-msg-title">
          <p class="ib-msg-from">${escapeHtml(msg.speaker || msg.senderLabel)} · <span class="muted">${escapeHtml(msg.season)} · mercado de ${escapeHtml(msg.windowLabel ?? msg.window)}</span></p>
          <h3 class="ib-receiving" role="status">Recibiendo mensaje<span class="ib-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span></h3>
        </div>
        ${tag("Entrante", "info")}
      </header>
      <div class="ib-receiving-lines" aria-hidden="true"><span></span><span></span><span></span></div>
    </article>`;
}

function renderMessage(msg) {
  if (msg.receiving && msg.status === "pending") return renderReceiving(msg);
  const pending = msg.status === "pending";
  const subject = msg.aiSubject || msg.subject;
  const busy = ["queued", "running"].includes(msg.text?.ai);
  return `<article class="ib-msg ${pending ? "is-pending" : "is-answered"} ib-sender-${escapeHtml(msg.sender)}" id="ib-${escapeHtml(msg.id)}">
      <header class="ib-msg-head">
        <span class="ib-avatar" aria-hidden="true">${escapeHtml(SENDER_INITIAL[msg.sender] ?? "?")}</span>
        <div class="ib-msg-title">
          <p class="ib-msg-from">${escapeHtml(msg.speaker || msg.senderLabel)} · <span class="muted">${escapeHtml(msg.season)} · mercado de ${escapeHtml(msg.windowLabel ?? msg.window)}</span></p>
          <h3>${escapeHtml(subject)}</h3>
        </div>
        ${pending ? tag("Pendiente", "warn") : msg.status === "expired" ? tag("Caducado") : tag("Respondido")}
      </header>
      <p class="ib-msg-body">${escapeHtml(msg.body)}</p>
      ${msg.pick ? "" : `<div class="ib-msg-tools">
        ${textBadge(msg)}
        ${!busy ? `<button type="button" class="link-btn" data-rewrite="${escapeHtml(msg.id)}">${msg.text?.source === "ai" ? "Redactar otra vez" : "Redactar con IA"}</button>` : ""}
        ${msg.text?.source === "ai" && !busy ? `<button type="button" class="link-btn" data-template="${escapeHtml(msg.id)}">Ver texto de plantilla</button>` : ""}
      </div>`}
      ${
        pending && msg.pick
          ? renderRivalPick(msg)
          : pending
          ? `<div class="ib-options"><p class="ib-options-label">Tu respuesta (el efecto se aplica al elegir):</p>${msg.options.map((o) => renderOption(msg, o)).join("")}</div>`
          : msg.status === "expired"
          ? `<div class="ib-answer"><p class="muted">No llegaste a responder: la pregunta caducó al cerrar el tramo, sin efectos.</p></div>`
          : `<div class="ib-answer"><p><strong>Respondiste:</strong> ${escapeHtml(msg.answer?.label ?? "")}</p>
              ${(msg.answer?.applied ?? []).length ? `<p class="ib-fx-row">${msg.answer.applied.map((a) => `<span class="ib-fx ib-fx-done">${escapeHtml(a)}</span>`).join("")}</p>` : ""}
              <p class="muted small">${escapeHtml(fmtDate(msg.answer?.at))}</p></div>`
      }
    </article>`;
}

function statusPill(status, labels) {
  return `<span class="ib-status ib-status-${STATUS_TONE[status] ?? "muted"}">${escapeHtml(labels[status] ?? status)}</span>`;
}

function closureText(c) {
  if (!c) return "";
  return c.moment === "winter" ? "cierre de invierno" : "final de temporada";
}

function renderSide(view) {
  const open = view.promises.filter((p) => p.status === "open");
  const closed = view.promises.filter((p) => p.status !== "open").slice(0, 12);
  const promiseRow = (p) => `<li>${statusPill(p.status, PROMISE_STATUS)}<div><strong>${escapeHtml(p.text)}</strong>${p.kind === "word" ? ` <span class="ib-word-tag" title="No se puede comprobar con los datos: al vencer te preguntarán si la cumpliste (o se cierra sola si apuntas el suceso)">De palabra</span>` : ""}
      <span class="muted small">${p.status === "open" ? `Se revisa en el ${escapeHtml(p.dueLabel ?? closureText(p.due))}` : escapeHtml(p.note ?? "")}</span>
      ${p.status === "open" && (p.onKept?.length || p.onBroken?.length) ? `<span class="ib-fx-row">${(p.onKept ?? []).map((e) => `<span class="ib-fx ib-fx-up">Si cumples: ${escapeHtml(e.label)}</span>`).join("")}${(p.onBroken ?? []).map((e) => `<span class="ib-fx ib-fx-down">Si no: ${escapeHtml(e.label)}</span>`).join("")}</span>` : ""}
      ${(p.applied ?? []).length ? `<span class="muted small">${escapeHtml(p.applied.join(" · "))}</span>` : ""}</div>
      ${p.status === "open" ? `<button type="button" class="icon-btn" data-cancel-promise="${escapeHtml(p.id)}" title="Cancelar promesa (sin premio ni castigo)" aria-label="Cancelar promesa">×</button>` : ""}</li>`;
  const rules = view.rules.slice(0, 10);
  const moods = view.moods ?? [];
  const MOOD_TONE = { unhappy: "warn", wants_out: "bad", committed: "ok" };
  const objectives = view.objectives.slice(0, 10);
  const checks = view.boardChecks.slice(0, 8);
  return `
    <section class="card ib-side-card">
      <header class="card-head"><h2>Promesas</h2><span class="muted small">${open.length} abiertas</span></header>
      ${open.length ? `<ul class="ib-list">${open.map(promiseRow).join("")}</ul>` : `<p class="muted small">Ninguna promesa abierta. Las abren tus respuestas y algunos sucesos.</p>`}
      ${closed.length ? `<details class="ib-details"><summary>Resueltas (${closed.length})</summary><ul class="ib-list">${closed.map(promiseRow).join("")}</ul></details>` : ""}
    </section>
    <section class="card ib-side-card">
      <header class="card-head"><h2>Tu perfil y el vestuario</h2></header>
      ${renderCoachProfile(view)}
      <p class="muted small">Cada respuesta suma a un perfil (calmado, ambicioso o polémico). El dominante cambia el tono de los mensajes y quién te escribe más.</p>
      ${moods.length ? `<h3 class="ib-sub">Ánimo de jugadores</h3><ul class="ib-list">${moods
        .map((m) => `<li><span class="ib-status ib-status-${MOOD_TONE[m.mood] ?? "info"}">${escapeHtml(m.label)}</span><div><strong>${escapeHtml(m.name ?? "")}</strong><span class="muted small">${escapeHtml(m.reason ?? "")}</span></div></li>`)
        .join("")}</ul>` : ""}
      ${(view.scheduled ?? []).length ? `<h3 class="ib-sub">Volverán a escribirte</h3><ul class="ib-list">${view.scheduled
        .map((x) => `<li><span class="ib-status ib-status-muted">${escapeHtml(x.sender ?? "")}</span><div><span class="muted small">En el ${escapeHtml(x.dueLabel ?? "")}</span></div></li>`)
        .join("")}</ul>` : ""}
    </section>
    <section class="card ib-side-card">
      <header class="card-head"><h2>Reglas temporales y junta</h2></header>
      ${rules.length ? `<ul class="ib-list">${rules.map((r) => `<li>${statusPill(r.status, RULE_STATUS)}<div><strong>${escapeHtml(r.text)}</strong></div></li>`).join("")}</ul>` : `<p class="muted small">Sin reglas temporales.</p>`}
      ${objectives.length ? `<h3 class="ib-sub">Objetivos extra de la junta</h3><ul class="ib-list">${objectives
        .map((o) => `<li>${statusPill(o.status, OBJECTIVE_STATUS)}<div><strong>${escapeHtml(o.text)}</strong><span class="muted small">${o.status === "open" ? `Se revisa en el ${escapeHtml(o.dueLabel ?? closureText(o.due))}` : escapeHtml(o.note ?? "")}</span></div></li>`)
        .join("")}</ul>` : ""}
      ${checks.length ? `<h3 class="ib-sub">Objetivos de la junta marcados por sucesos</h3><ul class="ib-list">${checks
        .map((c) => `<li>${statusPill(c.status, OBJECTIVE_STATUS)}<div><strong>${escapeHtml(c.objective)}</strong><span class="muted small">${escapeHtml(c.season)} · ${escapeHtml(c.note ?? "")}</span></div></li>`)
        .join("")}</ul>` : ""}
    </section>
    <section class="card ib-side-card">
      <header class="card-head"><h2>Sucesos apuntados</h2><button type="button" class="link-btn" data-add-event>Añadir</button></header>
      ${view.events.length ? `<ul class="ib-list">${view.events
        .slice(0, 15)
        .map((e) => `<li><span class="ib-status ib-status-muted">${escapeHtml(e.typeLabel)}</span><div><strong>${escapeHtml(e.summary)}</strong>
            <span class="muted small">${escapeHtml(e.season)} · ${escapeHtml(e.windowLabel ?? e.window)}</span></div>
            <button type="button" class="icon-btn" data-delete-event="${escapeHtml(e.id)}" title="Borrar este suceso (deshace sus medidores)" aria-label="Borrar suceso">×</button></li>`)
        .join("")}</ul>` : `<p class="muted small">Todavía no has apuntado ningún suceso del FIFA.</p>`}
    </section>
    <section class="card ib-side-card">
      <header class="card-head"><h2>Capítulos</h2><span class="muted small">Memoria de la partida</span></header>
      ${view.chapters.length ? `<ol class="ib-chapters">${view.chapters.map((c) => `<li><strong>${escapeHtml(c.label)}</strong><p class="small">${escapeHtml(c.summary)}</p></li>`).join("")}</ol>`
        : `<p class="muted small">Cada cierre (invierno y final de temporada, en el Editor) deja aquí un resumen. La IA lo usa para recordar lo que ha pasado.</p>`}
    </section>
    <details class="card ib-side-card ib-details">
      <summary>Historial (${view.history.length})</summary>
      <ul class="ib-history">${view.history.map((h) => `<li><span class="muted small">${escapeHtml(fmtDate(h.at))}</span> ${escapeHtml(h.text)}</li>`).join("")}</ul>
    </details>`;
}

function renderView(view, filter) {
  const pending = view.messages.filter((m) => m.status === "pending");
  const answered = view.messages.filter((m) => m.status !== "pending");
  const budget = view.budget ?? {};
  const shown = filter === "answered" ? answered : pending;
  return `
    ${renderMeters(view)}
    <p class="ib-line muted small">Temporada ${escapeHtml(view.season)}${view.competitions?.league?.name ? ` · ${escapeHtml(view.competitions.league.name)}` : ""} · mercado de ${escapeHtml(view.windowLabel)} · próximo cierre: ${escapeHtml(view.nextClosure?.label ?? "")}
      ${budget.ref ? ` · presupuesto movido por la bandeja esta temporada: ${budget.delta >= 0 ? "+" : "−"}${Math.abs(Math.round(budget.delta / 1000))} mil € (máx. ±${Math.round(budget.cap / 1000)} mil €)` : ""}
      ${budget.active ? ` · <strong>${budget.active > 0 ? "+" : "−"}${Math.abs(Math.round(budget.active / 1000))} mil € solo para este mercado</strong> (lo no gastado se retira al cerrarlo)` : ""}
      ${view.aiBusy ? ` · <span class="ib-ai-busy"><span class="spinner"></span> La IA local está redactando mensajes</span>` : ""}</p>
    <div class="ib-layout">
      <section class="ib-main">
        <div class="segmented" role="tablist">
          <button type="button" class="${filter !== "answered" ? "active" : ""}" data-ib-filter="pending">Pendientes (${pending.length})</button>
          <button type="button" class="${filter === "answered" ? "active" : ""}" data-ib-filter="answered">Respondidos (${answered.length})</button>
        </div>
        ${
          shown.length
            ? shown.map(renderMessage).join("")
            : `<div class="empty-state">${
                filter === "answered"
                  ? "Todavía no has respondido ningún mensaje."
                  : "No hay mensajes pendientes. Llegarán solos cuando pase algo en la partida (ventas, ofertas, contratos, cierres en el Editor…) o al apuntar un suceso."
              }</div>`
        }
      </section>
      <aside class="ib-side">${renderSide(view)}</aside>
    </div>`;
}

export async function renderInbox({ career }) {
  return renderSectionShell({
    career,
    title: "Bandeja del despacho",
    description:
      "Presidente, prensa, agentes, capitán y afición te escriben cuando pasa algo en la partida. Cada respuesta tiene efectos reales (medidores, presupuesto, promesas, reglas) que ves antes de elegir. El motor decide qué pasa; la IA local solo redacta el texto.",
    actions: `<button type="button" class="btn btn-primary" data-add-event>${icon("edit", "icon-inline")} Añadir suceso</button>`,
    content: `<div id="inbox-root"><div class="skeleton skeleton-block"></div></div>`,
  });
}

export function bindInbox({ career, scope, params }) {
  const root = document.getElementById("inbox-root");
  if (!assertCareerReady(career, root)) return;
  let view = null;
  let filter = "pending";
  let pollTimer = null;

  const paint = () => {
    if (!scope.isActive() || !view) return;
    root.innerHTML = renderView(view, filter);
    schedulePoll();
  };

  const schedulePoll = () => {
    window.clearTimeout(pollTimer);
    if (!view?.aiBusy) return;
    // Mientras llega un mensaje de un suceso se mira cada 3 s; si no, cada 12 s.
    const receiving = (view.messages ?? []).some((m) => m.receiving && m.status === "pending");
    pollTimer = window.setTimeout(async () => {
      if (!scope.isActive()) return;
      try {
        view = await fetchInbox(career, { sync: false });
        paint();
      } catch {
        schedulePoll();
      }
    }, receiving ? 3000 : 12000);
  };

  const load = async () => {
    root.classList.add("is-refreshing");
    try {
      view = await fetchInbox(career);
      // Llegas desde la Historia de la carrera con un mensaje concreto: se enseña y se resalta.
      const focus = params?.msg && (view.messages ?? []).find((m) => m.id === params.msg);
      if (focus) filter = focus.status === "pending" ? "pending" : "answered";
      paint();
      if (focus) {
        const el = document.getElementById(`ib-${focus.id}`);
        el?.scrollIntoView({ block: "start", behavior: "smooth" });
        el?.classList.add("is-focus");
      }
    } catch (error) {
      if (scope.isActive()) root.innerHTML = errorState(error.message || "No se pudo cargar la bandeja.");
    } finally {
      root.classList.remove("is-refreshing");
    }
  };

  const act = async (button, action, extra) => {
    button.disabled = true;
    try {
      view = await postInbox(career, action, extra);
      paint();
    } catch (error) {
      button.disabled = false;
      window.alert(error.message || "No se pudo completar la acción.");
    }
  };

  // Delegación: el contenido se repinta entero tras cada acción.
  document.querySelector(".view")?.addEventListener("click", (event) => {
    if (!scope.isActive()) return;
    const target = event.target.closest("button");
    if (!target) return;
    if (target.hasAttribute("data-add-event")) {
      openEventDialog(career, {
        onSaved: (result) => {
          view = result;
          filter = "pending";
          paint();
        },
      });
      return;
    }
    if (target.dataset.ibFilter) {
      filter = target.dataset.ibFilter;
      paint();
      return;
    }
    if (target.dataset.answer) {
      root.querySelectorAll(`[data-answer="${CSS.escape(target.dataset.answer)}"]`).forEach((b) => (b.disabled = true));
      act(target, "answer", { messageId: target.dataset.answer, optionId: target.dataset.option });
      return;
    }
    if (target.dataset.pickConfirm) {
      const box = root.querySelector(`[data-pick="${CSS.escape(target.dataset.pickConfirm)}"]`);
      const clubs = [...(box?.querySelectorAll("input[type=checkbox]:checked") ?? [])].map((i) => i.value);
      if (!clubs.length) return window.alert("Marca al menos un rival.");
      return act(target, "rivals_pick", { messageId: target.dataset.pickConfirm, clubs });
    }
    if (target.dataset.rewrite) return act(target, "rewrite", { messageId: target.dataset.rewrite });
    if (target.dataset.template) return act(target, "template", { messageId: target.dataset.template });
    if (target.dataset.deleteEvent) {
      if (!window.confirm("¿Borrar este suceso? Se deshace su efecto en los medidores y se quitan sus mensajes sin responder.")) return;
      act(target, "event_delete", { eventId: target.dataset.deleteEvent });
    }
    if (target.dataset.cancelPromise) {
      if (!window.confirm("¿Cancelar esta promesa? Se quita sin premio ni castigo y queda en el historial como cancelada.")) return;
      act(target, "promise_cancel", { promiseId: target.dataset.cancelPromise });
    }
  });

  load();
}
