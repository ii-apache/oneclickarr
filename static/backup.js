// The Backups page: where copies go, what is in them, and putting things back.
import { ago, ask, h, icon, logo, pressed, send, size, sure, sureWithPassword, toast } from "/ui.js";
import { backTabs } from "/keep.js";
import { connectDrive, KINDS } from "/files.js";
import { folderField } from "/fields.js";
import { already, theirCard, theirRow, theirTodos } from "/already.js";
import { desk, jobs, refresh, start } from "/app.js";
import { looks } from "/others.js";

const back = (what, more = {}) => ask("backup", { ...more, what });
const LOOK = { disk: ["usb", "#3a5a72"], folder: ["server", "#3a5a72"], s3: ["cloud-upload", "#1d6fd1"], sftp: ["globe", "#0f766e"] };
const name = (kind) => ({ tv: "TV shows", cloud: "Nextcloud files" })[kind] || KINDS[kind].name;
const day = (t) => { const d = new Date(t * 1000), today = new Date(), past = Math.round((new Date(today.toDateString()) - new Date(d.toDateString())) / 86400000), clock = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); return `${past === 0 ? "today" : past === 1 ? "yesterday" : d.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric", ...(past > 300 ? { year: "numeric" } : {}) })} at ${clock}`; };
const Day = (t) => day(t).replace(/^./, (c) => c.toUpperCase());

function dialog(title, ...body) {
  const box = h("dialog", { "aria-label": title }, h("div", { class: "stack" }, h("h2", {}, title), body)), close = () => { box.close(); box.remove(); };
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
  return { box, close };
}
const row = (i, title, text, work) => h("button", { type: "button", class: "pack", onclick: work }, icon(i), h("span", { class: "tight grow" }, h("b", {}, title), text && h("span", { class: "dim small" }, text)), icon("chevron-right"));
const typed = (label, hint, props = {}) => { const box = h("input", { type: "text", autocapitalize: "none", spellcheck: "false", autocomplete: "off", ...props }); return [h("label", { class: "field" }, label, hint && h("span", { class: "hint" }, hint), box), box]; };

