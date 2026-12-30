// The folders that the person's apps used before OneClickarr came. See oneclickarr/imports.py
import { ask, h, icon, pressed, toast } from "/ui.js";
import { desk, refresh } from "/app.js";
import { KINDS } from "/files.js";

export const foldersFound = (folders) => h("div", { class: "list" }, folders.map((f) => h("div", {}, icon(KINDS[f.kind].icon), h("div", { class: "tight grow" }, h("b", {}, KINDS[f.kind].name), h("span", { class: "dim small" }, f.path)), h("span", { class: "dim small" }, `from ${f.by.join(", ").replace(/, ([^,]*)$/, " and $1")}`))));

// Afterwards, on the page "Already on this computer": the ones that OneClickarr does not use yet
export function foldersCard() {
  const card = h("div", { class: "card", hidden: true });
  ask("already", { what: "settings" }).then(({ found }) => {
    const { places } = desk.state.settings, left = found.folders.filter((f) => places[f.kind] !== f.path);
    if (!left.length) return;
    const go = h("button", { class: "main" }, left.length === 1 ? "Use this folder" : "Use these folders"), spot = h("div", {});
    go.addEventListener("click", pressed(go, async () => {
      const got = await ask("setup", { places: { ...places, ...Object.fromEntries(left.map((f) => [f.kind, f.path])) } });
      await refresh(true);
      toast("Apps you install from now on use them");
      card.replaceChildren(h("h2", {}, "Your folders"), h("p", { class: "dim" }, got.note || "OneClickarr uses them now."));
    }, spot));
    card.replaceChildren(h("h2", {}, "Your folders"), h("p", { class: "dim" }, "Your apps already know these. OneClickarr can use the same ones, so nothing has to be moved."), foldersFound(left), h("div", { class: "row" }, go), spot);
    card.hidden = false;
  }).catch(() => {});
  return card;
}
