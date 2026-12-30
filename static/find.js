// One search for everything: apps, plugins, settings, guides, pages and things to do.
import { isSet } from "/parts.js";
import { link, looks, others } from "/others.js";
import { h, icon, logo, toast } from "/ui.js";
import { appUrl, desk, MORE_GUIDES, start } from "/app.js";
import { FINDS, GROUPS } from "/settings.js";
import { firstOf, setStyle } from "/looks.js";

// What people type who don't know the name of an app yet
export const ALSO = {
  jellyfin: "netflix stream film tv watch", plex: "netflix stream film tv watch", emby: "netflix stream film tv watch", navidrome: "spotify songs albums", audiobookshelf: "audible listen podcast", kavita: "kindle ebook manga reader", "calibre-web": "kindle ebook", komga: "comics reader",
  seerr: "request wish ask overseerr jellyseerr", sonarr: "series episodes automatic", radarr: "films automatic", lidarr: "albums automatic", prowlarr: "indexer tracker sites", bazarr: "subtitles language", qbittorrent: "torrent magnet", sabnzbd: "usenet nzb newsgroup", immich: "google photos pictures camera", nextcloud: "google drive dropbox calendar contacts files",
  romm: "games retro emulator", vpn: "vpn wireguard hide address private", tailscale: "remote away from home anywhere vpn", adguard: "ads tracker block dns", unbound: "dns", proxy: "https certificate domain proxy", vaultwarden: "bitwarden password manager", "uptime-kuma": "monitor down", ntfy: "push notification", scrutiny: "smart disk health drive", tautulli: "plex statistics", portainer: "docker containers", watchtower: "update containers", diun: "update message", flaresolverr: "cloudflare",
  dozzle: "logs errors", authelia: "sso single sign on oidc password account login once", speedtest: "speed internet slow mbit isp", cleanuparr: "stuck stalled torrent malware fake", recyclarr: "trash guides quality profile", kometa: "collections posters overlays pmm", tdarr: "convert compress transcode h265 hevc smaller room", crowdsec: "attack hacker firewall block fail2ban security", paperless: "documents scan letters bills receipts pdf", homeassistant: "smart home lights zigbee automation",
};
const slug = (text) => text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
export const spotOf = slug;

