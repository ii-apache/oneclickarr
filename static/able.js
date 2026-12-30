// What really works on this computer. The server tries each thing for a moment, see able.py.
import { ago, ask, h, icon, pressed } from "/ui.js";
import { desk, refresh } from "/app.js";

const all = () => desk.state.able?.list || [];
// Why an app is of no use here, or null. Only when two tries said so.
export const missing = (id) => { const need = all().find((x) => x.id === desk.state.able?.needs[id]); return need && need.ok === false ? need : null; };
export const lacks = (what) => { const x = all().find((y) => y.id === what); return x && x.ok === false ? x.why : null; };

export function againButton(after, small = true) {
  const button = h("button", { class: small ? "get" : null, onclick: pressed(null, async () => { button.replaceChildren(h("span", { class: "spin" }), "Trying it"); try { await ask("able"); await refresh(); } finally { button.replaceChildren(icon("refresh-cw"), "Check again"); } after?.(); }) }, icon("refresh-cw"), "Check again");
  return button;
}
export function missingNote(id, after) {
  const x = missing(id);
  return x && h("div", { class: "note warn" }, icon("circle-alert"), h("div", { class: "stack" }, h("span", {}, h("b", {}, "It does not work on this computer. "), x.why), h("div", {}, againButton(after))));
}
const MARK = { true: ["yes", "check", "Works"], false: ["not", "x", "Does not work here"], null: ["but", "info", "Could not be checked"] };
export function ableCard() {
  const card = h("div", { class: "card able" }), draw = () => {
    const at = desk.state.able?.at;
    card.replaceChildren(h("div", { class: "row wrap" }, h("div", { class: "tight grow" }, h("h2", {}, "What works here"), h("p", { class: "dim small" }, at ? `Tried ${ago(Date.now() / 1000 - at)} ago, and again by itself after a change to this computer. Nothing stays behind.` : "The first round is done a moment after the start.")), againButton(draw)),
      h("div", { class: "facts" }, all().map((x) => { const [look, sign, word] = MARK[x.ok]; return h("div", { class: look }, icon(sign), h("div", { class: "tight" }, h("b", {}, x.name), h("span", { class: "dim small" }, x.ok ? x.what : `${word}. ${x.why}`), x.each?.length > 1 && x.each.map(([name, ok, why]) => h("span", { class: "dim small" }, `${name}: ${ok ? "works" : why}`)))); })));
  };
  draw();
  return card;
}
