import { fetchAiBackground, fetchChallengeSummary, fetchGenAiStatus, fetchStory, fetchTransferReports, saveGenAiModel } from "../api.js";
import { escapeHtml } from "../ui.js";
import { tag, toast } from "../ui/components.js";
import { openFeature } from "../ui/feature-finder.js";
import { renderSectionShell } from "./section-shell.js";

/*
 * Herramientas de IA: acceso directo a todo lo que hace la IA local, con el estado de cada parte,
 * la conexión con Ollama y el modelo que se usa. Aquí no se genera nada: cada acceso abre su
 * pantalla (las rutas están en ui/feature-finder.js, por `key`) y allí se lanza la IA.
 */

const TOOLS = [
  { key: "ai-ojeador", title: "Ojeador", text: "Informe de un jugador: fortalezas, riesgos, encaje y cómo negociar.", where: "Mercado" },
  { key: "ai-director", title: "Director deportivo", text: "Plan de fichajes y salidas. Sin IA, sale un plan automático.", where: "Mercado" },
  { key: "ai-informe", title: "Informe de fichaje", text: "Qué opina el club de tu preselección. Sin IA, evaluación automática.", where: "Mercado" },
  { key: "ai-reto", title: "Resumen de tu reto", text: "Qué tipo de partida forman tus reglas y cómo afrontarla.", where: "Reglas" },
  { key: "ai-capitulo", title: "Narrar capítulo", text: "Crónica de un tramo ya cerrado de la temporada.", where: "Contexto de la partida" },
  { key: "chat", title: "Preguntar", text: "Chat sobre tu carrera. Sin IA, responde solo con los datos.", where: "Toda la app" },
];

const day = (iso) => new Date(iso).toLocaleDateString("es-ES", { day: "numeric", month: "short" });
const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;

/** Estado de algo generado: sin usar, al día o desactualizado. */
function generated(at, stale) {
  if (!at) return tag("Sin usar");
  return stale ? tag(`Desactualizado · ${day(at)}`, "warn") : tag(`Al día · ${day(at)}`, "ok");
}

/** El Director guarda por separado el plan con IA y el automático: cuenta el último. */
function directorState(meta) {
  const last = [meta.director, meta.director_auto].filter((m) => m?.generatedAt).sort((a, b) => b.generatedAt.localeCompare(a.generatedAt))[0];
  return generated(last?.generatedAt, last?.stale);
}

function reportsState(reports) {
  if (!reports.length) return tag("Sin usar");
  const stale = reports.filter((r) => r.stale).length;
  return tag(count(reports.length, "informe guardado", "informes guardados"), stale ? "" : "ok") + (stale ? ` ${tag(count(stale, "desactualizado", "desactualizados"), "warn")}` : "");
}

function chaptersState(chapters) {
  const closed = chapters.filter((c) => !c.current);
  if (!closed.length) return tag("Aún no hay capítulos cerrados");
  const pending = closed.filter((c) => !c.chronicle).length;
  return pending ? tag(count(pending, "capítulo sin narrar", "capítulos sin narrar"), "info") : tag("Todos narrados", "ok");
}

function renderConnection(status) {
  const models = status.models ?? [];
  let tone = "ok";
  let title = "Ollama conectado";
  let detail = `${count(models.length, "modelo instalado", "modelos instalados")}. El que elijas se usa en todas las funciones de IA.`;
  if (!status.available) {
    tone = "off";
    title = "Sin conexión con Ollama";
    detail = "Abre Ollama y pulsa «Comprobar». El resto de la app funciona sin IA.";
  } else if (!models.length) {
    tone = "warn";
    title = "Ollama conectado, sin modelos";
    detail = `Instala uno desde la terminal con: ollama pull ${status.model}`;
  } else if (!status.modelReady) {
    tone = "warn";
    title = `Falta el modelo ${status.model}`;
    detail = "Elige uno de los que tienes instalados.";
  }
  const options = [
    ...(status.modelReady ? [] : [`<option value="" selected disabled>${models.length ? "Elige un modelo" : "Ninguno disponible"}</option>`]),
    ...models.map((m) => `<option value="${escapeHtml(m)}"${status.modelReady && m === status.model ? " selected" : ""}>${escapeHtml(m)}</option>`),
  ].join("");
  return `
    <p class="ait-status"><strong><span class="ait-dot is-${tone}" aria-hidden="true"></span>${escapeHtml(title)}</strong><span class="muted small">${escapeHtml(detail)}</span></p>
    <label class="ait-model">Modelo <select id="ai-model"${models.length ? "" : " disabled"}>${options}</select></label>
    <button type="button" class="btn btn-ghost" data-ai-check>Comprobar</button>`;
}