export function things() {
  const { apps } = desk.catalog, own = desk.state.apps, out = [], mine = Object.keys(own).filter((a) => apps[a]);
  const page = (name, text, i, color, to, words, weight = 3) => out.push({ kind: "Pages", name, text, look: { icon: i, color }, to, words, weight });
  for (const id of mine) out.push({ kind: "Your apps", name: apps[id].name, text: apps[id].tagline, look: apps[id], app: id, words: `${ALSO[id] || ""} ${firstOf(id).name}`, weight: 6 });
  for (const s of Object.values(apps)) if (!own[s.id] && !s.unlisted) out.push({ kind: "App store", name: s.name, text: s.tagline, look: s, to: `#/app/${s.id}`, words: `${ALSO[s.id] || ""} install get`, weight: 4 });
  for (const o of others()) out.push({ kind: "Your apps", name: looks(o).name, text: looks(o).tagline || "Made outside OneClickarr", look: looks(o), to: link(o), words: `${o.name} ${o.image} container`.toLowerCase(), weight: 5 });
  page("Status", "How everything is doing", "gauge", "#1d6fd1", "#/", "home start overview dashboard");
  page("Apps", "Everything that is installed", "layout-grid", "#5b6472", "#/apps", "installed programs containers");
  page("App store", "Get new apps", "store", "#1d6fd1", "#/store", "install new download");
  page("Add any app", "From its Docker name, a link or its setup text", "package-plus", "#46518c", "#/store/add", "docker compose container image github custom own other not in the app store yaml run install");
  page("Stacks", "Everything for one purpose, in one press", "layers", "#7b5cc4", "#/stacks", "bundle set all in one install stack");
  for (const s of desk.catalog.bundles) out.push({ kind: "Stacks", name: `${s.name} stack`, text: "Everything for it, in one press", look: s, stack: s, to: `#/stacks/${s.id}`, words: `stack bundle all install ${s.apps.map((a) => apps[a].name).join(" ").toLowerCase()}`, weight: 3 });
  page("Plugins", "Extras for the apps you have", "puzzle", "#7a4fc2", "#/plugins", "addons extensions");
  page("Files", "Your movies, music and other files", "folder", "#1d6fd1", "#/files", "explorer upload folders");
  page("Accounts", "Logins for family and friends", "users", "#8944ab", "#/people", "people users family friends");
  page("Backups", "Copies in another place", "archive", "#0f766e", "#/backups", "restore copy usb cloud");
  page("History", "What was changed, with undo", "undo-2", "#6b7280", "#/history", "undo trash deleted back restore log changes");
  page("Guides", "Step by step help", "book-marked", "#a35c00", "#/guides", "help how to manual support");
  page("Settings", "Everything you can change", "settings", "#6b7280", "#/settings", "options preferences");
  page("What takes up space", "Large titles, copies, what nobody watches", "chart-pie", "#c2410c", "#/space", "disk full free room big");
  for (const k of desk.catalog.choose.kinds) page(k.title, "Compare prices and what others use", "scale", "#0f766e", `#/choose/${k.id}`, `compare cost price provider ${k.name}`, 2);
  const act = (name, text, i, color, go, words) => out.push({ kind: "Do something", name, text, look: { icon: i, color }, ...(typeof go === "string" ? { to: go } : { run: go }), words, weight: 2 });
  act("Add a person", "One login for all the apps you pick", "user", "#8944ab", "#/people", "account family friend new");
  act("Connect a NAS or a disk", "On the Files page", "server", "#3a5a72", "#/files", "drive usb raid network smb nfs synology truenas");
  if (!isSet("backups")) act("Set up backups", "On a USB disk, a NAS or online", "archive", "#0f766e", "#/backups", "copy safe");
  act("Bring in apps you already have", "Containers from before OneClickarr", "download", "#5b6472", "#/bring", "import existing docker");
  if (Object.values(desk.state.apps).some((o) => o.there)) act("Use one login in the apps you had", "Your name, e-mail address and password", "users", "#5b6472", "#/bring", "account username password email same change");
  act("Look for problems", "Ports, room and what else runs here", "search", "#248a3d", "#/check", "check health");
  const dark = window.look.dark();
  act(dark ? "Switch to light" : "Switch to dark", "Changes the look", dark ? "sun" : "moon", "#5b6472", () => { setStyle({ mode: dark ? "light" : "dark" }); }, "theme mode look appearance dark light night");
  if (mine.length && !desk.state.look_only) {
    act("Fix everything", "Looks at every app and repairs what it can", "wrench", "#c4231b", () => start("fix", { all: true }), "repair broken problem");
    for (const id of mine) if (!own[id].busy) {
      const n = apps[id].name;
      act(own[id].state === "stopped" ? `Start ${n}` : `Restart ${n}`, "", own[id].state === "stopped" ? "play" : "rotate-cw", apps[id].color, () => start("power", { app: id, what: own[id].state === "stopped" ? "start" : "restart" }), "");
      act(`Fix ${n}`, "", "wrench", apps[id].color, () => start("fix", { app: id }), "repair broken not working");
    }
  }
  for (const [name, id, spot, more] of FINDS) { const g = GROUPS.find((x) => x.id === id); out.push({ kind: "Settings", name, text: `In ${g.name}`, look: g, to: `#/settings/${id}${spot ? `/${spot}` : ""}`, words: more, weight: 3 }); }
  for (const g of GROUPS) out.push({ kind: "Settings", name: g.name, text: "Settings", look: g, to: `#/settings/${g.id}`, words: g.words, weight: 2 });
  for (const s of Object.values(apps)) for (const p of s.plugins.list) out.push({ kind: "Plugins", name: p.name, text: `For ${s.name}`, look: p, to: `#/plugin/${s.id}/${p.id}`, words: p.tagline, weight: own[s.id] ? 2 : 1 });
  for (const [id, title, text, i, color] of MORE_GUIDES) out.push({ kind: "Guides", name: title, text, look: { icon: i, color }, to: `#/guides/${id}`, words: "guide help how to", weight: 2, body: desk.catalog[id] });
  for (const s of Object.values(apps)) for (const m of s.guide.matchAll(/^## (.+)$/gm)) if (own[s.id] || !/^(Where to get|If something goes)/.test(m[1])) out.push({ kind: "Guides", name: m[1].replace(/[*`]/g, ""), text: `In the guide of ${s.name}`, look: s, to: `#/guides/app/${s.id}/${slug(m[1])}`, words: `${s.name} guide help how to`, weight: own[s.id] ? 1 : 0 });
  return out;
}

export function matches(all, text) {
  const words = text.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const score = (t) => {
    const name = t.name.toLowerCase(), parts = name.split(/[\s.]+/), more = `${t.text} ${t.words}`.toLowerCase().split(/[\s,]+/);
    const known = Boolean(t.app) || ["App store", "Pages"].includes(t.kind);  // for these, a word from the list counts like the name
    let sum = name === words.join(" ") ? 40 : 0;
    for (const [n, w] of words.entries()) {
      const at = n === 0 && name.startsWith(w) ? 20 : more.includes(w) && known ? 21 : parts.some((p) => p.startsWith(w)) ? 14 : w.length > 2 && name.includes(w) ? 8 : more.some((p) => p.startsWith(w)) ? 5 : 0;
      if (!at) return 0;
      sum += at;
    }
    return sum + t.weight;
  };
  return all.map((t) => [score(t), t]).filter(([s]) => s).sort((a, b) => b[0] - a[0] || a[1].name.localeCompare(b[1].name)).map(([, t]) => t);
}

let open = false;
export function find() {
  if (open || !desk.state?.ready || document.querySelector("dialog[open]")) return;
  open = true;
  const all = things(), list = h("div", { class: "hits", role: "listbox", id: "hits", "aria-label": "What was found" });
  const box = h("input", { type: "search", placeholder: "Search apps, settings, guides", "aria-label": "Search everything", role: "combobox", "aria-expanded": "true", "aria-controls": "hits", autocomplete: "off", autocapitalize: "none", spellcheck: "false", enterkeyhint: "go" });
  const dialog = h("dialog", { class: "find", "aria-label": "Search everything" }, h("div", { class: "row field-row" }, icon("search"), box, h("button", { class: "bare-link", onclick: () => close() }, "Cancel")), list);
  let shown = [], at = 0;
  const close = () => { open = false; dialog.close(); dialog.remove(); };
  // An installed app opens the app itself; the row's dots lead to everything else
  const target = (t) => (t.app ? (appUrl(t.app) && desk.state.apps[t.app].state !== "stopped" ? { url: appUrl(t.app) } : { to: `#/app/${t.app}` }) : t);
  const go = (t) => { const { url, to, run } = target(t); close(); if (url) window.open(url, "_blank", "noreferrer"); else if (to) { if (location.hash === to) dispatchEvent(new HashChangeEvent("hashchange")); location.hash = to; } else Promise.resolve(run()).catch((e) => toast(e.message)); };
  const mark = () => { [...list.querySelectorAll(".hit")].forEach((el, n) => el.setAttribute("aria-selected", String(n === at))); const now = list.querySelector("[aria-selected=true]"); box.setAttribute("aria-activedescendant", now?.id || ""); now?.scrollIntoView({ block: "nearest" }); };
  const draw = () => {
    const text = box.value;
    let groups;
    if (text.trim()) {
      const hits = matches(all, text), first = hits[0], rest = new Map();
      for (const t of hits.slice(1)) { if (!rest.has(t.kind)) rest.set(t.kind, []); if (rest.get(t.kind).length < 4) rest.get(t.kind).push(t); }
      groups = first ? [["Best match", [first]], ...[...rest].slice(0, 5)] : [];
    } else {
      const some = (kind, n) => all.filter((t) => t.kind === kind).slice(0, n);
      groups = [["Your apps", some("Your apps", 6)], ["Do something", some("Do something", 5)]].filter(([, l]) => l.length);
    }
    shown = groups.flatMap(([, l]) => l);
    at = 0;
    let n = 0;
    list.replaceChildren(...groups.map(([name, l]) => h("div", { class: "hit-group", role: "group", "aria-label": name }, h("h3", {}, name), l.map((t) => {
      const mine = n++, { url } = target(t);
      return h("div", { class: "hit", role: "option", id: `hit${mine}`, onclick: () => go(t), onpointermove: () => { if (at !== mine) { at = mine; mark(); } } }, logo(t.look), h("span", { class: "tight grow" }, h("b", {}, t.name), t.text && h("span", { class: "dim small" }, t.text)),
        t.app && h("button", { class: "icon", tabindex: -1, "aria-label": `More for ${t.name}`, onclick: (e) => { e.stopPropagation(); close(); location.hash = `#/app/${t.app}`; } }, icon("ellipsis")), h("span", { class: "dim small does" }, url ? "Open" : t.run ? "Do it" : t.kind === "App store" ? "Look" : "Go"));
    }))), ...(shown.length ? [] : [h("div", { class: "none" }, h("b", {}, `Nothing found for “${text.trim()}”`), h("p", { class: "dim small" }, "Try a single word, such as movies, backup or password."))]));
    mark();
  };
  box.addEventListener("input", draw);
  dialog.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (shown.length) { at = (at + (e.key === "ArrowDown" ? 1 : -1) + shown.length) % shown.length; mark(); } }
    else if (e.key === "Enter" && e.target === box) { e.preventDefault(); if (shown[at]) go(shown[at]); }
  });
  dialog.addEventListener("click", (e) => { if (e.target === dialog) close(); });
  dialog.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(dialog);
  dialog.showModal();
  draw();
  box.focus();
}
addEventListener("keydown", (e) => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
  if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !typing && !e.ctrlKey && !e.metaKey)) { e.preventDefault(); find(); }
});
