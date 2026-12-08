// Orbit viewer for the built GLB model.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

export async function openViewer(el, url) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  el.prepend(renderer.domElement);
  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(40, 1, 0.1, 20000);
  const ctl = new OrbitControls(cam, renderer.domElement);
  ctl.enableDamping = true;
  ctl.maxPolarAngle = Math.PI / 2 - 0.02;
  scene.add(new THREE.HemisphereLight(0xdfeaf2, 0x86998c, 1.5));
  const sun = new THREE.DirectionalLight(0xffffff, 2.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  scene.add(sun, sun.target);

  const gltf = await new GLTFLoader().loadAsync(url);
  const model = gltf.scene;
  model.traverse(o => {
    if (!o.isMesh) return;
    o.castShadow = o.receiveShadow = true;
    const m = o.material;
    // Steel is very metallic in the Blender materials. With no environment map here it would look black.
    if (m && m.metalness > 0.5) m.metalness = 0.25;
    if (m && m.transmission > 0) { m.transmission = 0; m.transparent = true; m.opacity = 0.35; m.roughness = 0.05; m.depthWrite = false; }
  });
  scene.add(model);
  // Frame on the structure only. River, approach roads and the paved apron carry kind "context"
  // and would make a bridge look like a sliver if they were counted.
  model.updateMatrixWorld(true);
  const box = new THREE.Box3();
  model.traverse(o => {
    if (!o.isMesh) return;
    const kind = (o.userData && o.userData.kind) || (o.parent && o.parent.userData && o.parent.userData.kind);
    if (kind === "context" || kind === "ground") return;
    box.expandByObject(o);
  });
  if (box.isEmpty()) box.setFromObject(model);
  const size = box.getSize(new THREE.Vector3()), c = box.getCenter(new THREE.Vector3());
  const r = size.length() / 2;
  const groundM = new THREE.Mesh(new THREE.CircleGeometry(r * 6, 64), new THREE.MeshStandardMaterial({ color: 0x9db59a, roughness: 1 }));
  groundM.rotation.x = -Math.PI / 2;
  groundM.position.set(c.x, box.min.y - 0.02, c.z);
  groundM.receiveShadow = true;
  scene.add(groundM);
  sun.position.set(c.x - r * 0.8, box.max.y + r * 1.2, c.z + r * 1.4);
  sun.target.position.copy(c);
  const s = sun.shadow.camera;
  s.left = s.bottom = -r * 1.3; s.right = s.top = r * 1.3; s.near = 0.1; s.far = r * 6; s.updateProjectionMatrix();
  sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.06;

  function reset() {
    cam.position.set(c.x - r * 1.5, c.y + r * 0.9, c.z + r * 2.0);
    ctl.target.copy(c);
    cam.near = r / 200; cam.far = r * 60; cam.updateProjectionMatrix();
    ctl.update();
  }
  function fit() {
    const w = el.clientWidth, hgt = el.clientHeight;
    renderer.setSize(w, hgt, false);
    cam.aspect = w / hgt; cam.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(fit);
  ro.observe(el);
  fit(); reset();
  let alive = true;
  (function loop() { if (!alive) return; ctl.update(); renderer.render(scene, cam); requestAnimationFrame(loop); })();
  return {
    reset,
    dispose() { alive = false; ro.disconnect(); ctl.dispose(); renderer.dispose(); renderer.domElement.remove(); },
  };
}
