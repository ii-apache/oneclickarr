// Settings, Look: change as little or as much as you like. Everything is on the page at once and saved on the server.
import { ask, copyable, h, icon, logo, pressed, sure, tabs, toast } from "/ui.js";
import { desk, PLACES } from "/app.js";
import { ICONS } from "/icons.js";
import { appsInOrder, firstOf, links, loadLook, look, nameApp, nameWidget, ownStyle, reset, setOwn, setPicture, setShared, setStyle, style, takeBack } from "/looks.js";

const again = () => dispatchEvent(new HashChangeEvent("hashchange"));
const field = (label, hint, ...box) => h("div", { class: "field" }, h("span", {}, label), hint && h("span", { class: "hint" }, hint), box);
const onOff = (title, hint, checked, work) => { const box = h("input", { type: "checkbox", checked, onchange: async () => { try { await work(box.checked); } catch (e) { box.checked = !box.checked; toast(e.message); } } }); return h("label", { class: "check" }, h("span", {}, title, hint && h("span", { class: "hint" }, hint)), box); };
const flag = (key, title, hint) => onOff(title, hint, style()[key], (on) => setStyle({ [key]: on }));
const group = (id, title, ...inside) => h("section", { id }, h("h2", {}, title), h("div", { class: "card" }, inside));

