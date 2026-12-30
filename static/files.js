// The Files page: where everything is kept, the file explorer, and connecting a NAS or another disk.
import { diskRows, goAlone, goneWord, newDisk, takeOut, useAgain } from "/disks.js";
import { againButton, lacks } from "/able.js";
import { ask, h, icon, logo, menuButton, passed, pressed, send, signed, size, sure, toast } from "/ui.js";
import { folderField } from "/fields.js";
import { desk, jobs, refresh, start } from "/app.js";
import { bestShelf, fastCard, shelfDialog, shelfOf, shelfRow, shelvesOf } from "/shelves.js";

export const KINDS = {
  movies: { name: "Movies", icon: "film", color: "#c2410c", at: "media/movies", how: "One folder for each film: Big Buck Bunny (2008) / Big Buck Bunny (2008).mkv" },
  tv: { name: "TV shows", icon: "tv", color: "#1d6fd1", at: "media/tv", how: "One folder for each show, with one for each season: Pioneer One / Season 01 / Pioneer One S01E01.mkv" },
  anime: { name: "Anime", icon: "sparkles", color: "#be3f8c", at: "media/anime", how: "The same as for TV shows: one folder for each show, with one for each season inside." },
  music: { name: "Music", icon: "music", color: "#c81e5b", at: "media/music", how: "One folder for each artist, with one for each album inside." },
  books: { name: "Books", icon: "book-open", color: "#8a5a2b", at: "media/books", how: "One folder for each author. EPUB works everywhere." },
  comics: { name: "Comics", icon: "book-marked", color: "#b45309", at: "media/comics", how: "One folder for each series, with CBZ or CBR files inside." },
  audiobooks: { name: "Audiobooks", icon: "headphones", color: "#7c3aed", at: "media/audiobooks", how: "A folder for the author, then one for each book." },
  podcasts: { name: "Podcasts", icon: "podcast", color: "#9333ea", at: "media/podcasts", how: "Audiobookshelf fills this by itself for the podcasts you follow." },
  games: { name: "Games", icon: "gamepad-2", color: "#6b46b8", at: "media/games/roms", needs: "romm", how: "One folder for each console, such as snes or gba, is there already." },
  photos: { name: "Photos", icon: "image", color: "#3f6fd8", at: "photos", keeper: "immich", how: "Immich keeps your photos here." },
  cloud: { name: "Nextcloud files", icon: "cloud", color: "#0b72b5", at: "cloud", keeper: "nextcloud", how: "Nextcloud keeps your files here." },
};
const MORE = { inbox: { name: "Book inbox", icon: "inbox", color: "#4d7c0f", at: "downloads/book-inbox", needs: "calibre-web", how: "Put an e-book in here, and Calibre-Web adds it to your library by itself." }, downloads: { name: "Downloads", icon: "download", color: "#0f766e", at: "downloads", how: "Your apps take finished things out of here by themselves." } };

