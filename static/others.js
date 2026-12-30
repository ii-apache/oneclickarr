// Containers that were on this computer before OneClickarr, or were made somewhere else.
import { appFile } from "/mine.js";
import { pickNumbers } from "/numbers.js";
import { ago, ask, back, copyable, h, icon, logo, menuButton, pressed, send, size, sure, sureWithPassword, toast } from "/ui.js";
import { already, ownUrl } from "/already.js";
import { desk, jobs, refresh, start, WORDS } from "/app.js";
import { look } from "/looks.js";
import { editOther } from "/custom.js";

const all = () => desk.state.others || [];
// How one looks: what the person chose, or what it is known for. The page of an app from the App store has its own picture
export const looks = (o, first) => { const own = (first || window.look.plain ? {} : look().others?.[o.name]) || {}, app = o.app ? desk.catalog.apps[o.app] : null; return { ...(app || {}), name: own.name || (app && !desk.state.apps[o.app] && all().filter((x) => x.app === o.app).length === 1 && app.name) || o.title || o.name, tagline: app?.tagline || o.text || "", icon: own.icon || app?.icon || o.icon || "box", color: own.color || app?.color || o.color || "#5b6472" }; };
export const link = (o) => `#/other/${encodeURIComponent(o.name)}`;
export const web = (o) => ownUrl(`other:${o.name}`) || (o.state !== "stopped" && o.link) || (o.web && o.state !== "stopped" ? `${o.web.safe ? "https" : "http"}://${location.hostname.includes(":") ? `[${location.hostname}]` : location.hostname}:${o.web.port}/` : null);
export const otherFor = (id) => all().find((o) => o.app === id && !o.hidden);
// A database that belongs to another container is no app of its own, so it is listed there
const inside = (o) => o.helps && all().some((x) => x.name === o.helps);
export const others = () => all().filter((o) => !o.hidden && !inside(o));
const helpersOf = (o) => all().filter((x) => x.helps === o.name);
// One whose database is broken is not well either
const stateOf = (o) => (o.busy ? "busy" : o.state === "running" && helpersOf(o).some((x) => x.state !== "running") ? "problem" : o.state);
const wordOf = (o) => o.busy || (stateOf(o) === "problem" && o.state === "running" ? "Its database does not work" : WORDS[stateOf(o)]);
let showHidden = false;

export function tile(o) {
  const url = web(o), state = stateOf(o), word = wordOf(o), it = looks(o);
  return h("div", { class: "card app" }, h("div", { class: "top" }, logo(it),
    h("div", { class: "tight grow" }, h("h3", {}, h("span", { class: `dot ${state}`, title: word, role: "img", "aria-label": word }), h("a", { class: "over", href: url || link(o), target: url ? "_blank" : null, rel: "noreferrer" }, it.name)), h("p", { class: "dim small" }, state !== "running" ? word : it.tagline ? it.tagline : o.project ? `Part of ${o.project}` : o.image.split("@")[0])),
    menuButton({ class: "icon above", "aria-label": `Manage ${it.name}` }, icon("ellipsis"), () => otherMenu(o))),
    (o.memory !== undefined || o.show?.length > 0) && h("div", { class: "figures" }, [...(o.show || []).map((n) => [n.label, n.value]), o.memory !== undefined && ["Memory", size(o.memory)], !o.show?.length && o.memory !== undefined && ["Processor", `${o.cpu}%`]].filter(Boolean).slice(0, 4).map(([label, value]) => h("div", { class: "figure" }, h("b", {}, value), h("span", {}, label)))));
}

// For the list on the Apps page
export const othersList = () => others().map((o) => ({ to: link(o), look: looks(o), name: looks(o).name, state: stateOf(o), word: o.busy || WORDS[stateOf(o)] }));
export function othersSection(draw, alone) {
  const away = all().filter((o) => o.hidden).length, shown = showHidden ? all().filter((o) => !inside(o) || o.hidden) : others();
  if (!all().length) return null;
  return h("section", {}, h("div", { class: "tight" }, !alone && h("h2", {}, "Also on this computer"), h("p", { class: "dim" }, "OneClickarr found these containers. It did not make them, and it changes nothing about them unless you press a button.")),
    h("div", { class: "grid" }, shown.map(tile)),
    away > 0 && h("div", {}, h("button", { onclick: () => { showHidden = !showHidden; draw(); } }, icon("eye-off"), showHidden ? "Put the hidden ones away" : `Show ${away} hidden`)));
}

