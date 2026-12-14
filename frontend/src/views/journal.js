// Historia de la carrera: arcos vivos (rivalidades, fichajes, canteranos, vestuario, liga, junta, perfil)
// y capítulos por cierre. Todo sale de la Bandeja del despacho y de tu partida: nada de cartas fijas.
import { fetchStory, postInbox, postStory } from "../api.js";
import { emptyState, errorState, tag, toast } from "../ui/components.js";
import { escapeHtml, icon } from "../ui.js";
import { openEventDialog } from "../ui/event-dialog.js";
import { assertCareerReady } from "../ui/section-loader.js";
import { renderSectionShell } from "./section-shell.js";

const STATUS_TONE = { ongoing: "accent", risk: "warn", good: "ok", bad: "bad" };
const METERS = [
  { key: "board", label: "Junta", color: "#60a5fa" },
  { key: "dressing", label: "Vestuario", color: "#f59e0b" },
  { key: "fans", label: "Afición", color: "#34d399" },
];

export async function renderJournal({ career }) {
  return renderSectionShell({
    career,
    title: "Historia de la carrera",
    description:
      "Los arcos de tu partida (rivalidades, fichajes, canteranos, vestuario, liga y junta) y un capítulo por cada cierre. Salen de lo que respondes en la Bandeja y de lo que apuntas: si algo no ha pasado, no aparece.",
    actions: `<button type="button" class="btn btn-primary" data-cs-add-event>${icon("edit", "icon-inline")} Añadir suceso</button>`,
    content: `<div id="journal-root"><div class="skeleton skeleton-block"></div></div>`,
  });
}

function milestoneRow(m) {
  const when = m.when || m.season;
  return `<li class="cs-ms ${m.tone ? `is-${escapeHtml(m.tone)}` : ""}">
      <span class="cs-ms-when">${escapeHtml(when || "—")}</span>
      <span class="cs-ms-text">${escapeHtml(m.label)}</span>
      ${m.messageId ? `<button type="button" class="link-btn small" data-cs-msg="${escapeHtml(m.messageId)}">Ver en la Bandeja</button>` : ""}
    </li>`;
}

function actionButton(a, arc) {
  if (a.kind === "open_message") return `<button type="button" class="btn btn-primary btn-sm" data-cs-msg="${escapeHtml(a.messageId)}">${escapeHtml(a.label)}</button>`;
  if (a.kind === "event")
    return `<button type="button" class="btn btn-ghost btn-sm" data-cs-event="${escapeHtml(a.type)}" data-cs-fields="${escapeHtml(JSON.stringify(a.fields ?? {}))}">${icon("edit", "icon-inline")} ${escapeHtml(a.label)}</button>`;
  if (a.kind === "cancel_promise")
    return `<button type="button" class="btn btn-ghost btn-sm cs-danger" data-cs-cancel="${escapeHtml(a.promiseId)}" data-cs-arc="${escapeHtml(arc.id)}">${escapeHtml(a.label)}</button>`;
  return "";
}

function renderArc(arc) {
  const shown = arc.milestones.slice(0, 3);
  const rest = arc.milestones.slice(3);
  return `<article class="cs-arc is-${escapeHtml(arc.status)}${arc.followed ? " is-followed" : ""}" id="arc-${escapeHtml(arc.id)}">
      <header class="cs-arc-head">
        <div>
          <p class="cs-arc-tags">${tag(arc.typeLabel)} ${tag(arc.statusLabel, STATUS_TONE[arc.status])}</p>
          <h3>${escapeHtml(arc.title)}</h3>
          ${arc.summary ? `<p class="muted small">${escapeHtml(arc.summary)}</p>` : ""}
        </div>
        <button type="button" class="cs-follow${arc.followed ? " is-on" : ""}" data-cs-follow="${escapeHtml(arc.id)}" aria-pressed="${arc.followed}"
          title="${arc.followed ? "Dejar de seguir (deja de salir en Inicio)" : "Seguir este arco (sale destacado en Inicio)"}">${arc.followed ? "★ Siguiendo" : "☆ Seguir"}</button>
      </header>
      <div class="cs-progress" role="img" aria-label="${escapeHtml(arc.progressLabel)}">
        <div class="cs-progress-bar"><span style="width:${arc.progress}%"></span></div>
        <span class="small muted">${escapeHtml(arc.progressLabel)}</span>
      </div>
      ${arc.next ? `<p class="cs-next">${icon("arrow", "icon-inline")} ${escapeHtml(arc.next.text)}</p>` : ""}
      ${arc.actions.length ? `<div class="cs-actions">${arc.actions.map((a) => actionButton(a, arc)).join("")}</div>` : ""}
      ${
        arc.milestones.length
          ? `<ol class="cs-ms-list">${shown.map(milestoneRow).join("")}</ol>
             ${rest.length ? `<details class="cs-more"><summary>Ver ${rest.length} hitos más</summary><ol class="cs-ms-list">${rest.map(milestoneRow).join("")}</ol></details>` : ""}`
          : `<p class="muted small">Sin hitos todavía.</p>`
      }
    </article>`;
}