export const DOWNLOADS = MORE.downloads;
const files = (op, more = {}) => send("/api/files", { ...more, op });
const link = (path) => `#/files/${path.split("/").map(encodeURIComponent).join("/")}`;
const here = (path, name) => (path ? `${path}/${name}` : name);
const drive = (id) => desk.state.drives.find((d) => d.id === id);
const kindOf = (path) => Object.entries(KINDS).find(([, k]) => path === k.at || path.startsWith(`${k.at}/`))?.[0] || (path.startsWith("media/games") ? "games" : KINDS[shelfOf(path)?.kind] ? shelfOf(path).kind : null);
export function spoken(path) {
  const [, id, sub] = /^@([a-z0-9]{6})(?:\/(.*))?$/.exec(path || "") || [];
  if (!id) return desk.state?.outside === "windows" && /^\/mnt\/[a-z](\/|$)/.test(path || "") ? `${path[5].toUpperCase()}:${path.slice(6).replaceAll("/", "\\") || "\\"}` : path;
  const shelf = shelfOf(path);
  if (shelf) return sub ? `${shelf.path}/${sub}` : shelf.path;
  const name = drive(id)?.name || "A drive that is not connected";
  return sub ? `${name}: ${sub}` : name;
}
const count = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function window_(title, ...body) {
  const box = h("dialog", { "aria-label": title }, h("div", { class: "stack" }, h("h2", {}, title), body));
  const close = () => { box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
  return { box, close };
}

// ---- Connecting a NAS or another disk ----
// done(path) gets the folder that was picked, or nothing
export function connectDrive(done) {
  const body = h("div", { class: "stack" }), { close } = window_("Connect a NAS or a disk", body);
  const cancel = () => h("button", { type: "button", class: "end", onclick: close }, "Cancel");
  const row = (i, title, text, work) => h("button", { type: "button", class: "pack", onclick: work }, icon(i), h("span", { class: "tight grow" }, h("b", {}, title), text && h("span", { class: "dim small" }, text)), icon("chevron-right"));
  const field = (label, hint, props) => { const box = h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "off", ...props }); return [h("label", { class: "field" }, label, hint && h("span", { class: "hint" }, hint), box), box]; };

  const look = async () => {
    body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Looking around on your home network and in this computer")), h("div", { class: "row" }, cancel()));
    let found = { nas: [], disks: [] }, plugged = { boxes: [] };
    try { [found, plugged] = await Promise.all([ask("drive", { what: "find" }), ask("disks", { what: "look" })]); } catch (e) { toast(e.message); }
    const spot = h("div", {});
    body.replaceChildren(...[
      found.nas.length > 0 && h("div", { class: "stack" }, h("h3", {}, "On your network"), found.nas.map((n) => row("server", n.name || n.host, n.name ? n.host : "Network drive", () => signIn({ host: n.host, name: n.name || "NAS", kinds: n.kinds })))),
      ...diskRows(plugged, async (d) => { const got = await ask("drive", { what: "add", kind: "disk", uuid: d.uuid }); await refresh(true); hold(got, d.name); }, close),
      !found.nas.length && !plugged.boxes.length && h("p", { class: "dim" }, "Nothing was found by itself. Check that your NAS is switched on and that file sharing (SMB or NFS) is on in its settings."),
      spot, row("pencil", "Type the address yourself", "For a NAS that is not in the list", () => signIn({ kinds: ["smb", "nfs"] })),
      h("div", { class: "row wrap" }, h("button", { type: "button", onclick: look }, icon("refresh-cw"), "Look again"), cancel())].filter(Boolean));
  };

  const signIn = (nas) => {
    let kind = nas.kinds.includes("smb") && !(lacks("smb") && nas.kinds.includes("nfs") && !lacks("nfs")) ? "smb" : "nfs";
    const cant = h("div", {}), tell = () => { const why = lacks(kind); cant.replaceChildren(why ? h("div", { class: "note warn" }, icon("circle-alert"), h("div", { class: "stack" }, h("span", {}, `${why} So folders of a NAS do not open this way here.`), h("div", {}, againButton(tell)))) : ""); };
    const [hostField, host] = field("Address of the NAS", "Its number, for example 10.0.0.20, or its name. You find it in the settings of the NAS or of your router.", {});
    const [userField, user] = field("User on the NAS", "The one you open its folders with. Leave both empty if it lets everyone in.", { value: nas.user || "" });
    const [wordField, word] = field("Password", null, { type: "password", autocomplete: "new-password" });
    const spot = h("div", {}), go = h("button", { class: "main" }, "Show its folders"), login = h("div", { class: "stack" }, userField, wordField);
    const ways = h("select", { onchange: (e) => { kind = e.target.value; login.hidden = kind === "nfs"; tell(); } }, h("option", { value: "smb", selected: kind === "smb" }, "SMB, the usual one"), h("option", { value: "nfs", selected: kind === "nfs" }, "NFS"));
    login.hidden = kind === "nfs";
    tell();
    const form = h("form", { class: "stack" }, nas.host ? h("p", { class: "dim" }, `Sign in to ${nas.name} (${nas.host}).`) : hostField, login, h("details", {}, h("summary", {}, "Advanced settings"), h("label", { class: "field" }, "Kind of connection", h("span", { class: "hint" }, "Pick NFS only if you switched it on on the NAS for this computer."), ways)), cant, spot, h("div", { class: "row wrap" }, h("button", { type: "button", onclick: look }, "Back"), cancel(), go));
    form.addEventListener("submit", pressed(go, async () => {
      const at = { ...nas, host: nas.host || host.value.trim().replace(/^(smb:)?[\\/]+/i, "").split(/[\\/]/)[0], kind, user: user.value.trim(), password: word.value };
      if (!at.host) throw new Error("Type the address of the NAS first.");
      const got = await ask("drive", { what: "shares", kind, host: at.host, user: at.user, password: at.password });
      if (got.error_kind === "login") throw new Error(at.user ? "The NAS did not accept this user and password." : "The NAS wants a user and a password.");
      if (got.error_kind === "away") throw new Error("The NAS does not answer. Check the address, and whether it is switched on.");
      pick({ ...at, name: at.name || at.host }, got.shares || []);
    }, spot));
    body.replaceChildren(form);
    (nas.host ? user : host).focus();
  };

  const pick = (nas, shares) => {
    const spot = h("div", {}), [nameField, share] = field("Name of the shared folder", shares.length ? null : "This NAS does not say which folders it has. Type the name the way the NAS shows it.", {});
    const go = h("button", { class: "main" }, "Connect"), connect = (name) => async () => { const got = await ask("drive", { what: "add", kind: nas.kind, host: nas.host, user: nas.user, password: nas.password, name: nas.name, share: name || share.value.trim() }); await refresh(true); hold(got, nas.name); };
    const form = h("form", { class: "stack" }, nameField, h("div", {}, go));
    form.addEventListener("submit", pressed(go, connect(), spot));
    body.replaceChildren(...[h("p", { class: "dim" }, shares.length ? `Which folder of ${nas.name} do you want to use?` : `${nas.name} let you in.`), ...shares.map((s) => row("folder", s, null, pressed(null, connect(s), spot))),
      shares.length ? h("details", {}, h("summary", {}, "It is not in the list"), form) : form, spot, h("div", { class: "row" }, h("button", { type: "button", onclick: () => signIn(nas) }, "Back"), cancel())]);
  };

  const hold = (got, name) => {
    if (done) { close(); return done(got, name); }
    const say = got.write ? `It has ${size(got.free)} free.` : "Your apps can only read what is on it. To let them add files, allow this user to write there in the settings of the NAS.";
    body.replaceChildren(h("div", { class: "row" }, h("div", { class: "logo", style: { background: "#248a3d" } }, icon("check")), h("div", { class: "tight" }, h("h3", {}, `${name} is connected`), h("p", { class: "dim small" }, say))),
      h("p", { class: "dim" }, "What do you want to keep on it? You can pick more than one, one after the other."),
      h("div", { class: "row wrap" }, Object.entries(KINDS).filter(([, k]) => !k.keeper || desk.state.apps[k.keeper]).filter(([, k]) => !k.needs || desk.state.apps[k.needs]).map(([key, k]) => h("button", { type: "button", onclick: () => { close(); movePlace(key, guess(key, got)); } }, icon(k.icon), k.name))),
      h("div", { class: "row" }, h("button", { type: "button", class: "main end", onclick: () => { close(); location.hash = link(`@${got.id}`); } }, "Just look at it")));
  };
  look();
}
// A folder on the drive that is there for this already, or a new one
const FITS = { movies: /^(movies?|films?|filme)$/i, tv: /^(tv|shows?|series|serien|tv[ _-]?(shows?|series))$/i, anime: /^animes?([ _-]?(shows?|series))?$/i, music: /^(music|musik|musique)$/i, books: /^(e?-?books?)$/i, comics: /^(comics?|manga)$/i, audiobooks: /^(audio[ _-]?books?)$/i, podcasts: /^podcasts?$/i, games: /^(games?|roms?)$/i, photos: /^immich$/i, cloud: /^nextcloud$/i };
const guess = (kind, got) => `@${got.id}/${(got.folders || []).find((f) => FITS[kind].test(f)) || (KINDS[kind].keeper ? { photos: "Immich", cloud: "Nextcloud" }[kind] : KINDS[kind].name)}`;