// Some choices next to each other. after: what else changes with it
function pick(label, now, choices, work, hint) {
  const row = h("div", { class: "looks", role: "group", "aria-label": label });
  const draw = (value) => row.replaceChildren(...choices.map(([id, name, i]) => h("button", { type: "button", "aria-pressed": String(id === value), onclick: async () => { draw(id); row.querySelector("[aria-pressed=true]").focus(); try { await work(id); } catch (e) { toast(e.message); } } }, i && icon(i), name)));
  draw(now);
  return field(label, hint, row);
}
const choose = (key, label, choices, hint, after) => pick(label, style()[key], choices, (v) => { setStyle({ [key]: v }); after?.(v); }, hint);
export const COLORS = [["#0071e3", "Blue"], ["#5e5ce6", "Indigo"], ["#9b51e0", "Purple"], ["#d6318f", "Pink"], ["#d93a30", "Red"], ["#e8710a", "Orange"], ["#d9a400", "Yellow"], ["#2f9e4f", "Green"], ["#0f8b8d", "Teal"], ["#6b7280", "Gray"]];
// Round samples and one for a color of your own. empty: a sample for "none"
export function colors(now, work, empty) {
  const row = h("div", { class: "swatches", role: "group", "aria-label": "Color" });
  const draw = (value) => {
    const known = COLORS.some(([c]) => c === value), own = h("input", { type: "color", value: /^#[0-9a-f]{6}$/.test(value || "") ? value : "#0071e3", "aria-label": "Another color", oninput: () => { work(own.value); wrap.style.setProperty("--it", own.value); wrap.classList.add("on"); for (const b of row.querySelectorAll("button")) b.setAttribute("aria-pressed", "false"); } });
    const wrap = h("label", { class: `swatch own${value && !known ? " on" : ""}`, title: "Another color", style: { "--it": value && !known ? value : "transparent" } }, own, icon("palette"));
    const sample = (color, name) => h("button", { type: "button", class: `swatch${color ? "" : " none"}`, "aria-pressed": String((color || null) === (value || null)), "aria-label": name, title: name, style: color ? { "--it": color } : {}, onclick: () => { draw(color); work(color); row.querySelector("[aria-pressed=true]")?.focus(); } }, color ? icon("check") : icon("ban"));
    row.replaceChildren(...[empty && sample(null, empty), ...COLORS.map(([c, name]) => sample(c, name)), wrap].filter(Boolean));
  };
  draw(now);
  return row;
}

// ---- Ready-made ----
const READY = [
  ["Standard", {}], ["Midnight", { mode: "dark", accent: "#5e8bff", back: "glow", cards: "glass" }], ["Forest", { mode: "dark", accent: "#3fae6a", back: "tint" }], ["Sunset", { mode: "dark", accent: "#ff7a45", back: "glow", cards: "glass", corners: "round", font: "round" }],
  ["Print", { mode: "light", accent: "#2f4b7c", cards: "line", corners: "sharp", font: "serif", shape: "square" }], ["Candy", { mode: "light", accent: "#d6318f", back: "glow", corners: "round", font: "round", shape: "circle" }], ["Quiet", { mode: "dark", accent: "#8e8e93", cards: "line", tone: "gray", calm: true }], ["Easy to read", { text: 120, room: "wide", font: "clear", icons: "large" }],
];
const same = (a) => { const full = { ...window.look.STANDARD, ...a }, now = style(); return Object.keys(full).every((k) => ["open", "menu", "clock", "sum", "notices", "show", "blur"].includes(k) || full[k] === now[k]); };
function ready() {
  const row = h("div", { class: "ready" }, READY.map(([name, some]) => {
    const s = { ...window.look.STANDARD, ...some }, dark = s.mode === "dark" || (s.mode === "auto" && window.look.dark()), ground = dark ? "#000" : "#f5f5f7", card = s.cards === "line" ? "transparent" : dark ? "#26262a" : "#fff";
    const back = s.back === "glow" ? `radial-gradient(90% 90% at 10% 0%, color-mix(in srgb, ${s.accent} ${dark ? 55 : 35}%, transparent), transparent 75%), ${ground}` : s.back === "tint" ? `color-mix(in srgb, ${s.accent} 16%, ${ground})` : ground;
    const round = { sharp: 2, soft: 6, round: 9 }[s.corners], line = dark ? "#55555c" : "#c4c4cb", box = { background: card, "border-radius": `${round}px`, border: `1px solid ${s.cards === "line" ? line : "transparent"}` };
    return h("button", { type: "button", class: "theme", "aria-pressed": String(same(some)), onclick: pressed(null, async () => { const { menu, open, clock, sum, notices } = style(); await loadLook({ ...some, menu, open, clock, sum, notices }); toast(`${name} is on`); again(); }) },
      h("span", { class: "mini", "aria-hidden": "true", style: { background: back } }, h("i", { class: "word", style: { background: dark ? "#f5f5f7" : "#1d1d1f" } }), h("i", { class: "a", style: box }, [0, 1, 2].map((n) => h("i", { style: { background: s.tone === "gray" ? "#59616d" : [s.accent, "#8b5cf6", "#2f9e4f"][n], "border-radius": s.shape === "circle" ? "50%" : s.shape === "square" ? "1px" : `${round * 0.6}px` } }))), h("i", { class: "b", style: box }, h("i", { style: { background: s.accent } }))), name);
  }));
  const mark = () => { if (!row.isConnected) return document.removeEventListener("look", mark); READY.forEach(([, some], n) => row.children[n].setAttribute("aria-pressed", String(same(some)))); };
  document.addEventListener("look", mark);
  return row;
}
// A photo from a phone is much larger than a screen, so it is made smaller here before it is sent
async function smaller(file) {
  let image;
  try { image = await createImageBitmap(file, { imageOrientation: "from-image" }); } catch { throw new Error("This picture can't be opened. Use a JPEG, PNG or WebP file."); }
  const part = Math.min(1, 2560 / Math.max(image.width, image.height)), canvas = h("canvas", {});
  canvas.width = Math.round(image.width * part);
  canvas.height = Math.round(image.height * part);
  const draw = canvas.getContext("2d");
  draw.fillStyle = "#808080";
  draw.fillRect(0, 0, canvas.width, canvas.height);
  draw.drawImage(image, 0, 0, canvas.width, canvas.height);
  return new Promise((done) => { canvas.toBlob(done, "image/jpeg", 0.84); });
}
function background() {
  const spot = h("div", {}), more = h("div", { class: "stack" });
  const file = h("input", { type: "file", accept: "image/*", hidden: true, onchange: () => load() });
  const load = pressed(file, async () => { if (!file.files[0]) return; await setPicture(await smaller(file.files[0])); file.value = ""; setStyle({ back: "picture" }); draw("picture"); toast("Your picture is on"); }, spot);
  const draw = (back) => more.replaceChildren(...(back !== "picture" ? [] : [
    h("div", { class: "row wrap" }, h("button", { type: "button", onclick: () => file.click() }, icon("image-plus"), look().picture ? "Another picture" : "Choose a picture"), look().picture && h("button", { type: "button", onclick: pressed(null, async () => { await setPicture(new Blob([])); setStyle({ back: "plain" }); again(); }) }, icon("trash-2"), "Remove it")),
    look().picture ? field("How strongly it shows", null, slide("show", 5, 40, 5, "%")) : h("p", { class: "dim small" }, "It stays on your server. Nobody else gets it."), look().picture && flag("blur", "Blur it a little", "Makes the text in front of it easier to read.")].filter(Boolean)));
  draw(style().back);
  return [choose("back", "Background", [["plain", "Plain"], ["tint", "Tinted"], ["glow", "Glow"], ["picture", "Picture"]], null, (v) => { draw(v); if (v === "picture" && !look().picture) file.click(); }), file, more, spot];
}
function slide(key, low, high, step, unit) {
  const out = h("b", { class: "nums" }, `${style()[key]}${unit}`), box = h("input", { type: "range", min: low, max: high, step, value: style()[key], "aria-label": key === "text" ? "Text size" : "Strength", oninput: () => { out.textContent = `${box.value}${unit}`; setStyle({ [key]: Number(box.value) }); } });
  return h("div", { class: "slide" }, box, out);
}
const styleTab = () => [
  h("section", { id: "ready" }, h("h2", {}, "Ready-made looks"), h("p", { class: "dim" }, "One press changes everything below. You can go on from there."), ready()),
  group("colors", "Colors", choose("mode", "Light or dark", [["auto", "Automatic", "sun-moon"], ["light", "Light", "sun"], ["dark", "Dark", "moon"]], "Automatic follows your device."), field("Color of buttons and links", null, colors(style().accent, (c) => setStyle({ accent: c }))), background(), choose("cards", "Boxes", [["solid", "Solid"], ["glass", "Glass"], ["line", "Outline"]])),
  group("sizes", "Text and shapes", field("Text size", null, slide("text", 85, 140, 5, "%")), choose("font", "Letters", [["system", "Standard"], ["round", "Round"], ["serif", "Book"], ["clear", "Extra clear"]], "Extra clear was made for people who see less well."), choose("corners", "Corners", [["sharp", "Sharp"], ["soft", "Soft"], ["round", "Round"]]), choose("room", "Space around things", [["tight", "Little"], ["normal", "Normal"], ["wide", "A lot"]]), flag("calm", "Less movement", "Nothing glides or grows any more.")),
  group("icons", "App icons", choose("shape", "Shape", [["soft", "Rounded"], ["circle", "Circle"], ["square", "Square"]]), choose("icons", "Size on the Status page", [["small", "Small"], ["normal", "Normal"], ["large", "Large"]]), choose("tone", "Color", [["own", "Their own"], ["accent", "Yours"], ["gray", "Gray"]]), flag("names", "Names under the icons")),
];

// ---- The menu ----
const swap = (list, at, way) => { const next = [...list]; [next[at], next[at + way]] = [next[at + way], next[at]]; return next; };
const mover = (name, at, count, move) => [h("button", { type: "button", class: "icon plain", disabled: at === 0, "aria-label": `Move ${name} up`, onclick: () => move(-1) }, icon("arrow-up")), h("button", { type: "button", class: "icon plain", disabled: at === count - 1, "aria-label": `Move ${name} down`, onclick: () => move(1) }, icon("arrow-down"))];
function menuTab() {
  const list = h("div", { class: "list editor" }), all = PLACES.flat(), mine = () => ({ order: [], hide: [], names: {}, ...look().menu });
  const save = async (some) => { try { await setShared({ menu: { ...mine(), ...some } }); draw(); } catch (e) { toast(e.message); } };
  const draw = () => {
    const m = mine(), order = [...m.order, ...all.map(([to]) => to).filter((to) => !m.order.includes(to))];
    list.replaceChildren(...order.map((to, at) => {
      const [, i, name] = all.find(([x]) => x === to), box = h("input", { type: "text", value: m.names[to] || name, maxlength: 24, "aria-label": `Name of ${name} in the menu`, onchange: () => save({ names: { ...m.names, [to]: box.value.trim() === name ? "" : box.value } }) });
      const keep = to === "#/settings";
      return h("div", { "data-key": to }, icon(i), box, mover(name, at, order.length, (way) => save({ order: swap(order, at, way) })), h("input", { type: "checkbox", checked: !m.hide.includes(to), disabled: keep, title: keep ? "Settings always stays, so that you find the way back" : null, "aria-label": `Show ${name}`, onchange: (e) => save({ hide: e.target.checked ? m.hide.filter((x) => x !== to) : [...m.hide, to] }) }));
    }));
  };
  draw();
  const first = h("select", { onchange: async () => { try { await setShared({ start: first.value }); toast("Saved"); } catch (e) { toast(e.message); } } }, all.map(([to, , name]) => h("option", { value: to, selected: (look().start || "#/") === to }, name)));
  return [
    group("place", "The menu", h("div", { class: "stack wide-only" }, choose("menu", "Where it is", [["left", "Left"], ["right", "Right"], ["bottom", "Bottom"]], "On a phone it is always at the bottom."), flag("open", "Keep it open", "Always shows the names, not only the pictures. Not for the one at the bottom.")), h("label", { class: "field" }, "First page", h("span", { class: "hint" }, "What you see when you open OneClickarr."), first)),
    group("places", "What is in it", h("p", { class: "dim small" }, "Type another name, change the order, or switch off what you don't use. A page that is off is still there: Search finds it."), list, h("div", {}, h("button", { type: "button", onclick: pressed(null, async () => { await reset("menu"); again(); }) }, icon("undo-2"), "Menu as it was"))),
  ];
}

// ---- Status page, apps, links ----
const statusTab = () => [
  group("page", "Around the widgets", onOff("Notices", "Tips, work in progress and what needs you. When off, only the number in the menu tells you about a problem.", style().notices && !(desk.state.board?.away || []).includes("notices"), async (on) => { if (on && (desk.state.board?.away || []).includes("notices")) { const away = desk.state.board.away.filter((a) => a !== "notices"); desk.state.board = { ...desk.state.board, away }; await ask("board", { away }); } await setStyle({ notices: on }); }), flag("sum", "The line under the name", "For example “Everything is running.”"), flag("clock", "Date and time")),
  group("widgets", "The widgets", h("p", { class: "dim" }, "Press Edit & Arrange on the Status page. There you move widgets, change their size, add and remove them. The pencil on each one gives it a name and a color of its own."), h("div", { class: "row wrap" }, h("a", { class: "button main", href: "#/" }, icon("layout-grid"), "Go to the Status page"), Object.keys(look().widgets || {}).length > 0 && h("button", { type: "button", onclick: pressed(null, async () => { await reset("widgets"); again(); }) }, icon("undo-2"), "Names and colors as they were"))),
];
const PICTURES = Object.keys(ICONS).filter((i) => ICONS[i][0] === "l" && !/^(chevron|arrow|ellipsis|x$|check$|pin|square$|menu|log-out|undo|plus|circle-|info|sun-moon|copy-check|list-filter|bell-off|timer-off|git-)/.test(i));
function look2(now, first, hint) {
  const shown = h("div", {}), set = { ...now };
  const draw = () => shown.replaceChildren(logo({ icon: set.icon || first.icon, color: set.color || first.color }, true));
  draw();
  const grid = h("div", { class: "picker", role: "group", "aria-label": "Picture" }), pick2 = (i) => h("button", { type: "button", "aria-pressed": String(i === (set.icon || first.icon)), "aria-label": i.replaceAll("-", " "), onclick: () => { set.icon = i === first.icon ? null : i; draw(); fill(); } }, icon(i));
  const fill = () => grid.replaceChildren(...[...new Set([first.icon, ...PICTURES])].map(pick2));
  fill();
  return { set, shown, el: [field("Color", hint, colors(set.color || null, (c) => { set.color = c; draw(); }, first.color && "As it was")), h("details", {}, h("summary", {}, "Another picture"), grid)] };
}
function windowed(title, inside, save, more) {
  const spot = h("div", {}), go = h("button", { class: "main" }, "Save"), form = h("form", { class: "stack" }, h("h2", {}, title), inside, spot, h("div", { class: "row wrap" }, more, h("button", { type: "button", class: "end", onclick: () => close() }, "Cancel"), go));
  const box = h("dialog", { "aria-label": title }, form), close = () => { box.close(); box.remove(); };
  form.addEventListener("submit", pressed(go, async () => { await save(); close(); again(); }, spot));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
  return close;
}
// Name, picture and color of one app, for its menu everywhere
export function editApp(id) {
  const first = firstOf(id), now = look().apps?.[id] || {}, it = look2(now, first), name = h("input", { type: "text", maxlength: 40, value: now.name || "", placeholder: first.name });
  const hide = h("input", { type: "checkbox", checked: !now.hide });
  const close = windowed(`Change ${first.name}`, [h("div", { class: "row" }, it.shown, h("label", { class: "field grow" }, "Name", name)), it.el, h("label", { class: "check" }, h("span", {}, "Show it in Your apps", h("span", { class: "hint" }, "On the Status page. The Apps page always has it.")), hide)],
    () => nameApp(id, { name: name.value.trim() === first.name ? "" : name.value, icon: it.set.icon, color: it.set.color, hide: !hide.checked }), Object.keys(now).length > 0 && h("button", { type: "button", onclick: pressed(null, async () => { await nameApp(id, null); close(); again(); }) }, "As it was"));
}
// The same for a container that OneClickarr did not make
export function editOther(o, first) {
  const all = look().others || {}, now = all[o.name] || {}, it = look2(now, first), name = h("input", { type: "text", maxlength: 40, value: now.name || "", placeholder: first.name });
  const keep = (some) => { const { [o.name]: gone, ...rest } = look().others || {}; return setShared({ others: some ? { ...rest, [o.name]: some } : rest }); };
  const close = windowed(`Change ${first.name}`, [h("div", { class: "row" }, it.shown, h("label", { class: "field grow" }, "Name", h("span", { class: "hint" }, `Only here. The container is still called ${o.name}.`), name)), it.el],
    () => keep({ name: name.value.trim() === first.name ? "" : name.value, icon: it.set.icon, color: it.set.color }), Object.keys(now).length > 0 && h("button", { type: "button", onclick: pressed(null, async () => { await keep(null); close(); again(); }) }, "As it was"));
}
export function editWidget(id, title, done) {
  const now = look().widgets?.[id] || {}, set = { color: now.color || null }, name = h("input", { type: "text", maxlength: 60, value: now.name || "", placeholder: title });
  const close = windowed("Change this widget", [h("label", { class: "field" }, "Name", name), field("Color", null, colors(set.color, (c) => { set.color = c; }, "No color"))], async () => { await nameWidget(id, { name: name.value.trim() === title ? "" : name.value, color: set.color }); done(); },
    Object.keys(now).length > 0 && h("button", { type: "button", onclick: pressed(null, async () => { await nameWidget(id, null); close(); done(); }) }, "As it was"));
}
function editLink(at) {
  const all = links(), now = all[at] || {}, it = look2(now, { icon: now.icon || "globe", color: now.color || "#0071e3" }), name = h("input", { type: "text", maxlength: 40, required: true, value: now.name || "", placeholder: "My router" }), url = h("input", { type: "text", inputmode: "url", autocapitalize: "none", autocomplete: "off", spellcheck: "false", required: true, value: now.url || "", placeholder: "192.168.1.1" }), menu = h("input", { type: "checkbox", checked: now.menu === true });
  windowed(at === undefined ? "Add a link" : "Change this link", [h("div", { class: "row" }, it.shown, h("label", { class: "field grow" }, "Name", name)), h("label", { class: "field" }, "Address", h("span", { class: "hint" }, "Anything that opens in a browser: your router, a camera, a website."), url), it.el, h("label", { class: "check" }, h("span", {}, "Also in the menu"), menu)], async () => {
    const one = { name: name.value, url: url.value, icon: it.set.icon || now.icon || "globe", color: it.set.color || now.color || "#0071e3", menu: menu.checked };
    await setShared({ links: at === undefined ? [...all, one] : all.map((l, n) => (n === at ? one : l)) });
  });
}
function appsTab() {
  const list = h("div", { class: "list editor" }), mine = h("div", { class: "list editor" });
  const draw = () => {
    const ids = appsInOrder(true), own = look().sort === "own", { apps } = desk.catalog;
    list.replaceChildren(...ids.map((id, at) => h("div", { class: look().apps?.[id]?.hide ? "faded" : null }, logo(apps[id]), h("div", { class: "tight grow" }, h("h3", {}, apps[id].name), (apps[id].name !== firstOf(id).name || look().apps?.[id]?.hide) && h("p", { class: "dim small" }, [apps[id].name !== firstOf(id).name && firstOf(id).name, look().apps?.[id]?.hide && "Hidden from Your apps"].filter(Boolean).join(", "))),
      own && mover(apps[id].name, at, ids.length, async (way) => { try { await setShared({ order: swap(ids, at, way) }); draw(); } catch (e) { toast(e.message); } }), h("button", { type: "button", class: "icon", "aria-label": `Change ${apps[id].name}`, onclick: () => editApp(id) }, icon("pencil")))));
    const all = links();
    mine.replaceChildren(...all.map((l, at) => h("div", {}, logo(l), h("div", { class: "tight grow" }, h("h3", {}, l.name), h("p", { class: "dim small address" }, l.url)), mover(l.name, at, all.length, async (way) => { await setShared({ links: swap(all, at, way) }); draw(); }), h("button", { type: "button", class: "icon", "aria-label": `Change ${l.name}`, onclick: () => editLink(at) }, icon("pencil")), h("button", { type: "button", class: "icon", "aria-label": `Remove ${l.name}`, onclick: pressed(null, async () => { await setShared({ links: all.filter((x, n) => n !== at) }); draw(); }) }, icon("trash-2")))));
    mine.hidden = !all.length;
  };
  draw();
  return [
    group("links", "Your own links", h("p", { class: "dim small" }, "They stand next to your apps on the Status page, and in the menu if you like."), mine, h("div", {}, h("button", { type: "button", onclick: () => editLink() }, icon("plus"), "Add a link"))),
    group("names", "Your apps", pick("Order", look().sort || "kind", [["kind", "By kind"], ["name", "A to Z"], ["own", "Your own"]], async (v) => { await setShared({ sort: v, ...(v === "own" && !look().order?.length && { order: appsInOrder(true) }) }); draw(); }), Object.keys(desk.state.apps).length ? list : h("p", { class: "dim" }, "Your apps show up here after you installed the first one.")),
  ];
}

// ---- Devices, sharing, for experts ----
function moreTab() {
  const spot = h("div", {}), code = h("textarea", { rows: 10, class: "code", spellcheck: "false", autocapitalize: "none", placeholder: ".card { border: 2px solid hotpink; }" });
  code.value = look().css || "";
  const saveCode = h("button", { type: "button", class: "main" }, "Save");
  saveCode.addEventListener("click", pressed(saveCode, async () => { await setShared({ css: code.value }); toast("Saved"); }, spot));
  const give = () => { const { at, ...some } = ownStyle() || look().style || {}, url = URL.createObjectURL(new Blob([JSON.stringify({ oneclickarr_look: 1, style: some, css: look().css || "" }, null, 1)], { type: "application/json" })); h("a", { href: url, download: "my-look.json" }).click(); setTimeout(() => URL.revokeObjectURL(url), 9000); };
  const file = h("input", { type: "file", accept: ".json,application/json", hidden: true });
  const wrong = h("div", {});
  file.addEventListener("change", pressed(file, async () => { let got; try { got = JSON.parse(await file.files[0].text()); } catch { throw new Error("This is not a look from OneClickarr."); } if (got?.oneclickarr_look !== 1) throw new Error("This is not a look from OneClickarr."); if (got.css && !(await sure("Use its style sheet too?", "This look brings a style sheet of its own. It can change every page. Only use one from somebody you trust.", "Use it"))) got.css = ""; await loadLook(got.style || {}, got.css || ""); toast("The look is on"); again(); }, wrong));
  return [
    group("devices", "Where it counts", onOff("This device has its own look", "Off: every phone and computer looks the same. On: what you change here in Style, the place of the menu and the switches of the Status page only count for this browser.", Boolean(ownStyle()), async (on) => { await setOwn(on); again(); }), onOff("The family page looks like this too", "It takes your color, letters, corners, and your names for the apps.", look().family !== false, (on) => setShared({ family: on }))),
    group("file", "Keep or share a look", h("p", { class: "dim small" }, "Saves colors, sizes and shapes in a small file, for a friend or another server. Names, links and your picture are not in it."), h("div", { class: "row wrap" }, h("button", { type: "button", onclick: give }, icon("download"), "Save as a file"), h("button", { type: "button", onclick: () => file.click() }, icon("upload"), "Open a file"), file), wrong),
    h("section", { id: "code" }, h("h2", {}, "For experts"), h("div", { class: "card" }, h("details", { open: Boolean(look().css) }, h("summary", {}, "Your own style sheet"), h("div", { class: "stack" }, h("p", { class: "dim small" }, "CSS that comes after everything else, so it can change any part of the page. If you can't read anything any more, open this address. It shows OneClickarr without your changes:"), h("div", { class: "row" }, h("b", { class: "address" }, `${location.origin}/?plain`), copyable(`${location.origin}/?plain`)), code, spot, h("div", {}, saveCode))))),
    group("reset", "Start over", h("p", { class: "dim small" }, "Colors, sizes, the menu, names, links and your style sheet go back to how they came. Your widgets stay where they are. You can take it back afterwards."), h("div", {}, h("button", { type: "button", class: "danger", onclick: async () => { if (await sure("Everything back to standard?", "Your apps and their settings do not change. Only the look goes back.", "Start over")) { try { await reset("all"); toast("Standard look"); again(); } catch (e) { toast(e.message); } } } }, icon("undo-2"), "Everything back to standard"))),
  ];
}
const TABS = [["style", "Style", styleTab, ["ready", "colors", "sizes", "icons"]], ["menu", "Menu", menuTab, ["place", "places"]], ["status", "Status page", statusTab, ["page", "widgets"]], ["apps", "Apps and links", appsTab, ["links", "names"]], ["more", "More", moreTab, ["devices", "file", "code", "reset"]]];
export function lookPage(spot) {
  const tab = TABS.find(([id, , , inside]) => id === spot || inside.includes(spot)) || TABS[0];
  return [
    window.look.plain && h("div", { class: "note" }, icon("info"), h("div", {}, "You see OneClickarr without your changes. ", h("a", { href: "/#/settings/look" }, "Show them again"), ", or start over under More.")),
    h("div", { class: "row wrap between" }, tabs("Look", `#/settings/look/${tab[0]}`, TABS.map(([id, name]) => [`#/settings/look/${id}`, name])), look().back && h("button", { type: "button", onclick: pressed(null, async () => { await takeBack(); toast("The look from before is back"); again(); }) }, icon("undo-2"), "Go back to the look before")), ...tab[2]()].filter(Boolean);
}
