// How the page looks. Loaded before the page is drawn, so it never flashes in the wrong colors. The server keeps the look (see looks.js);
// this browser only remembers the last one, for the moment until the server has answered. With ?plain at the end of the address
// everything is standard, for whoever made something unreadable.
(() => {
  const root = document.documentElement, light = matchMedia("(prefers-color-scheme: light)"), plain = new URLSearchParams(location.search).has("plain");
  const STANDARD = { mode: "auto", accent: "#0071e3", back: "plain", show: 25, blur: true, cards: "solid", corners: "soft", text: 100, room: "normal", font: "system", shape: "soft", icons: "normal", names: true, tone: "own", calm: false, menu: "left", open: false, clock: true, sum: true, notices: true };
  const read = (key, or) => { try { return JSON.parse(localStorage.getItem(key)) ?? or; } catch { return or; } };
  // Colors. What is written on a color, and the color of links, always stay readable, whatever somebody picks
  const parts = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  const bright = (rgb) => { const [r, g, b] = rgb.map((v) => { const c = v / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const between = (a, b) => { const [x, y] = [bright(a), bright(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
  const mix = (a, b, part) => a.map((v, i) => Math.round(v + (b[i] - v) * part));
  const css = (rgb) => `rgb(${rgb.join(",")})`;
  function readable(color, on, least) {
    const to = bright(on) < 0.2 ? [255, 255, 255] : [0, 0, 0];
    for (let part = 0; part <= 1; part += 0.05) { const now = mix(color, to, part); if (between(now, on) >= least) return now; }
    return to;
  }
  let now = { style: {}, css: "", picture: "" };
  const sheet = new CSSStyleSheet();
  const show = () => {
    const s = { ...STANDARD, ...(plain ? {} : now.style) }, dark = s.mode === "auto" ? !light.matches : s.mode === "dark";
    root.dataset.look = dark ? "dark" : "light";
    const back = s.back === "picture" && !now.picture ? "plain" : s.back;
    for (const [key, value] of Object.entries({ back, cards: s.cards, room: s.room, font: s.font, shape: s.shape, icons: s.icons, tone: s.tone, menu: s.menu, names: s.names ? "yes" : "no", calm: s.calm ? "yes" : "no" })) root.dataset[key] = value;
    root.classList.toggle("pinned", s.open);
    const set = (key, value) => (value === null ? root.style.removeProperty(key) : root.style.setProperty(key, value));
    set("--size", s.text === 100 ? null : String(s.text / 100));
    set("--round", s.corners === "soft" ? null : s.corners === "sharp" ? "0.28" : "1.4");
    const own = s.accent !== STANDARD.accent, color = parts(s.accent), card = dark ? [44, 44, 46] : [245, 245, 247], white = [255, 255, 255], black = [20, 20, 22];
    const text = between(color, white) >= 3.6 ? white : black;
    set("--main", own ? s.accent : null);
    set("--main-text", own ? css(text) : null);
    set("--press", own ? css(mix(color, text === white ? black : white, 0.14)) : null);
    set("--link", own ? css(readable(color, card, 4.6)) : null);
    let pass = "";
    try { pass = JSON.parse(localStorage.getItem("oneclickarr-key")).pass; } catch { /* not signed in */ }
    set("--picture", back === "picture" ? `url("/picture?v=${now.picture}&pass=${encodeURIComponent(pass)}")` : null);
    set("--show", back === "picture" ? String(s.show / 100) : null);
    set("--blur", back === "picture" && s.blur ? "18px" : null);
    sheet.replaceSync(plain ? "" : now.css || "");
    const meta = document.querySelector("meta[name=theme-color]");
    if (meta) meta.content = dark ? "#000000" : "#f5f5f7";
  };
  document.adoptedStyleSheets = [sheet];
  now = { ...now, ...read("oneclickarr-look", {}) };
  window.look = {
    STANDARD, plain, dark: () => root.dataset.look === "dark", style: () => ({ ...STANDARD, ...now.style }),
    apply(next) { now = { ...now, ...next }; try { localStorage.setItem("oneclickarr-look", JSON.stringify(now)); } catch { /* private window: the server has it */ } show(); },
  };
  light.addEventListener("change", show);
  show();
})();
