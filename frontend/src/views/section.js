import { findSection, findSetupAction } from "../config.js";
import { renderClubArchive, bindClubArchive } from "./club-archive.js";
import { renderClubContext, bindClubContext } from "./club-context.js";
import { renderObjectivesMatches, bindObjectivesMatches } from "./objectives-matches.js";
import { renderJournal, bindJournal } from "./journal.js";
import { renderRosterTools, bindRosterTools } from "./roster-tools.fixed.js";
import { renderAiLab, bindAiLab } from "./ai-lab.js";
import { renderAiTools, bindAiTools } from "./ai-tools.js";
import { renderSquadInfo, bindSquadInfo } from "./squad-info.js";
import { renderRealism, bindRealism } from "./realism.js";
import { renderSquadEditor, bindSquadEditor } from "./squad-editor.js";
import { renderSummary, bindSummary } from "./summary.js";
import { renderGameContext, bindGameContext } from "./game-context.js";
import { renderAcademy, bindAcademy } from "./academy.js";
import { renderInbox, bindInbox } from "./inbox.js";

const sectionRenderers = {
  "club-archive": renderClubArchive,
  "club-context": renderClubContext,
  "objectives-matches": renderObjectivesMatches,
  "roster-tools": renderRosterTools,
  "squad-info": renderSquadInfo,
  journal: renderJournal,
  "ai-lab": renderAiLab,
  "ai-tools": renderAiTools,
  realism: renderRealism,
  "squad-editor": renderSquadEditor,
  summary: renderSummary,
  "game-context": renderGameContext,
  academy: renderAcademy,
  inbox: renderInbox,
};

const sectionBinders = {
  "club-archive": bindClubArchive,
  "club-context": bindClubContext,
  "objectives-matches": bindObjectivesMatches,
  "roster-tools": bindRosterTools,
  "squad-info": bindSquadInfo,
  journal: bindJournal,
  "ai-lab": bindAiLab,
  "ai-tools": bindAiTools,
  realism: bindRealism,
  "squad-editor": bindSquadEditor,
  summary: bindSummary,
  "game-context": bindGameContext,
  academy: bindAcademy,
  inbox: bindInbox,
};

// El Despacho IA pasó a Mercado (Ojeador, Director deportivo e Informe de fichaje).
// La Historia de la carrera es una sección de Contexto de la partida (se conservan arc y tab).
const MOVED = {
  // La página Plantilla es ahora la primera pestaña del Editor de plantilla y ventana.
  "squad-info": () => ({ id: "squad-editor", tab: "plantilla" }),
  "ai-lab": (params) => ({ id: "roster-tools", pane: `ai-${["director", "informe"].includes(params.tool) ? params.tool : "ojeador"}` }),
  journal: (params) => ({ id: "game-context", pane: "gctx-story", ...(params.arc ? { arc: params.arc } : {}), ...(params.tab ? { tab: params.tab } : {}) }),
};

export async function renderSection(ctx) {
  // Resumen ya no es una sección del menú: vive como pestaña del Mapa del club.
  if (ctx.params.id === "summary") {
    history.replaceState(null, "", "#/map?tab=resumen");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    return { html: "" };
  }
  if (MOVED[ctx.params.id]) {
    const params = MOVED[ctx.params.id](ctx.params);
    Object.assign(ctx.params, params);
    history.replaceState(null, "", `#/section?${new URLSearchParams(params)}`);
  }
  const section = findSection(ctx.config, ctx.params.id);
  const setupAction = findSetupAction(ctx.config, ctx.params.id);
  const item = section ?? setupAction;

  if (!item) {
    return { html: `
      <div class="page section-page">
        <div class="panel panel-empty">
          <h2>Sección no encontrada</h2>
          <p>Esta vista no está configurada.</p>
          <button type="button" class="btn btn-primary" data-nav="home">Volver al inicio</button>
        </div>
      </div>
    ` };
  }

  const renderer = sectionRenderers[item.id];
  if (renderer) {
    const html = await renderer({ ...ctx, item });
    return { html, itemId: item.id };
  }

  return { html: `
    <div class="page section-page">
      <div class="panel panel-empty">
        <h2>Sección no encontrada</h2>
        <p>Esta vista no está configurada.</p>
        <button type="button" class="btn btn-primary" data-nav="home">Volver al inicio</button>
      </div>
    </div>
  ` };
}

export function bindSection(ctx, itemId) {
  const binder = sectionBinders[itemId];
  if (binder) binder(ctx);
}
