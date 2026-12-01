import { icon, typeIcon, hasGameIcon, useGameIcons } from "./icons.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// an error message with a way to the log
function showError(el, message) {
  el.hidden = !message;
  el.innerHTML = message ? `<span title="${esc(message)}">${esc(message)}</span><button type="button" class="details" data-report>Show details</button>` : "";
}

// the game writes a company name as "Heaven<sup>¢</sup>"; the list carries it without markup
const rich = (s) => esc(s).replace(/¢/g, "<sup>¢</sup>");
const BS = "Burning Shores - ";
const shortKind = (k) => k.replace(BS, "").replace("Text Datapoints - ", "Text: ").replace(" Datapoints", "");

for (const el of document.querySelectorAll("[data-icon]")) el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon));

// per-viewer conveniences only; the page works without storage
const store = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem("hfwdt." + key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("hfwdt." + key, JSON.stringify(value)); } catch { /* private window */ } },
};
const ui = {
  collected: store.get("collected", true),
  // switched-off rows: "type:<id>" or "kind:<datapoint kind>"; the two resources start switched off
  off: new Set(store.get("hidden", ["type:loot_greenshine", "type:loot_brimshine"])),
  open: store.get("open", false),            // the Datapoints entry is expanded
  tab: store.get("tab", "quests"),
  campfires: store.get("campfires", true),
  settlements: store.get("settlements", true),
  fog: store.get("fog", false),              // "where you have been", over the map
};
let S = null;                // last state from the server
const shownUnclear = new Set();

// ---------------------------------------------------------------- map (same transform as the tile pyramid)
// Tiles at zoom 9: px = (x + 5632) * 8, py = (9216 - y) * 8, so one Leaflet unit (512 px) is 64 m.
const L = window.L;
let map = null, markerLayer = null, unclearLayer = null, player = null, tiles = null, fog = null;
const placeLayers = {};
const markers = new Map();
const toLatLng = (x, y) => L.latLng((y - 9216) / 64, (x + 5632) / 64);
const TILE_BOUNDS = [[-256, 0], [-48, 208]];

function initMap() {
  map = L.map("map", { crs: L.CRS.Simple, attributionControl: false, zoomSnap: 0.5, wheelPxPerZoomLevel: 90,
    minZoom: 1.5, maxZoom: 10, maxBoundsViscosity: 0.8, zoomControl: false });
  L.control.zoom({ position: "bottomright" }).addTo(map);
  for (const [name, z] of [["edge", 250], ["fog", 260]]) { // above the tiles, below every marker
    const pane = map.createPane(name);
    pane.style.zIndex = z;
    pane.style.pointerEvents = "none";
  }
  markerLayer = L.layerGroup().addTo(map);
  unclearLayer = L.layerGroup().addTo(map);
  map.setMaxBounds(L.latLngBounds(TILE_BOUNDS).pad(0.4));
  map.fitBounds(TILE_BOUNDS);
  const far = () => {
    $("#mapwrap").classList.toggle("far", map.getZoom() < 4);
    $("#mapwrap").classList.toggle("overview", map.getZoom() < 4.5); // like the game: no campfires on the overview
  };
  map.on("zoomend", far);
  far();
}

let fitted = false, edge = null;
function drawBase() {
  // the soft border over the tiles' ragged outline; it covers the whole tile pyramid (131072 px at zoom 9)
  if (S.edge && !edge) edge = L.imageOverlay("/edge.png", [[-256, 0], [0, 256]], { pane: "edge", interactive: false }).addTo(map);
  // zoom 0-6 ship with the app, packs add more; above the highest installed level Leaflet scales it up
  const native = S.map.max_native;
  if (!tiles || tiles.native !== native) {
    tiles?.remove();
    tiles = L.tileLayer("/tiles/{z}/{x}/{y}.png", { minZoom: 1.5, maxNativeZoom: native, maxZoom: 10,
      bounds: TILE_BOUNDS, noWrap: true, keepBuffer: 4,
      errorTileUrl: "data:image/gif;base64,R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==" }).addTo(map); // empty tiles are not on disk
    tiles.native = native;
  }
  const key = ui.fog && S.fog ? JSON.stringify(S.save) : "";
  if (fog?.key !== key) {
    fog?.remove();
    // the fog image: 256 px, 64 m per pixel, top-left = world (-8192, 8192)
    fog = key ? L.imageOverlay(`/api/fog.png?v=${S.version}`, L.latLngBounds(toLatLng(-8192, -8192), toLatLng(8192, 8192)),
      { pane: "fog", interactive: false }).addTo(map) : null;
    if (fog) fog.key = key;
  }
}

