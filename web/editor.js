// Live 3D view of a building, drawn from the server's solids (shared/solids.py). No Blender build needed.
// Click or tap to pick a part. A picked wall can be dragged square to itself, a picked door or window
// along its wall. The drag only moves a light preview; the caller sends one edit operation on release
// and gives the view the new model when the server answers.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

// Brand colours for the selection. The model's own colours come with each solid (shared/solids.py works them out
// from the spec), so this file knows no colour rules. No red and no yellow.
const INK = 0x14213D, MINT = 0x3DDC97;
const FALLBACK = "#E6E9E4";
const PICKABLE = new Set(["wall", "door", "window", "slab", "stair", "parapet", "coping", "plinth", "roof", "sill", "sunshade", "canopy", "steps", "band"]);
const OPENING_PARTS = new Set(["door", "window", "sill", "sunshade", "canopy", "steps"]);

// ---------------------------------------------------------------- spec helpers, shared with the panel
export function openingIds(spec) {
  const out = [], count = {};
  for (const o of spec.openings || []) {
    count[o.wall] = (count[o.wall] || 0) + 1;
    out.push(typeof o.id === "string" && o.id ? o.id : `${o.wall}.o${count[o.wall]}`);
  }
  return out;
}
const len2 = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
function signedArea(p) {
  let s = 0;
  for (let i = 0; i < p.length; i++) { const a = p[i], b = p[(i + 1) % p.length]; s += a[0] * b[1] - b[0] * a[1]; }
  return s / 2;
}
function onSeg(p, a, b, tol = 1e-3) {
  const L = len2(a, b);
  if (L < 1e-9) return len2(p, a) <= tol;
  const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, dx = p[0] - a[0], dy = p[1] - a[1];
  const t = dx * ux + dy * uy, d = Math.abs(dx * uy - dy * ux);
  return d <= tol && t >= -tol && t <= L + tol;
}
// The direction a positive move_wall distance goes, as shared/edits.py works it out, and the words for it.
export function wallMove(spec, w) {
  const L = len2(w.start, w.end), u = [(w.end[0] - w.start[0]) / L, (w.end[1] - w.start[1]) / L];
  if (w.type === "ext") {
    const fp = spec.footprint || [];
    for (let i = 0; i < fp.length; i++) {
      const p0 = fp[i], p1 = fp[(i + 1) % fp.length];
      if (onSeg(w.start, p0, p1) && onSeg(w.end, p0, p1)) {
        const ud = [(p1[0] - p0[0]) / len2(p0, p1), (p1[1] - p0[1]) / len2(p0, p1)];
        const n = signedArea(fp) > 0 ? [ud[1], -ud[0]] : [-ud[1], ud[0]];
        return { n, u, plus: "outward", minus: "inward" };
      }
    }
    return { n: null, u, plus: "outward", minus: "inward" };
  }
  let n = [-u[1], u[0]];
  const alongX = Math.abs(n[0]) > Math.abs(n[1]) + 1e-9;
  if ((alongX ? n[0] : n[1]) < 0) n = [-n[0], -n[1]];
  // plain words, as seen standing at the front of the building
  return alongX ? { n, u, plus: "to the right", minus: "to the left" } : { n, u, plus: "towards the back", minus: "towards the front" };
}