const power = (o, what) => start("other", { name: o.name, what });
const remove = (o) => sureWithPassword(`Remove ${o.name}?`, ["The container goes away. Its folders and Docker volumes stay on this computer, so nothing you saved in them is deleted.", o.project && `It is part of ${o.project}. If you start that again the way it was made, the container comes back.`].filter(Boolean), "Remove", async (password) => {
  await send("/api/delete", { other: o.name, password });
  await refresh();
  location.hash = "#/";
});
export const withNews = () => others().filter((o) => o.news === true && !desk.state.look_only);
const update = async (o) => {
  if (await sure(`Update ${looks(o).name}?`, "OneClickarr downloads the newest version and starts it with the same settings. If it does not start, the old one comes back. Make a copy first of anything you can't miss, because a new version can change its own files.", "Update")) await power(o, "update");
};
// Behind the three dots of every container. here: on its own page
export function otherMenu(o, here) {
  const line = o.app === "tailscale", off = desk.state.look_only ? "Look only is on" : o.busy ? "It is being changed just now" : null, url = web(o);  // line: a Tailscale from before is only looked at
  return [!here && url && { icon: "external-link", name: "Open", href: url, out: true }, !here && { icon: "info", name: "Overview", href: link(o) }, !here && null,
    o.state === "stopped" ? { icon: "play", name: "Start", off, run: () => power(o, "start") } : !line && { icon: "rotate-cw", name: "Restart", off, run: () => power(o, "restart") }, !line && o.state !== "stopped" && { icon: "square", name: "Stop", off, run: () => power(o, "stop") },
    !line && { icon: "download", name: "Update", off: off || (o.keeps ? "Part of your own Immich. Update it the way you set it up, so your photos stay safe" : null), run: () => update(o) }, { icon: "pencil", name: "Name and icon", run: () => editOther(o, looks(o, true)) }, web(o) && { icon: "chart-column", name: "Pick a number", run: () => pickNumbers(o.name, looks(o).name) }, { icon: "share-2", name: "App file", run: () => appFile(o.name) }, !line && null, !line && { icon: "trash-2", name: "Remove", danger: true, off, run: () => remove(o) }].filter((x) => x !== false && x !== undefined && x !== "");
}

// Every way to open it. The number always works, also when the easy addresses are off
function addresses(o) {
  const number = o.web && `${o.web.safe ? "https" : "http"}://${location.hostname.includes(":") ? `[${location.hostname}]` : location.hostname}:${o.web.port}/`, net = desk.state.tailnet, on = desk.state.care.names.on;
  if (!number || o.state === "stopped" && !o.address) return null;
  const line = (title, url, text) => h("div", {}, h("div", { class: "tight grow" }, h("p", { class: "dim small" }, title), h("b", { class: "address" }, url || text), url && text && h("p", { class: "dim small" }, text)), url && copyable(url));
  return h("section", {}, h("h2", {}, "How to open it"), h("div", { class: "card" }, h("div", { class: "list" }, [
    o.address && line("Easy address", `http://${o.address}/`), line(o.address ? "With its number, at home" : "At home", number),
    net?.on && line("From anywhere, through Tailscale", o.address && desk.state.far?.route === "ok" && desk.state.far.names === "ok" ? `http://${o.address}/` : `${o.web.safe ? "https" : "http"}://${net.name}:${o.web.port}/`),
    on && !o.address && o.refuses && line("Easy address", null, "It only answers to names it knows, so it has none. Its number works.")].filter(Boolean))));
}
// Only when there is one: nothing is downloaded before you say so
const newVersion = (o) => o.news === true && h("div", { class: "note" }, icon("download"), h("div", { class: "row wrap grow" }, h("div", { class: "tight grow" }, h("b", {}, "A new version is ready"), h("span", { class: "dim small" }, "It keeps its settings, and the old version comes back when the new one does not start.")), h("button", { class: "get", disabled: desk.state.look_only || Boolean(o.busy), onclick: () => update(o) }, "Update")));

