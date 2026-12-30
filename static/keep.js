// History with undo, the trash, what takes up space, the look around, and other computers.
import { ableCard } from "/able.js";
import { ago, ask, back, h, icon, logo, pressed, send, size, sure, sureWithPassword, tabs, toast } from "/ui.js";
import { desk, jobs, refresh, start } from "/app.js";

const nameOf = (a) => desk.catalog.apps[a].name;
const list = (names) => names.join(", ").replace(/, ([^,]*)$/, " and $1");
const when = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const day = (t) => { const d = new Date(t * 1000), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000); return days === 0 ? "Today" : days === 1 ? "Yesterday" : d.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" }); };
const LOOK = { install: ["download", "#1d6fd1"], change: ["settings", "#6b7280"], care: ["settings", "#6b7280"], settings: ["settings", "#6b7280"], remove: ["package-open", "#8a6d1d"], delete: ["trash-2", "#c4231b"], update: ["refresh-cw", "#0f766e"], plugin: ["puzzle", "#8944ab"], bring: ["plug", "#248a3d"] };
const DONE = { Installing: "Installed", Updating: "Updated", Deleting: "Deleted", Changing: "Changed", Removing: "Removed", Fixing: "Looked after", Adding: "Added", Saving: "Saved", Connecting: "Connected", Restarting: "Started again", Starting: "Started", Stopping: "Stopped", Testing: "Tested", Taking: "Took", Setting: "Set", Bringing: "Brought", Backing: "Backed", Getting: "Got", Looking: "Looked", Using: "Used", Telling: "Told", Switching: "Switched", Trying: "Tried" };
const told = (e) => { const undo = e.title.startsWith("Undoing: "), [first, ...rest] = e.title.replace("Undoing: ", "").split(" "); const text = [e.ok ? DONE[first] || first : first, ...rest].join(" "); return undo ? `Undone: ${e.title.slice(9, 10).toLowerCase()}${e.title.slice(10)}` : text; };
const ASKS = {
  install: (n) => [`Remove ${n} again?`, "Its settings are kept for later. Your movies and other files stay."], change: (n) => [`Go back to the old settings of ${n}?`, "The app starts again with them."], remove: (n) => [`Install ${n} again?`, "It comes back with the settings it had."], delete: (n) => [`Bring ${n} back?`, "It comes out of the trash with everything it had, and is connected to your other apps again."],
  update: (n) => [`Go back to the old ${n}?`, `The version and the settings from just before the update come back. What changed in ${n} since then, for example what was watched, is lost.`], plugin: () => ["Undo this?", "The app may start again for a moment."], bring: (n) => [`Let go of ${n}?`, "It goes on running exactly like now, without OneClickarr."], care: () => ["Go back to the old setting?", ""], settings: () => ["Go back to the old name, address and time zone?", ""],
};

