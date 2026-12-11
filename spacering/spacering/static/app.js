const SVG_NS = "http://www.w3.org/2000/svg";
const RINGS = 6;
const INNER = 72;
const OUTER = 292;
const RING = (OUTER - INNER) / RINGS;
const MIN_ANGLE = 0.004;

const token = location.hash.slice(1);
const $ = (id) => document.getElementById(id);

let scanInfo = null;
let view = null;
const collected = new Map(); // path -> size

async function api(endpoint, body) {
  const res = await fetch(`/api/${endpoint}`, {
    method: body ? "POST" : "GET",
    headers: { "X-Token": token, "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function formatSize(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (bytes >= 1024 && i < units.length - 1) {
    bytes /= 1024;
    i++;
  }
  return `${bytes.toFixed(i && bytes < 10 ? 1 : 0)} ${units[i]}`;
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function show(section) {
  for (const id of ["start", "progress", "explorer"]) $(id).hidden = id !== section;
  $("new-scan").hidden = section === "start";
  if (section !== "explorer") $("crumbs").replaceChildren();
}

// ---- Start & progress ----

async function showStart() {
  show("start");
  const { places } = await api("places");
  $("places").replaceChildren(...places.map(placeCard));
}

function placeCard(place) {
  const detail = place.total
    ? `${formatSize(place.free)} free of ${formatSize(place.total)}`
    : "Your user folder";
  const card = el("button", { className: "place", onclick: () => startScan(place.path) },
    el("strong", { textContent: place.path }),
    el("span", { textContent: detail }));
  if (place.total) {
    const used = (place.total - place.free) / place.total;
    card.append(el("div", { className: "bar" }, el("i", { style: `width:${used * 100}%` })));
  }
  return card;
}

async function startScan(path) {
  $("start-error").textContent = "";
  try {
    await api("scan", { path });
  } catch (e) {
    $("start-error").textContent = e.message;
    return;
  }
  collected.clear();
  show("progress");
  poll();
}

async function poll() {
  const status = await api("status");
  if (status.state === "idle") return showStart();
  if (status.state === "done") {
    scanInfo = status;
    return openView(status.root);
  }
  $("progress-path").textContent = `Scanning ${status.root}`;
  $("progress-count").textContent = `${status.files.toLocaleString()} files · ${formatSize(status.bytes)}`;
  setTimeout(poll, 300);
}

// ---- Explorer ----

async function openView(path) {
  try {
    view = await api(`view?path=${encodeURIComponent(path)}`);
  } catch {
    view = await api(`view?path=${encodeURIComponent(scanInfo.root)}`);
  }
  show("explorer");
  render();
}

function goUp() {
  const crumbs = pathCrumbs();
  if (crumbs.length > 1) openView(crumbs[crumbs.length - 2].path);
}

function render() {
  renderCrumbs();
  renderChart();
  renderList();
  renderCollector();
  const { unreadable } = scanInfo;
  $("unreadable").hidden = !unreadable;
  $("unreadable").textContent =
    `${unreadable.toLocaleString()} items couldn't be read. Run SpaceRing as administrator to include them.`;
}

function pathCrumbs() {
  const sep = scanInfo.root.includes("\\") ? "\\" : "/";
  const rest = view.path.slice(scanInfo.root.length).split(/[\\/]/).filter(Boolean);
  const crumbs = [{ name: scanInfo.root, path: scanInfo.root }];
  for (const name of rest) {
    const parent = crumbs[crumbs.length - 1].path;
    crumbs.push({ name, path: parent.endsWith(sep) ? parent + name : parent + sep + name });
  }
  return crumbs;
}

function renderCrumbs() {
  $("crumbs").replaceChildren(...pathCrumbs().map((c) =>
    el("button", { textContent: c.name, onclick: () => openView(c.path) })));
}

// ---- Sunburst ----

function renderChart() {
  const chart = $("chart");
  const center = document.createElementNS(SVG_NS, "circle");
  center.setAttribute("r", INNER - 4);
  center.onclick = goUp;
  const segments = [];
  layout(view, 0, 2 * Math.PI, 0, null, segments);
  chart.replaceChildren(center, ...segments);
  setCenter(null);
}

function layout(node, start, end, depth, hue, out) {
  if (!node.children || depth >= RINGS) return;
  let angle = start;
  for (const child of node.children) {
    const span = node.size ? (end - start) * child.size / node.size : 0;
    // Top-level slices pick a hue from their position; descendants inherit it.
    const childHue = hue ?? ((angle + span / 2) / (2 * Math.PI)) * 330;
    if (span >= MIN_ANGLE) {
      child.color = colorFor(child, childHue, depth);
      out.push(segment(child, angle, angle + span, depth));
      layout(child, angle, angle + span, depth + 1, childHue, out);
    }
    angle += span;
  }
}

function colorFor(node, hue, depth) {
  if (node.other) return "hsl(0 0% 32%)";
  if (!node.dir) return `hsl(${hue} 18% ${52 - depth * 3}%)`;
  return `hsl(${hue} 68% ${64 - depth * 5}%)`;
}

function segment(node, start, end, depth) {
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("d", arcPath(start, end, INNER + depth * RING, INNER + (depth + 1) * RING));
  path.setAttribute("fill", node.color);
  if (node.dir) {
    path.classList.add("dir");
    path.onclick = () => openView(node.path);
  }
  path.onmouseenter = () => hover(node, path);
  path.onmouseleave = () => hover(null);
  node.segment = path;
  return path;
}

function arcPath(start, end, r0, r1) {
  end = Math.min(end, start + 2 * Math.PI - 1e-4); // a full circle can't be one arc
  const large = end - start > Math.PI ? 1 : 0;
  const point = (r, a) => `${(r * Math.sin(a)).toFixed(2)} ${(-r * Math.cos(a)).toFixed(2)}`;
  return `M${point(r1, start)} A${r1} ${r1} 0 ${large} 1 ${point(r1, end)}` +
    ` L${point(r0, end)} A${r0} ${r0} 0 ${large} 0 ${point(r0, start)}Z`;
}

function hover(node, segmentEl = node?.segment) {
  $("chart").classList.toggle("hovering", !!node);
  document.querySelectorAll(".hover").forEach((e) => e.classList.remove("hover"));
  if (node) {
    segmentEl?.classList.add("hover");
    node.row?.classList.add("hover");
  }
  setCenter(node);
}

function setCenter(node) {
  const shown = node || view;
  $("center-name").textContent = shown.name.split(/[\\/]/).filter(Boolean).pop() || shown.name;
  $("center-size").textContent = formatSize(shown.size);
  $("center-hint").textContent = node ? `${((node.size / view.size) * 100 || 0).toFixed(1)}%` :
    pathCrumbs().length > 1 ? "click to go up" : "";
}

// ---- Side list & collector ----

function renderList() {
  $("list").replaceChildren(...(view.children || []).map(listRow));
}

function listRow(node) {
  const row = el("li", { className: node.other ? "other" : node.dir ? "dir" : "" },
    el("span", { className: "name", textContent: node.name, title: node.path || "" }),
    el("span", { className: "size", textContent: formatSize(node.size) }));
  if (node.other) {
    row.append(el("span"), el("span"));
  } else {
    row.append(
      el("button", { className: "icon", textContent: "↗", title: "Show in Explorer",
        onclick: (e) => { e.stopPropagation(); api("reveal", { path: node.path }); } }),
      el("button", { className: `icon ${collected.has(node.path) ? "on" : ""}`,
        textContent: collected.has(node.path) ? "✓" : "+", title: "Collect for deletion",
        onclick: (e) => { e.stopPropagation(); toggleCollected(node); } }));
  }
  const share = view.size ? (node.size / view.size) * 100 : 0;
  row.append(el("div", { className: "swatch", style: `width:${share}%;background:${node.color || "#444"}` }));
  if (node.dir) row.onclick = () => openView(node.path);
  row.onmouseenter = () => hover(node);
  row.onmouseleave = () => hover(null);
  node.row = row;
  return row;
}

function toggleCollected(node) {
  if (collected.has(node.path)) collected.delete(node.path);
  else collected.set(node.path, node.size);
  renderList();
  renderCollector();
}

function renderCollector() {
  $("collector").hidden = collected.size === 0;
  const total = [...collected.values()].reduce((a, b) => a + b, 0);
  $("collected-size").textContent = `${collected.size} items · ${formatSize(total)}`;
  $("collected").replaceChildren(...[...collected].map(([path, size]) => el("li", {},
    el("span", { textContent: path, title: path }),
    el("span", { textContent: formatSize(size) }),
    el("button", { className: "icon", textContent: "×", title: "Remove",
      onclick: () => { collected.delete(path); renderList(); renderCollector(); } }))));
}

async function trashCollected() {
  const total = [...collected.values()].reduce((a, b) => a + b, 0);
  if (!confirm(`Move ${collected.size} items (${formatSize(total)}) to the Recycle Bin?`)) return;
  const { removed, failed } = await api("trash", { paths: [...collected.keys()] });
  removed.forEach((path) => collected.delete(path));
  $("trash-error").textContent = failed.map((f) => `${f.path}: ${f.error}`).join("\n");
  openView(view.path);
}

// ---- Wiring ----

$("custom").onsubmit = (e) => {
  e.preventDefault();
  startScan($("custom-path").value.trim());
};
$("cancel").onclick = async () => {
  await api("cancel", {});
  showStart();
};
$("new-scan").onclick = showStart;
$("trash").onclick = trashCollected;
document.addEventListener("keydown", (e) => {
  if (!$("explorer").hidden && e.target.tagName !== "INPUT" && (e.key === "Backspace" || e.key === "Escape")) goUp();
});

poll();
