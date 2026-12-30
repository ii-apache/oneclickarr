// The small notices next to the widgets of the Status page: what runs, what needs somebody, and what is left to do.
import { answer, wishes, wishText, wishTitle } from "/join.js";
import { ago, ask, h, icon, logo, pressed, size, toast } from "/ui.js";
import { backupTodos } from "/backup.js";
import { foundNews, locked, waiting } from "/bring.js";
import { foundRows } from "/keep.js";
import { already, foundWords } from "/already.js";
import { link, looks, withNews } from "/others.js";
import { reaches } from "/settings.js";
import { holdButton, inLine, seeButton, theLine } from "/line.js";
import { desk, hideJob, openJobs, refresh, shownJobs, start } from "/app.js";
import { upsTodos } from "/ups.js";
import { restart, restartNeeded } from "/patches.js";
import { asked, stopAsking, whyNot } from "/secure.js";

// How many things need somebody. The menu shows it on every page.
export const troubles = () => new Set(todos().filter(([, , , , , small]) => !small).map(([id, title]) => id || title)).size;
function todos() {
  const out = [];
  for (const [id, why] of Object.entries(desk.me ? {} : desk.state.owner_away || {})) if (desk.state.apps[id]) out.push([id, why === "word" ? `Your password does not open ${desk.catalog.apps[id].name}` : `Your account in ${desk.catalog.apps[id].name} is gone`, why === "word" ? "Did you change it there? Then type the new one. If you did not, an admin did, and one press gives you your usual login back." : "An admin may have deleted it. One press puts it back.", "settings"]);
  for (const [id, own] of Object.entries(desk.state.apps)) {
    const spec = desk.catalog.apps[id];
    if (own.busy) continue;
    if (own.tls && own.state !== "stopped" && desk.state.apps.proxy?.state === "stopped") out.push([id, `${spec.name} can't open now`, "It opens through Nginx Proxy Manager, and that is stopped. Start it again.", "overview", "#/app/proxy"]);
    if (own.state === "problem") out.push([id, `${spec.name} needs a look`, id === "vpn" ? "The VPN is not connected. Your download apps have no internet until it is." : "It does not answer. Its log may say why.", "log"]);
    for (const t of own.todo || []) out[own.feed ? "unshift" : "push"]([id, id === "ntfy" && desk.state.channel?.moved ? "Your phone needs the new topic" : id === "ntfy" ? "Connect your phone" : spec.name, id === "ntfy" ? desk.state.channel?.moved ? "The old one was easy to guess. Follow the new one, or no messages arrive." : desk.state.channel?.topic ? "Three steps, and messages from your server arrive there." : t : t, "guide", id === "ntfy" ? "#/settings/alerts/phone" : null, true]); // a failing drive matters more than a missing subtitle site
    for (const t of own.snags || []) out.push([id, `${spec.name} is not fully connected`, t, "settings", null, Boolean(own.there)]);
  }
  for (const [title, text] of upsTodos()) out[desk.state.ups.mine ? "unshift" : "push"]([null, title, text, null, "#/settings/power"]);
  for (const [title, text] of backupTodos()) out.unshift([null, title, text, null, "#/backups"]);
  for (const r of desk.state.raid) if (r.bad) out.unshift([null, r.safe === false ? `A disk of ${r.name} is gone` : `A disk in ${r.name} failed`, r.safe === false ? "What was on it can't be read until it is back. Check its cable and its power." : r.disks ? `${r.working} of ${r.disks} disks still work. Your files are there, but replace the broken disk soon.` : "Look at this ZFS pool soon. Your files may not be safe.", null, "#/files"]);
  for (const d of desk.state.drives) if (d.away && d.used.length) out.unshift([null, `${d.name} does not answer`, d.kind === "disk" ? "Is the disk plugged in? The apps that need it wait for it." : "Is it switched on? The apps that need it wait, and start by themselves as soon as it is back.", null, "#/files"]);
  for (const d of desk.state.machine.disks || []) if (desk.state.alarms.includes(d.path)) out.push([null, `Almost no room left for ${d.name.toLowerCase()}`, `Only ${size(d.free)} is free in ${d.path}. Look at what takes up space.`, null, "#/space"]);
  for (const b of desk.state.backups) if (b.trial?.ok === false) out.unshift([null, `The test of the backup to ${b.name} failed`, b.trial.text, null, "#/backups"]);
  for (const n of desk.state.nas) for (const d of [...(n.health?.disks || []), ...(n.health?.arrays || [])]) if (d.state === "problem") out.unshift([null, `${d.name} in ${n.name}: ${d.word.toLowerCase()}`, "Open the page of your NAS and follow what it says there. Replace a failed disk soon.", null, "#/"]);
  return out;
}