// campfires and settlements: orientation only, quieter than datapoints and underneath them
function drawPlaces() {
  for (const kind of ["campfire", "settlement"]) {
    if (!placeLayers[kind]) {
      placeLayers[kind] = L.layerGroup((S.places || []).filter((p) => p.kind === kind).map((p) => {
        const size = kind === "campfire" ? 26 : 32;
        const m = L.marker(toLatLng(...p.pos), { zIndexOffset: -1000, keyboard: false,
          icon: L.divIcon({ className: `pin-box place ${kind}`, html: `<div class="pin">${typeIcon(kind)}</div>`, iconSize: [size, size] }) });
        return m.bindTooltip(esc(p.name || "Campfire"), { direction: "top", offset: [0, -8] });
      }));
    }
    placeLayers[kind][ui[kind + "s"] ? "addTo" : "remove"](map);
  }
}

const typeOf = (id) => S.types.find((t) => t.id === id);
// datapoints are filtered by their kind (the sub-rows), everything else by its type
const rowKey = (d) => (typeOf(d.type)?.group === "datapoints" ? "kind:" + d.kind : "type:" + d.type);
const label = (d) => d.name || "Unnamed";
const category = (d) => d.kind || typeOf(d.type)?.title || d.type;
const shownRow = (d) => !ui.off.has(rowKey(d));
const visible = (d) => shownRow(d) && (ui.collected || !d.collected);
// what to say about a thing the save cannot tick
const NOT_RECORDED = "Your save does not record these, so they cannot be ticked";
// for types that are counted from the save although (some of) their map spots cannot be ticked
const LOST = "Not readable in this save, so it is neither collected nor missing";
const unknown = (d) => (d.lost ? LOST
  : typeOf(d.type)?.extra ? "Your save does not record what is at this spot, so it cannot be ticked" : NOT_RECORDED);
const status = (d) => (!d.readable ? unknown(d) : d.collected ? "Collected" : "Missing");

function pinIcon(d) {
  const game = hasGameIcon(d.type); // the symbols have air around them, so their box is larger
  if (!d.readable) { // neither missing nor collected: the save cannot tell
    return L.divIcon({ className: "pin-box", iconSize: game ? [36, 36] : [24, 24],
      html: `<div class="pin ${game ? "game " : ""}untracked">${typeIcon(d.type)}</div>` });
  }
  if (d.collected) {
    return L.divIcon({ className: "pin-box", iconSize: game ? [34, 34] : [18, 18],
      html: game ? `<div class="pin game have">${typeIcon(d.type)}<b>${icon("check")}</b></div>` : `<div class="pin have">${icon("check")}</div>` });
  }
  return L.divIcon({ className: "pin-box", iconSize: game ? [44, 44] : [28, 28],
    html: `<div class="pin ${game ? "game " : ""}miss">${typeIcon(d.type)}</div>` });
}

const popup = (d, text) => `<div class="mp-h">${typeIcon(d.type)}<span>${esc(label(d))}</span></div>
  <div class="mp-n">${rich(category(d))}\n${esc(text)}</div>`;

