// A new app could work together with one the person had before. That writes into their app, so OneClickarr asks first. See intact.py
import { ask, h, icon, logo, pressed, toast } from "/ui.js";
import { desk, refresh } from "/app.js";

const nameOf = (a) => desk.catalog.apps[a].name;
const listed = (list) => list.join(", ").replace(/, ([^,]*)$/, " and $1");
const NOTES = { search: "Its search sites are added", library: "It is told about new files", downloads: "The download app is added to its list", messages: "Its messages also come to your phone" };
// [{ key, theirs, others }]: the app from before, and those that would like to work with it. id: only what has to do with this app
export function wishes(id) {
  const out = new Map();
  for (const [key, state] of Object.entries(desk.state.links)) {
    const [a, b] = key.split(" ");
    if (state !== "asks" || (id && a !== id && b !== id)) continue;
    const theirs = desk.state.apps[a].there ? a : b, one = out.get(theirs) || { theirs, others: [], keys: [] };
    one.others.push(theirs === a ? b : a);
    one.keys.push(key);
    out.set(theirs, one);
  }
  return [...out.values()];
}
export async function answer(keys, yes) {
  await ask("join", { pairs: keys, yes });
  if (!yes) toast("They stay apart. You can still connect them on the page of the app");
  await refresh(true);
}
export const wishTitle = (w) => `Connect your ${nameOf(w.theirs)} to ${listed(w.others.map(nameOf))}?`;
export const wishText = (w) => `OneClickarr adds what is needed in ${nameOf(w.theirs)} and keeps a copy of its settings first. What is there stays.`;
// On the page of an app
export function joinCard(id) {
  const all = wishes(id), no = Object.entries(desk.state.links).filter(([k, s]) => s === "no" && k.split(" ").includes(id)).map(([k]) => k);
  if (desk.state.look_only || (!all.length && !no.length)) return null;
  const what = (w) => { const said = desk.catalog.links.filter(([a, b]) => w.keys.includes(`${a} ${b}`)).map(([, , why]) => NOTES[why]).filter(Boolean); return [...new Set(said)].map((s) => `${s}.`).join(" "); };
  const row = (w) => { const spot = h("div", {}); return h("div", { class: "stack" }, h("div", { class: "row" }, logo(desk.catalog.apps[w.theirs]), h("div", { class: "tight grow" }, h("h3", {}, wishTitle(w)), h("p", { class: "dim small" }, `${what(w)} ${wishText(w)}`.trim()))), spot,
    h("div", { class: "row wrap" }, h("button", { class: "main", onclick: pressed(null, () => answer(w.keys, true), spot) }, "Connect"), h("button", { onclick: pressed(null, () => answer(w.keys, false), spot) }, "Leave it as it is"))); };
  const spot = h("div", {}), others = [...new Set(no.flatMap((k) => k.split(" ")).filter((a) => a !== id))];
  return h("div", { class: "card", id: "join" }, all.map(row), no.length > 0 && h("div", { class: "stack" }, h("div", { class: "row wrap" }, h("div", { class: "tight grow" }, h("h3", {}, `Not connected to ${listed(others.map(nameOf))}`), h("p", { class: "dim small" }, "You wanted to leave it as it is.")), h("button", { onclick: pressed(null, () => answer(no, true), spot) }, icon("plus"), "Connect after all")), spot));
}
