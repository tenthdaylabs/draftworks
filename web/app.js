// SheetZero UI. Plain ES modules, no build step, no network calls beyond the local server. (AI options go through the
// local server too: the browser never talks to the model service.)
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
  units: localStorage.getItem("dw.units") === "ft" ? "ft" : "m", specMode: "edit", modelMode: "live", ed: null };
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
const NO_BLENDER = "Blender is not set up on this computer, so renders and the built model are off. Everything else works, including the live 3D model.";
function renderEngine() {
  const b = S.state.blender, e = $("#engine");
  e.className = "engine";
  // Blender is only needed for renders and the built model, so a missing Blender is a note, not a failure.
  const body = b.ok ? [h("b", {}, "Blender ready"), h("div", {}, b.label)]
    : [h("b", {}, "Blender is not set up"),
       h("div", {}, "You can design, edit the live 3D model, draw, count and check without it. Blender is only needed for renders and the built model."),
       h("div", {}, String(b.label || "").replace(/^Blender was not found\.\s*/, ""))];
  e.replaceChildren(...body,
    ...(b.notes || []).map(n => h("div", {}, n)), h("div", { class: "ver" }, `SheetZero ${S.state.version}, earlier called Draftworks. Concept models, not for construction.`));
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
             : h("button", { class: "btn primary", disabled: hasErr() || !S.state.blender.ok, id: "buildBtn", title: hasErr() ? "Fix the errors first" : (!S.state.blender.ok ? NO_BLENDER : ""), onclick: build }, "Build in Blender"))),
    h("div", { class: "progress" + (busy ? " on" : ""), id: "prog" }, h("i", { style: `width:${busy ? S.job.pct : 0}%` })),
    h("div", { class: "jobmsg", id: "jobmsg" }, S.job && S.job.project === S.cur.meta.id ? S.job.msg : ""),
    h("div", { class: "tabs", role: "tablist" }, TABS.map(([id, label]) => h("button", { role: "tab", "aria-selected": S.tab === id ? "true" : "false", onclick: () => { S.tab = id; disposeViewer(); render(); } }, label))),
    h("div", { class: "pane", id: "pane" }));
  ({ design: paneDesign, model: paneModel, renders: paneRenders, drawings: paneDrawings, quantities: paneQuantities, checks: paneChecks, spec: paneSpec, activity: paneActivity })[S.tab]($("#pane"));
}
function updateHeader() {
  $("#chipRow").replaceChildren(KIND[S.cur.meta.kind], issueChip(), buildChip());
  const bb = $("#buildBtn");
  if (bb) { bb.disabled = hasErr() || !S.state.blender.ok; bb.title = hasErr() ? "Fix the errors first" : (!S.state.blender.ok ? NO_BLENDER : ""); }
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
  if (spec.custom) form.append(h("div", { class: "note" }, "This design was edited in the 3D model tab or the Spec tab, or pasted. Changing a field here rebuilds the design from these fields and drops those edits. Colours and the elevation set in the 3D model tab are kept. Undo on the 3D model tab steps back over that rebuild."));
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
const ELEV = { front: "Front elevation", rear: "Rear elevation", left: "Left elevation", right: "Right elevation" };
const elevSide = v => typeof v === "string" && v.startsWith("elevation:") ? v.slice(10) : null;
const viewLabel = v => v === "elevation" ? "Side elevation" : v === "site" ? "Site plan" : elevSide(v) ? ELEV[elevSide(v)] : `${v} plan`;
function viewButtons(onpick) {
  return h("div", { class: "views" }, S.cur.views.length > 1 ? S.cur.views.map(v => h("button", { class: "btn", "aria-pressed": v === S.view ? "true" : "false", onclick: ev => {
    S.view = v;
    for (const b of ev.currentTarget.parentElement.querySelectorAll(".btn[aria-pressed]")) b.setAttribute("aria-pressed", b === ev.currentTarget ? "true" : "false");
    onpick();
  } }, viewLabel(v))) : null);
}
function sheet() { return h("div", { class: "sheet" }, h("div", { class: "inner", id: "sheetInner" })); }
const drawingUrl = () => `/api/projects/${S.cur.meta.id}/drawing?view=${encodeURIComponent(S.view || "")}&units=${S.units}` +
  (elevSide(S.view) && S.drawStyle === "colour" ? "&style=colour" : "");
async function drawSheet() {
  const inner = $("#sheetInner");
  if (!inner) return;
  try { inner.innerHTML = await api(drawingUrl()); } catch (e) { inner.textContent = e.message; }
}

// ---------------------------------------------------------------- 3D model tab
function needBuild(p, what) {
  p.append(h("div", { class: "empty" }, h("h2", {}, "Nothing built yet"), h("p", { class: "muted" }, `Build the design in Blender to get ${what}.`),
    S.state.blender.ok ? null : h("p", { class: "muted" }, NO_BLENDER),
    h("button", { class: "btn primary", disabled: !S.state.blender.ok || hasErr(), title: S.state.blender.ok ? "" : NO_BLENDER, onclick: build }, "Build in Blender")));
}
async function paneModel(p) {
  disposeViewer();
  const isBuilding = S.cur.spec.kind === "building";
  const modes = isBuilding ? h("div", { class: "seg", role: "group", "aria-label": "Which model" },
    [["live", "Live model"], ["built", "Built model"]].map(([m, l]) => h("button", { type: "button", "aria-pressed": S.modelMode === m ? "true" : "false",
      onclick: () => { if (S.modelMode !== m) { S.modelMode = m; disposeViewer(); render(); } } }, l))) : null;
  if (isBuilding && S.modelMode === "live") return paneLive(p, modes);
  const b = S.cur.builds.find(x => x.files && x.files.glb);
  if (!b) {
    if (modes) p.append(h("div", { class: "row", style: "margin-bottom:10px" }, modes,
      h("span", { class: "small muted" }, "The built model is the one Blender makes. The live model needs no build.")));
    return needBuild(p, "a 3D model you can orbit");
  }
  const box = h("div", { id: "viewer" }, h("div", { class: "hint" }, "Drag to orbit, right-drag to pan, scroll to zoom."));
  p.append(h("div", { class: "row", style: "margin-bottom:10px" }, modes,
    h("button", { class: "btn", onclick: () => S.viewer && S.viewer.reset() }, "Reset view"),
    h("a", { class: "btn", href: fileUrl(b, b.files.glb), download: S.cur.meta.name + ".glb" }, "Download GLB"),
    h("span", { class: "small muted" }, b.stats ? `Structure ${b.stats.size.join(" x ")} m, ${b.stats.faces.toLocaleString()} faces. Built ${b.build.replace("-", " ")}.` : "")), box);
  try {
    const { openViewer } = await import("./viewer.js");
    if (S.tab === "model") S.viewer = await openViewer(box, fileUrl(b, b.files.glb));
  } catch (e) { box.append(h("p", { style: "padding:20px" }, "The 3D view could not start: " + e.message)); }
}
function disposeViewer() { if (S.viewer) { S.viewer.dispose(); S.viewer = null; } if (S.ed) S.ed.editor = null; }

// ---------------------------------------------------------------- live model: edit the building in 3D
// Every change goes to the server as one edit operation (docs/EDITS.md). Nothing here edits the spec itself.
async function apiRaw(path, method = "GET", body) {
  const r = await fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  const data = await r.json();
  return { status: r.status, data };
}
const mText = v => { const x = Math.round(v * 1000) / 1000; return Math.abs(x * 100 - Math.round(x * 100)) < 1e-6 ? x.toFixed(2) : x.toFixed(3); };
const showL = v => S.units === "ft" ? fmtFtIn(v) : mText(v) + " m";
const FILL_NAME = { door: "Door", window: "Window", vent: "Ventilator", arch: "Plain opening" };
function lenField(name, v, label, attrs = {}) {
  const shown = S.units === "ft" ? fmtFtIn(v) : mText(v);
  const input = S.units === "ft"
    ? h("input", { name, value: shown, "data-shown": shown, "data-orig": v, inputmode: "text", "aria-label": label, ...attrs })
    : h("input", { type: "number", name, value: shown, step: 0.001, "aria-label": label, ...attrs });
  input.dataset.kind = "len";
  return input;
}
function lenOf(input) {
  if (S.units === "ft" && input.value === input.dataset.shown) return Number(input.dataset.orig);
  const v = readLen(input.value);
  if (v === null || Number.isNaN(v)) { input.classList.add("badval"); return NaN; }
  input.classList.remove("badval");
  return v;
}
function edInfo() {
  const spec = S.cur.spec, ids = openingIds(spec), sel = S.ed.sel;
  const walls = spec.walls || [];
  if (!sel) return { spec, ids };
  if (sel.type === "wall") return { spec, ids, wall: walls.find(w => w.id === sel.element) };
  if (sel.type === "opening") {
    const i = ids.indexOf(sel.element), o = i >= 0 ? spec.openings[i] : null;
    return { spec, ids, opening: o, wall: o && walls.find(w => w.id === o.wall) };
  }
  if (sel.type === "storey") return { spec, ids, storey: (spec.storeys || []).find(s => s.name === sel.element) };
  return { spec, ids };
}
let openingIds = null, wallMove = null;

async function paneLive(p, modes) {
  if (!S.ed || S.ed.project !== S.cur.meta.id) S.ed = { project: S.cur.meta.id, sel: null, last: null, log: null, cut: null, snap: true, editor: null };
  const E = S.ed;
  E.sel = null;
  const unitSeg = h("div", { class: "seg", role: "group", "aria-label": "Units" }, [["m", "m"], ["ft", "ft in"]].map(([u, l]) =>
    h("button", { type: "button", "aria-pressed": S.units === u ? "true" : "false", title: u === "m" ? "Metres" : "Feet and inches", onclick: ev => {
      S.units = u; localStorage.setItem("dw.units", u);
      for (const b of ev.currentTarget.parentElement.children) b.setAttribute("aria-pressed", b === ev.currentTarget ? "true" : "false");
      edPanel(); edMessage(); $("#edSnapTxt").textContent = snapWords();
    } }, l)));
  const storeys = (S.cur.spec.storeys || []).map(s => s.name);
  const cutSeg = h("div", { class: "seg", role: "group", "aria-label": "Storeys shown" }, [...storeys.map(n => [n, n]), [null, "All"]].map(([n, l]) =>
    h("button", { type: "button", "aria-pressed": (E.cut || null) === n ? "true" : "false", title: n ? `Show ${n} and the storeys below it. Hide the rest and the roof.` : "Show every storey and the roof", onclick: ev => {
      E.cut = n;
      for (const b of ev.currentTarget.parentElement.children) b.setAttribute("aria-pressed", b === ev.currentTarget ? "true" : "false");
      if (E.editor) E.editor.setCut(n);
      edPlan();
    } }, l)));
  const snapBox = h("label", { class: "small row snap", style: "gap:5px", title: "Hold Shift while dragging to move in 1 mm steps" },
    h("input", { type: "checkbox", checked: E.snap, id: "edSnap", onchange: ev => { E.snap = ev.target.checked; $("#edSnapTxt").textContent = snapWords(); } }),
    h("span", { id: "edSnapTxt" }, snapWords()));
  const box = h("div", { id: "viewer", class: "live" },
    h("div", { class: "hint" }, "Click or tap a part to pick it. Drag a picked wall, door or window to move it. Drag empty space to orbit."));
  p.append(
    h("div", { class: "edbar" }, modes,
      h("span", { class: "grp" },
        h("button", { class: "btn", id: "edUndo", disabled: true, onclick: () => edUndo("undo"), title: "Ctrl+Z" }, "Undo"),
        h("button", { class: "btn", id: "edRedo", disabled: true, onclick: () => edUndo("redo"), title: "Ctrl+Y or Ctrl+Shift+Z" }, "Redo")),
      h("span", { class: "grp" }, h("span", { class: "small muted" }, "Show"), cutSeg),
      h("span", { class: "grp" }, unitSeg, snapBox),
      h("button", { class: "btn", onclick: () => E.editor && E.editor.reset() }, "Reset view")),
    h("div", { class: "editor" }, h("div", { class: "edview" }, box, h("div", { id: "edmsg", class: "edmsg", hidden: true, role: "status", "aria-live": "polite" }),
      h("section", { id: "aiBox", class: "aibox", hidden: true, "aria-label": "AI options" })),
      h("aside", { class: "edpanel", "aria-label": "Selected part" },
        h("section", { id: "edSel", class: "edsel" }),
        h("section", { id: "edPlan", class: "edplan" }),
        h("section", { id: "edLog", class: "edlog" }))));
  edPanel(); edMessage(); aiShow();
  let model;
  try {
    const mod = await import("./editor.js");
    openingIds = mod.openingIds; wallMove = mod.wallMove;
    [model, E.log] = await Promise.all([api(`/api/projects/${S.cur.meta.id}/solids`), api(`/api/projects/${S.cur.meta.id}/edits`)]);
  } catch (e) {
    box.replaceChildren(h("div", { class: "empty", style: "margin:40px auto" }, h("h2", {}, "No live model"), h("p", { class: "muted" }, e.message)));
    return;
  }
  if (S.tab !== "model" || !box.isConnected) return;
  E.model = model;
  try {
    const { openEditor } = await import("./editor.js");
    E.editor = openEditor(box, {
      units: () => S.units, snap: () => E.snap, keepBuffer: !!window.__keepBuffer,
      onPick: s => { E.sel = s; edPanel(); edPlan(); },
      onDragEnd: (op, undoPreview) => edSend(op, undoPreview),
      dragText: (d, step) => {
        const free = step < 0.002 ? "  free" : "";
        if (d.op === "move_wall") return d.distance === 0 ? "0" + free : `${showL(Math.abs(d.distance))} ${d.distance > 0 ? d.words.plus : d.words.minus}${free}`;
        return `Offset ${showL(d.offset)}  (was ${showL(d.was)})${free}`;
      },
    });
    S.viewer = E.editor;
    E.editor.setModel(model, S.cur.spec);
    if (E.cut) E.editor.setCut(E.cut);
  } catch (e) { box.append(h("p", { style: "padding:20px" }, "The 3D view could not start: " + e.message)); return; }
  edPanel(); edPlan(); edLog();
}
const snapWords = () => S.ed && !S.ed.snap ? "Snap off (1 mm)" : (S.units === "ft" ? "Snap to 1 inch" : "Snap to 50 mm");

function edSelect(s) { S.ed.sel = s; if (S.ed.editor) S.ed.editor.select(s); edPanel(); edPlan(); }

function issueBoxes(issues) {
  return issues.map(i => h("div", { class: "issue " + i.level }, h("b", {}, (i.level === "error" ? "✕ Error" : "! Guideline") + (i.where ? ": " + i.where : "")), i.msg));
}
function edMessage() {
  const box = $("#edmsg");
  if (!box) return;
  const L = S.ed && S.ed.last;
  if (!L) { box.hidden = true; return; }
  box.hidden = false;
  const close = h("button", { class: "x", type: "button", "aria-label": "Close this message", onclick: () => { S.ed.last = null; edMessage(); } }, "✕");
  if (!L.ok) {
    box.className = "edmsg refused";
    box.replaceChildren(close, h("b", {}, "✕ Not changed"), h("p", {}, L.error), h("p", { class: "small" }, "The model is as it was. Nothing was saved."));
    return;
  }
  box.className = "edmsg done";
  const kids = [close, h("b", {}, "✓ " + L.description)];
  if (L.notes && L.notes.length) kids.push(h("ul", { class: "small" }, L.notes.map(n => h("li", {}, n))));
  if (L.changed && L.changed.length > 1) kids.push(h("p", { class: "small changed" }, h("span", { class: "muted" }, `Also changed (${L.changed.length - 1}): `), L.changed.slice(1).join(", ")));
  if (L.new_issues) {
    if (L.new_issues.length) kids.push(h("p", { class: "small", style: "margin:6px 0 2px" }, h("b", {}, `New finding${L.new_issues.length > 1 ? "s" : ""} (${L.new_issues.length})`)), ...issueBoxes(L.new_issues));
    else kids.push(h("p", { class: "small muted", style: "margin:6px 0 0" }, "No new findings."));
  }
  box.replaceChildren(...kids);
}
async function edAfter(r) {
  S.cur.spec = r.spec;
  S.cur.issues = r.issues || [];
  S.ed.log = r.log;
  S.ed.model = r.model;
  if (S.ed.editor && r.model) S.ed.editor.setModel(r.model, r.spec, true);
  updateHeader();
  loadProjects();
}
async function edSend(op, undoPreview) {
  let r;
  try { r = await apiRaw(`/api/projects/${S.cur.meta.id}/edit?units=${S.units}`, "POST", op); } catch (e) { if (undoPreview) undoPreview(); toast(e.message); return; }
  const d = r.data;
  if (r.status !== 200 || !d.ok) {
    if (undoPreview) undoPreview();
    S.ed.last = { ok: false, error: d.error || "The server refused the change.", refusal: d.refusal };
    if (d.log) S.ed.log = d.log;
  } else {
    S.ed.last = d;
    await edAfter(d);
    if (op.op === "add_opening" && d.changed && d.changed[0]) edSelect({ type: "opening", element: d.changed[0] });
    else if (op.op === "remove_opening") edSelect(null);
  }
  edMessage(); edPanel(); edPlan(); edLog();
}
async function edUndo(what) {
  if (!S.ed) return;
  const r = await apiRaw(`/api/projects/${S.cur.meta.id}/${what}`, "POST");
  if (r.status !== 200) { S.ed.last = { ok: false, error: r.data.error }; if (r.data.log) S.ed.log = r.data.log; edMessage(); edLog(); return; }
  S.ed.last = { ok: true, description: r.data.description };
  if (S.ed.ai) S.ed.ai.used = null;
  await edAfter(r.data);
  if (S.ed.sel && S.ed.editor && !S.ed.editor.selected()) S.ed.sel = null;
  edMessage(); edPanel(); edPlan(); edLog();
}

// In feet and inches a length is rounded to the inch, as on the Design tab, so the exact metres go beside it.
function numRow(label, v, metres) {
  return h("tr", {}, h("th", {}, label), h("td", { class: "num" }, v, S.units === "ft" && metres != null ? h("span", { class: "exact" }, metres) : null));
}
const lenRow = (label, v) => numRow(label, showL(v), mText(v) + " m");
function edPanel() {
  const box = $("#edSel");
  if (!box || !S.ed) return;
  if (!openingIds) { box.replaceChildren(h("h3", {}, "Pick a part"), h("p", { class: "small muted" }, "Loading the model.")); return; }
  const I = edInfo(), sel = S.ed.sel;
  const xy = p => S.units === "ft" ? `${fmtFtIn(p[0])}, ${fmtFtIn(p[1])}` : `${mText(p[0])}, ${mText(p[1])}`;
  const storeyOf = name => (I.spec.storeys || []).find(s => s.name === name);
  const heightForm = st => {
    const f = lenField("h", st.height, `Floor to floor height of ${st.name}`);
    return h("form", { class: "edrow", onsubmit: ev => { ev.preventDefault(); const v = lenOf(f); if (Number.isFinite(v)) edSend({ op: "set_storey_height", storey: st.name, height: v }); } },
      h("label", {}, `Storey ${st.name}, floor to floor`, f), h("button", { class: "btn" }, "Set"));
  };
  if (!sel || (!I.wall && !I.opening && !I.storey)) {
    const kids = [h("h3", {}, "Pick a part"),
      h("p", { class: "small muted" }, sel ? `${sel.kind === "stair" ? "Stair" : sel.kind[0].toUpperCase() + sel.kind.slice(1)} ${sel.element}. This part is not edited here. Pick a wall, door, window or floor slab.`
        : "Click or tap a wall, door, window or floor slab. Escape clears the pick."),
      h("h3", { style: "margin-top:14px" }, "Storeys")];
    for (const st of (I.spec.storeys || []).slice().reverse()) kids.push(heightForm(st));
    kids.push(...lookPanel());
    box.replaceChildren(...kids);
    return;
  }
  if (I.storey) {
    const st = I.storey;
    box.replaceChildren(h("h3", {}, `Floor slab of ${st.name}`), h("p", { class: "small muted" }, "The slab on top of this storey."),
      h("table", { class: "nums" }, lenRow("Floor level", st.elevation), lenRow("Floor to floor", st.height), lenRow("Slab", st.slab_thickness ?? 0.15),
        lenRow("Clear height", st.height - (st.slab_thickness ?? 0.15))),
      heightForm(st));
    return;
  }
  if (I.wall && sel.type === "wall") {
    const w = I.wall, st = storeyOf(w.storey) || {}, L = Math.hypot(w.end[0] - w.start[0], w.end[1] - w.start[1]);
    const t = w.thickness || (w.type === "ext" ? 0.23 : 0.115);
    const mv = wallMove(I.spec, w);
    const ops = I.ids.map((id, i) => [id, I.spec.openings[i]]).filter(([, o]) => o.wall === w.id);
    const dist = lenField("d", 0.3, "Distance to move");
    const dir = h("select", { name: "dir", "aria-label": "Which way" }, h("option", { value: "1" }, mv.plus), h("option", { value: "-1" }, mv.minus));
    const kids = [
      h("h3", {}, `Wall `, h("code", {}, w.id)),
      h("p", { class: "small muted" }, `${w.type === "ext" ? "Exterior" : "Interior"} wall on ${w.storey}.` + (w.type === "ext" ? " Moving it moves the whole face, on every storey." : "")),
      h("table", { class: "nums" }, lenRow("Length", L), lenRow("Thickness", t), lenRow("Height", (st.height ?? 3) - (st.slab_thickness ?? 0.15)),
        numRow("Start x, y", xy(w.start), `${mText(w.start[0])}, ${mText(w.start[1])} m`), numRow("End x, y", xy(w.end), `${mText(w.end[0])}, ${mText(w.end[1])} m`)),
      h("form", { class: "edrow", onsubmit: ev => { ev.preventDefault(); const v = lenOf(dist); if (Number.isFinite(v) && v > 0) edSend({ op: "move_wall", wall: w.id, distance: v * Number(dir.value) }); } },
        h("label", {}, "Move", dist), h("label", {}, "Which way", dir), h("button", { class: "btn" }, "Move")),
    ];
    if (!mv.n) kids.push(h("p", { class: "small muted" }, "This exterior wall is not on a footprint edge, so it cannot be moved."));
    if (w.type !== "ext") {
      const tf = lenField("t", t, "Thickness");
      kids.push(h("form", { class: "edrow", onsubmit: ev => { ev.preventDefault(); const v = lenOf(tf); if (Number.isFinite(v)) edSend({ op: "set_wall_thickness", wall: w.id, thickness: v }); } },
        h("label", {}, "Thickness", tf), h("button", { class: "btn" }, "Set")));
    }
    if (st.name) kids.push(heightForm(st));
    if (w.type === "ext") kids.push(wallColourForm(w));
    // add a door or a window on this wall
    const fill = h("select", { name: "fill", "aria-label": "What to add" }, Object.entries(FILL_NAME).map(([k, l]) => h("option", { value: k, selected: k === (S.ed.addFill || "window") }, l)));
    const dflt = k => k === "door" ? [0.9, 2.1, 0] : k === "vent" ? [0.6, 0.45, 2.1] : k === "arch" ? [1.0, 2.1, 0] : [1.2, 1.2, 0.9];
    const [dw, dh, ds] = dflt(S.ed.addFill || "window");
    const fo = lenField("o", Math.max(0.05, Math.round((L - dw) / 2 * 100) / 100), "Offset from the wall start"), fw = lenField("w", dw, "Width"), fh = lenField("h", dh, "Height"), fs = lenField("s", ds, "Sill");
    fill.addEventListener("change", () => { S.ed.addFill = fill.value; edPanel(); });
    kids.push(h("details", { class: "edadd", open: !!S.ed.addOpen, ontoggle: ev => { S.ed.addOpen = ev.target.open; } },
      h("summary", {}, "Add a door or a window"),
      h("form", { class: "edgrid", onsubmit: ev => {
        ev.preventDefault();
        const v = [fo, fw, fh, fs].map(lenOf);
        if (v.some(x => !Number.isFinite(x))) return;
        edSend({ op: "add_opening", wall: w.id, offset: v[0], width: v[1], height: v[2], sill: v[3], fill: fill.value });
      } }, h("label", { class: "full" }, "What", fill), h("label", {}, "Offset from start", fo), h("label", {}, "Width", fw), h("label", {}, "Height", fh), h("label", {}, "Sill", fs),
        h("button", { class: "btn primary full" }, "Add"))));
    if (ops.length) kids.push(h("p", { class: "small", style: "margin:10px 0 4px" }, h("b", {}, `Openings on this wall (${ops.length})`)),
      h("div", { class: "chips" }, ops.map(([id, o]) => h("button", { type: "button", class: "btn quiet", onclick: () => edSelect({ type: "opening", element: id }) },
        `${FILL_NAME[(o.fill || {}).type || "window"]} ${id}`))));
    box.replaceChildren(...kids);
    return;
  }
  // an opening
  const o = I.opening, w = I.wall, st = storeyOf(w.storey) || {};
  const kind = (o.fill || {}).type || "window";
  const L = Math.hypot(w.end[0] - w.start[0], w.end[1] - w.start[1]);
  const fo = lenField("o", o.offset, "Offset from the wall start"), fw = lenField("w", o.width, "Width"), fh = lenField("h", o.height, "Height"), fs = lenField("s", o.sill || 0, "Sill", kind === "door" ? { disabled: true, title: "A door starts at the floor" } : {});
  box.replaceChildren(
    h("h3", {}, `${(o.fill || {}).main ? "Main door" : FILL_NAME[kind]} `, h("code", {}, sel.element)),
    h("p", { class: "small muted" }, "On wall ", h("button", { type: "button", class: "link", onclick: () => edSelect({ type: "wall", element: w.id }) }, w.id), `, storey ${w.storey}. Wall length ${showL(L)}.`),
    h("table", { class: "nums" }, lenRow("Offset from start", o.offset), lenRow("Width", o.width), lenRow("Height", o.height), lenRow("Sill", o.sill || 0),
      lenRow("Top above floor", (o.sill || 0) + o.height), lenRow("Wall height", (st.height ?? 3) - (st.slab_thickness ?? 0.15))),
    h("form", { class: "edrow", onsubmit: ev => { ev.preventDefault(); const v = lenOf(fo); if (Number.isFinite(v)) edSend({ op: "move_opening", opening: sel.element, offset: v }); } },
      h("label", {}, "Offset from start", fo), h("button", { class: "btn" }, "Move")),
    h("form", { class: "edgrid", onsubmit: ev => {
      ev.preventDefault();
      const op = { op: "resize_opening", opening: sel.element };
      for (const [k, f, old] of [["width", fw, o.width], ["height", fh, o.height], ["sill", fs, o.sill || 0]]) {
        if (f.disabled) continue;
        const v = lenOf(f);
        if (!Number.isFinite(v)) return;
        if (Math.abs(v - old) >= 0.0005) op[k] = v;
      }
      if (Object.keys(op).length > 2) edSend(op); else { S.ed.last = { ok: false, error: "Change a width, height or sill first." }; edMessage(); }
    } }, h("label", {}, "Width", fw), h("label", {}, "Height", fh), h("label", {}, "Sill", fs), h("button", { class: "btn" }, "Resize")),
    h("div", { class: "row", style: "margin-top:12px" },
      h("button", { class: "btn", type: "button", onclick: () => edSend({ op: "remove_opening", opening: sel.element }) }, "Remove this opening")));
}

// ---------------------------------------------------------------- the look: colours and the elevation kit
// The server works out every colour (shared/look.py); this only shows them and sends one operation per change.
const HEXV = /^#?[0-9A-Fa-f]{6}$/;
function colourPair(value, label, send) {
  const hex = h("input", { class: "hex", value, maxlength: 7, spellcheck: "false", autocomplete: "off", "aria-label": `${label}, as #RRGGBB` });
  const pick = h("input", { type: "color", value: value.toLowerCase(), "aria-label": label, title: label });
  pick.addEventListener("change", () => { hex.value = pick.value.toUpperCase(); send(hex.value); });
  hex.addEventListener("keydown", ev => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    const v = hex.value.trim();
    send(HEXV.test(v) && v[0] !== "#" ? "#" + v.toUpperCase() : (HEXV.test(v) ? v.toUpperCase() : v));
  });
  return { pick, hex };
}
function lookOpen(key, dflt) {
  S.ed.lookOpen = S.ed.lookOpen || {};
  return S.ed.lookOpen[key] ?? dflt;
}
function lookGroup(key, title, dflt, ...body) {
  return h("details", { class: "edadd look", open: lookOpen(key, dflt), ontoggle: ev => { S.ed.lookOpen[key] = ev.target.open; } },
    h("summary", {}, title), ...body);
}
function lookPanel() {
  const L = S.ed.model && S.ed.model.look;
  if (!L) return [];
  const cols = Object.fromEntries(L.parts.map(p => [p.name, p.colour]));
  // palettes: four swatches (walls, trim, frames, doors), the name and one line
  const inUse = p => Object.entries(p.colours).every(([k, v]) => cols[k] === v);
  const pals = h("div", { class: "palettes" }, L.palettes.map(p => h("button", { type: "button", class: "pal", "aria-pressed": inUse(p) ? "true" : "false",
    title: p.description, onclick: () => edSend({ op: "apply_palette", palette: p.id }) },
    h("span", { class: "sw", "aria-hidden": "true" }, ["wall", "accent", "frame", "door"].map(k => h("i", { style: `background:${p.colours[k]}` }))),
    h("span", { class: "pn" }, p.name, inUse(p) ? h("span", { class: "tag" }, "in use") : null), h("span", { class: "pd small muted" }, p.description))));
  // part colours
  const rows = h("div", { class: "colours" }, L.parts.filter(p => p.shown).map(p => {
    const { pick, hex } = colourPair(p.colour, p.label, v => edSend({ op: "set_colour", part: p.name, colour: v }));
    const how = p.own ? null : p.follows ? `follows ${p.follows === "accent" ? "trim" : L.parts.find(x => x.name === p.follows).label.toLowerCase()}` : "default";
    return h("div", { class: "crow", title: p.doc }, h("span", { class: "cl" }, p.label, how ? h("span", { class: "small muted" }, how) : null), pick, hex,
      p.own ? h("button", { type: "button", class: "btn quiet", title: p.follows ? "Follow the " + (p.follows === "accent" ? "trim" : p.follows) + " colour again" : "Back to the default colour",
        onclick: () => edSend({ op: "set_colour", part: p.name, colour: null }) }, "Default") : h("span"));
  }));
  // elevation kit, in the project's units
  const kit = [];
  const check = (label, on, send) => h("label", { class: "small row look-check" }, h("input", { type: "checkbox", checked: on, onchange: ev => send(ev.target.checked) }), label);
  const sizeForm = (fields, mk) => h("form", { class: "edrow", onsubmit: ev => {
    ev.preventDefault();
    const v = fields.map(([, f]) => lenOf(f));
    if (v.every(Number.isFinite)) edSend(mk(v));
  } }, fields.map(([l, f]) => h("label", {}, l, f)), h("button", { class: "btn" }, "Set"));
  const sun = L.sunshades;
  const sd = lenField("sd", sun.depth, "Sunshade depth");
  kit.push(h("h4", {}, "Sunshades"), check("Over every outside window", sun.on, on => edSend({ op: "set_sunshades", on })),
    sizeForm([["Depth from the wall", sd]], ([d]) => ({ op: "set_sunshades", on: sun.on, depth: d })));
  kit.push(h("h4", {}, "Parapet"));
  if (L.parapet.flat) {
    const ph = lenField("ph", L.parapet.height, "Parapet height");
    kit.push(sizeForm([["Height, 0 for none", ph]], ([v]) => ({ op: "set_parapet", height: v })));
  } else kit.push(h("p", { class: "small muted" }, "A gable roof has no parapet."));
  const b = L.bands;
  kit.push(h("h4", {}, "Floor bands"));
  if (b.upper_floors) {
    const bh = lenField("bh", b.height, "Band height"), bp = lenField("bp", b.projection, "Band projection");
    kit.push(check(`At each upper floor (${b.upper_floors})`, b.on, on => edSend({ op: "set_bands", on })),
      sizeForm([["Height", bh], ["Stands out", bp]], ([hh, pp]) => ({ op: "set_bands", on: b.on, height: hh, projection: pp })));
  } else kit.push(h("p", { class: "small muted" }, "One storey: there is no upper floor for a band."));
  const c = L.canopy;
  kit.push(h("h4", {}, "Door canopy"));
  if (c.main_door) {
    const cd = lenField("cd", c.depth, "Canopy depth"), co = lenField("co", c.side_overhang, "Canopy past the door at each side");
    kit.push(check("Over the main door", c.on, on => edSend({ op: "set_canopy", on })), h("p", { class: "small muted", style: "margin:2px 0 0" }, "Each side is how far it runs past the door."),
      sizeForm([["Depth", cd], ["Each side", co]], ([d, o]) => ({ op: "set_canopy", on: c.on, depth: d, side_overhang: o })));
    const st = L.steps, tr = lenField("tr", st.tread, "Step tread"), so = lenField("so", st.side_overhang, "Steps past the door at each side");
    kit.push(h("h4", {}, "Entrance steps"), sizeForm([["Tread", tr], ["Each side", so]], ([t, o]) => ({ op: "set_steps", tread: t, side_overhang: o })));
  } else kit.push(h("p", { class: "small muted" }, "There is no main door on an outside wall, so there is no canopy or entrance steps."));
  const feat = L.feature_walls.length ? h("p", { class: "small muted" }, `Feature walls: ${L.feature_walls.join(", ")}. Pick a wall to change or clear its colour.`)
    : h("p", { class: "small muted" }, "Pick an outside wall to give it its own colour.");
  return [h("h3", { style: "margin-top:16px" }, "Look"),
    aiPanel(),
    lookGroup("pal", "Ready palettes", true, pals),
    lookGroup("col", "Colours of each part", false, rows, feat),
    lookGroup("kit", "Elevation", false, ...kit)];
}
// ---------------------------------------------------------------- AI options: the model proposes, SheetZero's rules decide
// The browser talks only to the local server. The server asks the model, checks every operation and sends back up to
// three options, each with its solids. "Use this option" applies one through the edit log as one undoable entry.
const MAIL = "hello@tenthdaylabs.com";
const mailLink = () => h("a", { href: `mailto:${MAIL}?subject=${encodeURIComponent("SheetZero test credits")}` }, MAIL);
function opWords(op) {
  if (!op || typeof op !== "object") return String(op);
  const rest = Object.entries(op).filter(([k]) => k !== "op").map(([k, v]) => `${k} ${v === null ? "default" : v}`);
  return `${op.op || "unknown"}${rest.length ? " (" + rest.join(", ") + ")" : ""}`;
}
function keyForm() {
  const f = h("input", { type: "password", autocomplete: "off", spellcheck: "false", placeholder: "Paste the access key", "aria-label": "Access key" });
  return h("form", { class: "edrow", onsubmit: async ev => {
    ev.preventDefault();
    try { S.assist = await api("/api/assist/key", "POST", { key: f.value.trim() }); f.value = ""; toast("Access key saved on this computer."); }
    catch (e) { toast(e.message); }
    edPanel();
  } }, h("label", {}, "Access key", f), h("button", { class: "btn" }, "Save"));
}
function aiPanel() {
  const A = S.ed.ai = S.ed.ai || { text: "", n: 3, geometry: false, res: null, err: null, busy: null, pics: [], used: null };
  const st = S.assist;
  const what = h("p", { class: "small muted aiwhat" }, h("b", {}, "What is sent: "),
    `the building's sizes and look, and the text you type, go to the model service (${(st && st.service) || "openrouter.ai"}). The design's name and your files do not.`);
  if (!st || !st.key) {
    return lookGroup("ai", "AI options", true,
      h("p", { class: "small" }, "AI options need test credits from Tenth Day Labs. Write to ", mailLink(), " and paste the access key you get here."),
      keyForm(), what,
      h("p", { class: "small muted" }, "Everything else here works without a key and without the internet."));
  }
  const ta = h("textarea", { class: "aitext", rows: 3, maxlength: st.limits.text, placeholder: "For example: warm stone walls with a deep green band and a bigger canopy",
    "aria-label": "Describe the look", oninput: ev => { A.text = ev.target.value; count.textContent = `${A.text.length} / ${st.limits.text}`; } });
  ta.value = A.text;
  const count = h("span", { class: "small muted" }, `${A.text.length} / ${st.limits.text}`);
  const n = h("select", { "aria-label": "How many options", onchange: ev => { A.n = +ev.target.value; } },
    [1, 2, 3].map(k => h("option", { value: k, selected: A.n === k }, `${k} option${k > 1 ? "s" : ""}`)));
  const geo = h("label", { class: "small aigeo" }, h("input", { type: "checkbox", checked: A.geometry, onchange: ev => { A.geometry = ev.target.checked; } }),
    "Also allow changes to walls, openings and storey heights");
  const kids = [h("p", { class: "small muted", style: "margin:6px 0 4px" }, `Describe the look you want. An AI model (${st.model}) proposes options; SheetZero checks every change with its rules.`),
    h("form", { class: "aiform", onsubmit: ev => { ev.preventDefault(); aiAsk(); } },
      h("label", { class: "small" }, "Describe the look", ta), h("div", { class: "row aibar" }, n, count),
      geo,
      A.busy ? h("div", { class: "row aibar" }, h("span", { class: "aiwait", role: "status" }, "Asking the model"), h("button", { type: "button", class: "btn", onclick: aiCancel }, "Cancel"))
        : h("button", { class: "btn primary" }, "Ask for options"))];
  if (A.err) kids.push(h("div", { class: "issue error", role: "alert" }, h("b", {}, "✕ No options"), A.err));
  if (A.res) kids.push(h("p", { class: "small" }, A.res.cannot ? "The model answered that this cannot be done here. " :
    `${A.res.options.length} option${A.res.options.length === 1 ? "" : "s"} ready. `,
    h("button", { type: "button", class: "link", onclick: () => { A.shown = true; aiShow(); edPanel(); } }, A.shown ? "Shown over the model" : "Show them")));
  kids.push(what, h("p", { class: "small muted aikey" }, `Access key set, ends with ${st.ends}. `,
    h("button", { type: "button", class: "link", onclick: async () => { S.assist = await api("/api/assist/key", "POST", { key: null }); edPanel(); } }, "Remove key")));
  return lookGroup("ai", "AI options", true, ...kids);
}
function aiShow() {
  const box = $("#aiBox");
  if (!box) return;
  const A = S.ed && S.ed.ai;
  if (!A || !A.res || !A.shown) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  const close = h("button", { class: "x", type: "button", "aria-label": "Close the options", onclick: () => { A.shown = false; aiShow(); edPanel(); } }, "✕");
  box.replaceChildren(close, h("h3", {}, A.res.cannot ? "No options" : `AI options for: ${A.asked}`), ...aiResults(A));
}
function aiResults(A) {
  const R = A.res, out = [h("p", { class: "small ainote" }, R.note)], cards = [];
  if (R.cannot) out.push(h("div", { class: "issue" }, h("b", {}, "Cannot be done here"), R.cannot));
  if (!R.cannot && !R.options.length) out.push(h("div", { class: "issue" }, h("b", {}, "No option could be used"), "SheetZero's rules refused every change the model proposed. Try saying it another way."));
  R.options.forEach((o, i) => {
    const used = A.used === i;
    cards.push(h("div", { class: "aicard" + (used ? " used" : "") },
      A.pics[i] ? h("img", { src: A.pics[i], alt: `3D picture of option ${i + 1}`, width: 480, height: 300 }) : h("div", { class: "aipic" }),
      h("b", {}, `${i + 1}. ${o.title}`), o.why ? h("p", { class: "small" }, o.why) : null,
      // the model's sentence is not the record: the list of changes is
      o.refused.length ? h("p", { class: "small aipart" }, "Part of this was left out. The list of changes below is what happens.") : null,
      R.left_out ? h("p", { class: "small muted aileft" }, h("b", {}, "Not done: "), R.left_out) : null,
      h("p", { class: "small aih" }, `Changes (${o.accepted.length})`),
      h("ol", { class: "small aichanges" }, o.accepted.map(a => h("li", {}, a.description))),
      o.refused.length ? [h("p", { class: "small aih" }, `Left out (${o.refused.length})`),
        h("ul", { class: "small aichanges" }, o.refused.map(r => h("li", {}, h("code", {}, opWords(r.op)), ": " + r.reason)))] : null,
      o.new_issues.length ? [h("p", { class: "small aih" }, `New finding${o.new_issues.length > 1 ? "s" : ""} (${o.new_issues.length})`), ...issueBoxes(o.new_issues)]
        : h("p", { class: "small muted" }, "No new findings."),
      h("button", { type: "button", class: used ? "btn" : "btn primary", disabled: A.used != null, onclick: () => aiUse(i) }, used ? "✓ In use" : "Use this option")));
  });
  if (cards.length) out.push(h("div", { class: "aigrid" }, cards));
  for (const d of R.dropped || []) out.push(h("div", { class: "issue small" }, h("b", {}, `Left out entirely: ${d.title}`),
    h("ul", { class: "aichanges" }, d.refused.map(r => h("li", {}, h("code", {}, opWords(r.op)), ": " + r.reason)))));
  if (A.used != null) out.push(h("p", { class: "small muted" }, "Undo takes the option back in one step."));
  return out;
}
async function aiAsk() {
  const A = S.ed.ai;
  if (!A.text.trim()) { A.err = "Describe the look you want first."; edPanel(); return; }
  const ctrl = new AbortController();
  A.busy = ctrl; A.err = null; A.res = null; A.pics = []; A.used = null; A.shown = false;
  edPanel(); aiShow();
  try {
    const r = await fetch(`/api/projects/${S.cur.meta.id}/assist?units=${S.units}`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: A.text, options: A.n, geometry: A.geometry }), signal: ctrl.signal });
    const d = await r.json();
    if (A.busy !== ctrl) return;
    if (!r.ok) { A.err = d.error || "The server returned an error."; if (d.code === "no_key") S.assist = await api("/api/assist/status").catch(() => S.assist); }
    else {
      A.res = d; A.shown = true; A.asked = A.text.trim();
      // one camera for every option: the bounds that hold the current model and every option
      const all = [S.ed.model, ...d.options.map(o => o.model)].filter(Boolean).map(m => m.bounds);
      const b = [[0, 1, 2].map(k => Math.min(...all.map(x => x[0][k]))), [0, 1, 2].map(k => Math.max(...all.map(x => x[1][k])))];
      try {
        const { stillOf } = await import("./editor.js");
        A.pics = d.options.map(o => stillOf(o.model, S.cur.spec, b));
      } catch (e) { A.pics = []; }
    }
  } catch (e) {
    if (A.busy !== ctrl) return;
    A.err = "Could not reach the SheetZero server. " + e.message;
  }
  A.busy = null;
  edPanel(); aiShow();
}
function aiCancel() {
  const A = S.ed.ai;
  if (A.busy) A.busy.abort();
  A.busy = null;
  A.err = "Stopped. Nothing was changed.";
  edPanel();
}
async function aiUse(i) {
  const A = S.ed.ai;
  let r;
  try { r = await apiRaw(`/api/projects/${S.cur.meta.id}/assist/use?units=${S.units}`, "POST", { proposal: A.res.proposal, option: i }); } catch (e) { toast(e.message); return; }
  const d = r.data;
  if (r.status !== 200 || !d.ok) {
    S.ed.last = { ok: false, error: d.error || "The server refused the option." };
    if (d.log) S.ed.log = d.log;
  } else {
    A.used = i; A.shown = false;
    S.ed.last = { ok: true, description: `AI option "${d.title}" in use: ${d.ops.length} change${d.ops.length > 1 ? "s" : ""}, proposed by ${d.op.model}.`,
      notes: d.descriptions, new_issues: d.new_issues };
    await edAfter(d);
  }
  edMessage(); edPanel(); edPlan(); edLog(); aiShow();
}
function wallColourForm(w) {
  const L = S.ed.model && S.ed.model.look;
  const cur = (L && L.walls[w.id]) || "#E6E9E4", own = /^#[0-9A-Fa-f]{6}$/.test(w.colour || "");
  const scope = h("select", { "aria-label": "Which walls" }, h("option", { value: "one" }, "This wall"), h("option", { value: "all", selected: S.ed.wallScope === "all" }, "This face on every storey"));
  scope.addEventListener("change", () => { S.ed.wallScope = scope.value; });
  const send = colour => edSend({ op: "set_wall_colour", wall: w.id, colour, ...(scope.value === "all" ? { all_storeys: true } : {}) });
  const { pick, hex } = colourPair(cur, `Colour of wall ${w.id}`, send);
  return h("div", { class: "edadd" }, h("b", {}, "Wall colour"),
    h("p", { class: "small muted", style: "margin:2px 0 0" }, own ? `This wall has its own colour, ${cur}.` : `It takes the wall colour, ${cur}.`),
    h("div", { class: "crow wallc" }, pick, hex), h("label", { class: "small wallscope" }, "Which walls", scope),
    h("div", { class: "row", style: "margin-top:8px;gap:8px" }, h("button", { type: "button", class: "btn wallset", onclick: () => send(hex.value.trim()) }, "Set"),
      h("button", { type: "button", class: "btn quiet", onclick: () => send(null) }, "Clear")));
}