// ---------------------------------------------------------------- geometry
// Edges of the union of a part's boxes (the cells a wall or a slab is cut into), as line segment end points. Only the
// outline of the union is kept: a box edge that lies inside a flat face of the union (a seam between two cells) is left
// out, so a wall shows its outline and its openings, not its cells. Every box face is cut on a grid of all the box
// sides in its plane; a grid cell is on the surface when boxes face it from one side only; an edge is kept where a
// surface cell meets a cell that is not on the surface of the same side.
export function unionEdges(boxes) {
  const r = v => Math.round(v * 1e6) / 1e6;
  const planes = new Map();
  for (const b of boxes) {
    for (let k = 0; k < 3; k++) {
      const [a, c] = [0, 1, 2].filter(i => i !== k);
      for (const [side, v] of [[-1, b.min[k]], [1, b.max[k]]]) {
        const key = k + "|" + r(v);
        if (!planes.has(key)) planes.set(key, { k, a, c, v, rects: [] });
        planes.get(key).rects.push({ side, a0: b.min[a], a1: b.max[a], c0: b.min[c], c1: b.max[c] });
      }
    }
  }
  const out = [];
  const pt = (P, x, y) => { const p = [0, 0, 0]; p[P.k] = P.v; p[P.a] = x; p[P.c] = y; return p; };
  for (const P of planes.values()) {
    const as = [...new Set(P.rects.flatMap(q => [r(q.a0), r(q.a1)]))].sort((x, y) => x - y);
    const cs = [...new Set(P.rects.flatMap(q => [r(q.c0), r(q.c1)]))].sort((x, y) => x - y);
    // state of each grid cell: +1 a box faces out on the high side only, -1 on the low side only, 0 none or both
    const st = [];
    for (let i = 0; i < as.length - 1; i++) {
      st.push([]);
      for (let j = 0; j < cs.length - 1; j++) {
        const ma = (as[i] + as[i + 1]) / 2, mc = (cs[j] + cs[j + 1]) / 2;
        let hi = false, lo = false;
        for (const q of P.rects) if (q.a0 < ma && ma < q.a1 && q.c0 < mc && mc < q.c1) { if (q.side > 0) hi = true; else lo = true; }
        st[i].push(hi === lo ? 0 : (hi ? 1 : -1));
      }
    }
    const at = (i, j) => (i < 0 || j < 0 || i >= st.length || j >= st[0].length) ? 0 : st[i][j];
    for (let i = 0; i < st.length; i++) for (let j = 0; j < st[i].length; j++) {
      const s0 = st[i][j];
      if (!s0) continue;
      if (at(i - 1, j) !== s0) out.push(pt(P, as[i], cs[j]), pt(P, as[i], cs[j + 1]));
      if (at(i + 1, j) !== s0) out.push(pt(P, as[i + 1], cs[j]), pt(P, as[i + 1], cs[j + 1]));
      if (at(i, j - 1) !== s0) out.push(pt(P, as[i], cs[j]), pt(P, as[i + 1], cs[j]));
      if (at(i, j + 1) !== s0) out.push(pt(P, as[i], cs[j + 1]), pt(P, as[i + 1], cs[j + 1]));
    }
  }
  return new Float32Array(out.flat());
}
function boxGeom(s) {
  const [x0, y0, z0] = s.min, [x1, y1, z1] = s.max;
  const g = new THREE.BoxGeometry(Math.max(x1 - x0, 1e-4), Math.max(y1 - y0, 1e-4), Math.max(z1 - z0, 1e-4));
  g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  return g;
}
function prismGeom(s) {
  const base = s.base.map(p => new THREE.Vector3(...p)), e = new THREE.Vector3(...s.extrude), n = base.length;
  // Newell normal, then drop the largest axis to triangulate the flat base in 2D
  const nn = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    const a = base[i], b = base[(i + 1) % n];
    nn.x += (a.y - b.y) * (a.z + b.z); nn.y += (a.z - b.z) * (a.x + b.x); nn.z += (a.x - b.x) * (a.y + b.y);
  }
  const ax = Math.abs(nn.x) >= Math.abs(nn.y) && Math.abs(nn.x) >= Math.abs(nn.z) ? "x" : Math.abs(nn.y) >= Math.abs(nn.z) ? "y" : "z";
  const flat = base.map(p => ax === "x" ? new THREE.Vector2(p.y, p.z) : ax === "y" ? new THREE.Vector2(p.z, p.x) : new THREE.Vector2(p.x, p.y));
  const tris = THREE.ShapeUtils.triangulateShape(flat, []);
  const top = base.map(p => p.clone().add(e));
  const pos = [];
  const push = (...ps) => { for (const p of ps) pos.push(p.x, p.y, p.z); };
  for (const [a, b, c] of tris) { push(base[a], base[b], base[c]); push(top[a], top[c], top[b]); }
  for (let i = 0; i < n; i++) {
    const j = (i + 1) % n;
    push(base[i], base[j], top[j]); push(base[i], top[j], top[i]);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.computeVertexNormals();
  return g;
}

