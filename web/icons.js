// Own line icons, 24 x 24, drawn for this tool.
const P = {
  download: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
  fog: '<path d="M7 18h10a4 4 0 0 0 .6-7.96A6 6 0 0 0 6.2 11 3.5 3.5 0 0 0 7 18Z"/>',
  campfire: '<path d="M12 3c1 3.500 5 5 5 9a5 5 0 0 1-10 0c0-2 1-3 2-4 .3 1.500 1 2.300 2 2.500C11 8 11 5.500 12 3Z"/><path d="M5 21h14"/>',
  settlement: '<path d="M3 20 12 5l9 15Z"/><path d="M9.500 20 12 14l2.500 6M10.500 3l3 4M13.500 3l-3 4"/>',
  logo: '<path d="M12 3 21 12 12 21 3 12Z"/><path d="M12 9 15 12 12 15 9 12Z"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><path d="M4 20 20 4"/>',
  check: '<path d="M4 12.5 9.5 18 20 6.5"/>',
  pin: '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11Z"/><circle cx="12" cy="10" r="2.5"/>',
  folder: '<path d="M3 6h6l2 2h10v11H3Z"/>',
  file: '<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v4h4"/>',
  home: '<path d="M3 11 12 4l9 7"/><path d="M6 10v10h12V10"/>',
  map: '<path d="M3 6 9 4l6 2 6-2v14l-6 2-6-2-6 2Z"/><path d="M9 4v14M15 6v14"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
  close: '<path d="M6 6l12 12M18 6 6 18"/>',
  pc: '<path d="M3 4h18v12H3Z"/><path d="M9 20h6M12 16v4"/>',
  shield: '<path d="M12 3 20 6v6c0 4.5-3.2 7.6-8 9-4.8-1.4-8-4.500-8-9V6Z"/><path d="M8.500 12l2.500 2.500 4.500-5"/>',
  code: '<path d="M8 7 3 12l5 5M16 7l5 5-5 5M14 5l-4 14"/>',
  flag: '<path d="M5 21V4M5 5h12l-2.500 3.500L17 12H5"/>',
  unclear: '<circle cx="12" cy="12" r="9" stroke-dasharray="3.5 3"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.500 2.300c-.8.4-1 .9-1 1.700"/><path d="M12 17h.01"/>',
  audio: '<path d="M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4"/>',
  hologram: '<path d="M12 3 6 15h12Z"/><path d="M5 19h14M8 22h8"/>',
  text: '<path d="M5 5h14M5 10h14M5 15h14M5 20h8"/>',
  glyph: '<path d="M12 3 20 7.500v9L12 21l-8-4.500v-9Z"/><path d="M9 9l6 6M15 9l-6 6"/>',
  blackbox: '<path d="M12 3 20 7v10l-8 4-8-4V7Z"/><path d="M4 7l8 4 8-4M12 11v10"/>',
  chip: '<path d="M7 7h10v10H7Z"/><path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>',
  ruin: '<path d="M4 20h16M6 20V8M11 20V8M16 20v-7M4 8h9M4 4h12l-1 4"/>',
  museum: '<path d="M3 9 12 4l9 5Z"/><path d="M6 12v6M10 12v6M14 12v6M18 12v6M4 21h16"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  wrench: '<path d="M14.500 6a4.500 4.500 0 0 0-5 6L3 18.500 5.500 21l6.500-6.500a4.500 4.500 0 0 0 6-5.500l-3 3-3-1-1-3Z"/>',
  people: '<circle cx="9" cy="8" r="3"/><path d="M3 20c0-3.500 2.500-6 6-6s6 2.500 6 6"/><path d="M16 5.500a3 3 0 0 1 0 5.500M18 14.500c1.800.8 3 2.800 3 5.500"/>',
  antenna: '<path d="M12 11v10M8 21h8"/><circle cx="12" cy="8" r="2"/><path d="M7 3a7 7 0 0 0 0 10M17 3a7 7 0 0 1 0 10"/>',
};

export const icon = (name) => `<svg class="ui" viewBox="0 0 24 24" aria-hidden="true">${P[name] || P.logo}</svg>`;

// datapoint kind -> icon, first match wins
const KINDS = [[/audio/i, "audio"], [/hologram/i, "hologram"], [/glyph/i, "glyph"], [/black box/i, "blackbox"],
  [/rcc/i, "chip"], [/relic/i, "ruin"], [/museum/i, "museum"], [/salvage/i, "wrench"], [/companion/i, "people"],
  [/mission control/i, "antenna"], [/side quest/i, "flag"], [/- quests$|^burning shores - quests$/i, "flag"],
  [/world/i, "globe"], [/text/i, "text"]];
const kindName = (kind) => (KINDS.find(([re]) => re.test(kind)) || [0, "text"])[1];

// The game's own map symbols (web/icons/, see README); the line icons above stand in for any that are missing.
// The game draws text, glyph, RCC and relic data with the same data symbol.
const GAME = { audio: "dp_audio", hologram: "dp_holo", glyph: "dp_glyph", blackbox: "black_box", chip: "dp_rcc",
  ruin: "dp_relic", wrench: "salvage", campfire: "campfire", settlement: "settlement" };
let available = new Set();
export const useGameIcons = (names) => { available = new Set(names); };
const picture = (file, fallback) => (available.has(file)
  ? `<img class="gi" src="/icons/${file}.png" alt="">` : icon(fallback));

export const kindIcon = (kind) => { const name = kindName(kind); return picture(GAME[name] || "dp_text", name); };
export const placeIcon = (place) => picture(place, place);
export const hasGameIcon = (kind) => available.has(GAME[kindName(kind)] || "dp_text");
