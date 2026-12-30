// What the person changed about the look: colors and sizes, the menu, names of apps and widgets, links. Kept on the server, so it is there
// again after a restart, on every device. This device can have a style of its own.
import { ask, toast } from "/ui.js";
import { desk } from "/app.js";

const KEY = "oneclickarr-device";
const device = () => { try { let id = localStorage.getItem(KEY); if (!id) { id = [...crypto.getRandomValues(new Uint8Array(8))].map((n) => n.toString(16).padStart(2, "0")).join(""); localStorage.setItem(KEY, id); } return id; } catch { return null; } };
export const look = () => desk.state?.look || {};
export const ownStyle = () => { const mine = look().devices?.[device()]; return mine || null; };
export const style = () => { const { at, ...some } = ownStyle() || look().style || {}; return { ...window.look.STANDARD, ...some }; };

// ---- The apps, with the name and icon the person gave them ----
const first = {};  // how they came
export const firstOf = (id) => first[id] || desk.catalog.apps[id];
function dress() {
  const mine = window.look.plain ? {} : look().apps || {};
  for (const [id, app] of Object.entries(desk.catalog.apps)) {
    first[id] ||= { name: app.name, icon: app.icon, color: app.color };
    Object.assign(app, first[id], mine[id]?.name && { name: mine[id].name }, mine[id]?.icon && { icon: mine[id].icon }, mine[id]?.color && { color: mine[id].color });
  }
}
let shown = "", waiting = {}, timer = 0;
// Puts what the server knows on the page. Returns whether the menu or a name changed, so that the page has to be drawn again
export function wear(own) {
  if (!own && Object.keys(waiting).length) return false;  // what was just picked is on its way to the server
  const now = JSON.stringify(look());
  if (now === shown) return false;
  const again = shown !== "";
  shown = now;
  const { at, ...some } = ownStyle() || look().style || {};
  window.look.apply({ style: some, css: look().css || "", picture: look().picture || "" });
  dress();
  return again;
}

// ---- Saving. What was changed is on the page at once, and on the server a moment later ----
async function push() {
  const some = waiting;
  waiting = {};
  try { take(await ask("look", { what: "set", device: device(), style: some })); } catch (e) { toast(e.message); }
}
function take(got) { if (Object.keys(waiting).length) return; desk.state.look = got.look; wear(); }
export function setStyle(some) {
  const mine = ownStyle(), standard = window.look.STANDARD;
  for (const [k, v] of Object.entries(some)) waiting[k] = v === standard[k] ? null : v;
  const next = Object.fromEntries(Object.entries({ ...(mine || look().style || {}), ...waiting }).filter(([, v]) => v !== null));
  desk.state.look = mine ? { ...look(), devices: { ...look().devices, [device()]: next } } : { ...look(), style: next };
  wear(true);
  document.dispatchEvent(new Event("look"));
  clearTimeout(timer);
  timer = setTimeout(push, 250);
}
addEventListener("pagehide", () => {
  if (!Object.keys(waiting).length) return;
  fetch("/api/do", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json", "X-OneClickarr": "1" }, body: JSON.stringify({ op: "look", what: "set", device: device(), style: waiting }) }).catch(() => {});
  waiting = {};
});
export async function setShared(some) { take(await ask("look", { what: "set", shared: some })); }
export const setOwn = async (on) => take(await ask("look", { what: "own", device: device(), on }));
export const reset = async (part) => take(await ask("look", { what: "reset", part, device: device() }));
export const takeBack = async () => take(await ask("look", { what: "back" }));
export const loadLook = async (some, css = look().css || "") => take(await ask("look", { what: "load", device: device(), style: some, css }));
export const setPicture = async (blob) => {
  let answer;
  try { answer = await fetch("/api/picture", { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-OneClickarr": "1" }, body: blob }); } catch { throw new Error("OneClickarr does not answer."); }
  const got = await answer.json().catch(() => ({}));
  if (!answer.ok) throw new Error(got.error || "This picture could not be saved.");
  take(got);
};
export const nameApp = (id, some) => { const { [id]: gone, ...rest } = look().apps || {}; return setShared({ apps: some ? { ...rest, [id]: { ...gone, ...some } } : rest }); };
export const nameWidget = (id, some) => { const { [id]: gone, ...rest } = look().widgets || {}; return setShared({ widgets: some ? { ...rest, [id]: some } : rest }); };
export const widgetLook = (id) => (window.look.plain ? {} : look().widgets?.[id] || {});
export const links = () => (window.look.plain ? [] : look().links || []);
// The apps in the order the person likes. all: also the ones that were hidden from "Your apps"
export function appsInOrder(all) {
  const { apps } = desk.catalog, mine = look(), ids = desk.catalog.groups.flatMap((g) => g.apps).filter((a) => desk.state.apps[a]), place = new Map([...ids.map((a, i) => [a, 1e4 + i]), ...(mine.order || []).map((a, i) => [a, i])]);
  if (mine.sort === "name") ids.sort((a, b) => apps[a].name.localeCompare(apps[b].name));
  if (mine.sort === "own") ids.sort((a, b) => place.get(a) - place.get(b));
  return all || window.look.plain ? ids : ids.filter((a) => !mine.apps?.[a]?.hide);
}
// Copies before 0.9.6 kept light or dark, and the open menu, only in the browser
export async function bringOver() {
  try {
    const mode = localStorage.getItem("look"), open = localStorage.getItem("menu") === "open";
    localStorage.removeItem("look"); localStorage.removeItem("menu");
    if (!look().style && !ownStyle() && (["light", "dark"].includes(mode) || open)) setStyle({ ...(["light", "dark"].includes(mode) && { mode }), ...(open && { open }) });
  } catch { /* a private window */ }
}