export function historyPage() {
  let entries = null, shown = 40;
  const body = h("div", { class: "stack", style: { gap: "28px" } });
  const undo = (e) => async () => {
    const [title, text] = ASKS[e.kind](e.app && nameOf(e.app));
    if (!(await sure(title, text, "Undo"))) return;
    const got = await ask("history", { what: "undo", id: e.id });
    if (got.said) toast(got.said);
    await refresh(true);
    await load();
  };
  const row = (e) => { const [i, color] = LOOK[e.kind] || (e.title.startsWith("Undoing") ? ["undo-2", "#5b6472"] : e.title.startsWith("Fixing") ? ["wrench", "#5b6472"] : ["activity", "#5b6472"]); return h("div", {}, e.app ? logo(desk.catalog.apps[e.app]) : logo({ icon: e.ok ? i : "circle-alert", color: e.ok ? color : "#8a3b2f" }), h("div", { class: "tight grow" }, h("h3", {}, told(e)), h("p", { class: `small ${e.ok ? "dim" : "bad"}` }, [when(e.when), e.by && `by ${e.by}`, !e.ok && (e.error || "Did not work"), e.undone && "Undone", e.why].filter(Boolean).join(". "))), e.can && h("button", { "aria-label": `Undo: ${e.title}`, onclick: pressed(null, undo(e)) }, icon("undo-2"), "Undo")); };
  const trashRow = (t) => h("div", { class: "trashed" }, logo(desk.catalog.apps[t.app]), h("div", { class: "tight grow" }, h("h3", {}, nameOf(t.app)), h("p", { class: "dim small" }, `Deleted ${day(t.when).toLowerCase()}. Kept for ${Math.max(1, Math.ceil((t.until - Date.now() / 1000) / 86400))} more days`)),
    h("button", { "aria-label": `Bring back ${nameOf(t.app)}`, onclick: pressed(null, async () => { await start("trash", { what: "restore", id: t.id }); }) }, "Bring back"),
    h("button", { class: "icon danger", "aria-label": `Delete ${nameOf(t.app)} for good`, onclick: () => sureWithPassword(`Delete ${nameOf(t.app)} for good?`, ["Its settings, accounts and lists can't be brought back after this."], "Delete for good", async (password) => { await send("/api/delete", { trash: t.id, password }); await refresh(true); draw(); }) }, icon("trash-2")));
  const draw = () => {
    const trash = desk.state.trash, days = new Map();
    for (const e of (entries || []).slice(0, shown)) { const d = day(e.when); days.set(d, [...(days.get(d) || []), e]); }
    body.replaceChildren(...[...jobs().slice(0, 2),
      trash.length > 0 && h("section", {}, h("h2", {}, "Trash"), h("div", { class: "card" }, h("div", { class: "list" }, trash.map(trashRow)))),
      !entries ? h("p", { class: "dim" }, "One moment") : !desk.state.care.history.on && !entries.length ? h("div", { class: "note" }, icon("info"), h("div", {}, "The history is switched off. ", h("a", { href: "#/settings/safety" }, "Switch it on"))) : !entries.length ? h("div", { class: "card empty" }, icon("undo-2"), h("p", { class: "dim" }, "Nothing was changed yet.")) : null,
      ...[...days].map(([d, some]) => h("section", {}, h("h2", {}, d), h("div", { class: "card" }, h("div", { class: "list" }, some.map(row))))),
      entries?.length > shown && h("div", {}, h("button", { onclick: () => { shown += 60; draw(); } }, "Show older ones"))].filter(Boolean));
  };
  const load = async () => { entries = (await ask("history")).entries; draw(); };
  let mark = "";
  const main = h("main", { class: "narrow" }, backTabs("#/history"), h("div", { class: "head" }, h("h1", {}, "History"), h("p", {}, "What was changed on this server, by you or by itself, and a way back.")), body);
  draw();
  load().catch((e) => toast(e.message));
  return { main, draw: () => { const now = desk.state.jobs.map((j) => j.id + j.state).join(); if (now !== mark) load().catch(() => {}); else if (!root().querySelector("dialog")) draw(); mark = now; } };
}
const root = () => document.getElementById("app");
// Both bring something back, so they stand next to each other
export const backTabs = (now) => tabs("Bring things back", now, [["#/backups", "Backups"], ["#/history", "History and trash"]]);

