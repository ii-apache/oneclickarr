// Boxes on the Status page that come with an app: Coming up, Downloads, Requests and Watching now. Several apps can fill one.
import { ask, h, logo, pressed } from "/ui.js";
import { appUrl, desk, refresh } from "/app.js";

// All rows for one box, each with the app that told it. null when no installed app fills this box
function rowsOf(box) {
  const from = Object.entries(desk.state.apps).filter(([, own]) => own.brings?.box === box && own.state === "running");
  return from.length ? from.flatMap(([app, own]) => own.brings.rows.map((r) => ({ ...r, app }))) : null;
}
// A date without an hour is the same day everywhere, so it is not moved into this time zone
const spot = (r) => { const d = new Date(r.when * 1000); return r.date ? new Date(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) : d; };
function dayName(d) {
  const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()), days = Math.round((start(d) - start(new Date())) / 86400000);
  return days === 0 ? "Today" : days === 1 ? "Tomorrow" : days === -1 ? "Yesterday" : d.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
}
const pill = (r) => r.word && h("span", { class: `pill${{ running: " good", problem: " bad" }[r.state] || ""}` }, r.word);
const names = (r) => h("div", { class: "tight grow" }, h("h3", {}, r.name), r.text && h("p", { class: "dim small" }, r.text));
const small = (app) => { const el = logo(desk.catalog.apps[app]); el.title = desk.catalog.apps[app].name; return el; };
const card = (title, end, ...rows) => h("div", { class: "card panel" }, h("div", { class: "row" }, h("h2", { class: "grow" }, title), end), h("div", { class: "rows brought" }, rows));
const more = (app, word) => { const url = appUrl(app); return url && h("a", { class: "small", href: url, target: "_blank", rel: "noreferrer" }, word || `Open ${desk.catalog.apps[app].name}`); };

function soon(rows) {
  const days = new Map();
  for (const r of rows.sort((a, b) => spot(a) - spot(b))) { const d = dayName(spot(r)); if (!days.has(d)) days.set(d, []); days.get(d).push(r); }
  return card("Coming up", null, ...[...days].flatMap(([d, list]) => [h("h4", {}, d), ...list.map((r) => h("div", {}, small(r.app), names(r), pill(r) || (!r.date && h("span", { class: "dim small nums" }, spot(r).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })))))]));
}
const bar = (r) => r.part !== undefined && h("div", { class: "meter", role: "progressbar", "aria-label": r.name, "aria-valuenow": Math.round(r.part * 100), "aria-valuemin": 0, "aria-valuemax": 100 }, h("i", { style: { width: `${Math.round(r.part * 100)}%` } }));
const loads = (rows) => card("Downloads", null, ...rows.map((r) => h("div", { "data-key": `${r.app} ${r.key || r.name}` }, small(r.app), h("div", { class: "tight grow" }, h("h3", { class: "file" }, r.name), h("p", { class: "dim small" }, r.text), bar(r)), pill(r) || h("span", { class: "dim small nums" }, `${Math.round(r.part * 100)}%`))));
const watching = (rows) => card("Watching now", null, ...rows.map((r) => h("div", { "data-key": `${r.app} ${r.key || r.name}` }, small(r.app), h("div", { class: "tight grow" }, h("h3", {}, r.name), h("p", { class: "dim small" }, r.text), bar(r)), pill(r))));
function asked(rows) {
  const say = (r, yes) => { const b = h("button", { class: yes ? "main" : null, "data-id": r.id, "aria-label": `${yes ? "Yes to" : "No to"} ${r.name}` }, yes ? "Yes" : "No"); b.addEventListener("click", pressed(b, async () => { await ask("request", { id: r.id, yes }); await refresh(); })); return b; };
  return card("Requests", more(rows[0].app), ...rows.sort((a, b) => (b.id !== undefined) - (a.id !== undefined)).map((r) => h("div", {}, names(r), r.id !== undefined && !desk.state.look_only ? h("div", { class: "row yesno" }, say(r, false), say(r, true)) : pill(r))));
}
const BOXES = [["asked", "Requests", asked, "inbox", "#7b5cc4"], ["watching", "Watching now", watching, "monitor-play", "#8944ab"], ["loads", "Downloads", loads, "download", "#b8860b"], ["soon", "Coming up", soon, "calendar-days", "#1d6fd1"]];
// Only boxes that have something to tell
export const broughtBoxes = (w) => BOXES.map(([id, title, draw, i, color]) => { const rows = rowsOf(id); return rows?.length > 0 && { id, title, w, look: { icon: i, color }, el: () => draw(rowsOf(id) || []) }; }).filter(Boolean);
export const waiting = () => (rowsOf("asked") || []).filter((r) => r.id !== undefined).length;