/** Mini gráfico de los medidores en cada cierre (de más antiguo a más reciente). */
function meterChart(chapters) {
  const pts = chapters.filter((c) => c.meters).slice().reverse();
  if (pts.length < 2) return "";
  const w = 320;
  const h = 90;
  const x = (i) => 10 + (i * (w - 20)) / (pts.length - 1);
  const y = (v) => h - 8 - ((Math.max(0, Math.min(100, v)) / 100) * (h - 16));
  const lines = METERS.map(
    (m) => `<polyline fill="none" stroke="${m.color}" stroke-width="2" points="${pts.map((c, i) => `${x(i)},${y(c.meters[m.key])}`).join(" ")}"/>` +
      pts.map((c, i) => `<circle cx="${x(i)}" cy="${y(c.meters[m.key])}" r="2.5" fill="${m.color}"><title>${escapeHtml(`${m.label} ${c.meters[m.key]} · ${c.label}`)}</title></circle>`).join(""),
  ).join("");
  return `<figure class="cs-chart">
      <svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" role="img" aria-label="Evolución de los medidores en cada cierre">
        <line x1="10" x2="${w - 10}" y1="${y(50)}" y2="${y(50)}" stroke="currentColor" stroke-opacity="0.15" stroke-dasharray="3 3"/>${lines}
      </svg>
      <figcaption class="small muted">${METERS.map((m) => `<span class="cs-key" style="--c:${m.color}"></span>${m.label}`).join(" ")} · de ${escapeHtml(pts[0].label)} a ${escapeHtml(pts[pts.length - 1].label)}</figcaption>
    </figure>`;
}

function meterDelta(ch, prev) {
  if (!ch.meters) return "";
  return `<p class="cs-meters">${METERS.map((m) => {
    const v = ch.meters[m.key];
    const d = prev?.meters ? v - prev.meters[m.key] : null;
    return `<span>${m.label} <strong>${v}</strong>${d ? ` <small class="${d > 0 ? "up" : "down"}">${d > 0 ? "+" : ""}${d}</small>` : ""}</span>`;
  }).join("")}</p>`;
}

function appliedText(applied) {
  const labels = (applied ?? []).map((e) => (typeof e === "string" ? e : e?.label)).filter(Boolean);
  return labels.length ? `<span class="small muted">(${labels.map(escapeHtml).join(", ")})</span>` : "";
}

