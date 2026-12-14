import { askCareerChat, clearCareerChat, fetchCareerChat, fetchGenAiStatus } from "../api.js";
import { escapeHtml, icon } from "../ui.js";

/*
 * Chat de la carrera: panel flotante, disponible en todas las secciones, para preguntar lo
 * que va pasando en la partida («¿por qué no cumplo este objetivo?», «¿qué significa esta
 * regla?»). Responde la IA local con los datos de la partida; sin IA, el backend contesta
 * con un aviso y los datos que encajan con la pregunta. La conversación se guarda en la partida.
 */

const SUGGESTIONS = [
  "¿Qué objetivos de la junta tengo en peligro?",
  "¿Estoy rompiendo alguna regla?",
  "¿Cuánto me queda para fichar?",
  "Explícame la regla de jerarquía salarial",
];

const keyOf = (career) => `${career.edition}|${career.team}|${career.profileId ?? "default"}`;

function renderMessage(message) {
  if (message.role === "user") {
    return `<div class="chat-msg chat-user"><p>${escapeHtml(message.text)}</p></div>`;
  }
  const facts = message.facts?.length ? `<ul class="chat-facts">${message.facts.map((f) => `<li>${escapeHtml(f)}</li>`).join("")}</ul>` : "";
  return `<div class="chat-msg chat-bot${message.offline ? " is-offline" : ""}"><p>${escapeHtml(message.text)}</p>${facts}</div>`;
}

export function initCareerChat(career) {
  const shell = document.getElementById("app-shell");
  if (!shell) return;
  const key = keyOf(career);
  const existing = document.getElementById("career-chat");
  if (existing?.getAttribute("data-career") === key) return;
  existing?.remove();

  shell.insertAdjacentHTML(
    "beforeend",
    `<div id="career-chat" class="career-chat" data-career="${escapeHtml(key)}">
      <button type="button" class="chat-launcher" data-chat-toggle aria-expanded="false" title="Pregunta lo que te pasa en la carrera">
        ${icon("spark", "icon-inline")}<span>Preguntar</span>
      </button>
      <section class="chat-panel" role="dialog" aria-label="Chat de la carrera" hidden>
        <header class="chat-head">
          <div>
            <strong>Pregunta sobre tu carrera</strong>
            <span class="chat-status muted small" data-chat-status>Comprobando la IA…</span>
          </div>
          <div class="chat-head-actions">
            <button type="button" class="btn-link" data-chat-clear title="Borrar la conversación">Borrar</button>
            <button type="button" class="chat-close" data-chat-toggle aria-label="Cerrar">×</button>
          </div>
        </header>
        <div class="chat-log" data-chat-log aria-live="polite"></div>
        <form class="chat-form" data-chat-form>
          <textarea rows="2" maxlength="500" placeholder="Ej.: ¿Por qué no he cumplido el objetivo de cantera?" data-chat-input></textarea>
          <button type="submit" class="btn btn-primary" data-chat-send>Enviar</button>
        </form>
      </section>
    </div>`,
  );

  const root = document.getElementById("career-chat");
  const panel = root.querySelector(".chat-panel");
  const log = root.querySelector("[data-chat-log]");
  const form = root.querySelector("[data-chat-form]");
  const input = root.querySelector("[data-chat-input]");
  const send = root.querySelector("[data-chat-send]");
  const statusLine = root.querySelector("[data-chat-status]");
  const launcher = root.querySelector(".chat-launcher");

  let messages = [];
  let loaded = false;
  let busy = false;

  const paint = () => {
    const thinking = busy
      ? `<div class="chat-msg chat-bot chat-thinking"><span class="spinner"></span> Pensando… con la IA local puede tardar 1-2 minutos.</div>`
      : "";
    const empty = !messages.length && !busy
      ? `<div class="chat-empty">
          <p class="muted small">Pregunta lo que te vaya pasando: un objetivo que falla, una regla que no entiendes, si puedes fichar… Respondo con los datos de tu partida.</p>
          <div class="chat-suggestions">${SUGGESTIONS.map((s) => `<button type="button" class="chat-chip" data-chat-suggest>${escapeHtml(s)}</button>`).join("")}</div>
        </div>`
      : "";
    log.innerHTML = empty + messages.map(renderMessage).join("") + thinking;
    log.scrollTop = log.scrollHeight;
    log.querySelectorAll("[data-chat-suggest]").forEach((btn) => btn.addEventListener("click", () => ask(btn.textContent)));
    send.disabled = busy;
  };

  const ask = async (text) => {
    const question = String(text ?? "").trim();
    if (!question || busy) return;
    busy = true;
    messages = [...messages, { role: "user", text: question }];
    input.value = "";
    paint();
    try {
      const result = await askCareerChat(career, question);
      messages = result.messages ?? [...messages, result.reply];
    } catch (error) {
      messages = [...messages, { role: "assistant", offline: true, text: error?.message ?? "No se pudo enviar la pregunta." }];
    } finally {
      busy = false;
      if (document.getElementById("career-chat") === root) paint();
    }
  };

  const open = async () => {
    panel.hidden = false;
    launcher.setAttribute("aria-expanded", "true");
    root.classList.add("is-open");
    input.focus();
    if (!loaded) {
      loaded = true;
      paint();
      fetchCareerChat(career)
        .then((payload) => {
          if (!busy) {
            messages = payload.messages ?? [];
            paint();
          }
        })
        .catch(() => {});
    }
    fetchGenAiStatus()
      .then((status) => {
        statusLine.textContent = status.available && status.modelReady
          ? `IA local lista · ${status.model}`
          : "IA no disponible: respondo solo con los datos de tu partida";
      })
      .catch(() => {
        statusLine.textContent = "No se pudo comprobar la IA";
      });
  };

  const close = () => {
    panel.hidden = true;
    launcher.setAttribute("aria-expanded", "false");
    root.classList.remove("is-open");
  };

  root.querySelectorAll("[data-chat-toggle]").forEach((btn) => btn.addEventListener("click", () => (panel.hidden ? open() : close())));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    ask(input.value);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      ask(input.value);
    }
    if (event.key === "Escape") close();
  });
  root.querySelector("[data-chat-clear]").addEventListener("click", async () => {
    if (busy) return;
    try {
      await clearCareerChat(career);
      messages = [];
      paint();
    } catch {
      // Si falla, la conversación sigue como estaba.
    }
  });
}
