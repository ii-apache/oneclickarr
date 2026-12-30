// "Pick a number": what an app offers to be shown in its box on the Status page
import { ask, h, icon, pressed, toast } from "/ui.js";
import { refresh } from "/app.js";

const UNITS = [["", "As it is"], ["bytes", "Room, such as 3.4 GB"], ["percent", "Percent"], ["seconds", "Time, such as 3 days"]], MOST = 4;

export function pickNumbers(name, title) {
  const box = h("dialog", { "aria-label": "Pick a number" }), body = h("div", { class: "stack" }), spot = h("div", {});
  const close = () => { box.close(); box.remove(); };
  const path = h("input", { type: "text", placeholder: "/api/stats", autocapitalize: "none", spellcheck: "false" }), key = h("input", { type: "password", autocomplete: "off" });
  const more = h("details", {}, h("summary", {}, "Is the right one missing?"), h("div", { class: "stack" },
    h("label", { class: "field" }, "Key", h("span", { class: "hint" }, `Many apps only tell their numbers to somebody with a key. You make one in the settings of ${title}, often under “API”.`), key),
    h("label", { class: "field" }, "Where it is", h("span", { class: "hint" }, "Only if its website names an address for its numbers. It begins with a slash."), path),
    h("div", {}, h("button", { type: "button", onclick: () => look() }, icon("search"), "Look again"))));
  const save = h("button", { class: "main" }, "Show it"), off = h("button", { class: "bad", hidden: true, onclick: async () => { try { await ask("numbers", { name, what: "off" }); await refresh(); toast("Taken off"); close(); } catch (e) { toast(e.message); } } }, "Take off");
  let rows = [];
  const count = () => { const n = rows.filter((r) => r.tick.checked).length; save.disabled = !n; save.textContent = n > 1 ? `Show these ${n}` : "Show it"; for (const r of rows) r.tick.disabled = !r.tick.checked && n >= MOST; };
  save.addEventListener("click", pressed(save, async () => {
    await ask("numbers", { name, what: "set", rows: rows.filter((r) => r.tick.checked).map((r) => ({ n: r.n, label: r.label.value, unit: r.unit.value })) });
    await refresh();
    toast("It is on the Status page");
    close();
  }, spot));
  const look = async () => {
    save.disabled = true;
    body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, `Looking what ${title} offers. This takes a few seconds.`)));
    let got;
    try { got = await ask("numbers", { name, what: "find", path: path.value, key: key.value }); } catch (e) { body.replaceChildren(h("div", { class: "note bad" }, icon("circle-alert"), h("div", {}, e.message))); return; }
    off.hidden = !got.on;
    more.open = !got.rows.length;
    if (!got.rows.length) { rows = []; count(); body.replaceChildren(h("div", { class: "note" }, icon("info"), h("div", {}, got.locked ? `${title} only tells its numbers to somebody with a key. Type one below, and look again.` : `${title} does not offer numbers in a place that OneClickarr knows. Its website may name one, often under “API”.`))); return; }
    rows = got.rows.map((r) => {
      const tick = h("input", { type: "checkbox", checked: r.on, onchange: () => { mine.hidden = !tick.checked; count(); } }), label = h("input", { type: "text", value: r.label, maxlength: 30, "aria-label": "Name of this number" }), unit = h("select", { "aria-label": "How to write it" }, UNITS.map(([v, word]) => h("option", { value: v, selected: v === r.unit }, word)));
      const mine = h("div", { class: "pair", hidden: !r.on }, label, unit);
      return { n: r.n, tick, label, unit, text: `${r.label} ${r.from}`.toLowerCase(), el: h("div", { class: "stack" }, h("label", { class: "check" }, h("span", {}, r.label, h("span", { class: "hint" }, r.from)), h("b", { class: "nums" }, r.says), tick), mine) };
    });
    const list = h("div", { class: "picks" }, rows.map((r) => r.el)), find = h("input", { type: "search", placeholder: "Find a number", "aria-label": "Find a number", oninput: () => { for (const r of rows) r.el.hidden = !r.text.includes(find.value.toLowerCase().trim()); } });
    body.replaceChildren(...[rows.length > 8 && find, list].filter(Boolean));
    count();
  };
  box.append(h("div", { class: "stack" }, h("h2", {}, "Pick a number"), h("p", { class: "dim" }, `This is what ${title} says about itself right now. Choose up to ${MOST}, and they are shown with it on the Status page.`), body, more, spot, h("div", { class: "row wrap" }, off, h("button", { class: "end", onclick: close }, "Cancel"), save)));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
  look();
}