// ---- Another place for one kind of thing ----
export function movePlace(kind, suggest) {
  const k = KINDS[kind], s = desk.state.settings, main = `${s.data}/${kind === "games" ? "media/games" : k.at}`, now = s.places[kind] || main;
  const field = folderField("New place", suggest || "", { hint: "Pick a drive, then a folder. A folder that does not exist yet is made.", drives: true });
  const spot = h("div", {}), more = h("div", { class: "stack" }), go = h("button", { class: "main" }, "Continue");
  let checked = null, bring = null;
  const form = h("form", { class: "stack" }, h("p", { class: "dim" }, "Now in ", h("b", {}, spoken(now)), "."), field.el, more, spot, h("div", { class: "row wrap" }, now !== main && h("button", { type: "button", onclick: () => { field.set(main); go.click(); } }, "Back to the main folder"), h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  form.addEventListener("submit", pressed(go, async () => {
    const path = field.value();
    if (!path) throw new Error("Pick a folder first.");
    if (checked !== path) {
      const got = await ask("place", { kind, path: path === main ? "" : path, look: true });
      checked = path;
      const keep = Boolean(k.keeper || kind === "games");
      bring = got.there > 0 && !keep ? h("input", { type: "checkbox", checked: true }) : null;
      more.replaceChildren(...[
        got.inside > 0 && h("div", { class: "note" }, icon("info"), h("div", {}, `There ${got.inside === 1 ? "is 1 thing" : `are ${got.inside} things`} in ${got.place} already. ${keep ? "They stay there." : "Your apps will find them."}`)),
        bring && h("label", { class: "check" }, h("span", {}, "Take along what is there now", h("span", { class: "hint" }, `${count(got.there, "folder or file", "folders and files")}. They are copied first, and only then cleared in the old place.`)), bring),
        keep && got.there > 0 && h("p", { class: "dim small" }, "Everything in it is taken along. The app is off while that happens."),
        got.note && h("div", { class: "note warn" }, icon("info"), h("div", {}, got.note)),
        !got.there && !got.inside && !got.note && h("div", { class: "note" }, icon("check"), h("div", {}, `${got.place} is ready to use.`))].filter(Boolean));
      go.replaceChildren(got.there > 0 ? "Move" : "Use this place");
      return;
    }
    await start("place", { kind, path: path === main ? "" : path, bring: bring ? bring.checked : true });
    close();
    toast(desk.state.look_only ? `${k.name}: the Files page shows this folder now` : `${k.name}: on their way to the new place`);
    await refresh(true);
    location.hash = "#/files";
  }, spot));
  const { close } = window_(`Another place for ${k.name.toLowerCase().replace("tv", "TV")}`, form);
  field.changed(() => { checked = null; more.replaceChildren(); go.replaceChildren("Continue"); });
}

// ---- The overview ----
function overview() {
  const main = h("main", {}), body = h("div", { class: "stack", style: { gap: "44px" } });
  let bin = null, moving = [];
  const tile = (key, k, kind) => {
    const own = desk.state.apps, users = kind ? Object.keys(own).filter((a) => desk.catalog.apps[a].holds?.includes(key)) : [], app = k.keeper && desk.catalog.apps[k.keeper], place = desk.state.settings.places[key], many = k.keeper || key === "inbox" ? null : shelvesOf(key).filter((x) => x.count), best = many && bestShelf(key);
    return h("div", { class: "card app" }, h("div", { class: "top" }, logo(k), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: key === "cloud" ? "#/app/nextcloud" : link(best && !best.main ? best.to : k.at) }, k.name)), h("p", { class: "dim small" }, many?.length > 1 ? `${spoken(best.path)} and ${many.length - 1} more` : place ? spoken(place) : best && !best.main ? spoken(best.path) : users.length ? users.slice(0, 3).map((a) => desk.catalog.apps[a].name).join(", ") + (users.length > 3 ? ` and ${users.length - 3} more` : "") : app ? app.name : kind ? "No app uses this yet" : k.how)),
      kind && !desk.me && h("button", { class: "icon above", "aria-label": `Folders for ${k.name}`, title: "Change the folder", onclick: () => (k.keeper ? movePlace(key) : shelfDialog(key)) }, icon("pencil"))));
  };
  const tell = (work) => async () => { try { await work(); } catch (e) { toast(e.message); } };
  const diskMenu = (d, forget) => [
    d.gone ? { icon: "plug", name: "Use it again", off: d.plugged ? null : "It is not plugged in", run: tell(() => useAgain(d)) } : { icon: "unplug", name: "Take out safely", off: desk.state.look_only ? "Look only is on" : null, run: tell(() => takeOut(d)) },
    d.disks > 1 && d.gone && d.plugged && { icon: "hard-drive", name: "Go on with one disk", run: tell(() => goAlone(d)) },
    !d.gone && (d.degraded || d.short > 0) && { icon: "circle-check", name: "Put a new disk in", run: tell(() => newDisk(d)) },
    d.disks > 1 && !d.gone && !d.degraded && { icon: "list-checks", name: "Compare its disks", run: tell(async () => { await ask("disks", { what: "check_pair", id: d.id }); await refresh(); toast("Comparing them. Your apps go on meanwhile."); }) },
    !d.used.length && { icon: "x", name: "Disconnect", run: tell(forget) }].filter(Boolean);
  const driveCard = (d) => {
    const names = d.used.map((u) => (u === "everything" ? "the main folder" : KINDS[u]?.name.toLowerCase().replace("tv", "TV"))).join(", ");
    const forget = async () => { if (await sure(`Disconnect ${d.name}?`, "OneClickarr lets go of it. Everything on it stays as it is.", "Disconnect")) { await ask("drive", { what: "forget", id: d.id }); toast("Disconnected"); await refresh(); } };
    return h("div", { class: "card app" }, h("div", { class: "top" }, logo({ icon: d.kind === "disk" ? "hard-drive" : "server", color: d.away || d.gone === "lost" ? "#8a3b2f" : d.gone ? "#5b5b63" : "#3a5a72" }), h("div", { class: "tight grow" }, h("h3", {}, d.gone ? d.name : h("a", { class: "over", href: link(`@${d.id}`) }, d.name)), h("p", { class: "dim small" }, d.gone ? goneWord(d) : d.away ? "Does not answer. Is it switched on?" : names ? `Holds ${names}` : d.share || "Not used by your apps yet")),
      d.kind === "disk" ? menuButton({ class: "icon above", "aria-label": `Manage ${d.name}` }, icon("ellipsis"), () => diskMenu(d, forget)) : !d.used.length && h("button", { class: "icon above", "aria-label": `Disconnect ${d.name}`, title: "Disconnect", onclick: pressed(null, forget) }, icon("unplug"))),
      d.size > 0 && h("div", {}, h("p", { class: "small nums" }, `${size(d.free)} free of ${size(d.size)}`), h("div", { class: `meter${d.free / d.size < 0.08 ? " full" : ""}` }, h("i", { style: { width: `${100 * (1 - d.free / d.size)}%` } }))));
  };
  let near = [];
  const KIND = { disk: ["hard-drive", "Drive"], usb: ["usb", "USB"], network: ["server", "On your network"] };
  const nearCard = () => near.length > 0 && h("section", {}, h("h2", {}, "The whole computer"), h("div", { class: "card" },
    h("p", { class: "dim small" }, "Every file on this computer and on what is connected to it. You can look, open, download and copy. Nothing there can be changed or deleted from this page."),
    h("div", { class: "list files" }, near.map((d) => { const root = d.path === "/", [ic, word] = KIND[d.kind]; return h("div", {}, h("a", { class: "row grow", href: link(`@computer${root ? "" : d.path}`) }, h("span", { class: "kind folder" }, icon(root ? "monitor" : ic)),
      h("span", { class: "tight grow" }, h("h3", {}, root ? "This computer's own drive" : d.name), h("span", { class: "dim small nums address" }, [root ? null : `${word}, ${d.path}`, d.size ? `${size(d.free)} free of ${size(d.size)}` : "Does not answer just now"].filter(Boolean).join(", "))), icon("chevron-right"))); }))));
  if (desk.state.care.whole.on && !desk.me) ask("drives", { everything: true }).then((got) => { near = got.drives; draw(); }).catch(() => {});
  const draw = () => {
    const own = desk.state.apps, room = desk.state.machine.disks?.[0];
    const home = !desk.state.settings.data.startsWith("@") && room && { id: "", kind: "disk", name: "This computer", used: ["everything"], free: room.free, size: room.size };
    body.replaceChildren(...[
      ...jobs(null, null).filter(Boolean).slice(0, 2), ...moving.map(moveCard),
      h("section", {}, h("div", { class: "grid" }, Object.entries(KINDS).filter(([, k]) => (!k.keeper || own[k.keeper]) && (!k.needs || own[k.needs])).map(([key, k]) => tile(key, k, true)), Object.entries(MORE).filter(([, k]) => !k.needs || own[k.needs]).map(([key, k]) => tile(key, k, false)))),
      h("section", {}, h("div", { class: "row wrap" }, h("h2", { class: "grow" }, "Drives"), h("button", { onclick: () => connectDrive() }, icon("plug"), "Connect a NAS or a disk")),
        h("div", { class: "grid" }, home && h("div", { class: "card app" }, h("div", { class: "top" }, logo({ icon: "monitor", color: "#3a5a72" }), h("div", { class: "tight grow" }, h("h3", {}, h("a", { class: "over", href: "#/files/all" }, home.name)), h("p", { class: "dim small address" }, `Main folder: ${desk.state.settings.data}`))), h("div", {}, h("p", { class: "small nums" }, `${size(home.free)} free of ${size(home.size)}`), h("div", { class: "meter" }, h("i", { style: { width: `${100 * (1 - home.free / home.size)}%` } })))), desk.state.drives.map(driveCard)),
        raidCard(), fastCard()),
      nearCard(),
      bin && h("section", {}, h("div", { class: "card" }, h("div", { class: "row" }, logo({ icon: "trash-2", color: "#5b5b63" }), h("div", { class: "tight grow" }, h("h3", {}, "Trash"), h("p", { class: "dim small" }, bin.items.length ? `${count(bin.items.length, "thing")}, ${size(bin.items.reduce((n, i) => n + i.size, 0))}. Cleared after ${bin.days} days.` : "Empty. What you delete here stays for 30 days.")), bin.items.length > 0 && h("a", { class: "button", href: "#/files/trash" }, "Open")))),
      h("p", { class: "dim small" }, "New to a NAS or RAID? ", h("a", { href: "#/guides/storage" }, "Read the guide"), "."),
    ].filter(Boolean));
  };
  main.append(h("div", { class: "row wrap" }, h("div", { class: "head grow" }, h("h1", {}, "Files"), h("p", {}, "Everything your apps keep for you, and where it is.")), h("a", { class: "button", href: "#/space" }, icon("chart-pie"), "What takes up space")), body);
  draw();
  const look = async () => { try { [bin, { jobs: moving }] = await Promise.all([files("bin"), files("jobs")]); draw(); } catch { /* starts in a moment */ } };
  look();
  const timer = setInterval(look, 5000);
  return { main, draw, leave: () => clearInterval(timer) };
}
export function raidCard() {
  if (!desk.state.raid.length) return null;
  const word = (r) => (r.busy ? `${r.busy}${r.percent !== null ? ` ${Math.round(r.percent)}%` : ""}` : r.bad ? (r.safe === false ? "A disk is gone" : "A disk failed") : "Healthy");
  return h("div", { class: "card" }, h("h3", {}, "RAID"), h("div", { class: "list" }, desk.state.raid.map((r) => h("div", {}, h("span", { class: `dot ${r.bad ? "problem" : r.busy ? "busy" : "running"}` }), h("div", { class: "tight grow" }, h("h3", {}, r.name), h("p", { class: "dim small" }, r.disks ? `${r.kind}, ${r.working} of ${r.disks} disks work` : r.kind)), h("span", { class: `pill ${r.bad ? "bad" : r.busy ? "warn" : "good"}` }, word(r))))));
}
const moveCard = (j) => (j.state === "running" || j.state === "failed" ? h("div", { class: "card" }, h("div", { class: "row" }, j.state === "running" ? h("span", { class: "spin" }) : icon("circle-alert"), h("h3", { class: "grow" }, j.text), j.state === "running" && h("b", { class: "nums" }, `${Math.round((100 * j.done) / Math.max(1, j.size))}%`))) : null);