// ---- What takes up space ----
const KINDS = { movies: ["Movies", "clapperboard", "#c2410c"], tv: ["TV shows", "tv", "#1d6fd1"], anime: ["Anime", "sparkles", "#be3f8c"], music: ["Music", "music", "#c4236b"], books: ["Books", "book-open", "#8a6d1d"], comics: ["Comics", "panels-top-left", "#7a4fc2"], audiobooks: ["Audiobooks", "headphones", "#0f766e"], podcasts: ["Podcasts", "podcast", "#8944ab"], games: ["Games", "gamepad-2", "#5b6472"], photos: ["Photos", "image", "#248a3d"], cloud: ["Nextcloud", "cloud", "#1d6fd1"], downloads: ["Downloads", "download", "#6b7280"] };
export function spacePage() {
  let got = null, tab = "large", shown = 30, timer = 0;
  const body = h("div", { class: "stack", style: { gap: "28px" } }), again = h("button", { onclick: pressed(null, async () => { await look(true); }) }, icon("refresh-cw"), "Look again");
  const main = h("main", { class: "narrow" }, h("div", { class: "row wrap" }, h("div", { class: "head grow" }, back("#/files", "Files"), h("h1", {}, "What takes up space"), h("p", {}, "OneClickarr only shows this. Nothing is deleted here.")), again), body);
  const title = (t) => { const [, i, color] = KINDS[t.kind] || KINDS.downloads; return h("div", {}, logo({ icon: i, color }), h("div", { class: "tight grow" }, h("h3", {}, t.name), h("p", { class: "dim small" }, [KINDS[t.kind]?.[0], tab === "idle" && (t.last ? `last watched ${new Date(t.last * 1000).toLocaleDateString([], { month: "long", year: "numeric" })}` : "never watched")].filter(Boolean).join(", "))), h("b", { class: "nums" }, size(t.size))); };
  const card = (rows) => [h("div", { class: "card" }, h("div", { class: "list" }, rows.slice(0, shown))), rows.length > shown && h("div", {}, h("button", { onclick: () => { shown += 50; draw(); } }, "Show more"))];
  const draw = () => {
    again.disabled = !got || got.busy;
    if (!got?.when) return body.replaceChildren(h("div", { class: "card" }, h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Looking at all your files. With a lot of them this takes a few minutes, and you can leave this page meanwhile."))));
    const sums = Object.entries(got.kinds || {}).filter(([, v]) => v).sort((a, b) => b[1] - a[1]), all = sums.reduce((n, [, v]) => n + v, 0), idle = got.idle || [], copies = got.copies || [];
    const tabs = [["large", "Largest"], ["idle", "Not watched for a year"], ["copies", "There twice"]];
    body.replaceChildren(...[got.error && h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, got.error)), got.busy && h("p", { class: "dim small" }, "Looking again. Below is what it was before."),
      got.off?.length > 0 && h("div", { class: "note warn" }, icon("info"), h("div", {}, `Without your ${list(got.off.map((k) => KINDS[k][0].toLowerCase()))}, because that drive does not answer.`)),
      all > 0 ? h("div", { class: "card" }, h("div", { class: "share", role: "img", "aria-label": sums.map(([k, v]) => `${KINDS[k][0]} ${size(v)}`).join(", ") }, sums.map(([k, v]) => h("i", { style: { "--part": v / all, background: KINDS[k][2] } }))), h("div", { class: "legend" }, sums.map(([k, v]) => h("span", {}, h("i", { style: { background: KINDS[k][2] } }), KINDS[k][0], h("b", { class: "nums" }, size(v)))))) : h("div", { class: "card empty" }, icon("folder"), h("p", { class: "dim" }, "Your folders are empty.")),
      all > 0 && h("div", { class: "chips all" }, tabs.map(([id, name]) => h("button", { "aria-pressed": String(tab === id), onclick: () => { tab = id; shown = 30; draw(); } }, name))),
      all > 0 && tab === "large" && card(got.titles.map(title)),
      all > 0 && tab === "idle" && (got.why ? h("div", { class: "note" }, icon("info"), h("div", {}, h("b", {}, "Not known. "), got.why)) : idle.length ? [h("p", { class: "dim" }, `${idle.length === 1 ? "1 title" : `${idle.length} titles`}, ${size(got.idle_size)} together. Nobody with an account watched them for a year. Titles that are not in your player, or where it is not certain, are left out.`), card(idle.map(title))] : h("p", { class: "dim" }, "Everything was watched within a year, or is newer than that.")),
      all > 0 && tab === "copies" && (copies.length ? [h("p", { class: "dim" }, `${size(got.copies_size)} would be free if each of these were there once. Files that only have two names, and take up their space once, are left out.`), card(copies.map((c) => h("div", {}, logo({ icon: "copy", color: "#5b6472" }), h("div", { class: "tight grow" }, c.paths.map((p) => h("p", { class: "small address" }, p)), c.paths.some((p) => p.includes("/torrents/")) && h("p", { class: "dim small" }, "The one in torrents may still be shared with others. Remove it in qBittorrent.")), h("b", { class: "nums" }, size(c.size)))))] : h("p", { class: "dim" }, "No large file is there twice.")),
      all > 0 && h("div", { class: "row wrap" }, h("a", { class: "button", href: "#/files" }, icon("folder"), "Open Files"), h("span", { class: "dim small" }, `Looked ${ago(Date.now() / 1000 - got.when)} ago, at ${got.count} titles and folders.`))].flat(3).filter(Boolean));
  };
  const look = async (fresh) => { clearTimeout(timer); got = await ask("space", { again: fresh || false }); got.titles = (got.titles || []).filter((t) => t.size > 1e6 && !/^\.|^appdata_|^nextcloud\.(db|log)/.test(t.name)); draw(); if (got.busy && main.isConnected) timer = setTimeout(() => look(false).catch(() => {}), 2500); };
  draw();
  setTimeout(() => look(false).catch((e) => toast(e.message)), 0);
  return { main, leave: () => clearTimeout(timer) };
}

