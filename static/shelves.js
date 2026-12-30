// The folders of each kind on the Files page, and downloads that go to a fast drive first. See oneclickarr/shelves.py and fast.py
import { ask, h, icon, pressed, size, sure, toast } from "/ui.js";
import { desk, refresh, start } from "/app.js";
import { folderField } from "/fields.js";
import { DOWNLOADS, KINDS, movePlace, spoken, window_ } from "/files.js";

const names = (l) => l.join(", ").replace(/, ([^,]*)$/, " and $1");
const about = (kind) => KINDS[kind] || DOWNLOADS;
const link = (path) => `#/files/${path.split("/").map(encodeURIComponent).join("/")}`;

// The folder for new things, and the others: [{to, path, by, count, main}]
export function shelvesOf(kind) {
  const s = desk.state.settings, { main, more } = desk.state.shelves, there = main[kind];
  const first = { to: about(kind).at, path: s.places[kind] || `${s.data}/${kind === "games" ? "media/games" : about(kind).at}`, by: [], count: there ?? null, main: true };
  return [first, ...(more[kind] || []).map((x) => ({ ...x, to: `@${x.id}` }))];
}
// The one to open: where something is in
export function bestShelf(kind) {
  const all = shelvesOf(kind);
  return all[0].count === -1 || all[0].count > 0 || desk.state.settings.places[kind] ? all[0] : all.find((x) => x.count > 0) || (all[0].count === null && all[1]) || all[0];
}
// "@a1b2c3/Films" is a folder of an app from before: which kind, and what is it called?
export function shelfOf(path) {
  const id = /^@([a-z0-9]{6})(\/|$)/.exec(path || "")?.[1];
  if (id) for (const [kind, list] of Object.entries(desk.state?.shelves?.more || {})) { const x = list.find((y) => y.id === id); if (x) return { ...x, kind }; }
  return null;
}
const from = (x) => (x.main ? "New things go here" : x.by.length ? `From ${names(x.by)}` : "Added by you");
const inside = (x) => (x.count === null ? "Not there yet" : x.count === -1 ? null : x.count === 0 ? "Empty" : `${x.count} ${x.count === 1 ? "thing" : "things"}`);

// Which folders a kind has, with everything to change them
export function shelfDialog(kind) {
  const body = h("div", { class: "stack" }), { close } = window_(`Folders for ${about(kind).name.toLowerCase().replace("tv", "TV")}`, body);
  const draw = () => {
    const spot = h("div", {}), again = async () => { await refresh(true); draw(); };
    const rows = shelvesOf(kind).map((x) => h("div", {}, h("span", { class: "kind folder" }, icon("folder")), h("div", { class: "tight grow" }, h("h3", { class: "address" }, spoken(x.path)), h("p", { class: "dim small" }, [from(x), inside(x)].filter(Boolean).join(". "))),
      x.main ? KINDS[kind] && h("button", { onclick: () => { close(); movePlace(kind); } }, "Change")
        : h("button", { "aria-label": `Leave out ${x.path}`, onclick: pressed(null, async () => { await ask("shelf", { what: "remove", kind, path: x.path }); await again(); toast("Left out. The folder itself stays as it is"); }, spot) }, "Leave out")));
    const field = folderField("Another folder", "", { hint: "It shows up here with everything that is in it. Nothing is moved." }), go = h("button", { class: "main" }, "Add"), form = h("form", { class: "stack", hidden: true }, field.el, h("div", { class: "row" }, go));
    form.addEventListener("submit", pressed(go, async () => { if (!field.value()) throw new Error("Pick a folder first."); await ask("shelf", { what: "add", kind, path: field.value() }); await again(); toast("Added"); }, spot));
    const plus = h("button", { type: "button", onclick: () => { form.hidden = false; plus.hidden = true; } }, icon("folder-plus"), "Add a folder");
    body.replaceChildren(h("div", { class: "card files" }, h("div", { class: "list" }, rows)), form, spot, h("div", { class: "row wrap" }, plus, h("button", { type: "button", class: "end", onclick: () => close() }, "Done")));
  };
  draw();
}

// On top of a folder: the other ones of the same kind, one press away
export function shelfRow(kind, path) {
  const all = shelvesOf(kind);
  if (desk.me && all.length < 2) return null;
  return h("div", { class: "row wrap" }, all.length > 1 && all.filter((x) => !x.main || x.count !== null).map((x) => h("a", { class: "button", href: link(x.to), "aria-current": x.to === path ? "page" : null }, icon(x.to === path ? "check" : "folder"), spoken(x.path))),
    !desk.me && h("button", { onclick: () => shelfDialog(kind) }, icon("folder-input"), all.length > 1 ? "Folders" : "Change the folder"));
}

