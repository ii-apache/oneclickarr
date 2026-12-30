// Form fields: one per kind of question in the catalog, and the folder picker.
import { ask, h, icon, size } from "/ui.js";
import { connectDrive, spoken } from "/files.js";
import { desk } from "/app.js";

export function fieldFor(o, value, installed) {
  const hint = o.hint && h("span", { class: "hint" }, o.hint, o.link && [" ", h("a", { href: o.link, target: "_blank", rel: "noreferrer" }, "Open the page")]);
  value = value ?? o.default;
  if (o.type === "switch") {
    const box = h("input", { type: "checkbox", checked: value });
    return { el: h("label", { class: "check" }, h("span", {}, o.label, hint), box), read: () => box.checked };
  }
  if (o.type === "choice") {
    const list = h("select", {}, o.choices.map(([v, name]) => h("option", { value: v, selected: v === value }, name)));
    return { el: h("label", { class: "field" }, o.label, hint, list), read: () => list.value };
  }
  if (o.type === "wireguard") {
    const file = h("input", { type: "file", accept: ".conf,text/plain" });
    return { el: h("label", { class: "field" }, o.label, installed ? h("span", { class: "hint" }, "Pick another file to use another VPN server. Leave it empty to keep the one you have.") : hint, file), read: async () => (file.files[0] ? file.files[0].text() : undefined) };
  }
  const secret = o.type === "password";
  const box = h("input", { type: secret ? "password" : o.type === "number" ? "number" : "text", value: secret ? "" : value, placeholder: secret && installed ? "Leave empty to keep it" : "", autocomplete: secret ? "new-password" : "off", autocapitalize: "none", spellcheck: "false" });
  return { el: h("label", { class: "field" }, o.label, hint, box), read: () => (secret && installed && !box.value ? undefined : box.value) };
}

// A folder of this computer ("/srv/media") or of a drive ("@abc123/Films"). People see the name of the drive instead of its id.
export function folderField(label, value, { empty = "", hint } = {}) {
  let real = value, changed = () => {};
  const box = h("input", { type: "text", value: spoken(value), placeholder: spoken(empty), autocapitalize: "none", spellcheck: "false", "aria-label": label, oninput: () => { real = box.value.trim(); changed(); } });
  const list = h("div", { hidden: true, class: "stack" });
  const put = (path) => { real = path; box.value = spoken(path); changed(); };
  const show = async (path) => {
    let got;
    try { got = await ask("browse", { path }); } catch { got = await ask("browse", { path: "/" }); }
    if (got.path !== "/") put(got.path);
    list.hidden = false;
    const row = (i, word, work) => h("button", { type: "button", onclick: work }, icon(i), word);
    const name = h("input", { type: "text", placeholder: "Name of the new folder", "aria-label": "Name of the new folder" });
    const make = h("div", { class: "row", hidden: true }, name, h("button", { type: "button", onclick: () => { const n = name.value.trim(); if (n) { put(`${got.path}/${n}`); list.hidden = true; } } }, "Add"));
    list.replaceChildren(h("div", { class: "browse" }, ...[
      got.path !== "/" && row("folder-up", got.up === null ? "All drives" : "Up one level", () => show(got.up ?? "/")),
      ...(got.path === "/" ? desk.state.drives.filter((d) => !d.away).map((d) => row(d.kind === "disk" ? "hard-drive" : "server", d.name, () => show(`@${d.id}`))) : []),
      got.path === "/" && row("plug", "Connect a NAS or a disk", () => connectDrive((drive) => show(`@${drive.id}`))),
      ...got.folders.map((f) => row("folder", f, () => show(got.path === "/" ? `/${f}` : `${got.path}/${f}`))),
      !got.folders.length && h("p", { class: "dim small", style: { padding: "8px 14px" } }, "No folders in here.")].filter(Boolean)), make,
    h("div", { class: "row wrap" }, got.path !== "/" && h("button", { type: "button", onclick: () => { make.hidden = false; name.focus(); } }, icon("folder-plus"), "New folder"), h("button", { type: "button", class: "end", onclick: () => { list.hidden = true; } }, got.path === "/" ? "Close" : "Use this folder")));
  };
  const el = h("div", { class: "field" }, label, hint && h("span", { class: "hint" }, hint), h("div", { class: "row" }, box, h("button", { type: "button", onclick: () => (list.hidden ? show(real || empty || "/") : (list.hidden = true)) }, "Browse")), list);
  return { el, value: () => real, set: (path) => { put(path); list.hidden = true; }, changed: (work) => { changed = work; } };
}

export const driveText = (d) => `${size(d.free)} free of ${size(d.size)}${d.network ? ", network drive" : ""}`;