function drawMarkers() {
  // the server only ever sends markers for items of group "site"
  const keep = new Set();
  for (const d of S.markers) {
    if (!S.save || !visible(d)) continue;
    keep.add(d.id);
    const sig = `${d.collected}|${d.readable}|${d.lost}|${label(d)}|${d.pos}`;
    let m = markers.get(d.id);
    if (m?.sig === sig) continue;
    if (m) markerLayer.removeLayer(m);
    m = L.marker(toLatLng(...d.pos), { icon: pinIcon(d), zIndexOffset: !d.readable ? 100 : d.collected ? 0 : 300,
      title: d.readable ? label(d) : `${label(d)} (${d.lost ? "not readable in this save" : "not tracked"})` })
      .bindPopup(popup(d, status(d)));
    m.sig = sig;
    markers.set(d.id, m.addTo(markerLayer));
  }
  for (const [id, m] of markers) if (!keep.has(id)) { markerLayer.removeLayer(m); markers.delete(id); }
}

const unclearMarkers = new Map();
function drawUnclear() {
  const open = unclearMarkers && [...unclearMarkers].find(([, m]) => m.isPopupOpen())?.[0];
  unclearLayer.clearLayers();
  unclearMarkers.clear();
  for (const d of S.unclear) {
    if (!shownUnclear.has(d.id) || d.collected || !d.pos) continue;
    const m = L.marker(toLatLng(...d.pos), { zIndexOffset: 500, title: "Unclear: " + label(d),
      icon: L.divIcon({ className: "pin-box", html: `<div class="pin doubt"><i></i></div>`, iconSize: [22, 22] }) })
      .bindPopup(popup(d, "Unclear: this spot is not confirmed."));
    unclearMarkers.set(d.id, m.addTo(unclearLayer));
  }
  if (open) unclearMarkers.get(open)?.openPopup();
}

function drawPlayer() {
  const pos = S.save?.position;
  $("#b-player").disabled = !pos;
  if (!pos) { player?.remove(); player = null; return; }
  const ll = toLatLng(...pos);
  const auto = /auto/i.test(S.save.kind) ? " (autosaves may keep the last save point)" : "";
  const text = "Position at save time" + auto;
  if (!player) {
    player = L.marker(ll, { zIndexOffset: 1000, icon: L.divIcon({ className: "", html: '<div class="player"><i></i></div>', iconSize: [22, 22] }) })
      .bindTooltip("", { direction: "top", offset: [0, -10] }).addTo(map);
  }
  player.setLatLng(ll).setTooltipContent(esc(text));
  if (!fitted) {
    fitted = true;
    map.setView(ll, 4.5, { animate: false });
  }
}

// ---------------------------------------------------------------- panels
const all = () => [...S.markers, ...S.quests, ...S.unclear];
const datapoints = () => all().filter((d) => typeOf(d.type)?.group === "datapoints");
const tally = (done, total) => (S.save ? `${done} / ${total}` : total);

// one clickable row: icon, name, done / total. Only a type the save cannot tick at all carries the "not tracked" mark.
function row(key, iconHtml, name, text, { tip = "", mark = false, cls = "" } = {}) {
  const sign = mark ? `<i class="nt" role="img" aria-label="Not tracked">${icon("untracked")}</i>` : "";
  return `<button class="kind ${cls}" data-row="${esc(key)}" aria-pressed="${!ui.off.has(key)}"${tip ? ` title="${esc(tip)}"` : ""}>${
    iconHtml}<span>${rich(name)}</span>${sign}<b>${text}</b></button>`;
}

function typeRow(t) {
  const key = "type:" + t.id, cls = "boxed";
  const spots = all().filter((d) => d.type === t.id);
  const blind = spots.filter((d) => !d.readable && !d.lost).length; // never recorded, in any save
  if (t.lost) { // recorded, but not readable in this save: no count that could be mistaken for "missing"
    return row(key, typeIcon(t.id), t.title, `${t.total ? tally(t.done, t.total) : "?"} <small>+${t.lost} unread</small>`,
      { tip: `${t.lost} cannot be read from this save: ${LOST.toLowerCase()}`, cls });
  }
  if (spots.length && blind === spots.length) { // none of its spots can ever be ticked: only how many there are
    const counted = t.total ? `. The ${t.total} you can collect are counted in the total at the top${
      S.save ? ` (${t.done} of ${t.total})` : ""}, but the save does not tell which spot is which` : "";
    return row(key, typeIcon(t.id), t.title, t.items, { tip: NOT_RECORDED + counted, mark: true, cls });
  }
  const tip = blind ? `${t.total} can be tracked. ${blind} of the ${spots.length} map spots cannot be ticked: your save does not record what is there` : "";
  return row(key, typeIcon(t.id), t.title, tally(t.done, t.total), { tip, cls });
}