// ---- The look around ----
const STATES = { good: ["check", "good"], look: ["info", "warn"], bad: ["circle-alert", "bad"], unknown: ["info", ""] };
export const checkRows = (found) => h("div", { class: "facts checks" }, found.map((f) => h("div", { class: { good: "yes", look: "but", bad: "bad" }[f.state] || "" }, icon(STATES[f.state][0]), h("div", { class: "tight" }, h("b", {}, f.what, f.state === "unknown" && ": not known"), h("span", { class: "dim small" }, f.text)))));
export function checkPage() {
  const body = h("div", { class: "card" }), look = async () => { body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Looking around"))); try { body.replaceChildren(checkRows((await ask("check")).found), h("div", {}, h("button", { onclick: look }, icon("refresh-cw"), "Look again"))); } catch (e) { body.replaceChildren(h("p", { class: "bad" }, e.message)); } };
  look();
  return { main: h("main", { class: "narrow" }, h("div", { class: "head" }, h("p", {}, h("a", { class: "back", href: "#/settings/safety" }, icon("chevron-left"), "Safety")), h("h1", {}, "This computer"), h("p", {}, "What matters for OneClickarr here. Looking changes nothing.")), ableCard(), body) };
}

// ---- Boxes for the Status page ----
export function computerCard(c, ring) {
  const m = c.machine || {}, apps = (c.apps || []).filter((a) => a.state !== "off"), works = apps.filter((a) => a.state === "running").length, bad = apps.filter((a) => ["problem", "stopped"].includes(a.state));
  const text = c.error ? `Does not answer${c.seen ? ` since ${when(c.seen)}` : ""}` : bad.length ? `${list(bad.map((a) => desk.catalog.apps[a.id]?.name || a.id))} ${bad.length > 1 ? "need" : "needs"} a look` : works === apps.length ? `${apps.length === 1 ? "1 app runs" : `All ${apps.length} apps run`}` : "Some apps are starting";
  return h("div", { class: "card panel" }, h("div", { class: "row" }, logo({ icon: "monitor", color: c.error ? "#8a3b2f" : "#3a5a72" }), h("div", { class: "tight grow" }, h("h3", {}, h("span", { class: `dot ${c.error || bad.length ? "problem" : works === apps.length ? "running" : "starting"}` }), c.name), h("p", { class: "dim small" }, text)), h("a", { class: "button get", href: `http://${c.at}/`, target: "_blank", rel: "noreferrer", "aria-label": `Open ${c.name}` }, "Open")),
    !c.error && m.memory_all && h("div", { class: "rings" }, m.cpu !== null && ring(m.cpu / 100, "#30b0ff", `${Math.round(m.cpu)}%`, "Processor"), ring(m.memory / m.memory_all, "#30d158", `${Math.round((100 * m.memory) / m.memory_all)}%`, `of ${size(m.memory_all)} memory`), (m.disks || []).slice(0, 3).map((d) => ring(1 - d.free / d.size, "#ff9f0a", size(d.free), `free for ${d.name.toLowerCase()}`))));
}
// What Fix it found, line by line. An offer is something only the person can decide, because it may cost something
export const foundRows = (found) => h("div", { class: "facts" }, found.map((f) => h("div", { class: { ok: "yes", fixed: "yes", open: "but", offer: "", tip: "" }[f.state] }, icon({ ok: "check", fixed: "wrench", open: "circle-alert", offer: "undo-2", tip: "info" }[f.state]),
  h("div", { class: "grow" }, h("span", {}, f.text), f.button && h("div", { class: "row above" }, f.to ? h("a", { class: "button", href: f.to }, f.button) : h("button", { onclick: pressed(null, async () => { if (await sure(`${f.button}?`, f.text, f.button)) await start("fix", f.ask); }) }, f.button))))));
