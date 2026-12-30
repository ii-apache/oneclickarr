// Compare: VPNs, Usenet providers and indexers.
import { h, icon, send } from "/ui.js";

const ORDERS = [["popular", "Most popular first"], ["start", "Lowest price to start"], ["year", "Lowest yearly price later"]];

export function chooseView(kindId, desk) {
  const all = desk.catalog.choose, kind = all.kinds.find((k) => k.id === kindId) || all.kinds[0];
  let order = sessionStorage.getItem("order") || "popular", fits = true, free = false;
  let known = { busy: true, tried: 0, items: {} };
  const day = (when) => new Date(when * 1000).toLocaleDateString([], { month: "long", day: "numeric" });
  const listed = new Date(`${all.checked}T12:00`).getTime() / 1000;
  const list = h("div", { class: "grid" });
  const checked = (i) => i.at && day(i.at) === day(Date.now() / 1000) ? h("span", { class: "pill good" }, icon("check"), "Price checked today") : h("span", { class: "pill" }, i.free ? "Free" : `Price from ${day(i.at || listed)}`);
  const why = (i) => i.free || i.at && i.at >= known.tried || known.busy ? null : h("p", { class: "dim small" }, i.live ? "Their page could not be read just now. Look there before you pay." : "They show their prices only after you sign up, so look there before you pay.");
  const popular = (i) => i.popular === null ? "Popularity: no numbers found" : kind.popular_low ? `Place ${i.popular.toLocaleString()} among all websites` : kind.popular_unit === "%" ? `${i.free ? "Free and paid together: used" : "Used"} by ${i.popular}% of VPN users` : `${i.popular.toLocaleString()} reviews${i.stars ? `, ${i.stars} of 5 stars` : ""}`;
  const fact = (type, i, ...text) => h("div", { class: type }, icon(i), h("span", {}, ...text));
  const card = (i, n) => h("div", { class: "card" }, h("div", { class: "row" }, h("h3", { class: "grow" }, i.name), n === 0 && h("span", { class: "pill good" }, ORDERS.find((o) => o[0] === order)[1].replace(" first", ""))),
    h("div", { class: "tight" }, h("div", { class: "price" }, i.price), h("p", { class: "dim small" }, i.later === "Free" ? "Free, always" : i.later === i.price ? "The price stays the same." : i.later.endsWith(".") ? i.later : `After that: ${i.later}`), i.deal && h("p", { class: "small" }, "Deal seen: ", h("a", { href: all.deals.url, target: "_blank", rel: "noreferrer" }, `${i.deal} through ${all.deals.name}`)), h("div", {}, checked(i)), why(i)),
    h("div", { class: "facts" }, fact("", "star", popular(i)), i.kind && fact("", "search", `${i.kind}. ${i.signup}.`), i.days && fact("", "hard-drive", `Keeps files for ${i.days.toLocaleString()} days (${Math.round(i.days / 365)} years). Network: ${i.network}.`), fact("yes", "check", i.good), fact("but", "circle-alert", i.watch),
      i.file && fact("", "download", "WireGuard file: ", h("a", { href: i.file_url, target: "_blank", rel: "noreferrer" }, i.file))),
    h("div", { style: { "margin-top": "auto" } }, h("a", { class: "button", href: i.url, target: "_blank", rel: "noreferrer" }, icon("external-link"), "Website")));
  const draw = () => {
    const low = order !== "popular" || kind.popular_low;
    const shown = kind.items.map((i) => ({ ...i, ...known.items[i.name] })).filter((i) => !(kind.id === "vpn" && (free ? !i.free : fits && !i.works))).sort((a, b) => a[order] === b[order] ? a.name.localeCompare(b.name) : a[order] === null ? 1 : b[order] === null ? -1 : low ? a[order] - b[order] : b[order] - a[order]);
    list.replaceChildren(...shown.map(card));
  };
  const pick = h("select", { onchange: (e) => { order = e.target.value; sessionStorage.setItem("order", order); draw(); } }, ORDERS.map(([v, name]) => h("option", { value: v, selected: v === order }, name)));
  const only = h("input", { type: "checkbox", checked: true, onchange: (e) => { fits = e.target.checked; draw(); } });
  const gratis = h("input", { type: "checkbox", onchange: (e) => { free = e.target.checked; first.hidden = free; warning.hidden = !free; draw(); } });
  const first = h("label", { class: "check" }, h("span", {}, "Only show VPNs that work with OneClickarr"), only);
  const warning = h("div", { class: "note warn", hidden: true }, icon("info"), h("div", {}, "Be careful with free VPNs that are not in this list. Many earn their money by selling what you do online. These three are the ones we found with a free plan, a paid plan that pays for it, and outside experts who checked that they keep no logs."));
  const status = h("span", { class: "dim small", role: "status" }), again = h("button", { onclick: () => ask(true) }, icon("refresh-cw"), "Check prices now");
  let gone = false;
  async function ask(now) {
    again.disabled = true;
    try {
      const before = known.tried;
      known = await send("/api/prices", { now });
      if (now && !known.busy && known.tried === before) status.textContent = "These prices were read a few minutes ago.";
      else status.textContent = known.busy ? "Reading the prices from the companies' own pages…" : !Object.values(known.items).some((i) => i.at >= known.tried) ? "No company's page could be reached. These are the last known prices." : `Last read ${new Date(known.tried * 1000).toLocaleString([], { month: "long", day: "numeric", hour: "numeric", minute: "2-digit" })}`;
    } catch (e) { known.busy = false; status.textContent = e.message; }
    if (gone) return;
    again.disabled = known.busy;
    draw();
    if (known.busy) setTimeout(() => gone || ask(false), 2000);
  }
  draw();
  ask(false);
  const rows = [h("div", { class: "row wrap" }, h("div", { class: "head grow" }, h("h2", {}, kind.title), h("p", {}, kind.text)), h("label", { class: "sorts small" }, "Sort by", pick)),
    h("section", {},
      kind.id === "vpn" && h("div", { class: "row wrap", style: { gap: "12px 32px" } }, h("label", { class: "check" }, h("span", {}, "Only show free ones"), gratis), first), kind.id === "vpn" && warning, h("div", { class: "row wrap" }, h("div", { class: "grow" }, status), again), list),
    h("section", {}, h("h2", {}, "Where the numbers come from"), h("p", { class: "dim" }, `${kind.popular}. OneClickarr reads the prices from the companies' own pages when you open this page, at most every 6 hours. Tax can come on top, and a company can show another price in another country. ${all.note} Euro and pound prices are turned into dollars only for sorting, with the rate of the European Central Bank.`), h("ul", { class: "small" }, kind.sources.map((s) => h("li", {}, h("a", { href: s.url, target: "_blank", rel: "noreferrer" }, s.name))))),
    h("p", { class: "dim" }, "Made your choice? ", h("a", { href: `#/app/${kind.app}${desk.state.apps[kind.app] ? "/guide" : ""}` }, `Go to the ${desk.catalog.apps[kind.app].name} guide`), ".")];
  return { rows: () => rows, kind: kind.id, leave: () => { gone = true; } };
}
