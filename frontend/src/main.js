import { runBootstrap } from "./bootstrap.js";
import { startRouter } from "./router.js";
import { initPlayerDetail } from "./ui/player-detail.js";
import "./styles.css";
import "./panels.css";
import "./everyday-tools.css";

async function boot() {
  await runBootstrap();
  initPlayerDetail();
  startRouter();
}

boot();