function renderChapter(ch, prev, busy) {
  const list = (title, items, cls = "") => (items?.length ? `<h4>${title}</h4><ul class="cs-list ${cls}">${items.join("")}</ul>` : "");
  const decisions = (ch.decisions ?? []).map(
    (d) => `<li><strong>${escapeHtml(d.who ?? "")}</strong>: «${escapeHtml(d.subject ?? "")}» → ${escapeHtml(d.answer ?? "")}
      ${appliedText(d.applied)}
      <button type="button" class="link-btn small" data-cs-msg="${escapeHtml(d.messageId)}">Ver</button></li>`,
  );
  const chron = ch.chronicle;
  return `<article class="cs-chapter${ch.current ? " is-current" : ""}">
      <header class="cs-chapter-head">
        <div>
          <p class="eyebrow">${escapeHtml(ch.season)}</p>
          <h3>${escapeHtml(ch.label.charAt(0).toUpperCase() + ch.label.slice(1))}</h3>
          ${ch.position ? `<p class="small">${ch.position.pos}º en ${escapeHtml(ch.position.league)}${ch.position.predicted ? ` (previsto ${ch.position.predicted}º)` : ""}${ch.cups ? ` · Copas: ${escapeHtml(ch.cups)}` : ""}</p>` : ""}
        </div>
        ${
          ch.current
            ? `<span class="small muted">Se cierra en el ${escapeHtml(ch.until ?? "próximo cierre")}: entonces podrás narrarlo</span>`
            : `<button type="button" class="btn btn-ghost btn-sm" data-cs-narrate="${escapeHtml(ch.id)}" ${busy ? "disabled" : ""}>${icon("spark", "icon-inline")} ${busy ? "Narrando…" : chron ? "Volver a narrar" : "Narrar capítulo"}</button>`
        }
      </header>
      ${meterDelta(ch, prev)}
      ${
        chron
          ? `<blockquote class="cs-chronicle">${chron.title ? `<strong>${escapeHtml(chron.title)}</strong><br>` : ""}${escapeHtml(chron.text)}
              <footer class="small muted">${chron.source === "ai" ? "Crónica redactada por la IA local con estos hechos" : `Crónica de plantilla${chron.note ? `: ${chron.note.startsWith("IA no disponible") ? "la IA no respondió a tiempo" : chron.note.replace(/^La IA/, "la IA")}` : ""}`}</footer></blockquote>`
          : ch.summary ? `<p class="small muted">${escapeHtml(ch.summary)}</p>` : ""
      }
      ${list("Decisiones", decisions)}
      ${list("Sucesos", (ch.events ?? []).map((e) => `<li>${escapeHtml(e)}</li>`))}
      ${list("Promesas cumplidas", (ch.kept ?? []).map((t) => `<li>${escapeHtml(t)}</li>`), "is-ok")}
      ${list("Promesas incumplidas", (ch.broken ?? []).map((t) => `<li>${escapeHtml(t)}</li>`), "is-bad")}
      ${list("Promesas que siguen abiertas", (ch.opened ?? []).map((t) => `<li>${escapeHtml(t)}</li>`))}
    </article>`;
}

function renderView(view, state) {
  if (!view.ready) return emptyState("La Historia empieza cuando abras la Bandeja del despacho por primera vez.");
  const arcs = view.arcs.filter((a) => (state.type === "all" || a.type === state.type) && (state.season === "all" || a.seasons.includes(state.season) || !a.seasons.length));
  const chapters = view.chapters.filter((c) => state.season === "all" || c.season === state.season);
  const types = [...new Set(view.arcs.map((a) => a.type))];
  const tabs = `<div class="segmented cs-tabs" role="tablist">
      <button type="button" class="${state.tab === "arcs" ? "active" : ""}" data-cs-tab="arcs">Arcos (${view.arcs.length})</button>
      <button type="button" class="${state.tab === "chapters" ? "active" : ""}" data-cs-tab="chapters">Capítulos (${view.chapters.length})</button>
    </div>`;
  const filters = `<div class="cs-filters">
      <label class="small">Temporada <select data-cs-season><option value="all">Todas</option>${view.seasons
        .map((s) => `<option value="${escapeHtml(s)}" ${s === state.season ? "selected" : ""}>${escapeHtml(s)}</option>`)
        .join("")}</select></label>
      ${
        state.tab === "arcs"
          ? `<div class="cs-chips">${["all", ...types]
              .map((t) => `<button type="button" class="cs-chip${state.type === t ? " is-on" : ""}" data-cs-type="${escapeHtml(t)}">${escapeHtml(t === "all" ? "Todos" : view.types[t] ?? t)}</button>`)
              .join("")}</div>`
          : ""
      }
    </div>`;
  const risk = view.arcs.filter((a) => a.status === "risk").length;
  const head = `<p class="small muted">Temporada ${escapeHtml(view.season)} · próximo cierre: ${escapeHtml(view.nextClosure)}${risk ? ` · ${tag(`${risk} en riesgo`, "warn")}` : ""}</p>`;
  const body =
    state.tab === "arcs"
      ? arcs.length
        ? `<div class="cs-arcs">${arcs.map(renderArc).join("")}</div>`
        : emptyState("No hay arcos con este filtro. Elige rivales, responde mensajes de fichajes o canteranos y apunta sucesos para que aparezcan.")
      : chapters.length
        ? `${meterChart(view.chapters.filter((c) => !c.current))}<div class="cs-timeline">${chapters
            .map((c) => renderChapter(c, view.chapters[view.chapters.indexOf(c) + 1], state.narrating === c.id))
            .join("")}</div>`
        : emptyState("Todavía no hay capítulos: se crean en cada cierre (invierno y final de temporada) que apuntas en el Editor.");
  return head + tabs + filters + body;
}

