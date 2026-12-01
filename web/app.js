import { icon, kindIcon } from "./icons.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const BS = "Burning Shores - ";
const shortKind = (k) => k.replace(BS, "").replace("Text Datapoints - ", "Text: ").replace(" Datapoints", "");

for (const el of document.querySelectorAll("[data-icon]")) el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon));

// per-viewer conveniences only; the page works without storage
const store = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem("hfwdpm." + key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("hfwdpm." + key, JSON.stringify(value)); } catch { /* private window */ } },
};
const ui = {
  names: store.get("names", false),          // names of missing datapoints (spoilers), hidden by default
  collected: store.get("collected", true),
  off: new Set(store.get("off", [])),        // switched-off kinds
  tab: store.get("tab", "quests"),
};
let S = null;                // last state from the server
const shownUnclear = new Set();

// ---------------------------------------------------------------- map (same transform as the tile pyramid)
// Tiles at zoom 9: px = (x + 5632) * 8, py = (9216 - y) * 8, so one Leaflet unit (512 px) is 64 m.
const L = window.L;
let map = null, markerLayer = null, unclearLayer = null, player = null, tiles = null, fog = null;
const markers = new Map();
const toLatLng = (x, y) => L.latLng((y - 9216) / 64, (x + 5632) / 64);
const TILE_BOUNDS = [[-256, 0], [-48, 208]];

function initMap() {
  map = L.map("map", { crs: L.CRS.Simple, attributionControl: false, zoomSnap: 0.5, wheelPxPerZoomLevel: 90,
    minZoom: 1.5, maxZoom: 10, maxBoundsViscosity: 0.8, zoomControl: false });
  L.control.zoom({ position: "bottomright" }).addTo(map);
  map.createPane("fog").style.zIndex = 250;
  markerLayer = L.layerGroup().addTo(map);
  unclearLayer = L.layerGroup().addTo(map);
  map.setMaxBounds(L.latLngBounds(TILE_BOUNDS).pad(0.4));
  map.fitBounds(TILE_BOUNDS);
  const far = () => $("#mapwrap").classList.toggle("far", map.getZoom() < 4);
  map.on("zoomend", far);
  far();
}

let fitted = false;
function drawBase() {
  if (S.tiles) {
    fog?.remove();
    fog = null;
    if (!tiles || tiles.key !== S.tiles_dir) {
      tiles?.remove();
      tiles = L.tileLayer("/tiles/{z}/{x}/{y}.png", { minZoom: 1.5, minNativeZoom: 2, maxNativeZoom: 9, maxZoom: 10,
        bounds: TILE_BOUNDS, noWrap: true, keepBuffer: 4,
        errorTileUrl: "data:image/gif;base64,R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==" }).addTo(map); // empty tiles are not on disk
      tiles.key = S.tiles_dir;
    }
  } else {
    tiles?.remove();
    tiles = null;
    fog?.remove();
    fog = null;
    // the fog image: 256 px, 64 m per pixel, top-left = world (-8192, 8192)
    if (S.fog) fog = L.imageOverlay(`/api/fog.png?v=${S.version}`, L.latLngBounds(toLatLng(-8192, -8192), toLatLng(8192, 8192)),
      { pane: "fog", interactive: false, className: "fogimg" }).addTo(map);
  }
}

const label = (d) => (d.collected || ui.names ? d.name || "Unnamed datapoint" : "Hidden name");
const visible = (d) => !ui.off.has(d.kind) && (ui.collected || !d.collected);

function pinIcon(d) {
  if (d.collected) return L.divIcon({ className: "pin-box", html: `<div class="pin have">${icon("check")}</div>`, iconSize: [18, 18] });
  return L.divIcon({ className: "pin-box", html: `<div class="pin miss">${icon(kindIcon(d.kind))}</div>`, iconSize: [28, 28] });
}

const popup = (d, status) => `<div class="mp-h">${icon(kindIcon(d.kind))}<span>${esc(label(d))}</span></div>
  <div class="mp-n">${esc(d.kind)}\n${esc(status)}</div>`;

