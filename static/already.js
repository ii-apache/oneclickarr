// What this computer had before OneClickarr: Gluetun, backups, a UPS, something that updates containers, and names.
import { ago, ask, h, icon, logo, pressed, toast } from "/ui.js";
import { desk, refresh } from "/app.js";
import { ownOpens } from "/secure.js";

export const already = () => desk.state.already || { vpn: [], backups: [], updates: [], names: null, tunnel: null };
export const own = (what) => desk.state.care[`own_${what}`];

// ---- Names from the person's own proxy ----
// The address with the own name for an app ("app:sonarr") or a container ("other:name"), when it is sure to open
export function ownUrl(what) {
  const n = already().names, one = n?.on && n.for[what], net = desk.state.tailnet;
  if (!one || one.works === false) return null;
  const here = one.url.startsWith("https:") ? ownOpens() : null;  // what this very device says counts more than what the server could find out
  if (!n.unsure && (here === false || (here === null && one.works !== true))) return null;
  if (net?.on && [net.name, net.ip].includes(location.hostname)) return null;  // away from home: the name may not lead here
  return one.url;
}
export const canName = (id) => { const n = already().names; return Boolean(n?.on && !n.error && n.by === "Nginx Proxy Manager" && desk.state.apps[id]?.port && !desk.catalog.apps[id].no_page && !n.for[`app:${id}`]); };
export function nameDialog(id) {
  const n = already().names, spec = desk.catalog.apps[id], spot = h("div", {}), go = h("button", { class: "main" }, "Add the name");
  const input = (more) => h("input", { type: "text", autocapitalize: "none", spellcheck: "false", ...more }), name = input({ value: n.ending ? `${id}.${n.ending}` : "", placeholder: `${id}.example.org`, required: true, autocomplete: "off" }), user = input({ type: "email", autocomplete: "off", required: true }), word = input({ type: "password", autocomplete: "off", required: true });
  const form = h("form", { class: "stack" }, h("div", { class: "row" }, logo(spec), h("h2", { class: "grow" }, `A name for ${spec.name}`)), h("p", { class: "dim" }, `OneClickarr adds one entry to your Nginx Proxy Manager (${n.where}), like the ones that are there. Nothing else in it changes.`),
    h("label", { class: "field" }, "Name", name), h("label", { class: "field" }, "E-mail of your login there", user), h("label", { class: "field" }, "Password there", h("span", { class: "hint" }, "Used once, now. OneClickarr does not keep it."), word),
    h("div", { class: "note" }, icon("info"), h("div", {}, "Your devices also have to know where this name leads. If one rule covers all your names, it works at once. If you add each name to your DNS by hand, add this one too.")), spot,
    h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  const box = h("dialog", { "aria-label": `A name for ${spec.name}` }, form), close = () => { box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  form.addEventListener("submit", pressed(go, async () => { await ask("already", { what: "name", app: id, name: name.value, user: user.value, password: word.value }); close(); toast("The name is there"); await refresh(true); }, spot));
  document.body.append(box);
  box.showModal();
}

// ---- Backups that were set up before ----
const when = (at) => { const d = new Date(at * 1000), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(at * 1000).setHours(0, 0, 0, 0)) / 864e5); return days === 0 ? `today at ${d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}` : days === 1 ? "yesterday" : `on ${d.toLocaleDateString([], { month: "long", day: "numeric" })}`; };
export const theirState = (b) => (b.running ? "busy" : b.ok === false || b.late ? "problem" : b.last && b.ok !== null && b.late === false ? "running" : "stopped");
export function theirText(b) {
  if (b.running) return "Runs right now";
  if (b.error) return b.error;
  if (b.stopped) return "Its container is stopped";
  if (b.ok === false) return b.last ? `The last try did not work. The last good copy is from ${ago(Date.now() / 1000 - b.last)} ago.` : "The last try did not work";
  if (b.late) return `Late. The last copy is from ${ago(Date.now() / 1000 - b.last)} ago.`;
  if (b.last) return b.kind === "folder" ? `The newest file is from ${when(b.last).replace("on ", "")}` : `Last ran ${when(b.last)}`;
  return "Set up. OneClickarr can't see when it last ran";
}
export const theirName = (b) => b.name.replace(/\.(timer|service)$/, "");
const about = (b) => [b.tool, { timer: "a timer of this computer", cron: "a line in the schedule (cron)", box: "a container", folder: "a folder you picked" }[b.kind]].filter(Boolean).join(", ");
export const theirRow = (b, to = "#/backups") => h("a", { href: to }, h("span", { class: `dot ${theirState(b)}` }), h("div", { class: "tight grow" }, h("h3", {}, theirName(b)), h("p", { class: "dim small" }, theirText(b))));
export function theirCard() {
  const list = already().backups;
  if (!list.length) return null;
  return h("div", { class: "card" }, h("div", { class: "row" }, logo({ icon: "archive", color: "#5b6472" }), h("div", { class: "tight grow" }, h("h3", {}, "Your own backups"), h("p", { class: "dim small" }, "They were here before OneClickarr. It only looks at them and tells you when one is late."))),
    h("div", { class: "list" }, list.map((b) => h("div", {}, h("span", { class: `dot ${theirState(b)}` }), h("div", { class: "tight grow" }, h("h3", {}, theirName(b)), h("p", { class: "dim small" }, theirText(b))), h("div", { class: "tight dim small", style: { "text-align": "right" } }, h("span", {}, about(b)), b.next && h("span", {}, `Next ${new Date(b.next * 1000).toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })}`))))),
    h("div", {}, h("a", { class: "button", href: "#/settings/already/own_backup" }, "What to look at")));
}
export const theirTodos = () => already().backups.filter((b) => theirState(b) === "problem").map((b) => [`Your backup ${theirName(b)} needs a look`, `${theirText(b)}${/\.$/.test(theirText(b)) ? "" : "."} Look at it where you set it up.`]);

// What was found, in a few words. Empty when there is nothing
export function foundWords() {
  const a = already(), ups = desk.state.ups.mine?.theirs, out = [];
  if (a.vpn.length) out.push("Gluetun");
  if (a.backups.length) out.push(a.backups.length > 1 ? `${a.backups.length} backups` : "a backup");
  if (ups || desk.state.ups.watched) out.push("a UPS");
  if (desk.state.channel?.found) out.push("your ntfy topics");
  if (desk.state.dns?.theirs?.chosen) out.push("your DNS servers");
  const by = [...new Set(a.updates.filter((u) => !u.mine).map((u) => u.kind))];
  out.push(...by);
  if (a.names && Object.keys(a.names.for).length) out.push(`names in ${a.names.by}`);
  return out;
}
