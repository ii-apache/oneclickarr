// Apps that are being installed: one small line for all of them, and a window with the order.
import { ask, h, icon, logo, morph, pressed, toast } from "/ui.js";
import { desk, refresh } from "/app.js";

const doing = (l, spec) => (l.percent === 100 ? "Unpacking" : (l.step?.text || "Getting ready").replace(`Downloading ${spec.name}`, "Downloading").replace(spec.name, "it"));
const some = (n) => (n === 1 ? "1 app" : `${n} apps`);
const going = (j) => ["running", "waiting"].includes(j.state);
// Belongs to the line: an installation, or a plugin that waits for its app
export const inLine = (j) => going(j) && Boolean(j.left || (j.plugin && j.state === "waiting"));

// Where the line is right now, or null when nothing is being installed
export function theLine() {
  const jobs = desk.state.jobs.filter((j) => going(j) && j.left);
  if (!jobs.length) return null;
  const job = jobs.find((j) => j.state === "running"), app = job?.app || null, step = job?.steps.at(-1);
  const waits = jobs.flatMap((j) => j.left).filter((a) => a !== app), held = Boolean(desk.state.held);
  const spec = desk.catalog.apps[app || waits[0] || job?.apps.at(-1)], percent = step?.state === "now" && step.percent > 0 ? step.percent : null;
  const title = held && !job ? "Installing is paused" : app ? `Installing ${desk.catalog.apps[app].name}` : job ? "Finishing the setup" : "Getting the next app ready";
  const now = held && !job ? null : held ? "Pauses after this step" : app && step ? doing({ step, percent }, spec) : step?.text || null;
  return { job, app, step, waits, held, spec, percent, title, text: [now, waits.length && `${some(waits.length)} ${now ? "more " : ""}${held && !job ? "waiting" : "in line"}`].filter(Boolean).join(", ") };
}
export const waitsFor = (id) => Boolean(theLine()?.waits.includes(id));

const act = (what, app) => async () => { await ask("line", { what, app }); await refresh(); };
export const holdButton = (l, small) => !desk.state.look_only && h("button", { class: small ? "get" : null, onclick: pressed(null, act(l.held ? "go" : "hold")) }, icon(l.held ? "play" : "pause"), l.held ? "Go on" : "Pause");
export const seeButton = (small) => h("button", { class: small ? "get" : null, onclick: showLine }, "See all");
const bar = (l) => l.percent && h("div", { class: "meter" }, h("i", { style: { width: `${l.percent}%` } }));

// On every page except Status, where it is a notice
export function lineCard() {
  const l = theLine();
  return l && h("div", { class: "card queue" }, h("div", { class: "row wrap" }, logo(l.spec), h("div", { class: "tight grow" }, h("h3", {}, l.title), h("p", { class: "dim small" }, l.text)), l.percent > 0 && l.percent < 100 && h("b", { class: "nums" }, `${l.percent}%`), h("div", { class: "row" }, holdButton(l, true), seeButton(true))), bar(l));
}
// On the page of an app that waits
export function waitCard(id) {
  const l = theLine(), at = l.waits.indexOf(id);
  return h("div", { class: "card queue" }, h("div", { class: "row wrap" }, h("div", { class: "tight grow" }, h("h3", {}, l.held ? "Installing is paused" : at ? `${at} ${at === 1 ? "app comes" : "apps come"} before this one` : "This one comes next"), h("p", { class: "dim small" }, l.app ? `Now: ${desk.catalog.apps[l.app].name}` : "It installs by itself.")),
    !desk.state.look_only && h("div", { class: "row" }, h("button", { class: "get", onclick: pressed(null, act("now", id)) }, icon("play"), "Install now"), h("button", { class: "get", onclick: pressed(null, act("out", id)) }, icon("x"), "Take out"))));
}

function showLine() {
  const list = h("div", { class: "lines queue-list" }), top = h("div", { class: "tight grow" }), foot = h("div", { class: "row wrap" }), wrong = h("div", {}), off = desk.state.look_only;
  const box = h("dialog", { "aria-label": "Installing", class: "queue-box", onclick: (e) => { if (e.target === box) close(); } }, h("div", { class: "stack" }, h("div", { class: "row" }, top, h("button", { class: "icon", "aria-label": "Close", onclick: () => close() }, icon("x"))), list, wrong, foot));
  const press = (what, a) => pressed(null, async () => { await act(what, a)(); draw(); }, wrong);
  const row = (a, l, n) => {
    const spec = desk.catalog.apps[a], here = n < 0, set = here && l.job.phase !== "download";
    return h("div", { class: "row", "data-key": a }, logo(spec), h("div", { class: "tight grow" }, h("b", {}, spec.name), h("p", { class: "dim small" }, here ? doing(l, spec) + (l.percent && l.percent < 100 ? `, ${l.percent}%` : "") : spec.download.replace(/^about (.)/, (_, c) => c.toUpperCase())), here && bar(l)),
      !here && !off && h("button", { class: "get", title: "Install this one now", "aria-label": `Install ${spec.name} now`, onclick: press("now", a) }, "Now"),
      !here && !off && (n > 0 ? h("button", { class: "icon", title: "Put it next", "aria-label": `Put ${spec.name} next`, onclick: press("next", a) }, icon("arrow-up")) : h("span", { class: "gap" })),
      !off && !set && h("button", { class: "icon", title: "Take it out", "aria-label": `Take ${spec.name} out`, onclick: press("out", a) }, icon("x")));
  };
  let last = null;
  const draw = () => {
    const l = theLine();
    if (!l) { close(); return toast("Everything in the line is installed"); }
    last = desk.state;
    morph(top, h("div", { class: "tight grow" }, h("h2", {}, l.held ? "Paused" : "Installing"), h("p", { class: "dim small" }, l.held && l.job ? "It pauses as soon as this step is done." : l.held ? "Nothing is downloaded until you press Go on." : l.app ? "“Now” stops the download that is running and puts that app back in the line." : l.text || "One moment.")));
    morph(list, h("div", { class: "lines queue-list" }, l.app && row(l.app, l, -1), l.waits.map((a, n) => row(a, l, n))));
    morph(foot, h("div", { class: "row wrap" }, holdButton(l), l.waits.length > 1 && !off && h("button", { class: "end", onclick: press("clear") }, "Take all out")));
  };
  const beat = setInterval(() => { if (!box.isConnected) clearInterval(beat); else if (last !== desk.state) draw(); }, 400);
  const close = () => { clearInterval(beat); if (box.open) box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  draw();
  if (box.isConnected) box.showModal();
}