// ---- Choosing a place, for a new backup or to find an old one ----
const ONLINE = [
  { id: "b2", name: "Backblaze B2", text: "The easiest one. The first 10 GB are free.", icon: "cloud-upload", kind: "b2", link: "https://secure.backblaze.com/app_keys.htm", steps: ["Make an account at Backblaze, or sign in.", "Open Application Keys and press Add a New Application Key.", "Type any name, leave the rest as it is, and press Create New Key.", "Copy the two codes it shows into the fields below."], user: "keyID", word: "applicationKey" },
  { id: "s3", name: "Another online storage", text: "Cloudflare R2, Wasabi, IDrive e2, Hetzner, Amazon S3 and others that speak S3", icon: "cloud", kind: "s3", steps: ["On the page of your provider, make a bucket. Keep it private.", "Make an access key that may read and write in it.", "Your provider shows the endpoint next to the bucket or the key."], user: "Access key", word: "Secret key" },
  { id: "sftp", name: "Another server or a Storage Box", text: "Anything you can reach with SFTP, also the computer of a friend", icon: "globe", kind: "sftp", steps: ["For a Hetzner Storage Box, switch on SSH support and External Reachability in its settings. Its port is 23."], user: "Username", word: "Password" },
];
export function choosePlace(old, done) {
  const body = h("div", { class: "stack" }), { close } = dialog(old ? "Where is your backup?" : "Where should the copies go?", body);
  const cancel = () => h("button", { type: "button", class: "end", onclick: close }, "Cancel");
  const again = () => h("button", { type: "button", onclick: first }, "Back");

  // Tries the place. "locked" means there is a backup already, which opens only with its key
  const take = async (place, key) => {
    const got = await back(old ? "open" : "add", { ...place, key });
    if (!got.locked) { close(); await refresh(true).catch(() => {}); return done(got); }
    const spot = h("div", {}), [field, box] = typed("Recovery key", "Six groups of four letters and numbers. OneClickarr showed it when the backup was made.", { placeholder: "XXXX-XXXX-XXXX-XXXX-XXXX-XXXX", autocapitalize: "characters" });
    const go = h("button", { class: "main" }, "Open"), form = h("form", { class: "stack" }, h("p", { class: "dim" }, key ? "This key does not fit. Compare it letter by letter." : old ? "Found it. It is locked, so nobody else can read it." : "There is a backup of OneClickarr in this place already. Type its recovery key to go on with it, or go back and pick an empty folder."), field, spot, !old && h("div", {}, h("button", { type: "button", onclick: pressed(null, () => take({ ...place, apart: true }), spot) }, "It is not from OneClickarr, make a separate folder")), h("div", { class: "row wrap" }, again(), cancel(), go));
    form.addEventListener("submit", pressed(go, () => { if (!box.value.trim()) throw new Error("Type the recovery key first."); return take(place, box.value); }, spot));
    body.replaceChildren(form);
    box.value = key || "";
    box.focus();
  };
  const busy = (text) => body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, text)));
  const attempt = async (place, text) => { busy(text); try { await take(place); } catch (e) { body.replaceChildren(h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, e.message)), h("div", { class: "row" }, again(), cancel())); } };

  const usb = async () => {
    busy("Looking for disks");
    let disks = [];
    try { ({ disks } = await back("find")); } catch (e) { toast(e.message); }
    body.replaceChildren(...[...disks.map((d) => row(d.usb ? "usb" : "hard-drive", d.name, `${size(d.size)}${d.usb ? ", USB" : ", in this computer"}`, () => attempt({ kind: "disk", uuid: d.uuid }, "Getting the disk ready. The first time also downloads the backup program."))),
      !disks.length && h("div", { class: "note" }, icon("info"), h("div", {}, "No disk was found. Plug it in and wait a few seconds. A brand new one may need formatting first: open the program Disks of this computer, pick it and choose Format Partition.")),
      disks.length > 0 && !old && h("p", { class: "dim small" }, "What is on the disk stays. The copies go in a folder of their own. You can unplug it whenever no backup is running."),
      h("div", { class: "row wrap" }, again(), h("button", { type: "button", onclick: usb }, icon("refresh-cw"), "Look again"), cancel())].filter(Boolean));
  };
  const nas = () => {
    const use = (id) => attempt({ kind: "folder", path: `@${id}/OneClickarr backup` }, "Looking into it. The first time also downloads the backup program."), have = desk.state.drives.filter((d) => !d.away);
    if (!have.length) { close(); return connectDrive((got) => { choosePlace(old, done).nas(got.id); }); }
    body.replaceChildren(...have.map((d) => row(d.kind === "disk" ? "hard-drive" : "server", d.name, d.used?.length && !old ? "Your apps keep things here too. A second place is safer for those." : d.share, () => use(d.id))), row("plug", "Connect another one", null, () => { close(); connectDrive((got) => { choosePlace(old, done).nas(got.id); }); }), h("div", { class: "row" }, again(), cancel()));
  };
  const folder = () => {
    const field = folderField("Folder", "", { hint: "Best on another disk than your media. A folder that does not exist yet is made." }), spot = h("div", {}), go = h("button", { class: "main" }, "Use this folder");
    const form = h("form", { class: "stack" }, field.el, spot, h("div", { class: "row wrap" }, again(), cancel(), go));
    form.addEventListener("submit", pressed(go, () => { if (!field.value()) throw new Error("Pick a folder first."); return take({ kind: "folder", path: field.value() }); }, spot));
    body.replaceChildren(form);
  };
  const online = () => body.replaceChildren(h("p", { class: "dim" }, "Everything is locked with your own key before it leaves. The provider can't read it."), ...ONLINE.map((o) => row(o.icon, o.name, o.text, () => signIn(o))), h("div", { class: "row" }, again(), cancel()));
  const signIn = (o) => {
    const [userField, user] = typed(o.user), [wordField, word] = typed(o.word, null, { type: "password", autocomplete: "new-password" }), extra = {}, more = [];
    const add = (key, ...how) => { const [el, box] = typed(...how); extra[key] = box; more.push(el); };
    if (o.id === "s3") { add("endpoint", "Endpoint", "For example s3.eu-central-1.wasabisys.com"); add("bucket", "Name of the bucket"); }
    if (o.id === "sftp") { add("host", "Address of the server", null, { placeholder: "u12345.your-storagebox.de" }); add("port", "Port", null, { type: "number", value: "22" }); extra.host.addEventListener("input", () => { if (/your-storagebox\.de$/.test(extra.host.value.trim())) extra.port.value = 23; }); }
    const spot = h("div", {}), go = h("button", { class: "main" }, old ? "Find my backup" : "Connect");
    const form = h("form", { class: "stack" }, h("div", { class: "guide" }, h("ol", {}, o.steps.map((s) => h("li", {}, s))), o.link && h("p", {}, h("a", { href: o.link, target: "_blank", rel: "noreferrer" }, `Open ${o.name}`))), more, userField, wordField, spot, h("div", { class: "row wrap" }, h("button", { type: "button", onclick: online }, "Back"), cancel(), go));
    form.addEventListener("submit", pressed(go, () => take({ kind: o.kind, user: user.value.trim(), password: word.value.trim(), ...Object.fromEntries(Object.entries(extra).map(([k, b]) => [k, b.value.trim()])) }), spot));
    body.replaceChildren(h("h3", {}, o.name), form);
  };
  function first() {
    body.replaceChildren(row("usb", "A USB disk", old ? "Plug it in first" : "Plug it in, and copies are made by themselves", usb), row("server", "A NAS", "A box with disks on your home network", nas), row("cloud-upload", "An online provider", old ? "Backblaze B2 and others" : "Safe from fire and theft too", online), row("folder", "Another folder", "For example on a second disk that is open already", folder), h("div", { class: "row" }, cancel()));
  }
  first();
  return { nas: (id) => attempt({ kind: "folder", path: `@${id}/OneClickarr backup` }, "Looking into it. The first time also downloads the backup program.") };
}