// What of it is in the nightly backup. Databases are copied in a way of their own, so nothing has to stop
const WHY = { large: "More than 2 GB, so it only comes along when you want it to", far: "On a network drive", media: "Part of your media, which you choose on the Backups page", off: "Left out by you" };
function backupPart(o) {
  const box = h("section", {});
  const draw = (b) => {
    const toggle = (label, hint, on, more) => { const i = h("input", { type: "checkbox", checked: on, disabled: desk.state.look_only, onchange: async () => { try { draw(await ask("other", { name: o.name, what: "choose", on: i.checked, ...more })); toast("Saved"); } catch (e) { i.checked = !i.checked; toast(e.message); } } }); return h("label", { class: "check" }, h("span", {}, label, hint && h("span", { class: "hint" }, hint)), i); };
    const l = b.last, said = !b.ready ? h("p", { class: "dim small" }, h("a", { href: "#/backups" }, "Set up a backup"), " first. From then on this one is saved every night too.")
      : !l ? h("p", { class: "dim small" }, "Comes along with the next backup.")
        : l.error ? h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, l.error))
          : l.unsure?.length ? h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, `Saved ${ago(Date.now() / 1000 - l.when)} ago, but this could not be copied while the app was using it: ${l.unsure.join(", ")}. The copy of it may be damaged.`))
            : h("p", { class: "dim small" }, `Saved ${ago(Date.now() / 1000 - l.when)} ago${l.dump ? ", with everything in its database" : ""}.`);
    box.replaceChildren(h("h2", {}, "Backup"), h("div", { class: "card" }, toggle("Save it every night", "Its files and databases go into your backup. It keeps running meanwhile.", b.on), b.on && said,
      b.on && b.folders.length > 0 && h("details", {}, h("summary", {}, b.folders.length === 1 ? "1 folder" : `${b.folders.length} folders`), h("div", { class: "stack" }, b.folders.map((f) => toggle(f.inside, [f.why ? WHY[f.why] : f.database ? "Its database" : "Comes along", f.size && size(f.size), f.outside].filter(Boolean).join(". "), !f.why, { folder: f.inside }))))));
  };
  ask("other", { name: o.name, what: "backup" }).then((b) => (b.folders.length ? draw(b) : box.remove())).catch(() => box.remove());
  return box;
}

function logs(name) {
  const box = h("pre", { class: "log", tabindex: 0 }, "One moment");
  const load = async () => { try { const { text } = await ask("other", { name, what: "logs" }); box.textContent = text; box.scrollTop = box.scrollHeight; } catch (e) { box.textContent = e.message; } };
  load();
  return h("section", {}, h("div", { class: "row wrap" }, h("h2", { class: "grow" }, "Log"), h("button", { onclick: load }, icon("refresh-cw"), "Refresh")), box);
}