// What makes a new server complete. Each step ticks itself off, and the box goes away when all are done.
function steps() {
  const { apps, backups, people, care, tailnet } = desk.state, shared = desk.catalog.accounts.some((a) => apps[a]);
  return [
    ["Install your first app", "Pick one from the App store", "#/store", Object.keys(apps).length > 0],
    ["Get messages on your phone", "So you hear it when something breaks", "#/settings/alerts", care.alerts.on && reaches()],
    ...(desk.state.patches?.can ? [["Keep the server itself safe", "Security updates for your Linux, every night", "#/settings/updates/patches", desk.state.patches.on]] : []),
    ["Set up a backup", "Copies on a USB disk, a NAS or online", "#/backups", backups.length > 0 || already().backups.some((b) => b.last && !b.late)],
    ["Give your family a login", shared ? "One person, one login, all your apps" : "Works as soon as you have an app to share", "#/people", people.length > 0],
    ["Watch away from home", "With Tailscale, without opening your router", "#/app/tailscale", Boolean(tailnet?.on)],
  ];
}

// A short name for a notice, so that one that was hidden stays hidden until it says something new
const mark = (text) => { let n = 7; for (const c of text) n = (n * 31 + c.charCodeAt(0)) >>> 0; return n.toString(36); };
const nameOf = (a) => desk.catalog.apps[a].name;
const board = () => desk.state.board || {};
async function keep(more) {
  desk.state.board = { ...board(), ...more };
  await ask("board", more);
  await refresh(true);
}
const quiet = (key) => (board().quiet || []).includes(key);

