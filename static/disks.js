// Disks that are plugged in: boxes with several of them, preparing empty ones, and taking them out safely.
import { ask, h, icon, pressed, send, size, sure, sureWithPassword, toast } from "/ui.js";
import { desk, refresh } from "/app.js";

const names = (list) => list.map((a) => desk.catalog.apps[a]?.name || a).join(", ").replace(/, ([^,]*)$/, " and $1");
const tb = (n) => (n >= 1e12 ? `${(n / 1e12).toFixed(1).replace(/\.0$/, "")} TB` : `${Math.round(n / 1e9)} GB`);  // the way it is printed on the disk

// Every box and disk, for the window "Connect a NAS or a disk". use(disk): opens one that has files on it
export function diskRows({ boxes, combine, parity, nas }, use, close) {
  const line = (i, title, text, acts) => h("div", { class: "disk" }, icon(i), h("div", { class: "tight grow" }, h("b", {}, title), h("span", { class: "dim small" }, text)), acts);
  const one = (d) => {
    const i = d.ssd ? "cpu" : "hard-drive", label = `${d.name}, ${tb(d.size)}`;
    if (d.state === "files") return d.open.map((f) => h("button", { type: "button", class: "pack", onclick: pressed(null, () => use(f)) }, icon(i), h("span", { class: "tight grow" }, h("b", {}, f.name), h("span", { class: "dim small" }, `${tb(f.size)}, has files on it (${f.system})${f.disks > 1 ? `, ${f.disks} disks together` : ""}`)), icon("chevron-right")));
    if (d.state === "empty") return line(i, label, nas ? `Empty. ${nas} looks after the disks here, so prepare it there.` : "Looks empty", null);
    if (d.state === "mine") return line(i, label, "Connected already", h("span", { class: "pill good" }, "In use"));
    if (d.state === "part") return line(i, label, "Works together with other disks", null);
    if (d.state === "open") return line(i, label, `Open on this computer in ${d.at[0]}. Pick that folder when you choose a place.`, null);
    return line(i, label, d.why, d.tool && h("button", { type: "button", class: "get", onclick: () => openRaid(d, close) }, "Open it"));
  };
  // Two disks of one mirror are one place, so they are one row, also when they are in two boxes
  const seen = new Set(), rows = (g) => g.disks.filter((d) => { const u = d.state === "files" && d.open.map((f) => f.uuid).join(); if (!u) return true; if (seen.has(u)) return false; seen.add(u); return true; }).map(one).flat();
  const loose = boxes.filter((g) => !g.box);
  const acts = () => {
    const list = boxes.flatMap((g) => g.disks), empty = list.filter((d) => d.state === "empty"), full = list.filter((d) => d.wipe && d.state !== "empty"), begin = (all) => { close(); prepareDisks(all, { combine, parity }); };
    if (nas || !empty.length && !full.length) return null;
    return h("div", { class: "row wrap" }, empty.length > 0 && h("button", { type: "button", class: "main", onclick: () => begin(empty) }, empty.length > 1 ? `Prepare the ${empty.length} empty disks` : "Prepare the empty disk"),
      full.length > 0 && h("button", { type: "button", onclick: () => begin([...empty, ...full]) }, list.length > 1 ? "Wipe disks or make a RAID" : "Wipe this disk"));
  };
  const slow = (g) => g.slow && h("div", { class: "note warn" }, icon("circle-alert"), h("div", {}, "It runs at the slow speed of old USB plugs. Use a blue plug or USB-C, and the cable that came with it."));
  return [...boxes.filter((g) => g.box).map((g) => h("div", { class: "stack" }, h("h3", {}, `${g.name} with ${g.disks.length} disks`), slow(g), rows(g))),
    loose.length > 0 && h("div", { class: "stack" }, h("h3", {}, "In or on this computer"), loose.map((g) => [slow(g), rows(g)]).flat(2)), acts()].filter(Boolean);
}

async function openRaid(d, close) {
  if (!await sure("Open this RAID?", `${d.tool.have ? "" : `Your Linux gets ${d.tool.program} first, the program for this kind of RAID. `}The disks are only opened the way they are. When one of them is missing, it stays closed.`, "Open it")) return;
  try { await ask("disks", { what: "open", disk: d.id }); close(); await refresh(); toast("Opening it. After that, look for it again under “Connect a NAS or a disk”."); } catch (e) { toast(e.message); }
}

