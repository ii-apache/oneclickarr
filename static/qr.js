// Draws a QR code. Written for OneClickarr after ISO/IEC 18004: bytes only, error correction level M.
const BLOCKS = [0, [10, 1, 16], [16, 1, 28], [26, 1, 44], [18, 2, 32], [24, 2, 43], [16, 4, 27], [18, 4, 31], [22, 2, 38, 2, 39], [22, 3, 36, 2, 37], [26, 4, 43, 1, 44], [30, 1, 50, 4, 51], [22, 6, 36, 2, 37]];
const EXP = [], LOG = [];
for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x & 256) x ^= 0x11d; }
const times = (a, b) => a && b ? EXP[(LOG[a] + LOG[b]) % 255] : 0;

function check(data, count) {
  let poly = [1];
  for (let i = 0; i < count; i++) { const next = [...poly, 0]; poly.forEach((c, j) => { next[j + 1] ^= times(c, EXP[i]); }); poly = next; }
  const rest = [...data, ...Array(count).fill(0)];
  for (let i = 0; i < data.length; i++) { const f = rest[i]; if (f) poly.forEach((c, j) => { rest[i + j] ^= times(c, f); }); }
  return rest.slice(data.length);
}

export function squares(text) {
  const bytes = [...new TextEncoder().encode(text)];
  const room = (v) => { const [, a, b, c = 0, d = 0] = BLOCKS[v]; return a * b + c * d; };
  const version = BLOCKS.findIndex((b, v) => v && room(v) >= bytes.length + (v > 9 ? 3 : 2));
  if (version < 1) throw new Error("Too long for a QR code");
  const bits = [], put = (value, n) => { for (let i = n - 1; i >= 0; i--) bits.push(value >> i & 1); };
  put(4, 4); put(bytes.length, version > 9 ? 16 : 8); bytes.forEach((b) => put(b, 8));
  put(0, Math.min(4, room(version) * 8 - bits.length));
  while (bits.length % 8) bits.push(0);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(""), 2));
  for (let i = 0; data.length < room(version); i++) data.push(i % 2 ? 0x11 : 0xec);
  const [ecc, ...groups] = BLOCKS[version], blocks = [];
  for (let g = 0, at = 0; g < groups.length; g += 2) for (let n = 0; n < groups[g]; n++) { blocks.push(data.slice(at, at + groups[g + 1])); at += groups[g + 1]; }
  const checks = blocks.map((b) => check(b, ecc)), words = [];
  for (let i = 0; i < Math.max(...blocks.map((b) => b.length)); i++) for (const b of blocks) if (i < b.length) words.push(b[i]);
  for (let i = 0; i < ecc; i++) for (const c of checks) words.push(c[i]);

  const size = 17 + 4 * version, grid = Array.from({ length: size }, () => Array(size).fill(0)), fixed = Array.from({ length: size }, () => Array(size).fill(false));
  const set = (r, c, on) => { if (r >= 0 && c >= 0 && r < size && c < size) { grid[r][c] = on ? 1 : 0; fixed[r][c] = true; } };
  for (let i = 0; i < size; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
  const spots = version === 1 ? [] : version < 7 ? [6, size - 7] : [6, (size - 1) / 2, size - 7];
  for (const r of spots) for (const c of spots) if (!(r === 6 && c === 6 || r === 6 && c === size - 7 || r === size - 7 && c === 6)) for (let y = -2; y <= 2; y++) for (let x = -2; x <= 2; x++) set(r + y, c + x, Math.max(Math.abs(x), Math.abs(y)) !== 1);
  for (const [r, c] of [[3, 3], [3, size - 4], [size - 4, 3]]) for (let y = -4; y <= 4; y++) for (let x = -4; x <= 4; x++) { const d = Math.max(Math.abs(x), Math.abs(y)); set(r + y, c + x, d !== 2 && d !== 4); }
  const format = (mask) => {
    let rest = mask;  // level M is 00
    for (let i = 0; i < 10; i++) rest = rest << 1 ^ (rest >> 9) * 0x537;
    const f = (mask << 10 | rest) ^ 0x5412, bit = (i) => f >> i & 1;
    for (let i = 0; i < 6; i++) set(i, 8, bit(i));
    set(7, 8, bit(6)); set(8, 8, bit(7)); set(8, 7, bit(8));
    for (let i = 9; i < 15; i++) set(8, 14 - i, bit(i));
    for (let i = 0; i < 8; i++) set(8, size - 1 - i, bit(i));
    for (let i = 8; i < 15; i++) set(size - 15 + i, 8, bit(i));
    set(size - 8, 8, 1);
  };
  format(0);
  if (version > 6) {
    let rest = version;
    for (let i = 0; i < 12; i++) rest = rest << 1 ^ (rest >> 11) * 0x1f25;
    const v = version << 12 | rest;
    for (let i = 0; i < 18; i++) { const on = v >> i & 1, a = size - 11 + i % 3, b = Math.floor(i / 3); set(a, b, on); set(b, a, on); }
  }
  let n = 0;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right = 5;
    for (let i = 0; i < size; i++) for (const c of [right, right - 1]) {
      const r = (right + 1 & 2) === 0 ? size - 1 - i : i;
      if (!fixed[r][c]) { grid[r][c] = n < words.length * 8 ? words[n >> 3] >> 7 - (n & 7) & 1 : 0; n++; }
    }
  }
  const MASKS = [(r, c) => (r + c) % 2, (r) => r % 2, (r, c) => c % 3, (r, c) => (r + c) % 3, (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2, (r, c) => r * c % 2 + r * c % 3, (r, c) => (r * c % 2 + r * c % 3) % 2, (r, c) => ((r + c) % 2 + r * c % 3) % 2];
  const flip = (m) => { for (let r = 0; r < size; r++) for (let c = 0; c < size; c++) if (!fixed[r][c] && MASKS[m](r, c) === 0) grid[r][c] ^= 1; };
  const ugly = () => {
    let score = 0, dark = 0;
    for (const at of [(a, b) => grid[a][b], (a, b) => grid[b][a]]) for (let a = 0; a < size; a++) {
      let run = 0, line = "";
      for (let b = 0; b < size; b++) { run = b && at(a, b) === at(a, b - 1) ? run + 1 : 1; if (run === 5) score += 3; else if (run > 5) score++; line += at(a, b); }
      for (const p of ["10111010000", "00001011101"]) for (let i = line.indexOf(p); i >= 0; i = line.indexOf(p, i + 1)) score += 40;
    }
    for (let r = 0; r < size; r++) for (let c = 0; c < size; c++) { dark += grid[r][c]; if (r && c && grid[r][c] === grid[r - 1][c] && grid[r][c] === grid[r][c - 1] && grid[r][c] === grid[r - 1][c - 1]) score += 3; }
    return score + Math.floor(Math.abs(dark * 20 - size * size * 10) / (size * size)) * 10;
  };
  let best = 0, least = Infinity;
  for (let m = 0; m < 8; m++) { flip(m); format(m); const s = ugly(); if (s < least) { least = s; best = m; } flip(m); }
  flip(best); format(best);
  return grid;
}

/** The code as a picture. It stays dark on white in dark mode too, because some cameras need that. */
export function qr(text, label) {
  const grid = squares(text), size = grid.length + 8, ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  svg.setAttribute("viewBox", `0 0 ${size} ${size}`); svg.setAttribute("class", "qr"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", label || "QR code"); svg.setAttribute("shape-rendering", "crispEdges");
  path.setAttribute("d", grid.flatMap((row, r) => row.map((on, c) => on ? `M${c + 4} ${r + 4}h1v1h-1z` : "")).join(""));
  svg.append(path);
  return svg;
}
