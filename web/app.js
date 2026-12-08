// Draftworks UI. Plain ES modules, no build step, no network calls beyond the local server.
const $ = (s, r = document) => r.querySelector(s);
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "html") e.innerHTML = v;
    else if (v === true) e.setAttribute(k, "");
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : document.createTextNode(k));
  return e;
};
async function api(path, method = "GET", body) {
  const r = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  const ct = r.headers.get("Content-Type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error(data.error || "The server returned an error.");
  return data;
}
let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("on"), 3600);
}

const S = { state: null, projects: [], cur: null, tab: "design", view: null, job: null, build: null, saveTimer: null, viewer: null,
  units: localStorage.getItem("dw.units") === "ft" ? "ft" : "m", specMode: "edit" };
const TABS = [["design", "Design"], ["model", "3D model"], ["renders", "Renders"], ["drawings", "Drawings"], ["quantities", "Quantities"],
  ["checks", "Checks"], ["spec", "Spec"], ["activity", "Activity"]];
const KIND = { building: "Building", bridge: "Bridge" };

// ---------------------------------------------------------------- units: the spec is always in metres
const FT = 0.3048;
function fmtFtIn(m) {
  const neg = m < 0, total = Math.round(Math.abs(m) / 0.0254);
  const s = `${Math.floor(total / 12)}' ${total % 12}"`;
  return neg ? "-" + s : s;
}
function parseFtIn(t) {
  t = String(t).trim();
  let m = t.match(/^(\d+(?:\.\d+)?)\s*(?:"|in|inch|inches)$/i);
  if (m) return +m[1] * 0.0254;
  m = t.match(/^(\d+(?:\.\d+)?)\s*(?:'|ft|feet)?\s*(?:(\d+(?:\.\d+)?)\s*(?:"|in|inch|inches)?)?$/i);
  if (!m) return NaN;
  const inch = m[2] ? +m[2] : 0;
  if (inch >= 12) return NaN;
  return Math.round((+m[1] * FT + inch * 0.0254) * 10000) / 10000;
}
const showLen = v => v == null || v === "" ? "" : (S.units === "ft" ? fmtFtIn(+v) : String(v));
function readLen(str) {
  if (String(str).trim() === "") return null;
  const v = S.units === "ft" ? parseFtIn(str) : Number(str);
  return Number.isFinite(v) ? Math.round(v * 1000) / 1000 : NaN;
}
function unitSwitch(onchange) {
  return h("div", { class: "seg", role: "group", "aria-label": "Units" },
    [["m", "Metres"], ["ft", "Feet and inches"]].map(([u, l]) => h("button", { type: "button", "aria-pressed": S.units === u ? "true" : "false", onclick: () => {
      S.units = u; localStorage.setItem("dw.units", u); onchange();
    } }, l)));
}

// ---------------------------------------------------------------- rail
async function loadProjects() {
  S.projects = await api("/api/projects");
  const nav = $("#projects");
  nav.replaceChildren(...S.projects.map(p => h("button", { class: "proj", "aria-current": S.cur && S.cur.meta.id === p.id ? "true" : "false", onclick: () => openProject(p.id) },
    p.thumb ? h("img", { src: p.thumb, alt: "" }) : h("div", { class: "ph" }, "not built"),
    h("div", {}, h("b", {}, p.name), h("span", {}, KIND[p.kind] || "")))));
  if (!S.projects.length) nav.append(h("p", { class: "small", style: "padding:6px;color:#C9E2D9" }, "No designs yet. Press New design to start."));
}
function renderEngine() {
  const b = S.state.blender, e = $("#engine");
  e.className = "engine" + (b.ok ? "" : " bad");
  e.replaceChildren(h("b", {}, b.ok ? "Blender ready" : "Blender not found"), h("div", {}, b.label),
    ...(b.notes || []).map(n => h("div", {}, n)), h("div", { class: "ver" }, `Draftworks ${S.state.version}. Concept models, not for construction.`));
}

// ---------------------------------------------------------------- new design
let pickedTpl = null;
function openNew() {
  pickedTpl = null;
  $("#createBtn").disabled = true;
  $("#newName").value = "";
  $("#tplList").replaceChildren(...S.state.templates.map(t => h("button", {
    type: "button", "aria-pressed": "false", onclick: ev => {
      pickedTpl = t.id;
      for (const b of $("#tplList").children) b.setAttribute("aria-pressed", "false");
      ev.currentTarget.setAttribute("aria-pressed", "true");
      $("#createBtn").disabled = false;
    }
  }, h("em", {}, KIND[t.kind]), h("b", {}, t.title), h("span", {}, t.note))));
  $("#newDlg").showModal();
}
$("#newBtn").addEventListener("click", openNew);
$("#newDlg").addEventListener("close", async () => {
  if ($("#newDlg").returnValue !== "ok" || !pickedTpl) return;
  try {
    const d = await api("/api/projects", "POST", { template: pickedTpl, name: $("#newName").value });
    S.tab = "design";
    setProject(d);
    await loadProjects();
  } catch (e) { toast(e.message); }
});

// ---------------------------------------------------------------- project
async function openProject(id) {
  try { setProject(await api("/api/projects/" + id)); } catch (e) { toast(e.message); }
  loadProjects();
}
function setProject(d) {
  disposeViewer();
  S.cur = d;
  S.view = d.views[0] || null;
  S.build = null;
  localStorage.setItem("dw.last", d.meta.id);
  render();
}
function refresh(d) { S.cur = d; if (!d.views.includes(S.view)) S.view = d.views[0] || null; }
function latestBuild() {
  const bs = S.cur.builds.filter(b => !b.error);
  return (S.build && bs.find(b => b.build === S.build)) || bs[0] || null;
}
function fileUrl(b, f) { return `/files/${S.cur.meta.id}/builds/${b.build}/${f}`; }
function issueChip() {
  const er = S.cur.issues.filter(i => i.level === "error").length, wn = S.cur.issues.length - er;
  if (er) return h("span", { class: "chip err" }, `${er} error${er > 1 ? "s" : ""} to fix`);
  if (wn) return h("span", { class: "chip warn" }, `${wn} guideline warning${wn > 1 ? "s" : ""}`);
  return h("span", { class: "chip ok" }, "Passes all rules");
}
function buildChip() {
  const b = latestBuild();
  if (!b) return h("span", { class: "small muted" }, "Not built yet");
  return b.ok ? h("span", { class: "chip ok" }, "Last build: checks passed") : h("span", { class: "chip err" }, "Last build: checks failed");
}
const hasErr = () => S.cur.issues.some(i => i.level === "error");

function render() {
  const m = $("#main");
  if (!S.cur) {
    m.replaceChildren(h("div", { class: "pane" }, h("div", { class: "empty" },
      h("h2", {}, "Design a building or a bridge"),
      h("p", { class: "muted" }, "Start from a house, a house on a 30 by 40 ft plot, a walk-up block, a flyover, a truss bridge or a cable-stayed bridge. Change the sizes, check them against the rules, then build the model in Blender for a 3D view, renders, drawings and rough quantities."),
      h("p", { class: "small muted" }, "These are concept models to explain an idea. They are not construction drawings."),
      h("button", { class: "btn primary", onclick: openNew }, "New design"))));
    return;
  }
  const busy = S.job && ["queued", "running"].includes(S.job.status) && S.job.project === S.cur.meta.id;
  m.replaceChildren(
    h("div", { class: "head" },
      h("div", { class: "title" },
        h("input", { class: "name", value: S.cur.meta.name, "aria-label": "Design name", onchange: async ev => { refresh(await api("/api/projects/" + S.cur.meta.id, "PUT", { name: ev.target.value })); loadProjects(); toast("Renamed"); } }),
        h("div", { class: "row small muted", id: "chipRow" }, KIND[S.cur.meta.kind], issueChip(), buildChip())),
      h("div", { class: "buildbar" },
        h("label", { class: "small muted" }, "Quality ", h("select", { id: "quality" },
          h("option", { value: "draft" }, "Draft, fast"), h("option", { value: "standard" }, "Standard"), h("option", { value: "final" }, "Final, 1080p"))),
        h("label", { class: "small row", style: "gap:5px" }, h("input", { type: "checkbox", id: "tt" }), "Turntable video"),
        busy ? h("button", { class: "btn", onclick: cancelJob }, "Cancel build")
             : h("button", { class: "btn primary", disabled: hasErr() || !S.state.blender.ok, id: "buildBtn", title: hasErr() ? "Fix the errors first" : (!S.state.blender.ok ? "Blender was not found" : ""), onclick: build }, "Build in Blender"))),
    h("div", { class: "progress" + (busy ? " on" : ""), id: "prog" }, h("i", { style: `width:${busy ? S.job.pct : 0}%` })),
    h("div", { class: "jobmsg", id: "jobmsg" }, S.job && S.job.project === S.cur.meta.id ? S.job.msg : ""),
    h("div", { class: "tabs", role: "tablist" }, TABS.map(([id, label]) => h("button", { role: "tab", "aria-selected": S.tab === id ? "true" : "false", onclick: () => { S.tab = id; disposeViewer(); render(); } }, label))),
    h("div", { class: "pane", id: "pane" }));
  ({ design: paneDesign, model: paneModel, renders: paneRenders, drawings: paneDrawings, quantities: paneQuantities, checks: paneChecks, spec: paneSpec, activity: paneActivity })[S.tab]($("#pane"));
}
function updateHeader() {
  $("#chipRow").replaceChildren(KIND[S.cur.meta.kind], issueChip(), buildChip());
  const bb = $("#buildBtn");
  if (bb) { bb.disabled = hasErr() || !S.state.blender.ok; bb.title = hasErr() ? "Fix the errors first" : ""; }
}

// ---------------------------------------------------------------- design tab
// [key, label, type, step]. Type "len" is a length in metres, shown in feet and inches when that is picked.
const F = {
  building: [
    ["Building", [["width", "Width", "len", 0.1], ["depth", "Depth", "len", 0.1], ["floors", "Floors", "int", 1], ["floor_height", "Floor to floor", "len", 0.05], ["plinth", "Plinth", "len", 0.05]]],
    ["Roof", [["roof", "Roof", { flat: "Flat with parapet", gable: "Gable, pitched" }], ["parapet", "Parapet", "len", 0.05]]],
    ["Openings and finish", [["window_width", "Window width", "len", 0.1], ["wall_color", "Wall colour", "color"], ["accent_color", "Accent colour", "color"], ["sunshades", "Sunshades over windows", "check"]]],
    ["Plot (optional)", [["plot_width", "Plot width", "len", 0.01, true], ["plot_depth", "Plot depth", "len", 0.01, true],
      ["setback_front", "Front setback", "len", 0.05], ["setback_rear", "Rear setback", "len", 0.05], ["setback_left", "Left setback", "len", 0.05], ["setback_right", "Right setback", "len", 0.05],
      ["road", "Road is at the", { front: "Front", rear: "Rear", left: "Left", right: "Right" }], ["coverage_limit", "Coverage limit, %", "num", 1, true], ["fsi_limit", "FSI limit", "num", 0.05, true]],
      "No setback, coverage or FSI numbers are built in, because they differ by city and plot size. Type the ones from your local bye-law, or leave the limits empty."]],
  bridge: [
    ["Structure", [["type", "Type", { girder: "Girder", truss: "Steel truss", cable_stayed: "Cable-stayed" }], ["spans", "Spans (comma separated)", "spans"], ["pier", "Piers", { hammerhead: "Single column", twin: "Twin columns", wall: "Wall" }]]],
    ["Deck", [["lanes", "Lanes", "int", 1], ["footpath", "Footpath each side", "len", 0.25]]],
    ["Crossing", [["crossing", "Goes over a", { road: "Road", river: "River", rail: "Railway" }], ["clearance", "Clearance", "len", 0.5]]]],
};
function paneDesign(p) {
  const spec = S.cur.spec, params = { ...(S.state.defaults[spec.kind] || {}), ...(spec.params || {}) };
  const form = h("form", { class: "form", onsubmit: e => e.preventDefault() });
  form.append(h("div", { class: "row" }, h("span", { class: "small muted" }, "Units"), unitSwitch(() => render())));
  if (spec.custom) form.append(h("div", { class: "note" }, "This design was edited or pasted in the Spec tab. Changing a field here rebuilds the design from these fields and drops those edits."));
  const unit = S.units === "ft" ? "" : ", m";
  for (const [legend, fields, hint] of F[spec.kind]) {
    const fs = h("fieldset", {}, h("legend", {}, legend));
    if (hint) fs.append(h("p", { class: "hint" }, hint));
    for (const [key, label, type, step, optional] of fields) {
      let input;
      const on = () => queueSave(form);
      if (type === "check") { fs.append(h("label", { class: "check" }, input = h("input", { type: "checkbox", name: key, checked: !!params[key], onchange: on }), label)); continue; }
      let lab = label;
      if (typeof type === "object") input = h("select", { name: key, onchange: on }, Object.entries(type).map(([v, l]) => h("option", { value: v, selected: params[key] === v }, l)));
      else if (type === "spans") {
        const shown = (params[key] || []).map(showLen).join(", ");
        input = h("input", { name: key, "data-kind": "spans", value: shown, "data-shown": shown, "data-orig": JSON.stringify(params[key] || []), onchange: on });
        lab = label + (S.units === "ft" ? "" : ", m");
      }
      else if (type === "color") input = h("input", { type: "color", name: key, value: params[key], onchange: on });
      else if (type === "len") {
        lab = label + unit;
        input = S.units === "ft"
          ? h("input", { name: key, "data-kind": "len", value: showLen(params[key]), "data-shown": showLen(params[key]), "data-orig": params[key] ?? "", placeholder: optional ? "none" : "", inputmode: "text", onchange: on })
          : h("input", { type: "number", name: key, "data-kind": "len", value: params[key] ?? "", step, min: 0, placeholder: optional ? "none" : "", onchange: on });
      } else input = h("input", { type: "number", name: key, "data-kind": type, value: params[key] ?? "", step, min: type === "int" ? 1 : 0, placeholder: optional ? "none" : "", onchange: on });
      fs.append(h("label", { class: "field" + (type === "spans" ? " full" : "") }, lab, input));
    }
    form.append(fs);
  }
  form.append(h("p", { class: "small muted", id: "saved" }, S.units === "ft" ? "Type feet and inches like 32' 6\". The design is still stored in metres. Changes save as you make them." : "Changes save as you make them."));
  p.append(h("div", { class: "design" }, form, h("div", {}, viewButtons(() => drawSheet()), sheet())));
  drawSheet();
}
function queueSave(form) {
  clearTimeout(S.saveTimer);
  S.saveTimer = setTimeout(async () => {
    const params = {};
    let bad = false;
    for (const el of form.elements) {
      if (!el.name) continue;
      el.classList.remove("badval");
      const kind = el.dataset.kind;
      if (el.type === "checkbox") params[el.name] = el.checked;
      else if (kind === "len" && el.dataset.shown !== undefined && el.value === el.dataset.shown) {
        // untouched in feet mode: keep the exact metres, so rounding to the inch never creeps into the spec
        params[el.name] = el.dataset.orig === "" ? null : Number(el.dataset.orig);
      } else if (kind === "spans" && el.value === el.dataset.shown) {
        params.spans = JSON.parse(el.dataset.orig);
      } else if (kind === "len") {
        const v = readLen(el.value);
        if (Number.isNaN(v)) { el.classList.add("badval"); bad = true; } else params[el.name] = v;
      } else if (kind === "spans") {
        const vals = el.value.split(",").map(x => readLen(x)).filter(x => x !== null);
        if (vals.some(Number.isNaN) || !vals.length) { el.classList.add("badval"); bad = true; } else params.spans = vals;
      } else if (kind === "int" || kind === "num") params[el.name] = el.value === "" ? null : Number(el.value);
      else params[el.name] = el.value;
    }
    if (bad) { $("#saved").textContent = S.units === "ft" ? "Not saved. A marked field is not a length. Write it like 32' 6\"." : "Not saved. A marked field is not a number."; return; }
    try {
      refresh(await api("/api/projects/" + S.cur.meta.id, "PUT", { params }));
      updateHeader();
      $("#saved").textContent = hasErr() ? "Saved, but the design has errors. See the Checks tab." : "Saved.";
      const vb = $(".views");
      if (vb) vb.replaceWith(viewButtons(() => drawSheet()));
      drawSheet();
    } catch (e) { toast(e.message); }
  }, 350);
}
const viewLabel = v => v === "elevation" ? "Side elevation" : v === "site" ? "Site plan" : `${v} plan`;
function viewButtons(onpick) {
  return h("div", { class: "views" }, S.cur.views.length > 1 ? S.cur.views.map(v => h("button", { class: "btn", "aria-pressed": v === S.view ? "true" : "false", onclick: ev => {
    S.view = v;
    for (const b of ev.currentTarget.parentElement.querySelectorAll(".btn[aria-pressed]")) b.setAttribute("aria-pressed", b === ev.currentTarget ? "true" : "false");
    onpick();
  } }, viewLabel(v))) : null);
}
function sheet() { return h("div", { class: "sheet" }, h("div", { class: "inner", id: "sheetInner" })); }
const drawingUrl = () => `/api/projects/${S.cur.meta.id}/drawing?view=${encodeURIComponent(S.view || "")}&units=${S.units}`;
async function drawSheet() {
  const inner = $("#sheetInner");
  if (!inner) return;
  try { inner.innerHTML = await api(drawingUrl()); } catch (e) { inner.textContent = e.message; }
}

// ---------------------------------------------------------------- 3D model tab
function needBuild(p, what) {
  p.append(h("div", { class: "empty" }, h("h2", {}, "Nothing built yet"), h("p", { class: "muted" }, `Build the design in Blender to get ${what}.`),
    h("button", { class: "btn primary", disabled: !S.state.blender.ok || hasErr(), onclick: build }, "Build in Blender")));
}
async function paneModel(p) {
  const b = S.cur.builds.find(x => x.files && x.files.glb);
  if (!b) return needBuild(p, "a 3D model you can orbit");
  const box = h("div", { id: "viewer" }, h("div", { class: "hint" }, "Drag to orbit, right-drag to pan, scroll to zoom."));
  p.append(h("div", { class: "row", style: "margin-bottom:10px" },
    h("button", { class: "btn", onclick: () => S.viewer && S.viewer.reset() }, "Reset view"),
    h("a", { class: "btn", href: fileUrl(b, b.files.glb), download: S.cur.meta.name + ".glb" }, "Download GLB"),
    h("span", { class: "small muted" }, b.stats ? `Structure ${b.stats.size.join(" x ")} m, ${b.stats.faces.toLocaleString()} faces. Built ${b.build.replace("-", " ")}.` : "")), box);
  try {
    const { openViewer } = await import("./viewer.js");
    if (S.tab === "model") S.viewer = await openViewer(box, fileUrl(b, b.files.glb));
  } catch (e) { box.append(h("p", { style: "padding:20px" }, "The 3D view could not start: " + e.message)); }
}
function disposeViewer() { if (S.viewer) { S.viewer.dispose(); S.viewer = null; } }

// ---------------------------------------------------------------- renders tab
function paneRenders(p) {
  const bs = S.cur.builds.filter(b => b.files && ((b.files.stills || []).length || b.files.turntable));
  if (!bs.length) return needBuild(p, "renders");
  const b = bs.find(x => x.build === S.build) || bs[0];
  const r = b.render || {};
  p.append(h("div", { class: "row", style: "margin-bottom:14px" },
    h("label", { class: "small muted" }, "Build ", h("select", { onchange: ev => { S.build = ev.target.value; render(); } }, bs.map(x => h("option", { value: x.build, selected: x.build === b.build }, `${x.build.replace("-", " ")} (${x.quality})`)))),
    h("span", { class: "small muted" }, r.size ? `${r.size[0]} x ${r.size[1]}, ${r.samples} samples, ${r.device === "CPU" ? "CPU" : "GPU (" + r.device + ")"}, ${b.seconds} s` : ""),
    b.files.glb && h("a", { class: "btn quiet", href: fileUrl(b, b.files.glb), download: "" }, "GLB model"),
    b.files.blend && h("a", { class: "btn quiet", href: fileUrl(b, b.files.blend), download: "" }, "Blender file")));
  if (r.note) p.append(h("p", { class: "note", style: "margin:0 0 14px" }, r.note));
  const g = h("div", { class: "gallery" });
  if (b.files.turntable) g.append(h("figure", {}, h("video", { src: fileUrl(b, b.files.turntable), controls: true, loop: true, muted: true }), h("figcaption", {}, "Turntable", h("a", { href: fileUrl(b, b.files.turntable), download: "" }, "Download"))));
  for (const f of b.files.stills || []) {
    const name = f.replace("render_", "").replace(".png", "");
    g.append(h("figure", {}, h("a", { href: fileUrl(b, f), target: "_blank" }, h("img", { src: fileUrl(b, f), alt: name + " view", loading: "lazy" })),
      h("figcaption", {}, name[0].toUpperCase() + name.slice(1) + " view", h("a", { href: fileUrl(b, f), download: `${S.cur.meta.name} ${name}.png` }, "Download"))));
  }
  p.append(g);
  if (b.turntable_error) p.append(h("p", { class: "note" }, b.turntable_error));
}

// ---------------------------------------------------------------- drawings tab
function paneDrawings(p) {
  const dxfUrl = () => `/api/projects/${S.cur.meta.id}/drawing.dxf?view=${encodeURIComponent(S.view || "")}`;
  const svgName = () => `${S.cur.meta.name} ${S.view || "drawing"}.svg`;
  const dl = h("a", { class: "btn", href: drawingUrl(), download: svgName() }, "Download SVG");
  const dx = h("a", { class: "btn", href: dxfUrl(), download: "" }, "Download DXF");
  if (hasErr()) { dx.removeAttribute("href"); dx.title = "Fix the errors first"; dx.style.opacity = .5; }
  const vb = viewButtons(() => { drawSheet(); dl.href = drawingUrl(); dl.download = svgName(); if (!hasErr()) dx.href = dxfUrl(); });
  p.append(h("div", { class: "row", style: "margin-bottom:10px" }, unitSwitch(() => render()), dl, dx,
    h("span", { class: "small muted" }, "Drawn from the spec, so it is always current. DXF is the R12 format that CAD programs read, in metres.")), vb, sheet());
  drawSheet();
}

// ---------------------------------------------------------------- quantities tab
const ftOf = { m2: [10.7639, "sq ft"], m: [3.28084, "ft"], m3: [35.3147, "cu ft"] };
const n2 = (x, d = 2) => Number(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
async function paneQuantities(p) {
  let q;
  try { q = await api(`/api/projects/${S.cur.meta.id}/quantities`); } catch (e) { p.append(h("p", { class: "note" }, e.message)); return; }
  const ft = S.units === "ft";
  const table = h("table", {}, h("tr", {}, h("th", {}, "Item"), h("th", { class: "num" }, "Quantity"), h("th", {}, "Unit"), ft ? h("th", { class: "num" }, "In feet") : null));
  let group = null;
  for (const ln of q.lines) {
    if (ln.group !== group) { group = ln.group; table.append(h("tr", { class: "group" }, h("td", { colspan: ft ? 4 : 3 }, group))); }
    const conv = ftOf[ln.unit];
    table.append(h("tr", {}, h("td", {}, ln.label), h("td", { class: "num" }, ln.unit === "nos" || ln.unit === "%" ? n2(ln.qty, ln.unit === "%" ? 1 : 0) : n2(ln.qty, ln.unit === "ratio" ? 2 : 2)), h("td", {}, ln.unit),
      ft ? h("td", { class: "num" }, conv ? `${n2(ln.qty * conv[0], 1)} ${conv[1]}` : "") : null));
  }
  const left = h("div", { class: "stack" },
    h("div", { class: "row" }, unitSwitch(() => render()), h("a", { class: "btn", href: `/api/projects/${S.cur.meta.id}/quantities.csv`, download: "" }, "Download CSV")),
    h("p", { class: "note", style: "margin:0" }, q.note + " No wastage, reinforcement, lintels or foundations below the plinth. Use it to compare options and talk to a client, then get a proper estimate."),
    table);
  if (q.rooms && q.rooms.length) left.append(h("div", {}, h("h3", {}, "Carpet area by room (clear, inside the walls)"),
    h("table", {}, h("tr", {}, h("th", {}, "Floor"), h("th", {}, "Room"), h("th", { class: "num" }, "sq m"), h("th", { class: "num" }, "sq ft")),
      q.rooms.map(r => h("tr", {}, h("td", {}, r.storey), h("td", {}, r.name), h("td", { class: "num" }, n2(r.carpet_m2)), h("td", { class: "num" }, n2(r.carpet_sqft, 0)))))));
  if (q.schedule && q.schedule.length) left.append(h("div", {}, h("h3", {}, "Door and window schedule"),
    h("table", {}, h("tr", {}, h("th", {}, "Type"), h("th", { class: "num" }, "Width"), h("th", { class: "num" }, "Height"), h("th", { class: "num" }, "Sill"), h("th", { class: "num" }, "Count")),
      q.schedule.map(r => h("tr", {}, h("td", {}, r.type), ...[r.width, r.height, r.sill].map(v => h("td", { class: "num" }, ft ? fmtFtIn(v) : n2(v) + " m")), h("td", { class: "num" }, r.count))))));
  // rates: typed by the user, blank by default
  const keys = S.state.rate_keys[S.cur.spec.kind] || [];
  const rates = S.cur.meta.rates || {};
  const costBox = h("div", {});
  const showCost = c => {
    costBox.replaceChildren(c.total == null
      ? h("p", { class: "small muted" }, "Type a rate to see a rough cost. No prices are built in.")
      : h("div", {}, h("p", { style: "margin:6px 0 2px" }, h("b", {}, "Rough cost: " + n2(c.total, 0))),
        h("p", { class: "small muted", style: "margin:0" }, "In the currency of your rates. Only the lines you gave a rate are in it" + (c.missing.length ? `; no rate yet for: ${c.missing.join(", ")}.` : "."))));
  };
  let t;
  const form = h("div", { class: "rates" }, keys.map(([k, label]) => h("label", {}, label, h("input", { type: "number", min: 0, step: "any", value: rates[k] ?? "", "data-k": k, oninput: () => {
    clearTimeout(t);
    t = setTimeout(async () => {
      const r = {};
      for (const el of form.querySelectorAll("input")) if (el.value !== "") r[el.dataset.k] = Number(el.value);
      try { const nq = await api(`/api/projects/${S.cur.meta.id}/rates`, "PUT", { rates: r }); S.cur.meta.rates = r; showCost(nq.cost); } catch (e) { toast(e.message); }
    }, 400);
  } }))));
  showCost(q.cost);
  p.append(h("div", { class: "cols" }, left, h("div", { class: "panel stack" }, h("div", {}, h("h3", {}, "Your unit rates"),
    h("p", { class: "small muted", style: "margin:0 0 10px" }, "Optional. Rates stay with this design on your computer."), form), costBox)));
}

// ---------------------------------------------------------------- checks tab
function issueTable(is) {
  return is.length ? h("table", {}, h("tr", {}, h("th", {}, "Level"), h("th", {}, "Where"), h("th", {}, "What to look at")),
    is.map(i => h("tr", {}, h("td", { class: i.level === "error" ? "bad" : "wrn" }, i.level === "error" ? "Error" : "Guideline"), h("td", {}, i.where || ""), h("td", {}, i.msg))))
    : h("p", { class: "ok" }, "No errors and no guideline warnings.");
}
function paneChecks(p) {
  const st = h("div", { class: "stack" });
  st.append(h("div", {}, h("h3", {}, "Rules, checked before a build"), issueTable(S.cur.issues)));
  const b = S.cur.builds.find(x => x.checks);
  st.append(h("div", {}, h("h3", {}, "Acceptance, measured on the built model"),
    b ? h("table", {}, h("tr", {}, h("th", {}, "Check"), h("th", {}, "Spec asks for"), h("th", {}, "Model has"), h("th", {}, "Result")),
      b.checks.map(c => h("tr", {}, h("td", {}, c.name), h("td", {}, fmt(c.want, c.unit)), h("td", {}, fmt(c.got, c.unit)), h("td", { class: c.ok ? "ok" : "bad" }, c.ok ? "Pass" : "Fail"))))
      : h("p", { class: "muted" }, "Build the design to measure the model against the spec."),
    b ? h("p", { class: "small muted" }, `From the build of ${b.build.replace("-", " ")}. Volumes must agree within ${Math.round(((b.stats || {}).volume_tolerance || 0.01) * 100)} percent.`) : null));
  st.append(h("p", { class: "note", style: "max-width:980px" }, "Rule numbers come from the National Building Code of India (2005 text, Part 3), IRC:5-2015 and textbook rules of thumb. docs/RULES.md lists the source of each one. They are guidelines for concept work, not legal compliance: your city's bye-laws decide, and a real building or bridge needs an architect and a structural engineer."));
  p.append(st);
}
const fmt = (v, u) => (Array.isArray(v) ? v.join(" x ") : v) + (u ? " " + u : "");

// ---------------------------------------------------------------- spec tab
function stripFences(t) {
  const m = t.match(/```(?:json)?\s*([\s\S]*?)```/i);
  return (m ? m[1] : t).trim();
}
function issueList(box, issues, parseError) {
  if (parseError) { box.replaceChildren(h("div", { class: "issue error" }, h("b", {}, "✕ Not valid JSON"), parseError)); return; }
  if (!issues.length) { box.replaceChildren(h("p", { class: "ok", style: "margin:0" }, "Passes all rules.")); return; }
  const er = issues.filter(i => i.level === "error").length;
  box.replaceChildren(h("p", { class: "small", style: "margin:0 0 4px" }, `${er} error${er === 1 ? "" : "s"}, ${issues.length - er} guideline warning${issues.length - er === 1 ? "" : "s"}. Errors must be fixed before the spec is used.`),
    ...issues.map(i => h("div", { class: "issue " + i.level }, h("b", {}, (i.level === "error" ? "✕ Error" : "! Guideline") + (i.where ? ": " + i.where : "")), i.msg)));
}
function paneSpec(p) {
  const modes = h("div", { class: "seg" }, [["edit", "Edit this spec"], ["paste", "Paste a spec"]].map(([m, l]) =>
    h("button", { type: "button", "aria-pressed": S.specMode === m ? "true" : "false", onclick: () => { S.specMode = m; render(); } }, l)));
  const box = h("div", { class: "issues" });
  const side = h("div", { class: "panel" }, h("h3", {}, "Rule check"), box);
  if (S.specMode === "paste") {
    const ta = h("textarea", { class: "spec paste", spellcheck: "false", "aria-label": "Paste a spec as JSON", placeholder: "Paste a spec here. It can come from your own editor, from docs/WRITING-A-SPEC.md, or from any assistant you asked to write one. The app's own rule check below decides whether it is accepted." });
    let checked = null, t;
    const useBtn = h("button", { class: "btn primary", disabled: true, onclick: async () => {
      if (!confirm("Replace this design with the pasted spec? The current spec is overwritten. Duplicate the design first if you want to keep it.")) return;
      try { checked.custom = true; refresh(await api("/api/projects/" + S.cur.meta.id, "PUT", { spec: checked })); S.specMode = "edit"; toast("Spec replaced"); render(); loadProjects(); } catch (e) { toast(e.message); }
    } }, "Replace this design");
    const newBtn = h("button", { class: "btn", disabled: true, onclick: async () => {
      try { const d = await api("/api/projects", "POST", { spec: checked, name: checked.name || "Pasted design" }); S.specMode = "edit"; S.tab = "design"; setProject(d); loadProjects(); toast("New design created"); } catch (e) { toast(e.message); }
    } }, "Save as a new design");
    const check = async () => {
      checked = null; useBtn.disabled = newBtn.disabled = true;
      const txt = stripFences(ta.value);
      if (!txt) { box.replaceChildren(h("p", { class: "small muted", style: "margin:0" }, "Paste a spec to check it.")); return; }
      let spec;
      try { spec = JSON.parse(txt); } catch (e) { issueList(box, [], e.message); return; }
      try {
        const r = await api("/api/check", "POST", { spec });
        issueList(box, r.issues);
        if (!r.issues.some(i => i.level === "error")) { checked = spec; useBtn.disabled = newBtn.disabled = false; }
      } catch (e) { issueList(box, [], e.message); }
    };
    ta.addEventListener("input", () => { clearTimeout(t); t = setTimeout(check, 400); });
    check();
    p.append(h("div", { class: "row", style: "margin-bottom:10px" }, modes, useBtn, newBtn,
      h("span", { class: "small muted" }, "Only a spec with no errors can be used. Code fences around the JSON are fine.")),
      h("div", { class: "cols" }, ta, side));
    return;
  }
  const ta = h("textarea", { class: "spec", spellcheck: "false", "aria-label": "Design spec as JSON" });
  ta.value = JSON.stringify(S.cur.spec, null, 1);
  issueList(box, S.cur.issues);
  let t;
  ta.addEventListener("input", () => { clearTimeout(t); t = setTimeout(async () => {
    let spec; try { spec = JSON.parse(ta.value); } catch (e) { issueList(box, [], e.message); return; }
    try { issueList(box, (await api("/api/check", "POST", { spec })).issues); } catch (e) { issueList(box, [], e.message); }
  }, 400); });
  p.append(h("div", { class: "row", style: "margin-bottom:10px" }, modes,
    h("button", { class: "btn primary", onclick: async () => {
      let spec;
      try { spec = JSON.parse(ta.value); } catch (e) { issueList(box, [], e.message); return; }
      spec.custom = true;
      try { refresh(await api("/api/projects/" + S.cur.meta.id, "PUT", { spec })); toast(hasErr() ? "Saved, but the spec has errors" : "Spec saved"); render(); } catch (e) { toast(e.message); }
    } }, "Save spec"),
    h("button", { class: "btn", onclick: async () => { refresh(await api("/api/projects/" + S.cur.meta.id)); render(); toast("Reloaded from disk"); } }, "Reload from disk"),
    h("button", { class: "btn", onclick: async () => { const d = await api(`/api/projects/${S.cur.meta.id}/duplicate`, "POST"); setProject(d); loadProjects(); toast("Duplicated"); } }, "Duplicate design"),
    h("button", { class: "btn", onclick: async () => { if (!confirm("Move this design to the archive folder? Its files stay on disk in projects/_archive.")) return; await api(`/api/projects/${S.cur.meta.id}/archive`, "POST"); S.cur = null; localStorage.removeItem("dw.last"); render(); loadProjects(); toast("Archived"); } }, "Archive design")),
    h("p", { class: "small muted", style: "margin:0 0 10px" }, `The full design in metres. The file is projects/${S.cur.meta.id}/spec.json. You can edit it here or in any text editor, then press Reload from disk.`),
    h("div", { class: "cols" }, ta, side));
}

// ---------------------------------------------------------------- activity tab
async function paneActivity(p) {
  const jobs = await api("/api/jobs");
  if (!jobs.length) { p.append(h("p", { class: "muted" }, "No builds have run since the app started. Finished builds stay listed under Renders.")); return; }
  const st = h("div", { class: "stack" });
  for (const j of jobs) {
    const full = S.job && S.job.id === j.id ? S.job : (["running", "failed", "done"].includes(j.status) ? await api("/api/jobs/" + j.id) : j);
    st.append(h("div", { class: "job" },
      h("div", { class: "row" }, h("b", {}, j.name), h("span", { class: "chip " + ({ done: "ok", failed: "err", cancelled: "warn" }[j.status] || "") }, j.status), h("span", { class: "small muted" }, `${j.quality}, ${j.outputs.join(" + ")}, ${j.seconds} s`)),
      h("div", { class: "small" }, j.msg),
      j.note ? h("p", { class: "note", style: "margin:6px 0 0" }, j.note) : null,
      full.log && full.log.length ? h("pre", { class: "log" }, full.log.join("\n")) : null));
  }
  p.append(st);
}

// ---------------------------------------------------------------- build jobs
async function build() {
  try {
    const outputs = ["stills", "glb", "blend"];
    if ($("#tt") && $("#tt").checked) outputs.push("turntable");
    S.job = await api(`/api/projects/${S.cur.meta.id}/build`, "POST", { quality: $("#quality") ? $("#quality").value : "draft", outputs });
    render();
    poll();
  } catch (e) { toast(e.message); }
}
async function cancelJob() { if (S.job) { S.job = await api(`/api/jobs/${S.job.id}/cancel`, "POST"); render(); } }
async function poll() {
  if (!S.job) return;
  try { S.job = await api("/api/jobs/" + S.job.id); } catch (e) { return; }
  const live = ["queued", "running"].includes(S.job.status);
  if (live) {
    const bar = $("#prog i"), msg = $("#jobmsg");
    if (bar && S.cur && S.job.project === S.cur.meta.id) { bar.style.width = S.job.pct + "%"; msg.textContent = `${S.job.msg} (${S.job.pct}%)`; }
    if (S.tab === "activity") { const lg = $("pre.log"); if (lg && S.job.log) lg.textContent = S.job.log.join("\n"); }
    setTimeout(poll, 1000);
  } else {
    toast(S.job.msg);
    if (S.cur && S.job.project === S.cur.meta.id) {
      refresh(await api("/api/projects/" + S.cur.meta.id));
      if (S.job.status === "done" && ["design", "spec"].includes(S.tab)) S.tab = "renders";
      disposeViewer();
      render();
    }
    loadProjects();
  }
}

// ---------------------------------------------------------------- start
(async function start() {
  try {
    S.state = await api("/api/state");
    renderEngine();
    await loadProjects();
    const last = localStorage.getItem("dw.last");
    const pick = S.projects.find(p => p.id === last) || S.projects[0];
    if (pick) await openProject(pick.id); else render();
    const jobs = await api("/api/jobs");
    const live = jobs.find(j => ["queued", "running"].includes(j.status));
    if (live) { S.job = live; render(); poll(); }
  } catch (e) {
    $("#main").replaceChildren(h("div", { class: "pane" }, h("div", { class: "empty" }, h("h2", {}, "The app server is not answering"), h("p", { class: "muted" }, "Start the app again (start_app.bat on Windows, start_app.sh on macOS and Linux), then reload this page. " + e.message))));
  }
})();