const holds = (x) => {  // what is on a disk, in one or two sentences
  if (x.empty) return "Empty";
  const parts = x.found.filter((f) => f.names.length || f.used > 5e8).map((f) => `${f.name ? `“${f.name}”: ` : ""}${size(f.used)}${f.names.length ? `, with ${f.names.slice(0, 5).join(", ")}${f.more + f.names.length > 5 ? ` and ${f.more + f.names.length - 5} more` : ""}` : ""}`);
  return [x.system && "A whole system is on it.", ...parts.map((p) => `${p}.`), x.group && "It belongs to a group of disks. Without it, the others may not open any more.", x.unread && "Some of what is on it can't be read here.", !parts.length && !x.unread && !x.system && "No files were found on it."].filter(Boolean).join(" ");
};

export function prepareDisks(disks, { combine, parity }) {
  const some = disks.some((d) => d.state !== "empty"), title = some ? disks.length > 1 ? "Wipe disks or make a RAID" : "Wipe this disk" : "Prepare empty disks";
  const box = h("dialog", { "aria-label": title }), close = () => { box.close(); box.remove(); }, spot = h("div", {});
  const inside = {}, hints = {}, left = {};  // left: a disk that looked empty, but is not
  // Empty ones are picked already. One with something on it only when the person picks it
  const picked = disks.map((d) => ({ d, tick: h("input", { type: "checkbox", checked: d.state === "empty", onchange: () => { look(d); draw(); } }) }));
  const name = h("input", { type: "text", maxlength: 12, value: "Media", autocapitalize: "words" }), ways = h("div", { class: "choices", role: "radiogroup", "aria-label": "What the disks become" });
  const go = h("button", { class: "main" }, "Continue");
  let way = "";
  const chosen = () => picked.filter((p) => p.tick.checked).map((p) => p.d), full = (d) => d.state !== "empty" || Boolean(left[d.id]);
  const look = async (d) => {
    if (!full(d) || inside[d.id]) return;
    hints[d.id].textContent = `${tb(d.size)}. Looking at what is on it`;
    try { inside[d.id] = await ask("disks", { what: "inside", disk: d.id }); hints[d.id].textContent = `${tb(d.size)}. ${holds(inside[d.id])}`; } catch (e) { picked.find((p) => p.d === d).tick.checked = false; hints[d.id].textContent = `${tb(d.size)}. ${e.message}`; }
    draw();
  };
  const draw = () => {
    const on = chosen(), n = on.length, sum = on.reduce((x, d) => x + d.size, 0), most = Math.max(0, ...on.map((d) => d.size)), least = Math.min(...on.map((d) => d.size));
    const list = [combine && n > 1 && ["mirror", "Everything twice", tb(Math.min(sum / 2, sum - most)), "RAID 1. One disk may break, and nothing is lost."],
      parity && n > 2 && ["parity", "Safe, with more room", tb((n - 1) * least), "RAID 5. One disk may break, and nothing is lost. A new disk takes a day or more to fill, and until then no other may break."],
      combine && n > 1 && ["one", "One big place", tb(sum), "The most room. When one disk breaks, all of it is lost, so only for what you can get again."],
      n > 0 && ["each", n > 1 ? "Each disk on its own" : "One place", n > 1 ? `${n} places` : tb(sum), n > 1 ? "When one disk breaks, only what was on it is lost." : "When the disk breaks, what was on it is lost."]].filter(Boolean);
    if (!list.some(([id]) => id === way)) way = list[0]?.[0] || "";
    ways.replaceChildren(...list.map(([id, word, room, text]) => h("button", { type: "button", class: "choice", role: "radio", "aria-checked": String(id === way), onclick: () => { way = id; draw(); ways.querySelector("[aria-checked=true]").focus(); } }, h("span", { class: "tight grow" }, h("b", {}, word), h("span", { class: "dim small" }, text)), h("b", { class: "nums" }, room))));
    if (!n) ways.replaceChildren(h("p", { class: "dim small" }, "Pick the disks you want to use."));
    go.disabled = !n || on.some((d) => full(d) && !inside[d.id]);
    go.className = on.some(full) ? "danger" : "main";
  };
  go.addEventListener("click", pressed(go, async () => {
    const on = chosen(), ids = on.map((d) => d.id), called = name.value.trim();
    const blank = on.filter((d) => !full(d));
    if (!/^[A-Za-z0-9][A-Za-z0-9 _-]{0,11}$/.test(called)) throw new Error("Give it a short name: up to 12 letters and numbers.");
    const result = { mirror: "They become a pair that keeps everything twice.", parity: "They become one place in which one disk may break.", one: "They become one big place.", each: on.length > 1 ? "Each becomes a place of its own." : "It becomes a place for your files." }[way];
    const uneven = Math.min(...on.map((d) => d.size)) < 0.5 * Math.max(...on.map((d) => d.size)) && (way === "parity" || way === "mirror" && on.length === 2);
    if (uneven && !await sure("Use disks of different sizes?", "Most of the bigger one stays unused in this kind of RAID. Two similar disks give you more room.", "Use them")) return;
    const seals = {};
    if (blank.length) { go.textContent = "Checking the disks"; try { Object.assign(left, (await ask("disks", { what: "check", disks: blank.map((d) => d.id) })).left); } finally { go.textContent = "Continue"; } }
    const lose = on.filter(full);
    if (lose.length) for (const d of on) seals[d.id] = (inside[d.id] || await ask("disks", { what: "inside", disk: d.id })).seal;
    close();
    const work = async (password) => {
      await send("/api/disks", { what: lose.length ? "wipe" : "prepare", disks: ids, way, name: called, password, ...(uneven && { uneven }), ...(lose.length && { seals }) });
      await refresh();
      toast(`${called} opens by itself when it is ready`);
      location.hash = "#/files";
    };
    if (lose.length) sureWithPassword(on.length > 1 ? `Erase everything on these ${on.length} disks?` : "Erase everything on this disk?", ["Everything on them will be gone for good. OneClickarr can't bring it back.".replace("them", on.length > 1 ? "them" : "it"), result], "Erase", work, h("div", { class: "stack" }, on.map((d) => h("div", { class: "disk" }, icon(d.ssd ? "cpu" : "hard-drive"), h("div", { class: "tight grow" }, h("b", {}, `${d.name}, ${tb(d.size)}`), h("span", { class: "dim small" }, left[d.id] ? "It looked empty, but there is still old data on it that can't be shown here. If you don't know what it was, cancel and find out first." : full(d) ? holds(inside[d.id]) : "Empty"))))));
    else sureWithPassword(on.length > 1 ? `Prepare these ${on.length} disks?` : "Prepare this disk?", [`${on.map((d) => `${d.name} (${tb(d.size)})`).join(", ")}. OneClickarr looked at ${on.length > 1 ? "them, and they are" : "it, and it is"} empty.`, result], "Prepare", work);
  }, spot));
  box.append(h("div", { class: "stack" }, h("h2", {}, title), h("p", { class: "dim" }, some ? "Pick a disk to see what is on it. Nothing is erased before you type your password." : "OneClickarr checks that they are really empty before it changes anything."),
    (disks.length > 1 || some) && h("div", { class: "list" }, picked.map(({ d, tick }) => h("label", { class: "check" }, h("span", {}, d.name, hints[d.id] = h("span", { class: "hint" }, `${tb(d.size)}. ${full(d) ? "Something is on it" : "Looks empty"}`)), tick))), ways,
    h("label", { class: "field" }, "Name", h("span", { class: "hint" }, "How you want to call this place."), name), spot, h("div", { class: "row wrap" }, h("button", { type: "button", class: "end", onclick: close }, "Cancel"), go)));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  draw();
  box.showModal();
}