// ---- Downloads on a fast drive first ----
const SORT = { ssd: "SSD", disk: "Hard disk", network: "On your network" };
const step = (i, title, text) => h("div", {}, h("span", { class: "kind" }, icon(i)), h("div", { class: "tight grow" }, h("h3", {}, title), h("p", { class: "dim small address" }, text)));

function fastDialog() {
  const body = h("div", { class: "stack" }, h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Looking at your drives"))), { close } = window_("Download to a fast drive first", body), now = desk.state.fast.on;
  ask("fast", { what: "look" }).then(({ drives }) => {
    const fit = drives.filter((d) => !d.same), spot = h("div", {}), go = h("button", { class: "main" }, "Use this drive"), torrents = h("input", { type: "checkbox", checked: Boolean(now?.torrents) });
    let path = now?.path || fit[0]?.path || "";
    const field = folderField("Folder on the fast drive", path, {});
    field.changed(() => { path = field.value(); });
    const pick = (d) => h("button", { type: "button", class: "choice", role: "radio", "aria-checked": String(d.path === path), onclick: () => { field.set(d.path); path = d.path; list.replaceChildren(...fit.map(pick)); } }, icon(d.sort === "ssd" ? "cpu" : "hard-drive"), h("span", { class: "grow" }, h("b", {}, d.name), h("span", { class: "dim small nums" }, [SORT[d.sort], `${size(d.free)} free`, d.small && "little room for large films"].filter(Boolean).join(", "))));
    const list = h("div", { role: "radiogroup", "aria-label": "Drive" }, fit.map(pick)), form = h("form", { class: "stack" }, fit.length ? list : h("div", { class: "note" }, icon("info"), h("div", {}, "All your media are on the only drive that was found. With an SSD next to it, or your media on a NAS, this makes downloads faster.")),
      h("details", { open: !fit.length }, h("summary", {}, "Another folder"), field.el),
      h("label", { class: "check" }, h("span", {}, "Torrents too", h("span", { class: "hint" }, "Finished torrents stay on the fast drive as long as they are shared, and need room there. Off is better for a small SSD.")), torrents),
      h("p", { class: "dim small" }, "Your download apps stop for a moment, and what they have now is taken along."), spot,
      h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
    form.addEventListener("submit", pressed(go, async () => { if (!path) throw new Error("Pick a drive first."); await start("fast", { what: "on", path, torrents: torrents.checked }); close(); toast("Your downloads are on their way to the fast drive"); await refresh(true); }, spot));
    body.replaceChildren(form);
  }).catch((e) => body.replaceChildren(h("p", { class: "dim" }, e.message), h("div", { class: "row" }, h("button", { class: "end", onclick: () => close() }, "Close"))));
}

export function fastCard() {
  const { on, before } = desk.state.fast, s = desk.state.settings, media = spoken(s.places.movies || s.data);
  const head = (text, ...more) => h("div", { class: "row wrap" }, h("div", { class: "tight grow" }, h("h3", {}, "Download to a fast drive first"), h("p", { class: "dim small" }, text)), more);
  const change = !desk.me && !desk.state.look_only;
  const parts = [];
  if (before.length) parts.push(h("div", { class: "note" }, icon("circle-check"), h("div", {}, `Your own ${names([...new Set(before.map((x) => x.name))])} ${before.length > 1 ? "do" : "does"} this already. OneClickarr leaves it as it is.`)),
    ...before.map((x) => h("div", { class: "list" }, step("download", `${x.name}${x.half ? " downloads here" : ""}${x.sort === "ssd" ? ", on your SSD" : ""}`, x.path), step("folder-input", `${x.half ? "Finished downloads go" : "Then"} ${x.large === "network" ? "to your NAS" : "to the large drive"}`, x.to.join(", ")))));
  if (on) parts.push(h("div", { class: "list" }, step("download", `Downloading and unpacking${on.sort === "ssd" ? ", on your SSD" : ""}`, on.path), step("folder-input", "Then Sonarr, Radarr and Lidarr put it here", media)), change && h("div", { class: "row wrap" }, h("button", { onclick: fastDialog }, "Change"),
    h("button", { onclick: pressed(null, async () => { if (await sure("Switch this off?", "Your downloads go to the main folder again. What is on the fast drive is taken along.", "Switch it off")) { await start("fast", { what: "off" }); toast("Your downloads are on their way back"); await refresh(true); } }) }, "Switch off")));
  return h("div", { class: "card", id: "fast" }, head("Downloading and unpacking happen on an SSD, and only what is finished goes to your NAS or large disk. That is faster, quieter, and easier on the disks.", !on && change && h("button", { class: before.length ? null : "main", onclick: fastDialog }, before.length ? "Also for apps from OneClickarr" : "Set it up")),
    ...parts, !on && !change && !desk.me && !before.length && h("p", { class: "dim small" }, "Switch Look only off to set it up."));
}