function drawMarkers() {
  // the server only ever sends markers for datapoints of group "site"
  const keep = new Set();
  for (const d of S.markers) {
    if (!S.save || !visible(d)) continue;
    keep.add(d.id);
    const sig = `${d.collected}|${label(d)}|${d.pos}`;
    let m = markers.get(d.id);
    if (m?.sig === sig) continue;
    if (m) markerLayer.removeLayer(m);
    m = L.marker(toLatLng(...d.pos), { icon: pinIcon(d), zIndexOffset: d.collected ? 0 : 300, title: label(d) })
      .bindPopup(popup(d, d.collected ? "Collected" : "Missing"));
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
      icon: L.divIcon({ className: "pin-box", html: `<div class="pin doubt">?</div>`, iconSize: [30, 30] }) })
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
const count = (list) => `${list.filter((d) => d.collected).length} / ${list.length}`;

function drawFilters() {
  const kinds = new Map();
  for (const d of all()) (kinds.get(d.kind) || kinds.set(d.kind, []).get(d.kind)).push(d);
  const groups = [["site", "Map spots", "pin", "Datapoints with a confirmed place: these are on the map"],
    ["quest", "From quests", "flag", "They arrive with a quest: listed, not on the map"],
    ["unclear", "Unclear", "unclear", "Place not confirmed: listed, shown on the map only on demand"]];
  let html = `<div class="groups">${groups.map(([g, name, ic, tip]) => {
    const [have, total] = S.save ? S.counts[g] || [0, 0] : ["–", S.counts[g]?.[1] ?? 0];
    return `<div class="stat" title="${esc(tip)}">${icon(ic)}<span>${name}</span><b>${have} / ${total}</b>
      <i style="--p:${S.save && total ? (100 * have) / total : 0}%"></i></div>`;
  }).join("")}</div>`;
  for (const [title, burning] of [["Base game", false], ["Burning Shores", true]]) {
    const names = [...kinds.keys()].filter((k) => k.startsWith(BS) === burning).sort();
    if (!names.length) continue;
    html += `<section><h3><button data-region="${burning}" title="Show or hide all of ${title}">${title}</button></h3>${names.map((k) =>
      `<button class="kind" data-kind="${esc(k)}" aria-pressed="${!ui.off.has(k)}">${icon(kindIcon(k))}<span>${esc(shortKind(k))}</span><b>${
        S.save ? count(kinds.get(k)) : kinds.get(k).length}</b></button>`).join("")}</section>`;
  }
  html += `<div class="legend"><span><i class="pin miss"></i>Missing</span><span><i class="pin have"></i>Collected</span><span><i class="pin doubt">?</i>Unclear</span></div>`;
  if (S.draft) html += `<p class="fine">Datapoint list: draft${S.game_version ? ", game " + esc(S.game_version) : ""}.</p>`;
  $("#filters").innerHTML = html;
}

function questLine(d) {
  const q = d.quest;
  if (!q?.name) return "Not yet received · source quest unknown";
  return `Not yet received · comes with quest ${q.name}${q.section ? ` (section ${q.section})` : ""}`;
}