export function otherPage(raw) {
  const name = decodeURIComponent(raw || ""), first = all().find((o) => o.name === name);
  if (!first) return { main: h("main", { class: "narrow" }, h("div", { class: "head" }, h("h1", {}, "This container is gone"), back("#/apps", "Apps"))) };
  const spec = looks(first), top = h("div", { class: "stack" }), acts = h("div", { class: "row acts" }), state = h("p", { class: "dim" }), about = h("div", { class: "stack" });
  const draw = () => {
    const o = all().find((x) => x.name === name);
    if (!o) return top.replaceChildren(h("p", {}, "This container is gone."));
    acts.replaceChildren(...[o.state === "stopped" ? h("button", { class: "main", onclick: pressed(null, () => power(o, "start")) }, icon("play"), "Start") : web(o) && h("a", { class: "button main", href: web(o), target: "_blank", rel: "noreferrer" }, icon("external-link"), "Open"),
      menuButton({ class: "icon", "aria-label": `Manage ${spec.name}` }, icon("ellipsis"), () => otherMenu(all().find((x) => x.name === name) || o, true))].filter(Boolean));
    state.replaceChildren(h("span", { class: `dot ${stateOf(o)}` }), ` ${wordOf(o)}. ${spec.tagline || (o.project ? `Part of ${o.project}` : "Made outside OneClickarr")}`);
    top.replaceChildren(...[...jobs(null, name), newVersion(o)].flat().filter(Boolean));
  };
  draw();
  ask("other", { name, what: "about" }).then(({ about: a }) => {
    const row = (left, right) => h("div", {}, h("div", { class: "tight grow" }, h("h3", {}, left), right && h("p", { class: "dim small" }, right)));
    const toggle = (label, hint, checked, what) => { const box = h("input", { type: "checkbox", checked, onchange: async () => { try { await ask("other", { name, what, on: box.checked }); await refresh(); toast("Saved"); } catch (e) { box.checked = !box.checked; toast(e.message); } } }); return h("label", { class: "check" }, h("span", {}, label, h("span", { class: "hint" }, hint)), box); };
    about.replaceChildren(...[
      h("div", { class: "card" }, first.app !== "tailscale" && toggle("Start by itself", "Starts together with the computer, and again after a crash.", a.boot, "boot"), toggle("Show on the Status page", "Switch this off for the ones you never look at.", !first.hidden, "show")),
      already().vpn.some((v) => v.name === name) && h("div", { class: "note" }, icon("info"), h("div", { class: "stack" }, "New download apps can go through this Gluetun, so you don't need a second one.", h("div", {}, h("a", { class: "button", href: "#/settings/already/own_vpn" }, already().tunnel === name ? "Look at it" : "Use it")))),
      first.can && h("div", { class: "note" }, icon("info"), h("div", { class: "stack" }, `This is ${desk.catalog.apps[first.app].name}. OneClickarr can look after it like an app it installed: with its numbers, plugins, accounts and backups. Nothing about it changes.`, h("div", {}, h("a", { class: "button main", href: "#/bring" }, "Bring it in")))),
      first.app === "tailscale" && h("div", { class: "note" }, icon("shield-check"), h("div", {}, "OneClickarr only looks at your Tailscale. It does not stop, restart, update or change it, so everybody who uses it stays connected.")),
      first.app && first.app !== "tailscale" && !first.can && h("p", { class: "dim" }, "This looks like ", h("b", {}, desk.catalog.apps[first.app].name), ". ", h("a", { href: `#/app/${first.app}` }, "Read about it in the App store"), "."),
      helpersOf(first).length > 0 && h("section", {}, h("h2", {}, "Belongs to it"), h("div", { class: "card" }, h("div", { class: "list" }, helpersOf(first).map((x) => h("a", { href: link(x) }, logo(looks(x)), h("div", { class: "tight grow" }, h("h3", {}, looks(x).name), h("p", { class: "dim small" }, x.kind === "database" ? "Keeps its data" : "Makes it faster")), h("span", { class: `dot ${x.state}`, title: WORDS[x.state], role: "img", "aria-label": WORDS[x.state] })))))),
      addresses(first), backupPart(first),
      h("details", { class: "card" }, h("summary", {}, "How it is made"), h("div", { class: "stack" },
        a.folders.length > 0 && h("div", { class: "list" }, a.folders.map((f) => row(f.outside, `Folder. Inside the container: ${f.inside}${f.read_only ? ", can only read" : ""}`))),
        a.ports.length > 0 && h("div", { class: "list" }, a.ports.map((p) => row(p.outside, `Port. Inside the container: ${p.inside.replace("/tcp", "").replace("/udp", " (UDP)")}`))),
        h("p", { class: "dim small" }, "Container: ", h("code", {}, name), " Image: ", h("code", {}, first.image), a.by && [" Made with Docker Compose: ", h("code", {}, a.by)]))),
      logs(name)].filter(Boolean));
  }).catch((e) => about.replaceChildren(h("p", { class: "dim" }, e.message)));
  return { main: h("main", { class: "narrow" }, h("div", { class: "stack" }, back("#/apps/others", "Apps"), h("div", { class: "row title" }, logo(spec, true), h("div", { class: "tight grow" }, h("h1", {}, spec.name), state), acts)), top, about), draw };
}