// ---- The recovery key ----
function showKey(key, fresh, done) {
  const word = h("p", { class: "key", tabindex: 0 }, key);
  const text = `Recovery key of the OneClickarr backups of ${desk.state.settings.name}\n\n${key}\n\nKeep this somewhere else than on this computer. Without it nobody can open the backups, not even you.\n\nTo get everything back on a new computer: install OneClickarr, and press "I have a backup" on its first page.\n`;
  const save = h("button", { type: "button", onclick: () => { const a = h("a", { href: URL.createObjectURL(new Blob([text], { type: "text/plain" })), download: "oneclickarr-recovery-key.txt" }); document.body.append(a); a.click(); a.remove(); } }, icon("download"), "Save as a file");
  const copy = navigator.clipboard && h("button", { type: "button", onclick: async () => { await navigator.clipboard.writeText(key); toast("Copied"); } }, icon("copy"), "Copy");
  const kept = h("input", { type: "checkbox", onchange: () => { go.disabled = !kept.checked; } }), go = h("button", { class: "main end", disabled: fresh, onclick: () => { close(); done?.(); } }, fresh ? "Continue" : "Done");
  const { box, close } = dialog("Your recovery key", h("p", { class: "dim" }, "Your copies are locked. This key opens them, for example when this computer is gone. Write it down, or save it on your phone or in a password manager."), word, h("div", { class: "row wrap" }, copy, save), fresh && h("label", { class: "check" }, h("span", {}, "I have saved it somewhere else than on this computer"), kept), h("div", { class: "row" }, go));
  if (fresh) box.addEventListener("cancel", (e) => { e.preventDefault(); e.stopImmediatePropagation(); }, true);
}