export async function renderAiTools({ career }) {
  return renderSectionShell({
    career,
    title: "Herramientas de IA",
    description: "Todo lo que puedes hacer con la IA local. Nada se ejecuta solo: elige una herramienta y lánzala en su pantalla.",
    content: `
      <section class="card ait-connection" id="ai-connection" aria-live="polite"><p class="muted">Comprobando la conexión con Ollama…</p></section>
      <div class="ait-grid">${TOOLS.map(
        (t) => `
        <button type="button" class="card ait-tool" data-ai-open="${t.key}">
          <strong>${escapeHtml(t.title)}</strong>
          <span class="muted small">${escapeHtml(t.text)}</span>
          <span class="ait-foot"><span class="muted small">${escapeHtml(t.where)}</span><span data-ai-state="${t.key}"></span></span>
        </button>`,
      ).join("")}</div>`,
  });
}

export function bindAiTools({ career, scope }) {
  const box = document.getElementById("ai-connection");
  if (!box) return;

  const check = async () => {
    const button = box.querySelector("[data-ai-check]");
    if (button) {
      button.disabled = true;
      button.textContent = "Comprobando…";
    }
    let status;
    try {
      status = await fetchGenAiStatus();
    } catch (error) {
      if (!scope.isActive()) return;
      box.innerHTML = `<p class="ait-status"><strong>No se pudo comprobar la conexión</strong><span class="muted small">${escapeHtml(error.message)}</span></p>
        <button type="button" class="btn btn-ghost" data-ai-check>Comprobar</button>`;
      return;
    }
    if (scope.isActive()) box.innerHTML = renderConnection(status);
  };

  box.addEventListener("click", (event) => {
    if (event.target.closest("[data-ai-check]")) check();
  });
  box.addEventListener("change", async (event) => {
    if (event.target.id !== "ai-model") return;
    event.target.disabled = true;
    try {
      const status = await saveGenAiModel(event.target.value);
      toast(`La IA usará ${escapeHtml(status.model)}.`, "ok");
      if (scope.isActive()) box.innerHTML = renderConnection(status);
    } catch (error) {
      toast(escapeHtml(error.message || "No se pudo cambiar el modelo."), "bad");
      if (scope.isActive()) check();
    }
  });

  document.querySelectorAll("[data-ai-open]").forEach((button) =>
    button.addEventListener("click", () => {
      const key = button.getAttribute("data-ai-open");
      if (key !== "chat") openFeature(key);
      else if (!document.querySelector("#career-chat.is-open")) document.querySelector(".chat-launcher")?.click();
    }),
  );

  // Cada estado se pide por su lado: si uno falla, su acceso sigue valiendo sin etiqueta.
  const state = (key, html) => {
    const slot = scope.isActive() && document.querySelector(`[data-ai-state="${key}"]`);
    if (slot) slot.innerHTML = html;
  };
  const ignore = () => {};
  check();
  fetchAiBackground(career)
    .then(({ meta = {} }) => {
      state("ai-ojeador", generated(meta.ojeador?.generatedAt, meta.ojeador?.stale));
      state("ai-director", directorState(meta));
    })
    .catch(ignore);
  fetchTransferReports(career).then((r) => state("ai-informe", reportsState(r.reports ?? []))).catch(ignore);
  fetchChallengeSummary(career).then((r) => state("ai-reto", generated(r.generatedAt, r.stale))).catch(ignore);
  fetchStory(career).then((r) => state("ai-capitulo", chaptersState(r.chapters ?? []))).catch(ignore);
}