// Everything there is to say, the most urgent first: { key, tone, look, title, text, to, act, small, body }
function all() {
  const { look_only, reports = [], apps } = desk.state, out = [];
  const line = theLine();
  if (line) out.push({ key: "line", tone: "work", look: line.spec, title: line.title, spin: !line.held || Boolean(line.job), percent: line.percent, text: line.text, line });
  for (const j of shownJobs()) {
    if (inLine(j)) continue;
    const step = j.steps.at(-1), busy = j.state === "running", app = desk.catalog.apps[j.apps[0]];
    out.push({ key: `job${j.id}`, tone: j.state === "failed" ? "bad" : busy ? "work" : "", look: app || { icon: "settings", color: "#5b6472" }, title: j.title, spin: busy, percent: busy && step?.percent > 0 ? step.percent : null,
      text: busy ? step?.text || "Getting ready" : j.state === "waiting" ? "Waiting for its turn" : j.state === "done" ? "Done" : j.error || "This did not fully work", job: j, gone: ["failed", "done"].includes(j.state) && (() => hideJob(j.id)) });
  }
  for (const r of reports.slice(-4).reverse()) out.push({ key: `report${r.id}`, tone: "warn", look: r.app ? desk.catalog.apps[r.app] : { icon: "users", color: "#8944ab" }, title: `${r.who} has trouble with ${r.app ? nameOf(r.app) : "something"}`, text: [r.text, `${ago(Date.now() / 1000 - r.when)} ago`].filter(Boolean).join(", "),
    act: r.app && apps[r.app] && !look_only && ["Fix it", () => start("fix", { app: r.app })], gone: async () => { await ask("family", { what: "seen", id: r.id }); await refresh(); } });
  if (restartNeeded()) out.push({ key: mark(`restart${desk.state.patches.restart}`), tone: "", small: true, look: { icon: "shield-alert", color: "#a35c00" }, title: "Your server needs a restart", text: "A security update only works after it. Everything starts again by itself.", to: "#/settings/updates/patches", act: !look_only && ["Restart now", restart, "power"] });
  const list = todos(), signs = { "#/backups": "archive", "#/settings/power": "battery-charging" };
  const note = ([id, title, text, tab, to, small]) => ({ key: mark(`${id}${title}${text}`), tone: small ? "" : "bad", small, look: id ? desk.catalog.apps[id] : { icon: signs[to] || "hard-drive", color: "#8a3b2f" }, title, text, to: to || `#/app/${id}/${tab}`,
    act: !small && id && !look_only && (apps[id].state === "problem" || apps[id].snags.length > 0) && ["Fix it", () => start("fix", { app: id })] });
  out.push(...list.filter((t) => !t[5]).map(note));
  const { doors } = desk.state;
  if (doors?.opens === false) out.push({ key: "door", tone: "warn", look: { icon: "globe", color: "#0f766e" }, title: `${doors.name.replace("http://", "")} does not open`, text: `Use ${doors.numbers[0]?.replace("http://", "") || "the number"} for OneClickarr until this is solved. That one always works.`, to: "#/settings/network/names" });
  if (whyNot() === "certificate" && !asked()) out.push({ key: "https", look: { icon: "lock", color: "#0f766e" }, title: "Open your apps with https", text: "This device has to get to know your server first. It takes a minute, once.", act: ["Set up this device", async () => { window.open("/trust", "_blank", "noreferrer"); }, "lock"], gone: async () => stopAsking() });
  const { harmed } = desk.state;
  if (harmed) out.push({ key: "harmed", tone: "bad", look: { icon: "shield-alert", color: "#8a3b2f" }, title: harmed.names.length === 1 ? `${harmed.names[0]} stopped running` : `${harmed.names.length} containers stopped running`, text: `${harmed.names.length > 1 ? `${harmed.names.join(", ")}. ` : ""}To be safe, OneClickarr only looks again and changes nothing. What it did is in the history.`, to: "#/history", gone: async () => { await ask("look_only", { on: look_only, seen: true }); await refresh(); } });
  if (look_only) out.push({ key: "look", look: { icon: "eye", color: "#5b6472" }, title: "Look only is on", text: "OneClickarr changes nothing. Switch it off when you are ready.", to: "#/settings/safety" });
  else if (!desk.state.jobs.some((j) => j.state === "running")) { const news = foundNews(); if (news) out.push({ key: mark(`found${news.title}`), small: true, look: { icon: "package-open", color: "#1d6fd1" }, title: news.title, text: news.text, to: "#/bring" }); }
  if (!look_only) for (const w of wishes()) out.push({ key: mark(`join${w.keys.join()}`), small: true, look: desk.catalog.apps[w.theirs], title: wishTitle(w), text: wishText(w), to: `#/app/${w.theirs}`, act: ["Connect", () => answer(w.keys, true)], gone: () => answer(w.keys, false) });
  const came = Object.keys(apps).filter((a) => apps[a].there);
  if (came.length) out.push({ key: mark(`came${came.sort().join()}`), small: true, look: { icon: "package-open", color: "#1d6fd1" }, title: came.length === 1 ? `${nameOf(came[0])} was here already` : `${came.length} of your apps were here already`, text: "OneClickarr looks after them now. They run the way they did.", to: "#/apps" });
  const had = look_only ? [] : foundWords();
  if (had.length) out.push({ key: mark(`had${had.map((w) => w.replace(/\d+/, "")).join()}`), small: true, look: { icon: "package-open", color: "#9a5b13" }, title: "OneClickarr uses what you have", text: `Found ${had.join(", ").replace(/, ([^,]*)$/, " and $1")}. See what it does with them.`, to: "#/settings/already" });
  const later = withNews();
  if (later.length) out.push({ key: mark(`news${later.map((o) => o.name).join()}`), small: true, look: later.length === 1 ? looks(later[0]) : { icon: "download", color: "#1d6fd1" }, title: later.length === 1 ? `New version of ${looks(later[0]).name}` : `${later.length} containers have a new version`, text: later.length === 1 ? "It waits until you press Update." : `${later.slice(0, 3).map((o) => looks(o).name).join(", ")}${later.length > 3 ? " and more" : ""}. They wait until you press Update.`, to: later.length === 1 ? link(later[0]) : "#/apps/others" });
  // What OneClickarr can do since an app came
  const fresh = desk.catalog.features.adds.filter((f) => { const by = f.by.filter((a) => apps[a]).map((a) => apps[a].since || 0); return by.length && Math.min(...by) > Date.now() / 1000 - 86400; });
  if (fresh.length) out.push({ key: mark(`fresh${fresh.map((f) => f.id).join()}`), small: true, look: { icon: "blocks", color: "#0f766e" }, title: "OneClickarr can do more now", text: `New: ${fresh.slice(0, 3).map((f) => f.name).join(", ")}${fresh.length > 3 ? ` and ${fresh.length - 3} more` : ""}.`, to: "#/store/features" });
  if (!(board().away || []).includes("todo")) out.push(...list.filter((t) => t[5]).map(note));
  const way = steps(), left = way.filter((s) => !s[3]);
  if (!look_only && Object.keys(apps).length && left.length && !(board().away || []).includes("first")) out.push({ key: "first", small: true, look: { icon: "compass", color: "#248a3d" }, title: `First steps, ${way.length - left.length} of ${way.length} done`, text: `Next: ${left[0][0]}`, to: left[0][2], percent: Math.round((100 * (way.length - left.length)) / way.length), way });
  const rank = { work: 0, bad: 1, warn: 2 };
  const place = (n) => rank[n.tone] ?? (n.key === "https" ? 3 : 4);
  return out.sort((a, b) => place(a) - place(b));
}