// ---- What is saved ----
function choose(b, fresh) {
  const own = (kind) => desk.state.apps[KINDS[kind].keeper], boxes = {}, sums = {}, total = h("p", { class: "dim small nums" });
  const kinds = Object.keys(KINDS).filter((k) => (!KINDS[k].keeper || own(k)) && (!KINDS[k].needs || desk.state.apps[KINDS[k].needs]));
  const line = (key, title, hint, locked) => { sums[key] = h("div", { class: "dim small nums" }); boxes[key] = h("input", { type: "checkbox", checked: locked || b.what.includes(key), disabled: locked, onchange: () => add() }); return h("label", { class: "check" }, h("span", {}, title, hint && h("span", { class: "hint" }, hint)), sums[key], boxes[key]); };
  let sizes = {}, alive = true;
  const add = () => { for (const k in sums) sums[k].textContent = sizes[k] === undefined ? "" : size(sizes[k]); const on = Object.keys(boxes).filter((k) => boxes[k].checked); total.textContent = on.every((k) => sizes[k] !== undefined) ? `Together ${size(on.reduce((n, k) => n + sizes[k], 0))}. After the first time only what changed is copied.` : "Counting how much there is"; };
  const count = async () => { while (alive) { try { const got = await back("sizes"); sizes = got.sizes; add(); if (!got.busy) return; } catch { return; } await new Promise((r) => setTimeout(r, 2000)); } };
  const hour = h("select", {}, Array.from({ length: 24 }, (_, i) => h("option", { value: i, selected: i === b.hour }, new Date(2020, 0, 1, i).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })))), every = h("select", {}, h("option", { value: "day", selected: b.every === "day" }, "Every night"), h("option", { value: "week", selected: b.every === "week" }, "Every week, on Sunday"));
  const limit = h("input", { type: "number", min: 0, value: b.limit || "", placeholder: "No limit" }), spot = h("div", {}), go = h("button", { class: "main" }, fresh ? "Make the first copy now" : "Save");
  const order = [...kinds].sort((a, c) => !KINDS[a].keeper - !KINDS[c].keeper), online = ["s3", "sftp"].includes(b.kind);
  const form = h("form", { class: "stack" }, h("div", { class: "lines" }, line("settings", "Your apps", "Their settings, accounts and what you have watched", true), order.map((k) => line(k, name(k), KINDS[k].keeper ? "Only you have these" : null))), total,
    h("div", { class: "row wrap" }, h("label", { class: "field grow" }, "How often", every), h("label", { class: "field grow" }, "At", hour)),
    online && h("details", {}, h("summary", {}, "Advanced settings"), h("label", { class: "field" }, "Fastest upload, in Mbit per second", h("span", { class: "hint" }, "So the rest of the house can still use the internet."), limit)), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: () => stop() }, fresh ? "Later" : "Cancel"), go));
  form.addEventListener("submit", pressed(go, async () => {
    await back("change", { id: b.id, kinds: kinds.filter((k) => boxes[k].checked), hour: +hour.value, every: every.value, limit: Math.max(0, Math.round(+limit.value || 0)) });
    if (fresh) await back("run", { id: b.id });
    stop();
    await refresh();
  }, spot));
  const { close, box } = dialog("What should be saved?", form), stop = () => { alive = false; close(); };
  box.addEventListener("cancel", () => { alive = false; });
  add();
  count();
}

