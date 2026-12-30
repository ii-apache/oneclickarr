// "Add any app": from its Docker name, a GitHub link or the setup text of its website. And the app file, to give one to a friend.
import { ask, back, copyable, h, icon, logo, pressed, toast } from "/ui.js";
import { desk, jobs, refresh } from "/app.js";
import { fieldFor, folderField } from "/fields.js";

const KINDS = [["own", "A folder of its own"], ["movies", "Movies"], ["tv", "Shows"], ["anime", "Anime"], ["music", "Music"], ["books", "Books"], ["comics", "Comics"], ["audiobooks", "Audiobooks"], ["podcasts", "Podcasts"], ["photos", "Photos"], ["games", "Games"], ["downloads", "Downloads"], ["media", "All my media"], ["pick", "Another folder"]];
let typed = "", got = null;
export const addWith = (text) => { typed = text; got = null; location.hash = "#/store/add"; };
// At the end of the App store, and when a search found nothing
export const addTeaser = (text) => h("section", {}, h("div", { class: "card" }, h("div", { class: "row" }, logo({ icon: "package-plus", color: "#46518c" }), h("div", { class: "tight grow" }, h("h3", {}, text ? "Is it not in the App store?" : "Another app?"), h("p", { class: "dim small" }, "OneClickarr can install almost any app that runs in Docker. All it needs is a name or a link.")),
  h("button", { class: "get", onclick: () => addWith(text || "") }, "Add any app"))));