export function bindJournal({ career, scope, params }) {
  const root = document.getElementById("journal-root");
  if (!assertCareerReady(career, root)) return;
  mountCareerStory(root, { career, scope, params, host: document.querySelector(".view") });
}

/** Contenido de la Historia de la carrera para incrustarlo en otra página (Contexto de la partida). */
export function renderCareerStoryPane() {
  return `<div class="cs-pane">
      <div class="cs-pane-head">
        <p class="muted small">Los arcos de tu partida (rivalidades, fichajes, canteranos, vestuario, liga y junta) y un capítulo por cada cierre. Salen de lo que respondes en la Bandeja y de lo que apuntas: si algo no ha pasado, no aparece.</p>
        <button type="button" class="btn btn-primary btn-sm" data-cs-add-event>${icon("edit", "icon-inline")} Añadir suceso</button>
      </div>
      <div class="cs-root"><div class="skeleton skeleton-block"></div></div>
    </div>`;
}

/**
 * Pinta la Historia de la carrera dentro de `root` y escucha sus botones en `host`.
 * params: tab ("arcs" | "chapters") y arc (id del arco a resaltar).
 */
export function mountCareerStory(root, { career, scope, params, host }) {
  host = host ?? root;
  const state = { tab: params?.tab === "chapters" ? "chapters" : "arcs", type: "all", season: "all", narrating: null };
  let view = null;

  const paint = () => {
    if (!scope.isActive() || !view) return;
    root.innerHTML = renderView(view, state);
    if (params?.arc) {
      const el = document.getElementById(`arc-${params.arc}`);
      if (el) {
        el.scrollIntoView({ block: "center" });
        el.classList.add("is-focus");
      }
      params.arc = null;
    }
  };

  const load = async () => {
    root.classList.add("is-refreshing");
    try {
      view = await fetchStory(career);
      paint();
    } catch (error) {
      if (scope.isActive()) root.innerHTML = errorState(error.message || "No se pudo cargar la historia de la carrera.");
    } finally {
      root.classList.remove("is-refreshing");
    }
  };

  host?.addEventListener("change", (event) => {
    if (!scope.isActive() || !event.target.matches("[data-cs-season]")) return;
    state.season = event.target.value;
    paint();
  });

  host?.addEventListener("click", async (event) => {
    if (!scope.isActive()) return;
    const b = event.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-cs-add-event")) return openEventDialog(career, { onSaved: () => load() });
    if (b.dataset.csTab) {
      state.tab = b.dataset.csTab;
      return paint();
    }
    if (b.dataset.csType) {
      state.type = b.dataset.csType;
      return paint();
    }
    if (b.dataset.csMsg) {
      window.location.hash = `/section?${new URLSearchParams({ id: "inbox", msg: b.dataset.csMsg })}`;
      return;
    }
    if (b.dataset.csEvent) {
      let fields = {};
      try {
        fields = JSON.parse(b.dataset.csFields || "{}");
      } catch {
        fields = {};
      }
      return openEventDialog(career, { type: b.dataset.csEvent, fields, onSaved: () => load() });
    }
    if (b.dataset.csFollow) {
      const arc = view.arcs.find((a) => a.id === b.dataset.csFollow);
      b.disabled = true;
      try {
        view = await postStory(career, arc?.followed ? "unfollow" : "follow", { arcId: b.dataset.csFollow });
        paint();
        toast(arc?.followed ? "Ya no sigues este arco." : "Siguiendo: lo verás destacado en Inicio.");
      } catch (error) {
        b.disabled = false;
        window.alert(error.message || "No se pudo guardar.");
      }
      return;
    }
    if (b.dataset.csCancel) {
      if (!window.confirm("¿Cancelar esta promesa? No tendrá premio ni castigo y quedará en el historial como cancelada.")) return;
      b.disabled = true;
      try {
        await postInbox(career, "promise_cancel", { promiseId: b.dataset.csCancel });
        await load();
        toast("Promesa cancelada.");
      } catch (error) {
        b.disabled = false;
        window.alert(error.message || "No se pudo cancelar la promesa.");
      }
      return;
    }
    if (b.dataset.csNarrate) {
      const id = b.dataset.csNarrate;
      const ch = view.chapters.find((c) => c.id === id);
      state.narrating = id;
      paint();
      try {
        view = await postStory(career, "narrate", { chapterId: id, force: Boolean(ch?.chronicle) });
      } catch (error) {
        window.alert(error.message || "No se pudo narrar el capítulo.");
      } finally {
        state.narrating = null;
        paint();
      }
    }
  });

  load();
}