// ---- Getting something back ----
async function putBack(b) {
  const body = h("div", { class: "stack" }), { close } = dialog("Get something back", body);
  const end = (...more) => h("div", { class: "row wrap" }, more, h("button", { type: "button", class: "end", onclick: close }, "Cancel"));
  const wait = (text) => body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, text)), end());
  const fail = (e, again) => body.replaceChildren(h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, e.message)), end(again && h("button", { type: "button", onclick: again }, "Back")));
  let copies = [], shown = 8;
  const list = () => body.replaceChildren(...[h("p", { class: "dim" }, "From which day?"), h("div", { class: "stack" }, copies.slice(0, shown).map((c) => row("archive", Day(c.when), [size(c.size), c.parts.settings && "apps", ...c.own.concat(c.kinds).map((k) => name(k).toLowerCase().replace("tv", "TV").replace("nextcloud", "Nextcloud"))].filter(Boolean).join(", "), () => from(c)))), copies.length > shown && h("button", { type: "button", onclick: () => { shown += 20; list(); } }, "Show older ones"), end()].filter(Boolean));
  const from = (c) => {
    const say = (k) => () => inside(c, k, k);
    body.replaceChildren(h("p", { class: "dim" }, `From ${day(c.when)}. What do you want back?`), ...[c.parts.settings && row("layout-grid", "An app, the way it was", "Its settings, accounts and lists", () => apps(c)), ...c.own.concat(c.kinds).map((k) => row(KINDS[k].icon, name(k), "One file, a folder or everything", say(k)))].filter(Boolean), end(h("button", { type: "button", onclick: list }, "Back")));
  };
  const apps = async (c) => {
    wait("Looking into the copy");
    try {
      const { apps: found, others = [] } = await back("apps", { id: b.id, copy: c.parts.settings });
      body.replaceChildren(h("p", { class: "dim" }, `Which app should be the way it was ${day(c.when)}?`), h("div", { class: "browse tall" }, found.map((a) => h("button", { type: "button", onclick: async () => {
        const spec = desk.catalog.apps[a];
        close();
        if (await sure(`Put back ${spec.name}?`, `${desk.state.apps[a] ? `What changed in ${spec.name} since ${day(c.when)} is lost.` : `${spec.name} is installed again with the settings of ${day(c.when)}.`} Your movies, photos and other files are not touched.`, "Put back")) await start("backup", { what: "app", id: b.id, copy: c.parts.settings, app: a });
      } }, logo(desk.catalog.apps[a]), desk.catalog.apps[a].name)), others.map((o) => { const it = lookOf(o.name); return h("button", { type: "button", onclick: () => other(c, o, it) }, logo(it), it.name); })), end(h("button", { type: "button", onclick: () => from(c) }, "Back")));
    } catch (e) { fail(e, () => from(c)); }
  };
  // One that OneClickarr did not make: back to its place only when the container is still there
  const lookOf = (n) => { const o = desk.state.others.find((x) => x.name === n); return o ? looks(o) : { name: n, icon: "box", color: "#5b6472" }; };
  const other = (c, o, it) => {
    const go = async (home) => { close(); await start("backup", { what: "other", id: b.id, copy: c.parts.settings, name: o.name, home, when: c.when }); if (!home) toast("On its way to a folder of its own"); };
    body.replaceChildren(h("p", { class: "dim" }, `${it.name}, from ${day(c.when)}`), h("div", { class: "stack" }, o.here && row("undo-2", "Put it back the way it was", `It stops for a moment. ${o.with.length ? "Its database goes back too. " : ""}When it does not start with the old files, those of today come back.`, async () => { close(); if (await sure(`Put back ${it.name}?`, `What changed in it since ${day(c.when)} is lost.`, "Put back")) await go(true); }),
      row("folder", "Only get its files", "Into a folder of their own, next to your media. Nothing else changes.", () => go(false))), end(h("button", { type: "button", onclick: () => apps(c) }, "Back")));
  };
  const inside = async (c, kind, path) => {
    wait("Looking into the copy");
    const copy = c.own.includes(kind) ? c.parts.settings : c.parts.media, up = () => (path === kind ? from(c) : inside(c, kind, path.slice(0, path.lastIndexOf("/"))));
    try {
      const { things } = await back("inside", { id: b.id, copy, path }), picked = new Set(), spot = h("div", {}), top = path === kind;
      const get = (paths, home) => async () => { await start("backup", { what: "get", id: b.id, copy, paths, home, when: c.when }); close(); toast(home ? "What is missing comes back to its place" : "They are on their way to a folder of their own"); };
      const some = h("button", { type: "button", class: "main", disabled: true });
      const draw = () => { some.disabled = !picked.size; some.replaceChildren(picked.size ? `Get ${picked.size} back` : "Pick something"); };
      some.addEventListener("click", pressed(some, () => get([...picked], false)(), spot));
      draw();
      body.replaceChildren(...[h("p", { class: "dim address" }, path.split("/").map((p, i) => (i ? p : name(kind))).join(" / ")),
        h("div", { class: "browse tall" }, things.map((t) => h("div", { class: "row" }, h("input", { type: "checkbox", "aria-label": `Pick ${t.name}`, onchange: (e) => { picked[e.target.checked ? "add" : "delete"](`${path}/${t.name}`); draw(); } }), h("button", { type: "button", class: "grow", disabled: !t.folder, onclick: () => inside(c, kind, `${path}/${t.name}`) }, icon(t.folder ? "folder" : "file"), h("span", { class: "tight address" }, t.name), !t.folder && h("span", { class: "dim small nums" }, size(t.size))))), !things.length && h("p", { class: "dim small", style: { padding: "10px 14px" } }, "This folder was empty.")),
        h("p", { class: "dim small" }, `What you pick goes in a new folder called Restored in your main folder, so nothing is replaced.`), spot,
        top && things.length > 0 && kind !== "cloud" && h("button", { type: "button", onclick: pressed(null, get([kind], true), spot) }, icon("undo-2"), "Put back everything that is missing"), end(h("button", { type: "button", onclick: up }, "Back"), some)].filter(Boolean));
    } catch (e) { fail(e, up); }
  };
  wait("Looking which copies there are");
  try { ({ copies } = await back("copies", { id: b.id })); if (copies.length) list(); else fail(new Error("There is no finished copy yet.")); } catch (e) { fail(e); }
}