// On top of the App store: apps that run on this computer already, before somebody installs a second one
export function haveAlready() {
  const { apps, jobs } = desk.state, list = waiting(), signs = locked();
  if (jobs.some((j) => ["running", "waiting"].includes(j.state)) || !list.length && !signs.length) return null;
  const ids = list.length ? list.map((o) => o.app) : signs, key = mark(`store${list.length ? "in" : "sign"}${[...ids].sort().join()}`), one = ids.length === 1, some = ids.slice(0, 3).map(nameOf), rest = ids.length - some.length;
  if (quiet(key)) return null;
  const said = rest ? `${some.join(", ")} and ${rest} more` : some.join(", ").replace(/, ([^,]*)$/, " and $1"), news = !list.length && foundNews();
  return h("section", { class: "card had", "aria-label": "Apps you already have" }, h("div", { class: "logos", "aria-hidden": "true" }, ids.slice(0, 5).map((a) => logo(desk.catalog.apps[a])), ids.length > 5 && h("span", { class: "logo more nums" }, `+${ids.length - 5}`)),
    h("div", { class: "tight" }, h("h2", {}, news ? news.title : one ? `You already have ${some[0]}` : `You already have ${ids.length} of these apps`),
      h("p", { class: "dim" }, news ? news.text : `${said} ${one ? "is" : "are"} on this computer already. Bring ${one ? "it" : "them"} in, and OneClickarr shows how ${one ? "it is" : "they are"} doing and connects ${one ? "it" : "them"} to what you install here. ${one ? "It stays where it is and keeps its" : "They stay where they are and keep their"} settings.`)),
    h("div", { class: "row wrap" }, h("a", { class: "button main", href: "#/bring" }, news ? "Sign in" : one ? "Bring it in" : "Bring them in"),
      h("button", { onclick: pressed(null, async () => { await keep({ quiet: [...(board().quiet || []), key].slice(-150) }); toast(news ? "You can still sign in on the page of each app" : "You find this again on the Apps page"); }) }, "Not now")));
}

