// A 3D model of the real ground around a property, with a flat water surface to raise.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Terrain } from "./terrain";

const WIDTH = 10; // scene units across the model

/** Height is stretched so gentle ground can be seen; the page states the factor. */
export function stretchFor(t: Terrain): number {
  let low = Infinity;
  let high = -Infinity;
  for (const h of t.heights) {
    if (h < low) low = h;
    if (h > high) high = h;
  }
  const natural = (high - low) / t.widthFt;
  return Math.min(12, Math.max(1, Math.round(0.14 / Math.max(natural, 0.001))));
}

export interface TerrainHandle { setWater: (aboveHomeFt: number) => void; dispose: () => void }

export function createTerrainScene(canvas: HTMLCanvasElement, t: Terrain, stretch: number): TerrainHandle {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#0a1424");
  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
  camera.position.set(0, 6.6, 9.4);
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  controls.enableZoom = false; // the wheel keeps scrolling the page
  controls.minPolarAngle = 0.25;
  controls.maxPolarAngle = 1.42;
  scene.add(new THREE.HemisphereLight("#dcecff", "#1b2a3d", 1.5));
  const sun = new THREE.DirectionalLight("#fff3dc", 2.4);
  sun.position.set(-6, 7, -3);
  scene.add(sun);

  const unit = (WIDTH / t.widthFt) * stretch;
  const y = (ft: number) => (ft - t.homeFt) * unit;
  const n = t.size;
  const ground = new THREE.PlaneGeometry(WIDTH, WIDTH, n - 1, n - 1).rotateX(-Math.PI / 2);
  const pos = ground.attributes.position as THREE.BufferAttribute;
  const colours = new Float32Array(pos.count * 3);
  const c = new THREE.Color();
  let low = Infinity;
  let high = -Infinity;
  for (const h of t.heights) {
    low = Math.min(low, h);
    high = Math.max(high, h);
  }
  const stops = ["#3f6b4a", "#7f9a5b", "#b9a878", "#e6dfd0"].map((s) => new THREE.Color(s));
  for (let i = 0; i < pos.count; i++) {
    pos.setY(i, y(t.heights[i]));
    const at = ((t.heights[i] - low) / Math.max(high - low, 0.1)) * (stops.length - 1);
    const k = Math.min(stops.length - 2, Math.floor(at));
    c.copy(stops[k]).lerp(stops[k + 1], at - k).toArray(colours, i * 3);
  }
  ground.setAttribute("color", new THREE.BufferAttribute(colours, 3));
  ground.computeVertexNormals();
  scene.add(new THREE.Mesh(ground, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95, side: THREE.DoubleSide })));

  const water = new THREE.Mesh(
    new THREE.PlaneGeometry(WIDTH, WIDTH).rotateX(-Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: "#2aa7e8", transparent: true, opacity: 0.68, roughness: 0.15, metalness: 0.1, depthWrite: false }),
  );
  water.visible = false;
  scene.add(water);

  // A marker, not to scale: a pin that stays visible above the water.
  const pin = new THREE.Group();
  const pinColour = new THREE.MeshStandardMaterial({ color: "#ff8a3d", emissive: "#a83c00", emissiveIntensity: 0.5 });
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 1, 10), pinColour);
  stem.position.y = 0.5;
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.13, 24, 16), pinColour);
  head.position.y = 1.05;
  pin.add(stem, head);
  scene.add(pin);

  const draw = () => renderer.render(scene, camera);
  controls.addEventListener("change", draw);
  const fit = () => {
    const { clientWidth: w, clientHeight: h } = canvas;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    draw();
  };
  const watch = new ResizeObserver(fit);
  watch.observe(canvas);
  fit();

  return {
    setWater(ft) {
      water.visible = ft > 0;
      water.position.y = y(t.homeFt + ft);
      draw();
    },
    dispose() {
      watch.disconnect();
      controls.dispose();
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry.dispose();
          (o.material as THREE.Material).dispose();
        }
      });
      renderer.dispose();
    },
  };
}