// ---- The page ----
function added(got) {
  const go = () => { const b = desk.state.backups.find((x) => x.id === got.id); if (b) choose(b, true); };
  if (got.key) showKey(got.key, true, go); else go();
}
export function backupText(b) {
  if (b.running) return b.running.text;
  if (b.away) return b.good ? "Not plugged in. The next copy is made when you plug it in." : "Not plugged in";
  if (b.error && !b.good) return b.error;
  return b.good ? `Last copy ${day(b.good.when)}` : `The first copy is made at ${new Date(2020, 0, 1, b.hour).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`;
}
const late = (b) => Date.now() / 1000 - (b.good?.when || 0) > (b.every === "week" ? 15 : 8) * 86400;
export const backupState = (b) => (b.running ? "busy" : b.good && late(b) ? "problem" : b.error && !b.error.startsWith("Saved") && !b.error.startsWith("You stopped") ? "problem" : b.good ? "running" : "stopped");
function card(b) {
  const spot = h("div", {}), run = b.running, act = (what, word) => pressed(null, async () => { await back(what, { id: b.id }); await refresh(); if (word) toast(word); }, spot);
  const facts = b.good && [["In the copy", size(b.good.size)], b.good.added > 0 && ["Added last time", size(b.good.added)], b.room && ["Room left", size(b.room.free)], [b.every === "day" ? "Every night" : "Every Sunday", new Date(2020, 0, 1, b.hour).toLocaleTimeString([], { hour: "numeric" })]].filter(Boolean);
  const forget = async () => { if (await sure(`Disconnect ${b.name}?`, "No new copies are made there. The ones that are there stay, and still open with your recovery key.", "Disconnect")) { await back("forget", { id: b.id }); await refresh(); } };
  return h("div", { class: "card panel" }, h("div", { class: "row wrap" }, logo({ icon: LOOK[b.kind][0], color: LOOK[b.kind][1] }), h("div", { class: "tight grow" }, h("h3", {}, h("span", { class: `dot ${backupState(b)}` }), b.name), h("p", { class: "dim small" }, backupText(b))),
    run ? h("button", { onclick: act("stop", "Stopping") }, "Stop") : h("button", { class: "main", disabled: b.away, onclick: act("run") }, "Back up now")),
    run && h("div", {}, h("div", { class: "meter" }, h("i", { style: { width: `${run.percent || 0}%` } })), h("p", { class: "dim small nums", style: { "margin-top": "8px" } }, [run.percent !== null && `${run.percent}%`, run.left > 60 && `about ${ago(run.left)} to go`, "You can go on using everything."].filter(Boolean).join(", ").replace(/, You/, ". You"))),
    b.error && !run && h("div", { class: `note${b.error.startsWith("You") ? "" : " bad"}` }, icon("circle-alert"), h("div", {}, b.error)),
    b.same && h("div", { class: "note warn" }, icon("info"), h("div", {}, "This is on the same disk as your apps. When that disk breaks, the copies are gone too. Add a second place.")),
    facts && h("div", { class: "figures", style: { "grid-template-columns": "repeat(auto-fit, minmax(120px, 1fr))" } }, facts.map(([label, value]) => h("div", { class: "figure" }, h("b", {}, value), h("span", {}, label)))),
    b.trial && h("div", { class: `note${b.trial.ok === false ? " bad" : ""}` }, icon(b.trial.ok ? "shield-check" : b.trial.ok === false ? "circle-alert" : "info"), h("div", {}, h("b", {}, b.trial.ok ? "Tested. " : b.trial.ok === false ? "The test failed. " : "Not known. "), `${b.trial.text} (${new Date(b.trial.when * 1000).toLocaleDateString()})`)),
    h("p", { class: "dim small" }, `Saves your ${["apps", ...b.what.map((k) => name(k).toLowerCase().replace("tv", "TV").replace("nextcloud", "Nextcloud"))].join(", ").replace(/, ([^,]+)$/, " and $1")}.`), spot,
    h("div", { class: "row wrap" }, h("button", { disabled: b.away || !b.good, onclick: () => putBack(b) }, icon("undo-2"), "Get something back"), h("button", { onclick: () => choose(b) }, icon("list-checks"), "What and when"), h("button", { disabled: b.away || !b.good || Boolean(run), onclick: act("trial", "The test runs now. Your apps are not touched.") }, icon("shield-check"), "Test it"), h("button", { class: "end", onclick: pressed(null, forget), disabled: Boolean(run) }, icon("unplug"), "Disconnect")));
}
export function backupsPage() {
  const body = h("div", { class: "stack", style: { gap: "28px" } }), add = () => choosePlace(false, added);
  const main = h("main", { class: "narrow" }, backTabs("#/backups"), h("div", { class: "head" }, h("h1", {}, "Backups"), h("p", {}, "A copy of your apps, photos and files in another place, made by itself every night.")), body);
  const draw = () => {
    const list = desk.state.backups;
    body.replaceChildren(...[...jobs().slice(0, 2), ...list.map(card), theirCard(),
      list.length ? h("div", { class: "row wrap" }, h("button", { onclick: add }, icon("plus"), "Add another place"), h("button", { class: "end", onclick: () => sureWithPassword("Show the recovery key?", ["Whoever has this key can open your copies."], "Show", async (password) => { const { key } = await send("/api/key", { password }); setTimeout(() => showKey(key, false), 50); }) }, icon("key-round"), "Recovery key"))
        : h("div", { class: "card" }, h("div", { class: "head" }, h("h2", {}, already().backups.length ? "One more copy, made by OneClickarr" : "Don't lose anything"), h("p", {}, already().backups.length ? "Your own backups go on as they are. This one also knows your apps: it can put back a single app, a photo or the whole server, and it is tested every month." : "Disks break, and mistakes happen. Pick a place once, and OneClickarr does the rest: it copies only what changed, keeps older copies too, and puts back a single photo or the whole server.")), h("div", {}, h("button", { class: "main", onclick: add }, "Set up backups"))),
      h("p", { class: "dim small" }, "New to this? ", h("a", { href: "#/guides/backup" }, "Read the guide"), ".")].filter(Boolean));
  };
  draw();
  return { main, draw };
}
export function backupBox() {
  return h("div", { class: "card" }, h("div", { class: "row" }, h("h3", { class: "grow" }, "Backups"), h("a", { href: "#/backups" }, "Open")), h("div", { class: "list" }, already().backups.map((b) => theirRow(b)), desk.state.backups.map((b) => h("a", { href: "#/backups" }, h("span", { class: `dot ${backupState(b)}` }), h("div", { class: "tight grow" }, h("h3", {}, b.name), h("p", { class: "dim small" }, backupText(b))), b.running && b.running.percent !== null && h("b", { class: "nums" }, `${b.running.percent}%`)))));
}
export function backupTodos() {
  return [...theirTodos(), ...desk.state.backups.filter((b) => !b.running && b.good && (backupState(b) === "problem" || b.away) && (late(b) || b.error)).map((b) => (late(b) ? [`No new copy on ${b.name} for ${Math.floor((Date.now() / 1000 - b.good.when) / 86400)} days`, b.away ? "Plug the disk in. The copy is made by itself." : b.error || "Look at the Backups page."] : [`The backup to ${b.name} did not work`, b.error]))];
}