function edPlan() {
  const box = $("#edPlan");
  if (!box || !S.ed || !S.ed.model) { if (box) box.replaceChildren(); return; }
  const sel = S.ed.sel, spec = S.cur.spec;
  const names = (spec.storeys || []).map(s => s.name);
  let name = sel && sel.storey;
  if (!name && sel && sel.type === "wall") name = ((spec.walls || []).find(w => w.id === sel.element) || {}).storey;
  if (!name && sel && sel.type === "opening") { const o = spec.openings[openingIds(spec).indexOf(sel.element)]; name = o && ((spec.walls || []).find(w => w.id === o.wall) || {}).storey; }
  if (!name && sel && sel.type === "storey") name = sel.element;
  name = name || S.ed.cut || names[0];
  const NS = "http://www.w3.org/2000/svg";
  const sv = (tag, a) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(a)) e.setAttribute(k, v); return e; };
  let parts = S.ed.model.solids.filter(s => s.storey === name && ["wall", "door", "window", "stair"].includes(s.kind));
  // a door or window is several pieces (frame, glass, leaf); on a straight wall they make one box at frame depth
  const pieces = {};
  for (const s of parts) if ((s.kind === "door" || s.kind === "window") && s.shape === "box") (pieces[s.element] = pieces[s.element] || []).push(s);
  parts = parts.filter(s => !pieces[s.element]).concat(Object.values(pieces).map(g => ({ kind: g[0].kind, element: g[0].element, shape: "box",
    min: [0, 1, 2].map(k => Math.min(...g.map(s => s.min[k]))), max: [0, 1, 2].map(k => Math.max(...g.map(s => s.max[k]))) })));
  const fp = spec.footprint;
  const xs = fp.map(p => p[0]), ys = fp.map(p => p[1]);
  const x0 = Math.min(...xs) - 0.6, x1 = Math.max(...xs) + 0.6, y0 = Math.min(...ys) - 1.1, y1 = Math.max(...ys) + 0.6;
  const svg = sv("svg", { viewBox: `${x0} ${-y1} ${x1 - x0} ${y1 - y0}`, class: "keyplan", role: "img", "aria-label": `Key plan of ${name}` });
  const order = { stair: 0, wall: 1, window: 2, door: 2 };
  for (const s of parts.sort((a, b) => order[a.kind] - order[b.kind])) {
    const on = sel && s.element === sel.element;
    const fill = on ? "#3DDC97" : { wall: "#E6E9E4", window: "#8DB3C7", door: "#4F6D7A", stair: "#DCE3E8" }[s.kind];
    const a = { fill, stroke: "#14213D", "stroke-width": on ? 0.09 : 0.025, "data-element": s.element, "data-kind": s.kind };
    let e;
    if (s.shape === "box") {
      if (on) svg.append(sv("rect", { x: s.min[0] - 0.14, y: -s.max[1] - 0.14, width: s.max[0] - s.min[0] + 0.28, height: s.max[1] - s.min[1] + 0.28, fill: "#3DDC97", opacity: 0.55 }));
      e = sv("rect", { ...a, x: s.min[0], y: -s.max[1], width: s.max[0] - s.min[0], height: s.max[1] - s.min[1] });
    } else e = sv("polygon", { ...a, points: s.base.map(p => `${p[0]},${-p[1]}`).join(" ") });
    if (s.kind !== "stair") {
      e.style.cursor = "pointer";
      e.addEventListener("click", () => edSelect({ type: s.kind === "wall" ? "wall" : "opening", element: s.element, kind: s.kind, storey: name }));
    }
    svg.append(e);
  }
  const t = sv("text", { x: (x0 + x1) / 2, y: -y0 - 0.3, "text-anchor": "middle", "font-size": 0.5, fill: "#566078" });
  t.textContent = "Front";
  svg.append(t);
  box.replaceChildren(h("div", { class: "row", style: "justify-content:space-between" }, h("h3", { style: "margin:0" }, `Key plan, ${name}`),
    h("button", { type: "button", class: "btn quiet", onclick: () => { S.tab = "drawings"; S.view = name; disposeViewer(); render(); } }, "Full plan")), svg,
    h("p", { class: "small muted", style: "margin:4px 0 0" }, "Walls, doors and windows of this storey. Click one to pick it."));
}