// Datapoints: one box. Its row shows or hides all of them, the arrow opens the categories.
const datapointKeys = () => [...new Set(datapoints().map(rowKey))];
function datapointEntry() {
  const types = S.types.filter((t) => t.group === "datapoints");
  if (!types.length) return "";
  const total = types.reduce((n, t) => n + t.total, 0);
  const keys = datapointKeys();
  let html = `<div class="dpbox"><div class="dphead"><button class="kind" data-all aria-pressed="${keys.some((k) => !ui.off.has(k))}" title="Show or hide all datapoints">${
    typeIcon("dp_text")}<span>Datapoints</span><b>${tally(S.counts.datapoints[0], total)}</b></button><button class="arrow" data-open aria-expanded="${
    ui.open}" title="${ui.open ? "Hide" : "Show"} the categories" aria-label="Datapoint categories">${icon("chevron")}</button></div>`;
  if (!ui.open) return html + "</div>";
  const kinds = new Map();
  for (const d of datapoints()) (kinds.get(d.kind) || kinds.set(d.kind, []).get(d.kind)).push(d);
  html += '<div class="sub">';
  for (const [title, burning] of [["Base game", false], ["Burning Shores", true]]) {
    const names = [...kinds.keys()].filter((k) => k.startsWith(BS) === burning).sort();
    if (!names.length) continue;
    html += `<h4><button data-region="${burning}" title="Show or hide all of ${title}">${title}</button></h4>${names.map((k) => {
      const list = kinds.get(k);
      const known = list.filter((d) => !d.lost);
      const text = known.length ? tally(known.filter((d) => d.collected).length, known.length) : "?";
      return row("kind:" + k, typeIcon(list[0].type), shortKind(k), text,
        known.length < list.length ? { tip: `${list.length - known.length} cannot be read from this save` } : {});
    }).join("")}`;
  }
  return html + "</div></div>";
}

function drawFilters() {
  const groups = [["site", "Map spots", "pin", "Collectibles with a confirmed place: these are on the map"],
    ["quest", "From quests", "flag", "They arrive with a quest: listed, not on the map"]];
  const layers = [["campfires", "campfire", "Campfires"], ["settlements", "settlement", "Settlements"],
    ["fog", "fog", "Where you have been"]];
  let html = `<div class="groups">${groups.map(([g, name, ic, tip]) => {
    const [have, total] = S.save ? S.counts[g] : ["–", S.counts[g][1]];
    return `<div class="stat" title="${esc(tip)}">${icon(ic)}<span>${name}</span><b>${have} / ${total}</b>
      <i style="--p:${S.save && total ? (100 * have) / total : 0}%"></i></div>`;
  }).join("")}</div>`;
  html += `<section>${datapointEntry()}</section>`;
  for (const [group, title] of [["collectibles", "Collectibles"], ["resources", "Resources"]]) {
    const rows = S.types.filter((t) => t.group === group);
    if (rows.length) html += `<section><h3>${title}</h3>${rows.map(typeRow).join("")}</section>`;
  }
  html += `<section><h3>Map</h3>${layers.map(([key, ic, name]) =>
    `<button class="kind quiet" data-layer="${key}" aria-pressed="${ui[key]}"${key === "fog" ? ' title="Darkens what your save has not uncovered (fog of war)"' : ""}>${
      ic === "fog" ? icon(ic) : typeIcon(ic)}<span>${name}</span></button>`).join("")}</section>`;
  const sample = hasGameIcon("dp_text") ? typeIcon("dp_text") : "";
  html += `<div class="legend"><span><i class="pin ${sample ? "game " : ""}miss">${sample}</i>Missing</span><span><i class="pin ${
    sample ? "game " : ""}have">${sample}${sample ? `<b>${icon("check")}</b>` : ""}</i>Collected</span><span title="${esc(NOT_RECORDED)}"><i class="pin ${
    sample ? "game " : ""}untracked">${sample}</i>Not tracked</span></div>`;
  $("#filters").innerHTML = html;
}