// ---- The explorer ----
const PICTURE = /\.(jpe?g|png|gif|webp|avif)$/i, FILM = /\.(mp4|m4v|webm|mkv|mov|avi|ts)$/i, SOUND = /\.(mp3|m4a|m4b|flac|ogg|opus|wav)$/i, TEXT = /\.(txt|srt|nfo|log)$/i, BOOK = /\.(epub|pdf|mobi|azw3|cbz|cbr)$/i, PACKED = /\.(zip|rar|7z|tar|gz)$/i;
const looks = (i) => (i.folder ? "folder" : PICTURE.test(i.name) ? "image" : FILM.test(i.name) ? "film" : SOUND.test(i.name) ? "music" : BOOK.test(i.name) ? "book-open" : PACKED.test(i.name) ? "archive" : TEXT.test(i.name) ? "file-text" : "file");
const address = (path, show) => passed(`/files/get?path=${encodeURIComponent(path)}${show ? "&show=1" : ""}`);

function nameDialog(title, value, word, work) {
  const box = h("input", { type: "text", value, required: true, maxlength: 200, "aria-label": "Name" }), spot = h("div", {}), go = h("button", { class: "main" }, word);
  const form = h("form", { class: "stack" }, box, spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  form.addEventListener("submit", pressed(go, async () => { await work(box.value.trim()); close(); }, spot));
  const { close } = dialog(title, form);
  box.focus();
  box.setSelectionRange(0, /\.[a-z0-9]{2,5}$/i.test(value) ? value.lastIndexOf(".") : value.length);
}

function moveDialog(paths, done, copy = false) {
  const word = copy ? "Copy" : "Move";
  let at = paths[0].startsWith("@computer") ? "media" : paths[0].split("/").slice(0, -1).join("/");
  const list = h("div", { class: "browse" }), where = h("b", { class: "grow address" }), spot = h("div", {}), go = h("button", { class: "main" }, `${word} here`);
  const show = async (path) => {
    const got = await files("list", { path });
    at = path;
    where.replaceChildren(trail(path).map((t) => t[1]).join(" / "));
    list.replaceChildren(...[path && h("button", { type: "button", onclick: () => show(path.split("/").slice(0, -1).join("/")) }, icon("folder-up"), "Up one level"), ...got.items.filter((i) => i.folder && !paths.includes(here(path, i.name))).map((i) => h("button", { type: "button", onclick: () => show(here(path, i.name)) }, icon("folder"), i.name)), ...(path ? [] : desk.state.drives.filter((d) => !d.away).map((d) => h("button", { type: "button", onclick: () => show(`@${d.id}`) }, icon("server"), d.name)))].filter(Boolean));
  };
  go.addEventListener("click", pressed(go, async () => { await files(copy ? "copy" : "move", { paths, to: at }); close(); await done(at); }, spot));
  const { close } = window_(paths.length === 1 ? `${word} ${paths[0].split("/").at(-1)}` : `${word} ${paths.length} things`, list, h("div", { class: "row" }, icon("folder"), where), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  show(at).catch(() => show(""));
}

function preview(path, item) {
  const name = item.name, src = address(path, true), box = h("div", { class: "preview" });
  if (PICTURE.test(name)) box.append(h("img", { src, alt: name }));
  else if (FILM.test(name)) { const v = h("video", { src, controls: true, playsinline: true }); v.addEventListener("error", () => box.replaceChildren(h("p", { class: "dim" }, "Your browser can't play this kind of video. Jellyfin and the other players can."))); box.append(v); }
  else if (SOUND.test(name)) box.append(h("audio", { src, controls: true }));
  else if (TEXT.test(name) && item.size < 2e6) { const pre = h("pre", { class: "log" }, "Opening"); fetch(src).then((r) => r.text()).then((t) => { pre.textContent = t; }); box.append(pre); }
  const { box: d, close } = window_(name, box.childNodes.length ? box : h("p", { class: "dim" }, "This kind of file has no preview."), h("p", { class: "dim small" }, `${size(item.size)}, ${new Date(item.changed * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}`), h("div", { class: "row wrap" }, h("a", { class: "button", href: address(path), download: name }, icon("download"), "Download"), h("button", { class: "main end", onclick: () => close() }, "Close")));
  d.classList.add("wide");
}

// "media/movies/Heat" -> [["media/movies", "Movies"], ["media/movies/Heat", "Heat"]]
function trail(path) {
  const pieces = path.split("/").filter(Boolean), out = [];
  pieces.forEach((p, n) => {
    const so = pieces.slice(0, n + 1).join("/"), known = [...Object.values(KINDS), ...Object.values(MORE)].find((k) => k.at === so);
    if (so === "media" || so === "media/games") return;
    out.push([so, so === "@computer" ? "The whole computer" : p.startsWith("@") ? (KINDS[shelfOf(p)?.kind] || (shelfOf(p) && DOWNLOADS))?.name || drive(p.slice(1))?.name || "Drive" : known?.name || { torrents: "Torrents", usenet: "Usenet" }[p] || p]);
  });
  return out.length ? out : [["", "This computer"]];
}

const uploads = [];  // goes on while you look at other folders
let sending = false;
async function sendAll(changed) {
  if (sending) return;
  sending = true;
  for (let u; (u = uploads.find((x) => x.state === "waiting"));) {
    u.state = "running";
    const id = [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, "0")).join(""), piece = 16e6;
    try {
      for (let from = 0; from === 0 || from < u.file.size; from += piece) {
        const ask_ = new URLSearchParams({ path: u.path, name: u.file.name, id, start: from, size: u.file.size });
        const got = await fetch(`/api/upload?${ask_}`, { method: "POST", headers: signed({ "Content-Type": "application/octet-stream" }), body: u.file.slice(from, from + piece) });
        const said = await got.json().catch(() => ({}));
        if (!got.ok) throw new Error(said.error || "The upload was cut off.");
        u.done = Math.min(from + piece, u.file.size);
        changed();
      }
      u.state = "done";
    } catch (e) { u.state = "failed"; u.error = e instanceof TypeError ? "The connection was lost." : e.message; }
    changed();
  }
  sending = false;
  const kinds = new Set(uploads.filter((u) => u.state === "done").map((u) => kindOf(u.path)).filter(Boolean));
  uploads.splice(0, uploads.length, ...uploads.filter((u) => u.state === "failed"));
  changed();
  for (const kind of kinds) ask("scan", { kind }).then(({ asked }) => asked.length && toast(`${asked.join(" and ")} ${asked.length === 1 ? "is" : "are"} looking for the new files`)).catch(() => {});
}
addEventListener("beforeunload", (e) => { if (sending) e.preventDefault(); });

function explorer(path) {
  const main = h("main", {}), top = h("div", { class: "stack" }), body = h("div", { class: "stack" }), picked = new Set(), kind = kindOf(path), known = kind && KINDS[kind].at === path ? KINDS[kind] : Object.values(MORE).find((k) => k.at === path);
  let got = null, choosing = false, order = localStorage.getItem("files-order") || "name", find = "", hidden = localStorage.getItem("files-hidden") === "1";
  const file = h("input", { type: "file", multiple: true, hidden: true });
  const load = async () => {
    if (!got) setTimeout(() => { if (!got && !body.childElementCount) body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Opening"))); }, 400);
    try { got = await files("list", { path, hidden }); } catch (e) { body.replaceChildren(h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, e.message)), h("div", {}, h("a", { class: "button", href: "#/files" }, "Back to Files"))); return; }
    draw();
  };
  const add = (list) => { uploads.push(...[...list].map((f) => ({ file: f, path, done: 0, state: "waiting" }))); drawTop(); sendAll(() => { if (!main.isConnected) return; drawTop(); if (!uploads.some((u) => u.state === "running")) load(); }); };
  file.addEventListener("change", () => { add(file.files); file.value = ""; });
  const trash = async (names) => { await files("trash", { paths: names.map((n) => here(path, n)) }); picked.clear(); choosing = false; toast(names.length === 1 ? `${names[0]} is in the trash for 30 days` : `${names.length} things are in the trash for 30 days`); await load(); if (kind) ask("scan", { kind }).catch(() => {}); };
  const copy = (names) => moveDialog(names.map((n) => here(path, n)), async (to) => { picked.clear(); choosing = false; toast("Copying. You see how far it is on the Files page."); await load(); const k = kindOf(to); if (k) ask("scan", { kind: k }).catch(() => {}); }, true);
  const move = (names) => moveDialog(names.map((n) => here(path, n)), async (to) => { picked.clear(); choosing = false; toast("Moved"); await load(); for (const k of new Set([kind, kindOf(to)].filter(Boolean))) ask("scan", { kind: k }).catch(() => {}); });
  const menu = (i) => {
    const { close } = window_(i.name, h("div", { class: "browse" }, [
      !i.folder && !i.closed && ["download", "Download", () => { const a = h("a", { href: address(here(path, i.name)), download: i.name }); document.body.append(a); a.click(); a.remove(); }],
      canChange() && ["pencil", "Rename", () => nameDialog("Rename", i.name, "Rename", async (name) => { await files("rename", { path: here(path, i.name), name }); await load(); })],
      canChange() && ["folder-input", "Move", () => move([i.name])], !i.closed && !got.kept && ["copy", "Copy to a folder", () => copy([i.name])], canChange() && ["trash-2", "Delete", () => trash([i.name]).catch((e) => toast(e.message))]].filter(Boolean).map(([ic, word, work]) => h("button", { onclick: () => { close(); work(); } }, icon(ic), word))),
      i.closed && h("p", { class: "dim small" }, "Only the system may open this."),
      !canChange() && !got.look && h("p", { class: "dim small" }, got.kept ? `${got.kept} looks after these files. Change them in ${got.kept}.` : desk.state.look_only ? "Look only is on, so nothing is changed here." : "Your apps may only read what is in here."), h("div", { class: "row" }, h("button", { class: "end", onclick: () => close() }, "Close")));
  };
  const canChange = () => got.write && !got.kept;
  const drawTop = () => {
    const now = uploads.find((u) => u.state === "running"), left = uploads.filter((u) => u.state === "waiting").length, failed = uploads.filter((u) => u.state === "failed");
    top.replaceChildren(...[
      now && h("div", { class: "card" }, h("div", { class: "row" }, h("span", { class: "spin" }), h("div", { class: "tight grow" }, h("h3", { class: "address" }, now.file.name), h("p", { class: "dim small" }, `${size(now.done)} of ${size(now.file.size)}${left ? `, ${left} more to go` : ""}. Keep this page open.`)), h("b", { class: "nums" }, `${Math.round((100 * now.done) / Math.max(1, now.file.size))}%`)), h("div", { class: "meter", style: { "margin-top": 0 } }, h("i", { style: { width: `${(100 * now.done) / Math.max(1, now.file.size)}%` } }))),
      ...failed.map((u) => h("div", { class: "note bad" }, icon("circle-alert"), h("div", { class: "grow" }, `${u.file.name}: ${u.error}`), h("button", { class: "icon", "aria-label": "Hide this message", onclick: () => { uploads.splice(uploads.indexOf(u), 1); drawTop(); } }, icon("x"))))].filter(Boolean));
  };
  const draw = () => {
    if (!got) return;
    const sorted = [...got.items].filter((i) => !find || i.name.toLowerCase().includes(find.toLowerCase()));
    if (order !== "name") sorted.sort((a, b) => b.folder - a.folder || (b[order] || 0) - (a[order] || 0));
    const change = canChange() && !(path === "" || path === "media" || path === "downloads"), names = [...picked];
    const rows = sorted.map((i) => {
      const full = here(path, i.name), text = [i.closed && "Only for the system", i.folder ? null : size(i.size), i.changed > 0 && new Date(i.changed * 1000).toLocaleDateString([], { dateStyle: "medium" })].filter(Boolean).join(", ");
      const inside = [h("span", { class: `kind${i.folder ? " folder" : ""}` }, icon(i.closed ? "lock" : looks(i))), h("span", { class: "tight grow" }, h("h3", {}, i.name), h("span", { class: "dim small nums" }, text))];
      if (choosing) return h("label", {}, h("input", { type: "checkbox", class: "tick", checked: picked.has(i.name), onchange: (e) => { e.target.checked ? picked.add(i.name) : picked.delete(i.name); draw(); } }), inside);
      return h("div", {}, i.folder ? h("a", { class: "row grow", href: link(full) }, inside) : h("button", { class: "bare grow", onclick: () => preview(full, i) }, inside), h("button", { class: "icon", "aria-label": `More for ${i.name}`, onclick: () => menu(i) }, icon("ellipsis")));
    });
    body.replaceChildren(...[
      h("div", { class: "row wrap" }, choosing ? [h("b", { class: "nums" }, `${picked.size} picked`), h("button", { onclick: () => { got.items.forEach((i) => picked.add(i.name)); draw(); } }, "All"), change && h("button", { disabled: !picked.size, onclick: () => move(names) }, icon("folder-input"), "Move"), h("button", { disabled: !picked.size, onclick: () => copy(names) }, icon("copy"), "Copy"), change && h("button", { class: "danger", disabled: !picked.size, onclick: pressed(null, () => trash(names)) }, icon("trash-2"), "Delete"), h("button", { class: "end", onclick: () => { choosing = false; picked.clear(); draw(); } }, "Done")]
        : [change && h("button", { class: "main", onclick: () => file.click() }, icon("upload"), "Upload"), change && h("button", { onclick: () => nameDialog("New folder", "", "Make", async (name) => { await files("make", { path, name }); await load(); }) }, icon("folder-plus"), "New folder"), (change || got.look) && got.items.length > 0 && h("button", { onclick: () => { choosing = true; draw(); } }, "Select"),
          got.items.length > 1 && h("label", { class: "sorts end" }, h("span", { class: "dim small" }, "Sort by"), h("select", { onchange: (e) => { order = e.target.value; localStorage.setItem("files-order", order); draw(); } }, [["name", "Name"], ["changed", "Newest"], ["size", "Largest"]].map(([v, w]) => h("option", { value: v, selected: v === order }, w))))]),
      got.kept && h("div", { class: "note" }, icon("info"), h("div", {}, `${got.kept} looks after these files and keeps a list of them. You can look here, but change them in ${got.kept}.`)),
      !got.write && !got.kept && !got.look && path && h("div", { class: "note warn" }, icon("info"), h("div", {}, desk.state.look_only ? "Look only is on, so you can open and download here, but nothing is changed." : "Your apps can read what is in here, but not change it.")),
      got.items.length > 30 && h("input", { type: "search", placeholder: "Find in this folder", value: find, "aria-label": "Find in this folder", oninput: (e) => { find = e.target.value; draw(); body.querySelector("input[type=search]")?.focus(); } }),
      rows.length ? h("div", { class: "card files" }, h("div", { class: "list" }, rows)) : h("div", { class: "card empty" }, icon(find ? "search" : "folder"), h("p", { class: "dim" }, find ? "Nothing with this name." : "Nothing in here yet."), !find && change && h("p", { class: "dim small" }, "Drag files here, or press Upload.")),
      got.more > 0 && h("p", { class: "dim small" }, `And ${got.more} more.`), h("p", { class: "dim small nums" }, `${size(got.free)} free on this drive.`), h("div", {}, h("button", { class: "link", onclick: pressed(null, async () => { hidden = !hidden; localStorage.setItem("files-hidden", hidden ? "1" : ""); await load(); }) }, hidden ? "Leave out hidden files" : "Show hidden files"))].filter(Boolean));
  };
  const steps = trail(path), shelf = shelfOf(path)?.kind || (path === "downloads" ? path : kind), row = shelf && !KINDS[shelf]?.keeper && (/^@[a-z0-9]{6}$/.test(path) || path === (KINDS[shelf] || DOWNLOADS).at) ? shelfRow(shelf, path) : null;
  main.append(file, h("div", { class: "head" }, h("nav", { class: "trail", "aria-label": "Where you are" }, h("a", { href: "#/files" }, "Files"), steps.slice(0, -1).map(([to, name]) => [icon("chevron-right"), h("a", { href: link(to) }, name)])), h("h1", {}, steps.at(-1)[1]), known && h("p", {}, known.how)), ...(row ? [row] : []), top, body);
  let over = 0;
  main.addEventListener("dragenter", (e) => { if (e.dataTransfer?.types.includes("Files")) { over++; main.classList.add("drop"); } });
  main.addEventListener("dragleave", () => { over = Math.max(0, over - 1); if (!over) main.classList.remove("drop"); });
  main.addEventListener("dragover", (e) => e.preventDefault());
  main.addEventListener("drop", (e) => { e.preventDefault(); over = 0; main.classList.remove("drop"); if (got && canChange() && e.dataTransfer.files.length) add(e.dataTransfer.files); });
  drawTop();
  load();
  return { main };
}

function trashPage() {
  const main = h("main", { class: "narrow" }), body = h("div", { class: "stack" });
  const load = async () => {
    const got = await files("bin");
    body.replaceChildren(...[got.items.length > 0 && h("div", {}, h("button", { class: "danger", onclick: pressed(null, async () => { if (await sure("Empty the trash?", "Everything in it is gone for good.", "Empty the trash")) { await files("empty", { all: true }); await load(); } }) }, icon("trash-2"), "Empty the trash")),
      got.items.length ? h("div", { class: "card files" }, h("div", { class: "list" }, got.items.map((i) => h("div", {}, h("span", { class: `kind${i.folder ? " folder" : ""}` }, icon(looks({ folder: i.folder, name: i.path }))), h("div", { class: "tight grow" }, h("h3", {}, i.path.split("/").at(-1)), h("p", { class: "dim small" }, `${trail(i.path).slice(0, -1).map((t) => t[1]).join(" / ") || "Files"}, ${size(i.size)}, deleted ${new Date(i.when * 1000).toLocaleDateString([], { dateStyle: "medium" })}`)),
        h("button", { onclick: pressed(null, async () => { await files("restore", { ids: [i.id] }); toast("It is back in its old place"); const kind = kindOf(i.path); if (kind) ask("scan", { kind }).catch(() => {}); await load(); }) }, icon("undo-2"), "Put back"))))) : h("div", { class: "card empty" }, icon("trash-2"), h("p", { class: "dim" }, "The trash is empty."))].filter(Boolean));
  };
  main.append(h("div", { class: "head" }, h("nav", { class: "trail", "aria-label": "Where you are" }, h("a", { href: "#/files" }, "Files")), h("h1", {}, "Trash"), h("p", {}, "What you delete stays here for 30 days. It still takes up room until then.")), body);
  load().catch((e) => body.replaceChildren(h("p", { class: "dim" }, e.message)));
  return { main };
}

export function filesPage(pieces) {
  const path = pieces.filter(Boolean).map(decodeURIComponent).join("/");
  return !path ? overview() : path === "trash" ? trashPage() : explorer(path === "all" ? "" : path);
}