export function notices() {
  const list = h("div", { class: "notes" }), foot = h("div", { class: "row wrap" }), count = h("span", { class: "dim small nums" }), fix = h("span", {}), el = h("aside", { class: "notices", "aria-label": "Notices" }, h("div", { class: "row" }, h("h2", {}, "Notices"), count, fix), list, foot);
  let open = false, seen = "";
  const one = (n) => {
    const hide = n.gone || (n.small && (() => keep(n.key === "first" ? { away: [...new Set([...(board().away || []), "first"])] } : { quiet: [...(board().quiet || []), n.key].slice(-150) })));
    const head = h(n.to ? "a" : "div", { class: "notice-head", href: n.to || null }, n.spin ? h("span", { class: "spin" }) : logo(n.look), h("div", { class: "tight grow" }, h("h3", {}, n.title), h("p", { class: "dim small", title: n.text.length > 110 ? n.text : null }, n.text)), n.percent && !n.way ? h("b", { class: "nums small" }, `${n.percent}%`) : "");
    const fold = (id, name, body) => h("details", { open: openJobs.has(id), ontoggle: (e) => (e.target.open ? openJobs.add(id) : openJobs.delete(id)) }, h("summary", {}, name), body);
    return h("div", { class: `card notice ${n.tone || ""}`, role: n.tone === "bad" ? "alert" : null }, head, hide && h("button", { class: "icon dismiss", "aria-label": `Hide: ${n.title}`, title: "Hide", onclick: pressed(null, async () => { await hide(); draw(); }) }, icon("x")),
      n.percent > 0 && h("div", { class: "meter" }, h("i", { style: { width: `${n.percent}%` } })),
      n.line && h("div", { class: "row" }, holdButton(n.line, true), seeButton(true)),
      n.act && h("div", {}, h("button", { class: "get", onclick: pressed(null, n.act[1]) }, icon(n.act[2] || "wrench"), n.act[0])),
      n.job?.found?.length > 0 && fold(`${n.job.id}f`, "What was found", foundRows(n.job.found)),
      n.job && n.job.steps.length > 1 && fold(n.job.id, "Details", h("div", { class: "steps" }, n.job.steps.filter((s) => s.state !== "now").map((s) => h("div", { class: s.state }, icon(s.state === "failed" ? "circle-alert" : "check"), s.text)))),
      n.way && fold("first", "All steps", h("div", { class: "steps" }, n.way.map(([name, , to, ok]) => ok ? h("div", { class: "done" }, icon("check"), name) : h("a", { href: to }, icon("chevron-right"), name)))));
  };
  const draw = () => {
    const every = all(), shown = every.filter((n) => !n.small || !quiet(n.key)), hidden = every.length - shown.length + ["first"].filter((k) => (board().away || []).includes(k) && steps().some((s) => !s[3])).length + ((board().away || []).includes("todo") ? todos().filter((t) => t[5]).length : 0);
    const most = innerWidth < 760 ? 2 : innerWidth < 1240 ? 4 : 6, must = shown.filter((n) => n.tone === "bad" || n.spin).length, cut = Math.max(most, Math.min(must, most + 3)), limit = open || shown.length === cut + 1 ? shown.length : cut;
    const now = JSON.stringify([shown.map(({ look, act, gone, line, ...n }) => [n, line?.held]), hidden, limit, open, board().side]);
    if (now === seen) return;
    seen = now;
    el.parentElement?.classList.toggle("right", board().side === "right");
    count.replaceChildren(shown.length ? String(shown.length) : "");
    const broken = Object.values(desk.state.apps).filter((a) => !a.busy && (a.state === "problem" || a.snags.length)).length;
    fix.replaceChildren(broken > 1 && !desk.state.look_only ? h("button", { class: "get", onclick: pressed(null, () => start("fix", { all: true })) }, icon("wrench"), "Fix all") : "");
    list.replaceChildren(...(shown.length ? shown.slice(0, limit).map(one) : [h("div", { class: "card notice calm" }, h("div", { class: "notice-head" }, icon("check"), h("p", { class: "dim small" }, "Nothing needs you right now.")))]));
    foot.replaceChildren(...[shown.length > limit && h("button", { class: "bare-link small", onclick: () => { open = true; draw(); } }, `Show ${shown.length - limit} more`), open && shown.length > cut + 1 && h("button", { class: "bare-link small", onclick: () => { open = false; draw(); } }, "Show less"),
      hidden > 0 && h("button", { class: "bare-link small", onclick: pressed(null, async () => { await keep({ quiet: [], away: (board().away || []).filter((k) => !["first", "todo"].includes(k)) }); draw(); }) }, `Bring back ${hidden} hidden`)].filter(Boolean));
    foot.hidden = !foot.childElementCount;
  };
  addEventListener("resize", draw);
  return { el, draw, leave: () => removeEventListener("resize", draw) };
}
export const turnSide = async () => { try { await keep({ side: board().side === "right" ? "left" : "right" }); document.querySelector(".dash")?.classList.toggle("right", board().side === "right"); } catch (e) { toast(e.message); } };