const openCards = new Set(); // quest cards showing their details

// a short card: name and quest. A click opens the details.
function questCard(d, name) {
  const q = d.quest, on = openCards.has(d.id);
  const line = (d.lost ? "not readable in this save · " : "") + (q?.name ? `comes with quest ${q.name}` : "source quest unknown");
  const details = !on ? "" : `<div class="more">${q?.how ? `<p>${esc(q.how)}</p>` : ""}${
    q?.section ? `<p>Section: ${esc(q.section)}</p>` : ""}<small>${rich(category(d))}${d.readable ? "" : " · " + esc(unknown(d))}</small></div>`;
  return `<li class="card${on ? " open" : ""}"><button data-card="${esc(d.id)}" aria-expanded="${on}">${name}<span class="line"${
    on ? "" : ` title="${esc(line)}"`}>${esc(line)}</span></button>${details}</li>`;
}

function drawLists() {
  for (const b of document.querySelectorAll("#lists [data-tab]")) {
    const g = b.dataset.tab;
    b.setAttribute("aria-selected", ui.tab === g);
    b.querySelector("small").textContent = S.save ? S[g].filter((d) => !d.collected).length : "";
  }
  const open = S.save ? S[ui.tab].filter((d) => !d.collected && shownRow(d)) : [];
  const key = (d) => `${ui.tab === "quests" ? d.quest?.name || "￿" : ""}|${category(d)}|${d.name}`;
  open.sort((a, b) => key(a).localeCompare(key(b)));
  const rows = open.map((d) => {
    const name = `<span class="li-h">${typeIcon(d.type)}<span>${esc(label(d))}</span></span>`;
    if (ui.tab === "quests") return questCard(d, name);
    const on = shownUnclear.has(d.id);
    return `<li>${name}<small>${rich(category(d))}${d.readable ? "" : " · " + esc(unknown(d))}</small>${d.pos
      ? `<button class="btn small" data-show="${esc(d.id)}" aria-pressed="${on}">${icon("pin")}${on ? "Hide spot" : "Show unconfirmed spot"}</button>`
      : "<p>No place known</p>"}</li>`;
  });
  const empty = !S.save ? "No save open" : ui.off.size ? "Nothing here with these filters" : "Nothing missing here";
  const list = $("#list"), scroll = list.scrollTop;
  list.innerHTML = rows.join("") || `<li class="empty">${icon(ui.tab === "quests" ? "flag" : "unclear")}${empty}</li>`;
  list.scrollTop = scroll;
}

const ago = (t) => {
  const s = Math.max(0, Date.now() / 1000 - t);
  if (s < 90) return "just now";
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 129600) return `${Math.round(s / 3600)} h ago`;
  return new Date(t * 1000).toISOString().slice(0, 10);
};

function drawBar() {
  const s = S.save, chip = $("#savechip");
  chip.hidden = !s;
  $("#total").hidden = !s;
  if (s) {
    const hms = s.playtime_s != null ? `${Math.floor(s.playtime_s / 3600)} h ${Math.floor((s.playtime_s % 3600) / 60)} min` : "";
    chip.title = `${s.file}\n${s.title}\nPlayed: ${hms}\n${S.source_is_file ? "Following this file" : "Following the folder"}`;
    chip.innerHTML = `<i class="live"></i><b>${esc(s.kind)}</b><span>${esc([s.quest, s.level && "Level " + s.level].filter(Boolean).join(" · "))}</span><small>${ago(s.mtime)}</small>`;
    const every = S.counts.all;
    $("#total").title = "Everything the save can tell about. Types it cannot read are not counted.";
    $("#total").innerHTML = `${icon("logo")}<b>${every[0]} / ${every[1]}</b><span>collected</span>`;
  }
  showError($("#notice"), S.error);
  $("#b-collected").setAttribute("aria-pressed", ui.collected);
}