export function addPage() {
  const body = h("div", { class: "stack" }), work = h("div", { class: "stack" }), spot = h("div", {});
  const box = h("textarea", { rows: 3, placeholder: "linuxserver/heimdall", "aria-label": "Docker name, link or setup text", autocapitalize: "none", spellcheck: "false", oninput: () => { typed = box.value; box.rows = Math.min(14, Math.max(3, box.value.split("\n").length)); } });
  box.value = typed;
  const go = h("button", { class: "main" }, icon("search"), "Look it up");
  const look = pressed(go, async () => {
    body.replaceChildren(h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Reading what the app needs. This can take half a minute.")));
    try { got = await ask("mine", { what: "look", text: box.value }); } catch (e) { got = null; body.replaceChildren(); throw e; }
    show();
  }, spot);
  const form = h("form", { class: "card", onsubmit: look }, h("label", { class: "field" }, "What do you want to add?", h("span", { class: "hint" }, "One of these: its Docker name, its page on GitHub or Docker Hub, the setup text from its website, or an app file from a friend."), box), spot, h("div", {}, go));
  const show = () => { body.replaceChildren(); if (got) body.append(...found(got, () => { got = null; typed = box.value = ""; body.replaceChildren(); })); };
  const draw = () => work.replaceChildren(...jobs().slice(0, 2));
  show(); draw();
  return { main: h("main", { class: "narrow" }, h("div", { class: "head" }, back("#/store", "App store"), h("h1", {}, "Add any app"), h("p", {}, "It is set up like the others: with updates, copies, Fix it and a page of its own.")), work, form, body,
    !got && h("details", { class: "card fold" }, h("summary", {}, h("span", { class: "grow" }, "Where do I find this?"), icon("chevron-right")), h("div", { class: "stack" }, h("p", {}, "Search the web for the name of the app and the word Docker. Then any of these works:"),
      h("ul", {}, h("li", {}, "The address of its page on ", h("b", {}, "github.com"), " or ", h("b", {}, "hub.docker.com"), "."), h("li", {}, "Its name there, such as ", h("code", {}, "linuxserver/heimdall"), "."), h("li", {}, "The gray box on its website that begins with ", h("code", {}, "services:"), " or ", h("code", {}, "docker run"), ". Copy all of it.")),
      h("p", { class: "dim small" }, "Only add apps from people you trust. OneClickarr shows what an app may reach before it is installed, but it can't look inside.")))), draw };
}

function found(it, over) {
  const spot = h("div", {}), go = h("button", { class: "main" }, "Install"), name = h("input", { type: "text", value: it.name, maxlength: 40 }), agree = h("input", { type: "checkbox" });
  const folders = it.folders.map((f) => {
    const other = folderField("Which folder?", "", {}), list = h("select", { "aria-label": `What goes into ${f.target}`, onchange: () => { other.el.hidden = list.value !== "pick"; } }, KINDS.map(([v, word]) => h("option", { value: v, selected: v === f.kind }, word)));
    other.el.hidden = true;
    return { el: h("div", { class: "stack" }, h("label", { class: "field" }, h("span", {}, "Folder ", h("code", {}, f.target)), f.ro && h("span", { class: "hint" }, "The app only reads it."), list), other.el), read: () => { if (list.value !== "pick") return list.value; if (!other.value()) throw new Error(`Pick a folder for ${f.target}.`); return other.value(); } };
  });
  const fields = it.options.map((o) => ({ o, ...fieldFor(o, undefined, false) })), first = fields.filter((f) => !f.o.advanced), rest = fields.filter((f) => f.o.advanced);
  const port = h("input", { type: "number", min: 1024, max: 65535, value: it.port }), env = h("textarea", { rows: 2, placeholder: "NAME=value", autocapitalize: "none", spellcheck: "false" }), keep = h("textarea", { rows: 1, placeholder: "/config", autocapitalize: "none", spellcheck: "false" });
  go.addEventListener("click", pressed(go, async () => {
    if (it.risks.length && !agree.checked) throw new Error("Read what this app may do, and tick the box if that is fine with you.");
    const options = {};
    for (const f of fields) { const v = await f.read(); if (v !== undefined) options[f.o.key] = v; }
    const made = await ask("mine", { what: "add", draft: it.draft, name: name.value, port: Number(port.value) || undefined, agree: agree.checked, options, env: env.value, keep: keep.value, folders: Object.fromEntries(folders.map((f, n) => [n, f.read()])) });
    toast(`Installing ${name.value}`);
    over();
    await refresh(true);
    location.hash = `#/app/${made.app}`;
  }, spot));
  return [it.known && desk.catalog.apps[it.known] && h("div", { class: "note" }, icon("info"), h("div", { class: "stack" }, h("span", {}, `${desk.catalog.apps[it.known].name} is in the App store already. From there it is set up and connected for you.`), h("div", {}, h("a", { class: "button", href: `#/app/${it.known}` }, "Show it in the App store")))),
    it.there && h("div", { class: "note" }, icon("info"), h("div", {}, "You have this one already, as ", h("a", { href: `#/other/${encodeURIComponent(it.there)}` }, it.there), ". A second one starts empty.")),
    h("div", { class: "card" }, h("div", { class: "row" }, logo(it, true), h("div", { class: "tight grow" }, h("h2", {}, it.name), h("p", { class: "dim small" }, [it.download, it.parts > 1 && `${it.parts} parts`].filter(Boolean).join(", ")))), it.about && h("p", { class: "about" }, it.about),
      it.risks.length > 0 && h("div", { class: "note warn" }, icon("circle-alert"), h("div", { class: "stack" }, h("b", {}, "This app can reach more than others"), h("ul", {}, it.risks.map((r) => h("li", {}, r.text))), h("label", { class: "check" }, h("span", {}, "I trust the people who make it"), agree))),
      it.notes.map((n) => h("div", { class: "note" }, icon("info"), h("div", {}, n))),
      folders.length > 0 && h("div", { class: "stack" }, h("h3", {}, "What may it use?"), h("p", { class: "dim small" }, "Choose what the app finds in each folder."), folders.map((f) => f.el)),
      first.length > 0 && h("div", { class: "stack" }, h("h3", {}, "It asks for this"), first.map((f) => f.el)),
      h("details", {}, h("summary", {}, "More settings"), h("div", { class: "stack" }, h("label", { class: "field" }, "Name", name), h("label", { class: "field" }, "Port", h("span", { class: "hint" }, "The number in its address. OneClickarr takes the next free one when this one is taken."), port), rest.map((f) => f.el),
        h("label", { class: "field" }, "Other settings", h("span", { class: "hint" }, "One on each line, the way its website writes them."), env), h("label", { class: "field" }, "Folders to keep", h("span", { class: "hint" }, "Only if its website names a folder that is not in the list. Write how the folder is called inside the app."), keep))),
      spot, h("div", { class: "row wrap" }, h("a", { href: it.website, target: "_blank", rel: "noreferrer" }, "Its website"), h("button", { type: "button", class: "end", onclick: over }, "Cancel"), go))].filter(Boolean);
}

// A small text that sets the app up the same way somewhere else
export async function appFile(id) {
  let file;
  try { file = await ask("mine", { what: "file", name: id }); } catch (e) { toast(e.message); return; }
  const box = h("dialog", { "aria-label": "App file" }), close = () => { box.close(); box.remove(); }, link = URL.createObjectURL(new Blob([file.file], { type: "application/json" }));
  box.append(h("div", { class: "stack" }, h("h2", {}, `App file of ${file.name}`), h("p", { class: "dim" }, "With it, anybody with OneClickarr gets the same app: open the App store, press Add any app, and paste it there. Passwords, and folders and addresses of yours, are not in it."),
    h("div", { class: "row" }, h("p", { class: "grow dim small" }, "Look through it before you share it."), copyable(file.file, "the app file")), h("pre", { class: "log", tabindex: 0, style: { "max-height": "40vh" } }, file.file),
    h("div", { class: "row wrap" }, h("a", { class: "button", href: link, download: `${id}.oneclickarr.json` }, icon("download"), "Save"), h("button", { class: "main end", onclick: close }, "Done"))));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box);
  box.showModal();
}