// For the card of a disk on the Files page
export const goneWord = (d) => (d.gone === "out" ? d.plugged ? "Taken out. You can unplug it now." : "Taken out. Plug it in again to go on." : d.plugged ? "Plugged in, but it does not open" : `Not connected.${d.waits.length ? ` ${names(d.waits)} ${d.waits.length > 1 ? "wait" : "waits"} for it.` : ""}`);
export async function takeOut(d) {
  const { apps } = await ask("disks", { what: "eject", id: d.id, look: true });
  if (!await sure(`Take out ${d.name}?`, apps.length ? `${names(apps)} stop${apps.length > 1 ? "" : "s"} until it is plugged in again. Nothing on it changes.` : "Nothing uses it right now.", "Take out")) return;
  await ask("disks", { what: "eject", id: d.id });
  await refresh();
  toast("One moment. Its card says when you can unplug it.");
}
export const useAgain = async (d) => { await ask("disks", { what: "again", id: d.id }); await refresh(); };
export async function goAlone(d) {
  if (!await sure(`Go on with one disk?`, "Everything is on the disk that is left. Until a new one is in, there is only this one copy, so put a new disk in soon.", "Go on")) return;
  await ask("disks", { what: "alone", id: d.id });
  await refresh();
  toast("It works again, with one disk");
}
export async function newDisk(d) {
  const { boxes } = await ask("disks", { what: "look" }), empty = boxes.flatMap((g) => g.disks).filter((x) => x.state === "empty");
  if (!empty.length) return toast("Plug in a new, empty disk first. It has to be at least as big as the broken one.");
  const list = h("select", {}, empty.map((x) => h("option", { value: x.id }, `${x.name}, ${tb(x.size)}`)));
  sureWithPassword(`Put a new disk into ${d.name}?`, ["Everything is copied to it, so that there are two copies again. That can take hours, and your apps go on meanwhile."], "Use this disk", async (password) => { await send("/api/disks", { what: "swap", id: d.id, disk: list.value, password }); await refresh(); toast("Copying has begun"); }, h("label", { class: "field" }, "The new, empty disk", list));
}