function drawSource() {
  $("#source-now").textContent = S.source ? `Open: ${S.source}`
    : S.default_exists ? `Default folder: ${S.default_dir}` : "The default save folder was not found. Choose your folder.";
  $("#s-default").disabled = !S.default_exists;
}

const size = (bytes) => (bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.round(bytes / 1e6)} MB`);
let packsDrawn = "";
function drawPacks() {
  const { rows, busy } = S.map;
  const btn = (action, level, ic, text, title, off) =>
    `<button class="btn small" data-pack="${action}" data-level="${level}" title="${esc(title)}"${off ? " disabled" : ""}>${icon(ic)}${text}</button>`;
  const html = rows.map((r, i) => {
    // what a download fetches: this level plus the missing ones below it
    const fetch = rows.slice(1, i + 1).filter((x) => !x.installed).reduce((n, x) => n + x.bytes, 0);
    let right;
    if (r.job) {
      const pct = Math.floor((100 * r.job.done) / Math.max(1, r.job.total));
      right = `<span class="job">${r.job.step === "Cancelling" ? "Cancelling…" : `${r.job.step} ${pct} %`}</span>${btn("cancel", r.level, "close", "Cancel", "Stop the download")}`;
    } else if (r.queued) right = '<span class="job">Waiting</span>';
    else if (r.included) right = `<span class="have-it">${icon("check")}Included</span>`;
    else if (r.installed) {
      const above = rows.slice(i + 1).some((x) => x.installed);
      right = `<span class="have-it">${icon("check")}Installed</span>${btn("remove", r.level, "trash", "Remove",
        above ? "Also removes the levels above it" : "Delete this level from your disk", busy)}`;
    } else right = btn("download", r.level, "download", "Download", `Downloads ${size(fetch)}`, busy);
    const note = r.installed || r.included ? `${size(r.disk || r.bytes)} on disk` : fetch > r.bytes ? `${size(fetch)} with the level below` : size(r.bytes);
    return `<li><div><b>${esc(r.name)}</b><small>${note}</small></div>${right}${r.error ? `<p class="error"><span>${esc(r.error)}</span><button type="button" class="details" data-report>Show details</button></p>` : ""}</li>`;
  }).join("");
  if (html !== packsDrawn) $("#packs").innerHTML = packsDrawn = html; // unchanged rows keep hover and focus
}

let watching = false;
async function watchPacks() { // while a download runs, ask for its progress
  if (watching) return;
  watching = true;
  try {
    while (S.map.busy) {
      await new Promise((done) => setTimeout(done, 500));
      const r = await fetch("/api/packs");
      if (r.ok) S.map = await r.json();
      drawPacks();
    }
    drawBase();
  } catch { /* the long poll reports a stopped server */ }
  watching = false;
}

function render() {
  useGameIcons(S.icons || []);
  drawBar();
  drawFilters();
  drawLists();
  drawSource();
  drawPacks();
  if (S.map.busy) watchPacks();
  if (map) {
    drawBase();
    drawPlaces();
    drawMarkers();
    drawUnclear();
    drawPlayer();
  }
}

// ---------------------------------------------------------------- server
async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error);
}

let down = false; // restarting or stopped from this page

async function load(since = "") {
  const r = await fetch("/api/state" + (since ? `?since=${encodeURIComponent(since)}` : ""));
  if (!r.ok) throw new Error(r.statusText);
  const data = await r.json();
  if (data.unchanged) return;
  if (S && data.source !== S.source) { fitted = false; shownUnclear.clear(); }
  const first = !S;
  S = data;
  render();
  if (first && !S.source) openSource();
}

async function follow() { // long poll: the server answers as soon as something changes
  while (!down) {
    try {
      await load(S?.version);
      if (!down) $("#bar").classList.remove("offline");
    } catch (e) {
      if (down) return;
      $("#bar").classList.add("offline");
      showError($("#notice"), e instanceof TypeError ? "The local server is not running." : "The local server reported an error.");
      await new Promise((done) => setTimeout(done, 3000));
      if (S) S.version = "reconnect";
    }
  }
}

// ---------------------------------------------------------------- controls
const intro = $("#intro"), source = $("#source"), settings = $("#settings"), menu = $("#menu");
function openSource() {
  $("#s-error").hidden = true;
  if (!intro.open) source.showModal();
}
intro.addEventListener("close", () => {
  store.set("intro", true);
  if (S && !S.source) openSource();
});
const fromMenu = (open) => () => { menu.hidePopover(); open(); };
$("#m-save").onclick = fromMenu(openSource);
$("#m-settings").onclick = fromMenu(() => { $("#p-error").hidden = true; settings.showModal(); });
$("#m-about").onclick = fromMenu(() => intro.showModal());

// ---------------------------------------------------------------- report a problem: shows the log, sends nothing
const report = $("#report"), reportLog = $("#report-log"), copyLabel = $("#report-copy span:last-child");
async function openReport() {
  if (menu.matches(":popover-open")) menu.hidePopover();
  copyLabel.textContent = "Copy";
  reportLog.textContent = "Loading the log …";
  if (!report.open) report.showModal();
  try {
    const r = await fetch("/api/log");
    if (!r.ok) throw new Error(r.statusText);
    const { header, text } = await r.json();
    reportLog.textContent = `${header}\n\n${text}`; // what you see is what Copy copies
  } catch {
    reportLog.textContent = "The local server does not answer. The log is the file logs/tracker.log in the app folder.";
  }
  reportLog.scrollTop = reportLog.scrollHeight;
}
$("#m-report").onclick = openReport;
$("#report-close").onclick = () => report.close();
$("#report-copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(reportLog.textContent);
    copyLabel.textContent = "Copied";
  } catch { // no clipboard access: select the text instead
    getSelection().selectAllChildren(reportLog);
    copyLabel.textContent = document.execCommand("copy") ? "Copied" : "Press Ctrl+C";
  }
};
document.addEventListener("click", (e) => { if (e.target.closest("[data-report]")) openReport(); });
$("#source-close").onclick = () => source.close();
$("#settings-close").onclick = () => settings.close();

// a change asked for in a dialog; its error shows in that dialog
async function act(url, body, closes = true, dialog = source, error = $("#s-error")) {
  error.hidden = true;
  dialog.classList.add("busy");
  try {
    const before = S.source;
    await post(url, body);
    await load();
    if (closes && (url === "/api/source" || S.source !== before)) source.close();
  } catch (e) {
    showError(error, e.message);
  }
  dialog.classList.remove("busy");
}
$("#s-default").onclick = () => act("/api/source", { path: "" });
$("#s-folder").onclick = () => act("/api/pick", { what: "folder" });
$("#s-file").onclick = () => act("/api/pick", { what: "file" });
$("#packs").onclick = (e) => {
  const b = e.target.closest("[data-pack]");
  if (b) act(`/api/packs/${b.dataset.pack}`, { level: Number(b.dataset.level) }, false, settings, $("#p-error"));
};
$("#s-form").onsubmit = (e) => {
  e.preventDefault();
  const path = $("#s-path").value.trim().replace(/^"|"$/g, "");
  if (path) act("/api/source", { path });
};

const powerDialog = $("#power");
powerDialog.addEventListener("cancel", (e) => e.preventDefault()); // Escape does not close it
function say(title, text) {
  $("#power-h").textContent = title;
  $("#power-text").textContent = text;
  if (!powerDialog.open) powerDialog.showModal();
}
const START_AGAIN = "Start it again with start.bat or python server.py.";

async function power(what) {
  const boot = S.version.split("-")[0];
  down = true;
  try {
    await post(`/api/${what}`, {});
  } catch (e) {
    down = false;
    if (e instanceof TypeError) { // no answer at all: the server is already gone
      menu.hidePopover();
      return say("The server is not running", START_AGAIN);
    }
    showError($("#a-error"), e.message);
    return;
  }
  menu.hidePopover();
  $("#bar").classList.add("offline");
  if (what === "stop") return say("Server stopped", START_AGAIN);
  say("Restarting…", "The page reconnects by itself.");
  for (let i = 0; i < 60; i++) {
    await new Promise((done) => setTimeout(done, 500));
    try {
      const r = await fetch("/api/state");
      if (r.ok && !(await r.json()).version.startsWith(boot + "-")) return location.reload();
    } catch { /* not back yet */ }
  }
  say("The server did not come back", START_AGAIN);
}
// stopping asks once more, inside the menu
function confirmStop(asking) {
  $("#a-confirm").hidden = !asking;
  $("#a-restart").hidden = $("#a-stop").hidden = asking;
  $("#a-error").hidden = true;
}
menu.addEventListener("toggle", () => confirmStop(false));
$("#a-restart").onclick = () => power("restart");
$("#a-stop").onclick = () => { confirmStop(true); $("#a-stop-no").focus(); };
$("#a-stop-no").onclick = () => { confirmStop(false); $("#a-stop").focus(); };
$("#a-stop-yes").onclick = () => power("stop");

$("#b-collected").onclick = () => { store.set("collected", (ui.collected = !ui.collected)); render(); };
$("#b-player").onclick = () => player && map.flyTo(player.getLatLng(), Math.max(map.getZoom(), 5.5), { duration: 0.6 });

const saveOff = () => { store.set("hidden", [...ui.off]); render(); };
$("#filters").onclick = (e) => {
  const layer = e.target.closest("[data-layer]")?.dataset.layer;
  if (layer) {
    store.set(layer, (ui[layer] = !ui[layer]));
    return render();
  }
  if (e.target.closest("[data-all]")) {
    const keys = datapointKeys();
    const hide = keys.some((k) => !ui.off.has(k));
    for (const k of keys) ui.off[hide ? "add" : "delete"](k);
    return saveOff();
  }
  if (e.target.closest("[data-open]")) {
    store.set("open", (ui.open = !ui.open));
    return drawFilters();
  }
  const key = e.target.closest("[data-row]")?.dataset.row;
  if (key) {
    if (!ui.off.delete(key)) ui.off.add(key);
    return saveOff();
  }
  const region = e.target.closest("[data-region]")?.dataset.region;
  if (region) {
    const keys = [...new Set(datapoints().filter((d) => String(d.kind.startsWith(BS)) === region).map(rowKey))];
    const hide = keys.some((k) => !ui.off.has(k));
    for (const k of keys) ui.off[hide ? "add" : "delete"](k);
    saveOff();
  }
};
$("#lists").onclick = (e) => {
  const tab = e.target.closest("[data-tab]")?.dataset.tab;
  if (tab) { store.set("tab", (ui.tab = tab)); return drawLists(); }
  const card = e.target.closest("[data-card]")?.dataset.card;
  if (card) {
    if (!openCards.delete(card)) openCards.add(card);
    drawLists();
    return document.querySelector(`[data-card="${CSS.escape(card)}"]`)?.focus({ preventScroll: true });
  }
  const id = e.target.closest("[data-show]")?.dataset.show;
  if (!id || !map) return;
  const on = !shownUnclear.delete(id);
  if (on) shownUnclear.add(id);
  drawLists();
  drawUnclear();
  const m = unclearMarkers.get(id);
  if (on && m) {
    map.setView(m.getLatLng(), Math.max(map.getZoom(), 5), { animate: false });
    m.openPopup();
  }
};

if (L) initMap();
else $("#map").innerHTML = '<p class="nomap">The map library (web/vendor/leaflet) could not be loaded. Lists and counters still work.</p>';
if (!store.get("intro", false)) intro.showModal();
load().catch(() => {}).finally(follow);
setInterval(() => S && drawBar(), 60000);