// ---------------------------------------------------------------- the view
export function openEditor(el, opt = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: !!opt.keepBuffer });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  el.prepend(renderer.domElement);
  const canvas = renderer.domElement;
  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(40, 1, 0.1, 20000);
  const ctl = new OrbitControls(cam, canvas);
  ctl.enableDamping = true;
  ctl.maxPolarAngle = Math.PI / 2 - 0.02;
  scene.add(new THREE.HemisphereLight(0xdfeaf2, 0x86998c, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 2.3);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  scene.add(sun, sun.target);
  // The spec's coordinates are metres with Z up. This group turns them so Y is up: (x, y, z) -> (x, z, -y).
  const root = new THREE.Group();
  root.rotation.x = -Math.PI / 2;
  scene.add(root);
  let ground = null;

  const label = document.createElement("div");
  label.className = "draglabel";
  label.hidden = true;
  el.append(label);

  // One material per colour, glass or not, box or prism, picked or not. A picked part is tinted towards mint and also gets
  // an ink outline and ink edges, so it shows on any colour, mint included.
  const mats = {};
  const matFor = (s, sel) => {
    const colour = /^#[0-9A-Fa-f]{6}$/.test(s.colour || "") ? s.colour : FALLBACK;
    const glass = s.part === "glass", box = s.shape === "box";
    const back = s.kind === "slab" || s.kind === "context" || s.kind === "plinth";
    const key = [colour, glass, box, back, sel].join("|");
    if (!mats[key]) {
      const base = new THREE.Color(colour), mint = new THREE.Color(MINT);
      // the pick tints towards mint; a part that is already near mint is tinted towards ink instead, so the tint always shows
      const near = Math.hypot(base.r - mint.r, base.g - mint.g, base.b - mint.b) < 0.3;
      const c = sel ? base.clone().lerp(near ? new THREE.Color(INK) : mint, near ? 0.45 : 0.6) : base;
      // boxes are closed and face outward, so only their front faces are drawn: a frame face that lies in the plane of a
      // wall's reveal then cannot flicker through it
      mats[key] = new THREE.MeshStandardMaterial({ color: c, roughness: glass ? 0.35 : 0.9, metalness: 0,
        side: box ? THREE.FrontSide : THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: back ? 1 : 0, polygonOffsetUnits: 1 });
    }
    return mats[key];
  };
  // A wall box that holds the corner at the wall's start shows that corner's end on the face of the wall before it, so that
  // face of the box takes the other wall's colour (solids.py gives it as start_face). Box faces: +x, -x, +y, -y, +z, -z.
  const materialOf = (s, sel) => {
    const base = matFor(s, sel), f = s.start_face;
    if (!f || s.shape !== "box") return base;
    const n = f.normal, k = Math.abs(n[0]) > Math.abs(n[1]) ? (n[0] > 0 ? 0 : 1) : (n[1] > 0 ? 2 : 3);
    const arr = [base, base, base, base, base, base];
    arr[k] = matFor({ ...s, colour: f.colour }, sel);
    return arr;
  };
  const edgeMat = new THREE.LineBasicMaterial({ color: 0x8C99A8, transparent: true, opacity: 0.55 });
  const selEdgeMat = new THREE.LineBasicMaterial({ color: INK });
  const outlineMat = new THREE.MeshBasicMaterial({ color: INK, side: THREE.BackSide });
  const outlineFrontMat = new THREE.MeshBasicMaterial({ color: INK });

  let model = null, spec = null, meshes = [], byElement = new Map(), sel = null, cutZ = Infinity, frame = null;
  let selDecor = [];

  function clear() {
    for (const m of meshes) { m.geometry.dispose(); if (m.userData.edges) m.userData.edges.geometry.dispose(); }
    for (const d of selDecor) d.geometry.dispose();
    root.clear();
    meshes = []; byElement = new Map(); selDecor = [];
  }
  function build() {
    clear();
    const joined = new Map();     // walls and slabs: one set of edges per element, the outline of all its boxes
    for (const s of model.solids) {
      const g = s.shape === "box" ? boxGeom(s) : prismGeom(s);
      const m = new THREE.Mesh(g, materialOf(s, false));
      const zs = s.shape === "box" ? [s.min[2], s.max[2]] : [...s.base.map(p => p[2]), ...s.base.map(p => p[2] + s.extrude[2])];
      // a floor band belongs to the floor above it: it is hidden with that floor's slab
      const minZ = s.kind === "band" ? (Math.min(...zs) + Math.max(...zs)) / 2 : Math.min(...zs);
      m.userData = { kind: s.kind, element: s.element, storey: s.storey, solid: s, minZ };
      m.castShadow = s.kind !== "context";
      m.receiveShadow = true;
      if ((s.kind === "wall" || s.kind === "slab") && s.shape === "box") {
        const key = s.kind + "|" + s.element;
        if (!joined.has(key)) joined.set(key, []);
        joined.get(key).push(m);
      } else if (s.kind !== "context") {
        const e = new THREE.LineSegments(new THREE.EdgesGeometry(g, 25), edgeMat);
        e.raycast = () => {};
        m.add(e);
        m.userData.edges = e;
      }
      root.add(m);
      meshes.push(m);
      if (!byElement.has(s.element)) byElement.set(s.element, []);
      byElement.get(s.element).push(m);
    }
    for (const ms of joined.values()) {
      // the edges hang on the lowest box, so they move with a dragged wall and hide with its storey
      const host = ms.reduce((a, b) => (b.userData.minZ < a.userData.minZ ? b : a));
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(unionEdges(ms.map(m => m.userData.solid)), 3));
      const e = new THREE.LineSegments(g, edgeMat);
      e.raycast = () => {};
      host.add(e);
      host.userData.edges = e;
    }
    applyCut();
    paintSelection();
  }
  function fitFrame() {
    const b = opt.bounds || model.bounds;
    const c = new THREE.Vector3((b[0][0] + b[1][0]) / 2, (b[0][2] + b[1][2]) / 2, -(b[0][1] + b[1][1]) / 2);
    const size = new THREE.Vector3(b[1][0] - b[0][0], b[1][2] - b[0][2], b[1][1] - b[0][1]);
    const r = size.length() / 2;
    frame = { c, r, minY: b[0][2] };
    if (ground) { ground.geometry.dispose(); scene.remove(ground); }
    ground = new THREE.Mesh(new THREE.CircleGeometry(r * 6, 64), new THREE.MeshStandardMaterial({ color: 0x9db59a, roughness: 1 }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(c.x, b[0][2] - 0.02, c.z);
    ground.receiveShadow = true;
    ground.raycast = () => {};
    scene.add(ground);
    sun.position.set(c.x - r * 0.8, c.y + r * 1.6, c.z + r * 1.4);
    sun.target.position.copy(c);
    const sc = sun.shadow.camera;
    sc.left = sc.bottom = -r * 1.4; sc.right = sc.top = r * 1.4; sc.near = 0.1; sc.far = r * 6; sc.updateProjectionMatrix();
    sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.04;
  }
  function reset() {
    if (!frame) return;
    const { c, r } = frame;
    const k = (el.clientWidth < el.clientHeight ? 1.45 : 1.12) * (opt.zoom || 1);
    cam.position.set(c.x - r * 1.3 * k, c.y + r * 1.0 * k, c.z + r * 1.9 * k);
    ctl.target.copy(c);
    cam.near = r / 200; cam.far = r * 60; cam.updateProjectionMatrix();
    ctl.update();
  }

  // ------------------------------------------------ storeys above a cut are hidden, with the roof
  function applyCut() {
    for (const m of meshes) m.visible = m.userData.kind === "context" || m.userData.minZ < cutZ - 1e-4;
    if (sel && !(byElement.get(sel.element) || []).some(m => m.visible)) select(null, true);
  }
  function setCut(storeyName) {
    const st = spec && (spec.storeys || []).find(s => s.name === storeyName);
    cutZ = st ? st.elevation + st.height - (st.slab_thickness ?? 0.15) : Infinity;
    applyCut();
    paintSelection();
  }

  // ------------------------------------------------ selection
  function paintSelection() {
    for (const d of selDecor) { d.geometry.dispose(); d.removeFromParent(); }
    selDecor = [];
    for (const m of meshes) {
      const on = sel && m.userData.element === sel.element;
      m.material = materialOf(m.userData.solid, on);
      if (m.userData.edges) m.userData.edges.material = on ? selEdgeMat : edgeMat;
      if (on && m.visible && m.userData.solid.shape === "box") {
        // a heavier edge: an ink shell a little larger than the part, seen from inside
        const s = m.userData.solid, pad = 0.025;
        const sh = new THREE.Mesh(boxGeom({ min: s.min.map(v => v - pad), max: s.max.map(v => v + pad) }), outlineMat);
        sh.raycast = () => {};
        m.add(sh);
        selDecor.push(sh);
      }
    }
    // a door or window sits inside its wall, so a shell would be hidden: draw an ink frame round it on both wall faces
    const host = sel && sel.type === "opening" && (byElement.get(sel.element) || [])[0];
    if (host && host.visible) for (const g of openingFrame(sel.element)) {
      const bar = new THREE.Mesh(g, outlineFrontMat);
      bar.raycast = () => {};
      host.add(bar);
      selDecor.push(bar);
    }
  }
  function openingFrame(oid) {
    const i = openingIds(spec).indexOf(oid), o = i >= 0 ? spec.openings[i] : null;
    const w = o && (spec.walls || []).find(x => x.id === o.wall), st = w && (spec.storeys || []).find(x => x.name === w.storey);
    if (!st) return [];
    const L = len2(w.start, w.end), u = [(w.end[0] - w.start[0]) / L, (w.end[1] - w.start[1]) / L], n = [-u[1], u[0]];
    const t = w.thickness || (w.type === "ext" ? 0.23 : 0.115), bw = 0.07, z0 = st.elevation;
    const s0 = ((o.fill || {}).type === "door") ? 0 : (o.sill || 0), s1 = s0 + o.height, a0 = o.offset, a1 = o.offset + o.width;
    const ang = Math.atan2(u[1], u[0]), out = [];
    const bar = (ua, ub, va, vb, side) => {
      const g = new THREE.BoxGeometry(ub - ua, 0.012, vb - va);
      g.rotateZ(ang);
      const along = (ua + ub) / 2, across = side * (t / 2 + 0.008);
      g.translate(w.start[0] + u[0] * along + n[0] * across, w.start[1] + u[1] * along + n[1] * across, z0 + (va + vb) / 2);
      return g;
    };
    for (const side of [1, -1]) {
      out.push(bar(a0 - bw, a1 + bw, s1, s1 + bw, side), bar(a0 - bw, a0, s0, s1, side), bar(a1, a1 + bw, s0, s1, side));
      if (s0 > 0) out.push(bar(a0 - bw, a1 + bw, s0 - bw, s0, side));
    }
    return out;
  }
  function select(s, quiet) {
    sel = s && s.element ? s : null;
    paintSelection();
    if (!quiet && opt.onPick) opt.onPick(sel);
  }

  // ------------------------------------------------ picking and dragging
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  function hitAt(ev) {
    const r = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    const hits = ray.intersectObjects(meshes.filter(m => m.visible && PICKABLE.has(m.userData.kind)), false);
    return hits[0] || null;
  }
  const toWorldDir = d => new THREE.Vector3(d[0], d[1], d[2] || 0).applyQuaternion(root.quaternion);
  let down = null, drag = null;

  function startDrag(ev, hit) {
    const w = sel.type === "wall" ? (spec.walls || []).find(x => x.id === sel.element) : null;
    const ids = openingIds(spec);
    const oi = sel.type === "opening" ? ids.indexOf(sel.element) : -1;
    const o = oi >= 0 ? spec.openings[oi] : null;
    const host = o ? (spec.walls || []).find(x => x.id === o.wall) : w;
    if (!host) return false;
    const mv = wallMove(spec, host);
    const axis = sel.type === "wall" ? mv.n : mv.u;
    if (!axis) return false;
    const axisW = toWorldDir(axis).normalize();
    const p0 = hit.point.clone();
    // the drag plane holds the axis and faces the camera as much as it can
    const view = cam.position.clone().sub(p0).normalize();
    const nrm = axisW.clone().cross(view).cross(axisW).normalize();
    if (nrm.lengthSq() < 1e-6) return false;
    drag = { axisW, axis, p0, plane: new THREE.Plane().setFromNormalAndCoplanarPoint(nrm, p0), meshes: byElement.get(sel.element) || [],
             value: 0, kind: sel.type, wall: host, opening: o, words: mv, moved: false };
    if (sel.type === "wall") for (const oid of ids.filter((_, i) => spec.openings[i].wall === host.id)) drag.meshes = drag.meshes.concat(byElement.get(oid) || []);
    drag.base = drag.meshes.map(m => m.position.clone());
    ctl.enabled = false;
    canvas.setPointerCapture(ev.pointerId);
    return true;
  }
  function snapStep(ev) {
    if (ev.shiftKey || (opt.snap && !opt.snap())) return 0.001;
    return opt.units && opt.units() === "ft" ? 0.0254 : 0.05;
  }
  function moveDrag(ev) {
    const r = canvas.getBoundingClientRect();
    ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, cam);
    const p = new THREE.Vector3();
    if (!ray.ray.intersectPlane(drag.plane, p)) return;
    const raw = p.sub(drag.p0).dot(drag.axisW);
    const step = snapStep(ev);
    let v;
    if (drag.kind === "wall") v = Math.round(raw / step) * step;
    else { const off = drag.opening.offset + raw; v = Math.round(off / step) * step - drag.opening.offset; }
    v = Math.round(v * 1000) / 1000;
    drag.value = v;
    drag.moved = drag.moved || Math.abs(raw) > 0.01;
    const shift = new THREE.Vector3(drag.axis[0] * v, drag.axis[1] * v, 0);
    drag.meshes.forEach((m, i) => m.position.copy(drag.base[i]).add(shift));
    const text = opt.dragText ? opt.dragText(drag.kind === "wall"
      ? { op: "move_wall", distance: v, words: drag.words, wall: drag.wall }
      : { op: "move_opening", offset: Math.round((drag.opening.offset + v) * 1000) / 1000, was: drag.opening.offset }, step) : String(v);
    label.textContent = text;
    label.hidden = false;
    label.style.left = (ev.clientX - r.left + 14) + "px";
    label.style.top = (ev.clientY - r.top - 34) + "px";
  }
  function revert() {
    if (drag) drag.meshes.forEach((m, i) => m.position.copy(drag.base[i]));
    label.hidden = true;
  }
  function endDrag(ev) {
    const d = drag;
    drag = null;
    ctl.enabled = true;
    label.hidden = true;
    try { canvas.releasePointerCapture(ev.pointerId); } catch (e) { /* already released */ }
    if (!d.moved || Math.abs(d.value) < 0.0005) { d.meshes.forEach((m, i) => m.position.copy(d.base[i])); return; }
    const op = d.kind === "wall" ? { op: "move_wall", wall: d.wall.id, distance: d.value }
      : { op: "move_opening", opening: sel.element, offset: Math.round((d.opening.offset + d.value) * 1000) / 1000 };
    const undoPreview = () => d.meshes.forEach((m, i) => m.position.copy(d.base[i]));
    if (opt.onDragEnd) opt.onDragEnd(op, undoPreview); else undoPreview();
  }

  canvas.addEventListener("pointerdown", ev => {
    if (ev.button !== 0 && ev.pointerType === "mouse") return;
    down = { x: ev.clientX, y: ev.clientY, id: ev.pointerId };
    if (!sel || !["wall", "opening"].includes(sel.type)) return;
    const hit = hitAt(ev);
    if (hit && hit.object.userData.element === sel.element) startDrag(ev, hit);
  }, { capture: true });
  canvas.addEventListener("pointermove", ev => { if (drag) moveDrag(ev); });
  canvas.addEventListener("pointerup", ev => {
    if (drag) { endDrag(ev); down = null; return; }
    if (!down || Math.hypot(ev.clientX - down.x, ev.clientY - down.y) > 5) { down = null; return; }
    down = null;
    const hit = hitAt(ev);
    if (!hit) { select(null); return; }
    const u = hit.object.userData;
    // a sill, sunshade, canopy or steps picks its door or window; a floor band picks the floor it belongs to
    const type = u.kind === "wall" && u.element !== "roof" ? "wall" : OPENING_PARTS.has(u.kind) ? "opening"
      : (u.kind === "slab" || u.kind === "band") ? "storey" : "other";
    select({ type, element: u.element, kind: u.kind, storey: u.storey });
  });
  canvas.addEventListener("pointercancel", ev => { if (drag) { revert(); drag = null; ctl.enabled = true; } down = null; });

  function fit() {
    const w = el.clientWidth, hgt = el.clientHeight;
    if (!w || !hgt) return;
    renderer.setSize(w, hgt, false);
    cam.aspect = w / hgt; cam.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(fit);
  ro.observe(el);
  fit();
  let alive = true;
  (function loop() { if (!alive) return; ctl.update(); renderer.render(scene, cam); requestAnimationFrame(loop); })();

  return {
    setModel(m, s, keepView) {
      const first = !model;
      model = m; spec = s;
      if (first || !keepView) fitFrame();
      build();
      if (sel && !byElement.has(sel.element)) select(null);
      if (first) reset();
    },
    select(s) { select(s, true); },
    selected: () => sel,
    setCut, reset, revert,
    get dragging() { return !!drag; },
    // where a part, or a point in spec coordinates, is on screen (used by browser checks)
    screenOf(element) {
      // a point where a ray from the camera meets this part first, so a click there picks it
      const ms = (byElement.get(element) || []).filter(m => m.visible);
      const r = canvas.getBoundingClientRect();
      const size = m => { const v = new THREE.Box3().setFromObject(m).getSize(new THREE.Vector3()); return v.x * v.y + v.y * v.z + v.x * v.z; };
      for (const m of ms.sort((a, b) => size(b) - size(a))) {
        const b = new THREE.Box3().setFromObject(m);
        for (const fx of [0.5, 0.3, 0.7, 0.15, 0.85]) for (const fy of [0.5, 0.3, 0.7]) for (const fz of [0.5, 0.25, 0.75]) {
          const p = new THREE.Vector3(b.min.x + (b.max.x - b.min.x) * fx, b.min.y + (b.max.y - b.min.y) * fy, b.min.z + (b.max.z - b.min.z) * fz);
          const s = this.pointOnScreen(p, true);
          if (s.x < r.left + 4 || s.x > r.right - 4 || s.y < r.top + 4 || s.y > r.bottom - 4) continue;
          const hit = hitAt({ clientX: s.x, clientY: s.y });
          if (hit && hit.object.userData.element === element) return s;
        }
      }
      return null;
    },
    pointOnScreen(p, world) {
      const v = world ? p.clone() : root.localToWorld(new THREE.Vector3(p[0], p[1], p[2]));
      v.project(cam);
      const r = canvas.getBoundingClientRect();
      return { x: r.left + (v.x + 1) / 2 * r.width, y: r.top + (1 - v.y) / 2 * r.height };
    },
    // one frame as a PNG data URL (used for the small pictures of AI options)
    snapshot() { fit(); ctl.update(); renderer.render(scene, cam); return canvas.toDataURL("image/png"); },
    dispose(loseContext) {
      alive = false; ro.disconnect(); ctl.dispose(); clear(); renderer.dispose(); canvas.remove(); label.remove();
      for (const m of Object.values(mats)) m.dispose();
      if (loseContext) renderer.forceContextLoss();
    },
  };
}

// A still picture of a model, drawn in a hidden box of the given size. Every picture made with the same bounds has the
// same camera, so options can be compared side by side.
export function stillOf(model, spec, bounds, width = 480, height = 300) {
  const box = document.createElement("div");
  box.style.cssText = `position:fixed;left:-10000px;top:0;width:${width}px;height:${height}px`;
  document.body.append(box);
  const ed = openEditor(box, { bounds, keepBuffer: true, zoom: 0.78 });
  try {
    ed.setModel(model, spec);
    return ed.snapshot();
  } finally {
    ed.dispose(true);
    box.remove();
  }
}