function drawLists() {
  for (const b of document.querySelectorAll("#lists [data-tab]")) {
    const g = b.dataset.tab;
    b.setAttribute("aria-selected", ui.tab === g);
    b.querySelector("small").textContent = S.save ? S[g].filter((d) => !d.collected).length : "";
  }
  const open = S.save ? S[ui.tab].filter((d) => !d.collected && !ui.off.has(d.kind)) : [];
  const key = (d) => `${ui.tab === "quests" ? d.quest?.name || "￿" : ""}|${d.kind}|${ui.names ? d.name : d.id}`;
  open.sort((a, b) => key(a).localeCompare(key(b)));
  const rows = open.map((d) => {
    const name = `<div class="li-h">${icon(kindIcon(d.kind))}<span class="${ui.names ? "" : "veil"}">${esc(label(d))}</span></div>`;
    if (ui.tab === "quests") {
      return `<li>${name}<p>${esc(questLine(d))}</p>${ui.names && d.quest?.how ? `<p>${esc(d.quest.how)}</p>` : ""}<small>${esc(d.kind)}</small></li>`;
    }
    const on = shownUnclear.has(d.id);
    return `<li>${name}<small>${esc(d.kind)}</small>${d.pos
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
    const have = Object.values(S.counts).reduce((n, c) => n + c[0], 0);
    const total = Object.values(S.counts).reduce((n, c) => n + c[1], 0);
    $("#total").innerHTML = `${icon("logo")}<b>${have} / ${total}</b><span>collected</span>`;
  }
  $("#notice").hidden = !S.error;
  $("#notice").textContent = S.error || "";
  $("#b-spoiler").setAttribute("aria-pressed", ui.names);
  $("#b-spoiler").innerHTML = icon(ui.names ? "eye" : "eyeOff");
  $("#b-collected").setAttribute("aria-pressed", ui.collected);
}

function drawSource() {
  $("#source-now").textContent = S.source ? `Open: ${S.source}`
    : S.default_exists ? `Default folder: ${S.default_dir}` : "The default save folder was not found. Choose your folder.";
  $("#s-default").disabled = !S.default_exists;
  $("#tiles-now").textContent = S.tiles_dir
    ? (S.tiles ? `Using tiles from ${S.tiles_dir}` : `No tiles found in ${S.tiles_dir}`)
    : "Without tiles, the background is your save's own fog-of-war image.";
  $("#t-clear").disabled = !S.tiles_dir;
}

function render() {
  drawBar();
  drawFilters();
  drawLists();
  drawSource();
  if (map) {
    drawBase();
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
  for (;;) {
    try {
      await load(S?.version);
      $("#bar").classList.remove("offline");
    } catch {
      $("#bar").classList.add("offline");
      $("#notice").hidden = false;
      $("#notice").textContent = "The local server is not running.";
      await new Promise((done) => setTimeout(done, 3000));
      if (S) S.version = "reconnect";
    }
  }
}

// ---------------------------------------------------------------- controls
const intro = $("#intro"), source = $("#source");
function openSource() {
  $("#s-error").hidden = true;
  if (!intro.open) source.showModal();
}
intro.addEventListener("close", () => {
  store.set("intro", true);
  if (S && !S.source) openSource();
});
$("#b-info").onclick = () => intro.showModal();
$("#b-source").onclick = openSource;
$("#source-close").onclick = () => source.close();

async function act(url, body, closes = true) {
  $("#s-error").hidden = true;
  source.classList.add("busy");
  try {
    const before = S.source;
    await post(url, body);
    await load();
    if (closes && (url === "/api/source" || S.source !== before)) source.close();
  } catch (e) {
    $("#s-error").textContent = e.message;
    $("#s-error").hidden = false;
  }
  source.classList.remove("busy");
}
$("#s-default").onclick = () => act("/api/source", { path: "" });
$("#s-folder").onclick = () => act("/api/pick", { what: "folder" });
$("#s-file").onclick = () => act("/api/pick", { what: "file" });
$("#t-pick").onclick = () => act("/api/pick", { what: "tiles" }, false);
$("#t-clear").onclick = () => act("/api/tiles", { path: "" }, false);
$("#s-form").onsubmit = (e) => {
  e.preventDefault();
  const path = $("#s-path").value.trim().replace(/^"|"$/g, "");
  if (path) act("/api/source", { path });
};

$("#b-spoiler").onclick = () => { store.set("names", (ui.names = !ui.names)); render(); };
$("#b-collected").onclick = () => { store.set("collected", (ui.collected = !ui.collected)); render(); };
$("#b-player").onclick = () => player && map.flyTo(player.getLatLng(), Math.max(map.getZoom(), 5.5), { duration: 0.6 });

const saveOff = () => { store.set("off", [...ui.off]); render(); };
$("#filters").onclick = (e) => {
  const kind = e.target.closest("[data-kind]")?.dataset.kind;
  if (kind) {
    if (!ui.off.delete(kind)) ui.off.add(kind);
    return saveOff();
  }
  const region = e.target.closest("[data-region]")?.dataset.region;
  if (region) {
    const names = [...new Set(all().map((d) => d.kind))].filter((k) => String(k.startsWith(BS)) === region);
    const hide = names.some((k) => !ui.off.has(k));
    for (const k of names) ui.off[hide ? "add" : "delete"](k);
    saveOff();
  }
};
$("#lists").onclick = (e) => {
  const tab = e.target.closest("[data-tab]")?.dataset.tab;
  if (tab) { store.set("tab", (ui.tab = tab)); return drawLists(); }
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
else $("#map").innerHTML = '<p class="nomap">The map library could not be loaded from cdnjs.cloudflare.com. Lists and counters still work.</p>';
if (!store.get("intro", false)) intro.showModal();
load().catch(() => {}).finally(follow);
setInterval(() => S && drawBar(), 60000);
