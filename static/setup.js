// The first visit: the folder and the login. Nothing is installed here: the person picks apps in the App store.
import { ask, h, icon, pressed, size, toast } from "/ui.js";
import { desk } from "/app.js";
import { checkRows } from "/keep.js";
import { choosePlace } from "/backup.js";
import { connectDrive, spoken } from "/files.js";
import { driveText, folderField } from "/fields.js";
import { foldersFound } from "/imports.js";

export function setupPage(done) {
  const main = h("main", { class: "narrow" });
  const answers = {};
  const found = ask("already", { what: "settings" }).then((got) => got.found).catch(() => ({ folders: [] })); // what the apps from before know
  const page = (step, title, text, body, word, work, back) => {
    const spot = h("div", {}), button = h("button", { class: "main" }, word);
    const form = h("form", { class: "stack" }, body, h("div", { class: "row wrap" }, back && h("button", { type: "button", onclick: back }, "Back"), button), spot);
    form.addEventListener("submit", pressed(button, work, spot));
    main.replaceChildren(h("div", { class: "head" }, h("p", { class: "small" }, `Step ${step} of 2`), h("h1", {}, title), h("p", {}, text)), form);
    scrollTo(0, 0);
  };

  const folder = () => {
    const field = folderField("Main folder", answers.data || "/srv/media", { hint: "OneClickarr makes it if it does not exist, with folders for movies, shows, music and downloads inside." });
    const drives = h("div", { class: "stack" });
    const added = [];
    const show = (found) => drives.replaceChildren(...[...added, ...found].map((d) => {
        const b = h("button", { type: "button", class: "pack", "aria-pressed": String(field.value() === d.suggest), onclick: () => { field.set(d.suggest); drives.querySelectorAll(".pack").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); } }, icon(d.path.startsWith("@") ? "server" : "hard-drive"), h("span", { class: "tight" }, h("b", {}, d.name || (d.path === "/" ? "This computer's own drive" : spoken(d.path))), h("span", { class: "dim small" }, driveText(d))), h("span", { class: "mark" }, icon("check")));
      return b;
    }), h("button", { type: "button", class: "pack", onclick: () => connectDrive((got) => {
      if (!got.write) return toast("OneClickarr can't write on this drive. Allow it in the settings of the NAS, or pick another folder.");
      const one = { path: `@${got.id}`, free: got.free, size: got.size, suggest: `@${got.id}/OneClickarr` };
      added.unshift(one);
      field.set(one.suggest);
      show(found);
    }) }, icon("plug"), h("span", { class: "tight grow" }, h("b", {}, "Use a NAS or another disk"), h("span", { class: "dim small" }, "OneClickarr finds it and connects it for you")), icon("chevron-right")));
    const nasNote = h("p", { class: "note", hidden: true }), yours = h("div", {});
    let touched = Boolean(answers.data);
    field.el.addEventListener("input", () => { touched = true; });
    const full = h("p", { class: "dim small" }, "Do you already have a folder full of movies? Install your apps first, then point OneClickarr to it on the Files page.");
    const theirs = found.then((got) => {
      if (!got.folders.length) return;
      full.hidden = true;
      const use = h("input", { type: "checkbox", checked: answers.places !== null, onchange: () => { answers.places = use.checked ? places : null; } }), places = Object.fromEntries(got.folders.map((f) => [f.kind, f.path]));
      if (answers.places !== null) answers.places = places;
      yours.replaceChildren(h("div", { class: "card" }, h("label", { class: "check" }, h("span", {}, "Use the folders you already have", h("span", { class: "hint" }, "Your apps know them, so there is nothing to move. OneClickarr changes no file in them.")), use), foldersFound(got.folders)));
      if (!touched && got.data) { answers.near = got.data; field.set(got.data); }
    });
    ask("drives").then(({ drives: found, system }) => {
      if (system) { nasNote.textContent = `This is a NAS with ${system}. Make a shared folder for media on its own page first, then pick that folder here. This way you also see your movies in the file app of the NAS.`; nasNote.hidden = false; }
      theirs.then(() => { if (!touched && !answers.near && found[0]) field.set(found[0].suggest); show(found); });
      show(found);
    }).catch(() => show([]));
    page(1, "Where should your media go?", "Pick a place with a lot of room. Movies and shows take much of it.", h("div", { class: "stack" }, nasNote, yours, drives, h("div", { class: "card" }, field.el), full, h("p", { class: "dim small" }, "Moving from another computer? ", h("button", { type: "button", class: "link", onclick: () => choosePlace(true, whole) }, "I have a backup"), ".")), "Continue", async () => { if (!field.value()) throw new Error("Choose a folder first."); answers.data = field.value(); login(); });
  };

  // Everything from a backup of another computer
  const whole = (got) => {
    const field = folderField("Main folder", answers.data || "/srv/media", { hint: "Your files go here." }), spot = h("div", {}), button = h("button", { class: "main" }, "Bring everything back");
    const names = got.apps.length === 1 ? "1 app" : `${got.apps.length} apps`, kinds = got.kinds.map((k) => ({ tv: "TV shows", cloud: "Nextcloud files" })[k] || k);
    const form = h("form", { class: "stack" }, h("div", { class: "card" }, field.el), h("div", { class: "row wrap" }, h("button", { type: "button", onclick: folder }, "Back"), button), spot);
    form.addEventListener("submit", pressed(button, async () => { await ask("backup", { what: "all", data: field.value(), host: location.hostname }); location.hash = "#/"; await done(true); }, spot));
    main.replaceChildren(h("div", { class: "head" }, h("h1", {}, `Welcome back, ${got.name}`), h("p", {}, `This copy is from ${new Date(got.when * 1000).toLocaleString([], { dateStyle: "long", timeStyle: "short" })}. It has ${names}${kinds.length ? `, your ${kinds.join(", ")}` : ""} and all settings, ${size(got.size)} together.`)), form);
    scrollTo(0, 0);
  };

  const login = () => {
    found.then((got) => { if (got.user && !user.value) user.value = got.user; });
    const user = h("input", { type: "text", value: answers.user || "", autocapitalize: "none", spellcheck: "false", autocomplete: "username" }), word = h("input", { type: "password", autocomplete: "new-password", value: answers.password || "" }), email = h("input", { type: "email", autocomplete: "email", value: answers.email || "", placeholder: "you@example.com" }), name = h("input", { type: "text", value: answers.name || "Media server", maxlength: 40 });
    page(2, "One login for all your apps", "OneClickarr makes an account with this name and password in each app you install, so you don't have to.", h("div", { class: "card" }, h("label", { class: "field" }, "Username", h("span", { class: "hint" }, "Small letters and numbers, starting with a letter."), user), h("label", { class: "field" }, "Password", h("span", { class: "hint" }, "At least 12 characters, without spaces. Use another one than for your e-mail."), word), h("label", { class: "field" }, "E-mail address, if you like", h("span", { class: "hint" }, "Some apps use an e-mail address as the sign-in name or ask for one. OneClickarr fills it in for you. It stays on this computer."), email), h("label", { class: "field" }, "Name of this server", name)), answers.only ? "Show me my server" : "Go to the App store", async () => {
      Object.assign(answers, { user: user.value.trim().toLowerCase(), password: word.value, email: email.value.trim(), name: name.value });
      if (answers.only) await ask("look_only", { on: true });
      await ask("setup", { data: answers.data, ...(answers.places && { places: answers.places }), name: answers.name, host: location.hostname.replace(/[[\]]/g, "").includes(":") ? "localhost" : location.hostname, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "Etc/UTC", login: { user: answers.user, password: answers.password, email: answers.email } });
      await done(answers.only);
    }, folder);
  };

  // Something runs here already: look around first, and change nothing until the person says so
  const inUse = () => {
    const only = h("input", { type: "checkbox", checked: answers.only ?? true }), rows = h("div", { class: "card" }, h("div", { class: "row" }, h("span", { class: "spin" }), h("p", { class: "dim" }, "Looking around")));
    only.addEventListener("change", () => { answers.only = only.checked; });
    answers.only = only.checked;
    const n = desk.state.others.length;
    const go = h("button", { class: "main", onclick: folder }, "Continue");
    main.replaceChildren(h("div", { class: "head" }, h("h1", {}, "This computer is in use"), h("p", {}, `${n === 1 ? "1 container runs" : `${n} containers are`} here already. OneClickarr has not changed anything, and never changes one of them by itself.`)),
      h("div", { class: "card" }, h("label", { class: "check" }, h("span", {}, "Only look for now", h("span", { class: "hint" }, "OneClickarr shows how everything is doing and changes nothing: nothing is installed, updated or repaired. Switch it off under Settings, Safety when you are ready.")), only)), h("h2", {}, "What OneClickarr found"), rows, h("div", {}, go));
    ask("check").then(({ found }) => rows.replaceChildren(checkRows(found))).catch((e) => rows.replaceChildren(h("p", { class: "bad" }, e.message)));
    scrollTo(0, 0);
  };
  if (desk.state.others.length) inUse(); else folder();
  return main;
}
