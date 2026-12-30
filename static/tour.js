// A short look around for somebody who is new. It opens once, after the first setup, and never again by itself. Settings, General starts it again.
import { ask, h, icon } from "/ui.js";

const STEPS = [
  [null, "sparkles", "Welcome to OneClickarr", "Take one minute and you know your way around. The menu has only a few places."],
  ["#/store", "store", "App store", "Everything starts here. Pick one app, or a whole stack such as Movies and shows. OneClickarr installs it, sets it up and connects it to your other apps."],
  ["#/", "gauge", "Status", "How everything is doing, live. Most apps can add a widget here. With Edit & Arrange you move widgets, add more or put some away."],
  ["#/apps", "layout-grid", "Apps", "All your apps. Open one, change its settings, or update it."],
  ["#/files", "folder", "Files", "Where your movies, photos and downloads are. You also connect a NAS or an extra disk here."],
  ["seek", "search", "Search", "Can't find something? Type a word here, such as subtitles or dark."],
  ["#/guides", "book-marked", "Guides", "Every app has a guide in plain words: the first steps, what else it can do, and help when something goes wrong."],
  ["#/settings", "settings", "Settings", "Messages to your phone, updates, easy addresses. Everything that works by itself has a switch here. This tour is under General."],
];
const WAIT = 5; // seconds until it can be skipped

const seen = (el) => el && el.getClientRects().length > 0;
function spotOf(to) {
  if (!to) return null;
  const menu = document.querySelector(".side nav"), one = menu?.querySelector(to === "seek" ? ".seek" : `a[href="${to}"]`);
  return seen(one) ? one : [menu?.querySelector(".more")].find(seen) || null; // on a phone, some places are under More
}

export function tour(first) {
  if (document.querySelector("dialog.tour")) return;
  let at = 0, left = first ? WAIT : 0, timer;
  const ring = h("div", { class: "tour-ring", "aria-hidden": "true" }), card = h("div", { class: "tour-card" });
  const skip = h("button", { class: "skip" }), box = h("dialog", { class: "tour", "aria-label": "A short tour" }, ring, card);
  const close = () => { clearInterval(timer); removeEventListener("resize", place); box.close(); box.remove(); };
  const tick = () => { skip.disabled = left > 0; skip.textContent = left > 0 ? `Skip in ${left}` : first ? "Skip" : "Close"; };
  function place() {
    const target = spotOf(STEPS[at][0]), r = target?.getBoundingClientRect(), low = r && r.top > innerHeight * 0.75 && innerWidth < 861;
    ring.hidden = false;
    Object.assign(ring.style, r ? { left: `${r.left - 4}px`, top: `${r.top - 4}px`, width: `${r.width + 8}px`, height: `${r.height + 8}px` } : { left: "50%", top: "50%", width: "0px", height: "0px" });
    ring.classList.toggle("none", !r);
    const w = card.offsetWidth, t = card.offsetHeight, edge = 16;
    const x = !r ? (innerWidth - w) / 2 : low ? Math.min(Math.max(edge, r.left + r.width / 2 - w / 2), innerWidth - w - edge) : r.right + 22;
    const y = !r ? (innerHeight - t) / 2 : low ? r.top - t - 22 : Math.min(Math.max(edge, r.top + r.height / 2 - t / 2), innerHeight - t - edge);
    Object.assign(card.style, { left: `${Math.max(edge, x)}px`, top: `${Math.max(edge, y)}px` });
  }
  function draw() {
    const [, sign, title, text] = STEPS[at], last = at === STEPS.length - 1;
    const next = h("button", { class: "main", onclick: () => { if (!last) { at += 1; draw(); } else { close(); if (first) location.hash = "#/store"; } } }, !at ? "Show me" : !last ? "Next" : first ? "Go to the App store" : "Done");
    card.replaceChildren(h("div", { class: "row" }, h("span", { class: "tour-sign" }, icon(sign)), h("h2", { "aria-live": "polite" }, title)), h("p", {}, text, spotOf(STEPS[at][0])?.classList.contains("more") && " You find it under More."),
      h("div", { class: "tour-dots", role: "img", "aria-label": `Step ${at + 1} of ${STEPS.length}` }, STEPS.map((_, n) => h("i", { class: n === at ? "on" : null }))),
      h("div", { class: "row" }, last && first ? null : skip, h("span", { class: "grow" }), at > 0 && h("button", { onclick: () => { at -= 1; draw(); } }, "Back"), next));
    place();
    next.focus({ preventScroll: true });
  }
  skip.addEventListener("click", close);
  box.addEventListener("cancel", (e) => { e.preventDefault(); if (left <= 0) close(); });
  box.addEventListener("keydown", (e) => { if (e.key === "ArrowRight" && at < STEPS.length - 1) { at += 1; draw(); } else if (e.key === "ArrowLeft" && at > 0) { at -= 1; draw(); } });
  tick();
  if (left) timer = setInterval(() => { left -= 1; tick(); if (left <= 0) clearInterval(timer); }, 1000);
  document.body.append(box);
  box.showModal();
  draw();
  addEventListener("resize", place);
  if (first) ask("tour").catch(() => {}); // seen, on every device
}