function edLog() {
  const box = $("#edLog");
  if (!box || !S.ed || !S.ed.log) return;
  const L = S.ed.log;
  const u = $("#edUndo"), r = $("#edRedo");
  if (u) u.disabled = !L.can_undo;
  if (r) r.disabled = !L.can_redo;
  const tm = t => new Date(t * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const items = L.entries.slice().reverse().map(e => h("li", { class: e.applied ? "on" : "off" },
    h("span", { class: "tag" }, e.applied ? "✓ Applied" : "↶ Undone"),
    e.kind === "replace" ? h("span", { class: "tag whole" }, "Whole spec") : null,
    e.kind === "assist" ? h("span", { class: "tag whole" }, "AI option") : null,
    h("span", { class: "n" }, `#${e.n}`), h("span", { class: "when" }, tm(e.time)),
    h("div", {}, e.description)));
  box.replaceChildren(h("h3", {}, "Edit log"),
    L.entries.length ? h("ol", { class: "log" }, items) : h("p", { class: "small muted" }, "No edits yet. Every change made here is listed, newest first, and can be undone."),
    ...(L.dropped ? [h("p", { class: "small muted" }, `Only the last ${L.limit} entries are kept. ${L.dropped} older ${L.dropped === 1 ? "one was" : "ones were"} dropped and cannot be undone.`)] : []));
}

// For browser checks: where a part of the live model is on screen.
window.sheetzeroLive = { where: id => S.ed && S.ed.editor ? S.ed.editor.screenOf(id) : null,
  point: p => S.ed && S.ed.editor ? S.ed.editor.pointOnScreen(p) : null };
document.addEventListener("keydown", ev => {
  if (S.tab !== "model" || !S.ed || !S.ed.editor) return;
  const t = ev.target, inField = t && (t.closest("input, textarea, select, [contenteditable]") !== null);
  if (ev.key === "Escape" && !inField) { if (S.ed.editor.dragging) return; edSelect(null); return; }
  if (inField || !(ev.ctrlKey || ev.metaKey)) return;
  const k = ev.key.toLowerCase();
  if (k === "z" && !ev.shiftKey) { ev.preventDefault(); edUndo("undo"); }
  else if (k === "y" || (k === "z" && ev.shiftKey)) { ev.preventDefault(); edUndo("redo"); }
});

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
  const svgName = () => `${S.cur.meta.name} ${elevSide(S.view) ? viewLabel(S.view) + (S.drawStyle === "colour" ? " colour" : "") : S.view || "drawing"}.svg`;
  const dl = h("a", { class: "btn", href: drawingUrl(), download: svgName() }, "Download SVG");
  const dx = h("a", { class: "btn", href: dxfUrl(), download: "" }, "Download DXF");
  if (hasErr()) { dx.removeAttribute("href"); dx.title = "Fix the errors first"; dx.style.opacity = .5; }
  // line or colour: only the elevations have a colour style
  const style = h("div", { class: "seg", role: "group", "aria-label": "Elevation style", title: "Line: paper and ink, like a CAD sheet. Colour: each part in its colour from the look." },
    [["line", "Line"], ["colour", "Colour"]].map(([v, l]) => h("button", { type: "button", "aria-pressed": (S.drawStyle || "line") === v ? "true" : "false", onclick: ev => {
      S.drawStyle = v;
      for (const b of ev.currentTarget.parentElement.children) b.setAttribute("aria-pressed", b === ev.currentTarget ? "true" : "false");
      update();
    } }, l)));
  const update = () => { drawSheet(); dl.href = drawingUrl(); dl.download = svgName(); if (!hasErr()) dx.href = dxfUrl(); style.hidden = !elevSide(S.view); };
  const vb = viewButtons(update);
  style.hidden = !elevSide(S.view);
  p.append(h("div", { class: "row", style: "margin-bottom:10px" }, unitSwitch(() => render()), style, dl, dx,
    h("span", { class: "small muted" }, "Drawn from the spec, so it is always current. DXF is the R12 format that CAD programs read, in metres. Elevations come in a line style and a colour style; the DXF has the lines.")), vb, sheet());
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
    S.assist = await api("/api/assist/status").catch(() => null);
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
