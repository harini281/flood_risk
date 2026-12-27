// A 3D river valley whose river rises with the risk level: calm in its channel at Low, full
// to its banks at Elevated, over them at High, and into the town at Severe. The sky, clouds
// and rain follow. It is an illustration of what the levels mean, never a map of real water.
import * as THREE from "three";

export interface FloodSceneHandle {
  /** 0 Low, 1 Elevated, 2 High, 3 Severe. The river moves there smoothly. */
  setLevel: (level: number) => void;
  setPlaying: (playing: boolean) => void;
  dispose: () => void;
}

const SIZE = 180;
/** Water height at each level, against banks at about 0.6. */
const WATER = [-1.25, 0.4, 1.4, 2.4];

const SKY = [
  { top: "#2f74b8", low: "#cfe6f2", fog: "#bcd6e2", sun: "#fff1d6", power: 3.0, fill: 1.25, cloud: "#ffffff", under: "#a9bfd0", water: "#1f6f8c" },
  { top: "#41688f", low: "#d8d5c4", fog: "#aebfc6", sun: "#ffe2b0", power: 2.3, fill: 1.1, cloud: "#e8ebee", under: "#7c8c9b", water: "#2b6676" },
  { top: "#2b4059", low: "#c0a48c", fog: "#87919a", sun: "#ffbf8a", power: 1.6, fill: 0.95, cloud: "#a9b0b8", under: "#4a5663", water: "#4f6258" },
  { top: "#111c2b", low: "#66717c", fog: "#4b5762", sun: "#c8d6ea", power: 0.95, fill: 0.85, cloud: "#6d7884", under: "#222c38", water: "#54533f" },
].map((s) => ({
  ...s,
  top: new THREE.Color(s.top), low: new THREE.Color(s.low), fog: new THREE.Color(s.fog), sun: new THREE.Color(s.sun),
  cloud: new THREE.Color(s.cloud), under: new THREE.Color(s.under), water: new THREE.Color(s.water),
}));

/** Repeatable random numbers, so the valley is the same on every visit. */
function randomFrom(seed: number): () => number {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash(x: number, y: number): number {
  const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return s - Math.floor(s);
}

function noise(x: number, y: number): number {
  const ix = Math.floor(x), iy = Math.floor(y);
  const fx = x - ix, fy = y - iy;
  const ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
  const a = hash(ix, iy), b = hash(ix + 1, iy), c = hash(ix, iy + 1), d = hash(ix + 1, iy + 1);
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}

function fbm(x: number, y: number): number {
  let sum = 0, amp = 0.5;
  for (let i = 0; i < 5; i++) {
    sum += amp * noise(x, y);
    x = x * 2.03 + 17.1; y = y * 2.03 + 9.2; amp *= 0.5;
  }
  return sum;
}

const smooth = (a: number, b: number, v: number) => {
  const t = Math.min(1, Math.max(0, (v - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

const riverX = (z: number) => 8 * Math.sin(z * 0.05 + 0.5) + 5 * Math.sin(z * 0.023 - 0.4) + 2;
const HALF_WIDTH = 5;

/** Distance from the middle of the river, allowing for its slant. */
function riverDistance(x: number, z: number): number {
  const slope = riverX(z + 0.5) - riverX(z - 0.5);
  return Math.abs(x - riverX(z)) / Math.sqrt(1 + slope * slope);
}

export function groundHeight(x: number, z: number): number {
  const d = riverDistance(x, z);
  const channel = -3.2 + 3.8 * smooth(HALF_WIDTH * 0.35, HALF_WIDTH + 1.4, d);
  const plain = 2.7 * smooth(HALF_WIDTH + 1, 30, d) + (fbm(x * 0.09, z * 0.09) - 0.5) * 0.9 * smooth(6, 11, d);
  const hills = smooth(24, 72, d) * (7 + 30 * fbm(x * 0.028 + 4, z * 0.028));
  const far = smooth(-28, -86, z) * smooth(9, 42, d) * 26 * fbm(x * 0.035 + 9, z * 0.035 + 3);
  return channel + plain + hills + far;
}

function buildGround(): THREE.Mesh {
  const geometry = new THREE.PlaneGeometry(SIZE, SIZE, 230, 230).rotateX(-Math.PI / 2);
  const pos = geometry.attributes.position as THREE.BufferAttribute;
  for (let i = 0; i < pos.count; i++) pos.setY(i, groundHeight(pos.getX(i), pos.getZ(i)));
  geometry.computeVertexNormals();
  const normal = geometry.attributes.normal as THREE.BufferAttribute;
  const colours = new Float32Array(pos.count * 3);
  const mud = new THREE.Color("#7b6a4d"), grass = new THREE.Color("#5f8a45"), meadow = new THREE.Color("#88a552");
  const forest = new THREE.Color("#33573a"), rock = new THREE.Color("#7f7f79"), snow = new THREE.Color("#e9eef2");
  const c = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const patch = fbm(x * 0.13, z * 0.13);
    c.copy(grass).lerp(meadow, smooth(0.35, 0.65, patch));
    c.lerp(forest, smooth(5, 13, y));
    c.lerp(rock, Math.max(smooth(0.86, 0.68, normal.getY(i)), smooth(20, 27, y + patch * 5)));
    c.lerp(snow, smooth(27, 32, y + patch * 6));
    c.lerp(mud, smooth(0.75, 0.05, y));
    c.multiplyScalar(0.86 + 0.28 * noise(x * 1.7, z * 1.7));
    c.toArray(colours, i * 3);
  }
  geometry.setAttribute("color", new THREE.BufferAttribute(colours, 3));
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1 }));
  mesh.receiveShadow = true;
  return mesh;
}

/** The ground's height as a texture, so the water knows its depth and where the shore is. */
function heightTexture(): THREE.DataTexture {
  const n = 384;
  const data = new Uint16Array(n * n);
  for (let j = 0; j < n; j++)
    for (let i = 0; i < n; i++)
      data[j * n + i] = THREE.DataUtils.toHalfFloat(groundHeight(((i + 0.5) / n - 0.5) * SIZE, ((j + 0.5) / n - 0.5) * SIZE));
  const texture = new THREE.DataTexture(data, n, n, THREE.RedFormat, THREE.HalfFloatType);
  texture.minFilter = texture.magFilter = THREE.LinearFilter;
  texture.needsUpdate = true;
  return texture;
}

const WATER_VERTEX = `
  varying vec3 vWorld;
  void main() {
    vec4 w = modelMatrix * vec4(position, 1.0);
    vWorld = w.xyz;
    gl_Position = projectionMatrix * viewMatrix * w;
  }`;

const WATER_FRAGMENT = `
  uniform sampler2D uGround; uniform float uTime, uRough, uFogNear, uFogFar;
  uniform vec3 uDeep, uSky, uHorizon, uFog, uSun, uSunDir;
  varying vec3 vWorld;
  float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float n(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y);
  }
  float waves(vec2 p) {
    float t = uTime;
    return n(p * 0.55 + vec2(0.0, -t * 0.9)) * 0.6 + n(p * 1.3 + vec2(t * 0.25, -t * 1.5)) * 0.3
         + n(p * 3.1 + vec2(-t * 0.4, -t * 2.2)) * 0.13;
  }
  void main() {
    float ground = texture2D(uGround, vWorld.xz / ${SIZE.toFixed(1)} + 0.5).r;
    float depth = vWorld.y - ground;
    if (depth < 0.0) discard;
    vec2 p = vWorld.xz;
    float e = 0.12, w0 = waves(p);
    float slope = mix(0.28, 0.85, uRough);
    vec3 normal = normalize(vec3((w0 - waves(p + vec2(e, 0.0))) / e * slope, 1.0, (w0 - waves(p + vec2(0.0, e))) / e * slope));
    vec3 view = normalize(cameraPosition - vWorld);
    float fresnel = 0.05 + 0.95 * pow(1.0 - max(dot(normal, view), 0.0), 4.0);
    vec3 bounce = reflect(-view, normal);
    vec3 sky = mix(uHorizon, uSky, clamp(bounce.y * 1.5, 0.0, 1.0));
    vec3 body = mix(uDeep * 1.5 + 0.05, uDeep * 0.62, smoothstep(0.0, 2.6, depth));
    vec3 colour = mix(body, sky, clamp(fresnel, 0.0, 0.82));
    colour += uSun * pow(max(dot(bounce, uSunDir), 0.0), 130.0) * 0.9;
    float shore = smoothstep(0.42, 0.0, depth + (n(p * 2.2 + uTime * 0.35) - 0.5) * 0.35);
    float crests = smoothstep(0.66, 0.86, w0) * uRough;
    colour = mix(colour, vec3(0.9, 0.93, 0.92) * (0.45 + 0.55 * uHorizon), clamp(shore * 0.55 + crests * 0.6, 0.0, 0.8));
    float dist = length(cameraPosition - vWorld);
    colour = mix(colour, uFog, smoothstep(uFogNear, uFogFar, dist));
    gl_FragColor = vec4(colour, smoothstep(0.0, 0.16, depth) * 0.96);
    #include <colorspace_fragment>
  }`;

function buildTown(random: () => number): THREE.Group {
  const group = new THREE.Group();
  const spots: { x: number; z: number; y: number; r: number; s: number }[] = [];
  for (let tries = 0; tries < 1600 && spots.length < 46; tries++) {
    const z = -34 + random() * 56;
    const side = random() < 0.62 ? 1 : -1;
    const x = riverX(z) + side * (HALF_WIDTH + 4 + random() * 19);
    // Keep the near left bank open: the page's words sit over it.
    if ((side < 0 && z > 4) || Math.abs(z + 6) < 3.2 || spots.some((o) => Math.hypot(o.x - x, o.z - z) < 3.5)) continue;
    const slope = riverX(z + 0.5) - riverX(z - 0.5);
    spots.push({ x, z, y: groundHeight(x, z), r: Math.atan(slope) + (random() - 0.5) * 0.35, s: 0.85 + random() * 0.4 });
  }
  const walls = new THREE.InstancedMesh(new THREE.BoxGeometry(2, 2.1, 2.5), new THREE.MeshStandardMaterial({ roughness: 0.9 }), spots.length);
  const prism = new THREE.CylinderGeometry(1.52, 1.52, 2.8, 3, 1).rotateX(Math.PI / 2).rotateZ(Math.PI).scale(1, 0.62, 1);
  const roofs = new THREE.InstancedMesh(prism, new THREE.MeshStandardMaterial({ roughness: 0.8, flatShading: true }), spots.length);
  const panes = new THREE.InstancedMesh(new THREE.BoxGeometry(2.05, 0.5, 0.42), new THREE.MeshBasicMaterial({ color: "#ffd58a" }), spots.length * 2);
  panes.name = "windows";
  const wallColours = ["#f1ece0", "#e4d3b7", "#d9e0e2", "#c9a58a", "#efe3cf"], roofColours = ["#9b4a36", "#7d3f35", "#4c5a67", "#a5603f"];
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), v = new THREE.Vector3();
  const colour = new THREE.Color();
  spots.forEach((o, i) => {
    q.setFromAxisAngle(up, o.r);
    const scale = new THREE.Vector3(o.s, o.s, o.s);
    walls.setMatrixAt(i, m.compose(v.set(o.x, o.y + 0.9 * o.s, o.z), q, scale));
    walls.setColorAt(i, colour.set(wallColours[Math.floor(random() * wallColours.length)]));
    roofs.setMatrixAt(i, m.compose(v.set(o.x, o.y + 2.4 * o.s, o.z), q, scale));
    roofs.setColorAt(i, colour.set(roofColours[Math.floor(random() * roofColours.length)]));
    [-0.6, 0.6].forEach((dz, k) => {
      const off = new THREE.Vector3(0, 0, dz * o.s).applyQuaternion(q);
      panes.setMatrixAt(i * 2 + k, m.compose(v.set(o.x + off.x, o.y + 1.35 * o.s, o.z + off.z), q, scale));
    });
  });
  walls.castShadow = walls.receiveShadow = roofs.castShadow = true;
  group.add(walls, roofs, panes);

  // A stone bridge across the river, with its road.
  const stone = new THREE.MeshStandardMaterial({ color: "#a79f92", roughness: 0.95 });
  const bridge = new THREE.Group();
  const deck = new THREE.Mesh(new THREE.BoxGeometry(23, 0.55, 2.8), stone);
  deck.position.y = 3.1;
  bridge.add(deck);
  for (const z of [-1.3, 1.3]) {
    const rail = new THREE.Mesh(new THREE.BoxGeometry(23, 0.5, 0.22), stone);
    rail.position.set(0, 3.6, z);
    bridge.add(rail);
  }
  for (const x of [-7.4, -2.6, 2.6, 7.4]) {
    const pier = new THREE.Mesh(new THREE.BoxGeometry(0.95, 6.4, 2.5), stone);
    pier.position.set(x, -0.1, 0);
    bridge.add(pier);
  }
  bridge.position.set(riverX(-6), 0, -6);
  bridge.rotation.y = Math.atan(riverX(-5.5) - riverX(-6.5));
  bridge.traverse((o) => { o.castShadow = true; o.receiveShadow = true; });
  group.add(bridge);
  return group;
}

function buildTrees(random: () => number): THREE.Group {
  const spots: number[][] = [];
  for (let tries = 0; tries < 9000 && spots.length < 950; tries++) {
    const x = (random() - 0.5) * SIZE * 0.92, z = (random() - 0.5) * SIZE * 0.92;
    const d = riverDistance(x, z), y = groundHeight(x, z);
    if (d < 9 || y > 21 || fbm(x * 0.07 + 30, z * 0.07) < (d < 30 ? 0.56 : 0.38)) continue;
    spots.push([x, y, z, 0.7 + random() * 0.8, random()]);
  }
  const group = new THREE.Group();
  const leaf = new THREE.MeshStandardMaterial({ roughness: 1, flatShading: true });
  const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.12, 0.17, 0.9, 5), new THREE.MeshStandardMaterial({ color: "#5b4632" }), spots.length);
  const lower = new THREE.InstancedMesh(new THREE.ConeGeometry(1.05, 2.1, 7), leaf, spots.length);
  const upper = new THREE.InstancedMesh(new THREE.ConeGeometry(0.74, 1.8, 7), leaf, spots.length);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), v = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), s = new THREE.Vector3();
  const colour = new THREE.Color();
  spots.forEach(([x, y, z, size, tone], i) => {
    q.setFromAxisAngle(up, tone * 6);
    s.setScalar(size);
    trunk.setMatrixAt(i, m.compose(v.set(x, y + 0.35 * size, z), q, s));
    lower.setMatrixAt(i, m.compose(v.set(x, y + 1.7 * size, z), q, s));
    upper.setMatrixAt(i, m.compose(v.set(x, y + 2.8 * size, z), q, s));
    colour.setHSL(0.29 + tone * 0.07, 0.34, 0.2 + tone * 0.1);
    lower.setColorAt(i, colour);
    upper.setColorAt(i, colour.offsetHSL(0, 0, 0.035));
  });
  lower.castShadow = upper.castShadow = true;
  group.add(trunk, lower, upper);
  return group;
}

/** A soft, lumpy puff, drawn once and shared by every cloud. */
function puffTexture(): THREE.DataTexture {
  const n = 128;
  const data = new Uint8Array(n * n * 4);
  for (let j = 0; j < n; j++)
    for (let i = 0; i < n; i++) {
      const x = (i / n) * 2 - 1, y = (j / n) * 2 - 1;
      const edge = 1 - Math.hypot(x, y) - (fbm(i * 0.055, j * 0.055) - 0.5) * 0.95;
      const k = (j * n + i) * 4;
      data[k] = data[k + 1] = data[k + 2] = 255;
      data[k + 3] = 255 * smooth(0.02, 0.62, edge) * smooth(1, 0.72, Math.hypot(x, y));
    }
  const texture = new THREE.DataTexture(data, n, n);
  texture.magFilter = texture.minFilter = THREE.LinearFilter;
  texture.needsUpdate = true;
  return texture;
}

const CLOUD_VERTEX = `
  attribute vec3 aCentre; attribute vec4 aLook; // size, turn, height in the cloud, order it appears
  uniform float uTime, uCover;
  varying vec2 vUv; varying float vShade, vAlpha;
  void main() {
    vec3 centre = aCentre;
    centre.x = mod(centre.x + uTime * (0.55 + uCover * 0.5) + 120.0, 240.0) - 120.0;
    float show = smoothstep(aLook.w - 0.12, aLook.w + 0.12, uCover);
    float c = cos(aLook.y), s = sin(aLook.y);
    vec2 corner = mat2(c, s, -s, c) * position.xy * aLook.x * (0.7 + 0.3 * show);
    vec4 view = viewMatrix * vec4(centre, 1.0);
    view.xy += corner * vec2(1.35, 0.9);
    vUv = uv;
    vShade = clamp(aLook.z + position.y * c * 0.75, 0.0, 1.0);
    vAlpha = show * smoothstep(120.0, 92.0, abs(centre.x));
    gl_Position = projectionMatrix * view;
  }`;

const CLOUD_FRAGMENT = `
  uniform sampler2D uPuff; uniform vec3 uTop, uUnder; uniform float uFlash;
  varying vec2 vUv; varying float vShade, vAlpha;
  void main() {
    float a = texture2D(uPuff, vUv).a * vAlpha * 0.78;
    if (a < 0.008) discard;
    gl_FragColor = vec4(mix(uUnder, uTop, vShade) + uFlash * vec3(0.32, 0.36, 0.45), a);
    #include <colorspace_fragment>
  }`;

function buildClouds(random: () => number, material: THREE.ShaderMaterial): THREE.Mesh {
  const puffs: number[][] = [];
  for (let c = 0; c < 34; c++) {
    const x = (random() - 0.5) * 240, z = -84 + random() * 58, y = 19 + random() * 7 + (-z - 26) * 0.12;
    const wide = 8 + random() * 11, order = c < 9 ? 0.0 : 0.14 + (c / 34) * 0.8;
    for (let p = 0; p < 15; p++) {
      const t = random() * 2 - 1, lift = random() * (1 - t * t);
      puffs.push([x + t * wide, y + lift * 6.5, z + (random() - 0.5) * 8, (8 + random() * 7) * (1 - 0.35 * t * t), random() * 6.28, 0.25 + lift * 0.75, order]);
    }
  }
  puffs.sort((a, b) => a[2] - b[2]);
  const geometry = new THREE.InstancedBufferGeometry();
  const quad = new THREE.PlaneGeometry(1, 1);
  geometry.index = quad.index;
  geometry.setAttribute("position", quad.attributes.position);
  geometry.setAttribute("uv", quad.attributes.uv);
  geometry.setAttribute("aCentre", new THREE.InstancedBufferAttribute(new Float32Array(puffs.flatMap((p) => p.slice(0, 3))), 3));
  geometry.setAttribute("aLook", new THREE.InstancedBufferAttribute(new Float32Array(puffs.flatMap((p) => p.slice(3))), 4));
  geometry.instanceCount = puffs.length;
  const mesh = new THREE.Mesh(geometry, material);
  mesh.frustumCulled = false;
  mesh.renderOrder = 3;
  return mesh;
}

function buildRain(random: () => number, material: THREE.ShaderMaterial): THREE.LineSegments {
  const drops = 5200;
  const position = new Float32Array(drops * 6), tail = new Float32Array(drops * 2), order = new Float32Array(drops * 2);
  for (let i = 0; i < drops; i++) {
    const x = (random() - 0.5) * 95, y = random() * 34, z = -38 + random() * 76, o = random();
    position.set([x, y, z, x, y, z], i * 6);
    tail.set([0, 1], i * 2);
    order.set([o, o], i * 2);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(position, 3));
  geometry.setAttribute("aTail", new THREE.BufferAttribute(tail, 1));
  geometry.setAttribute("aOrder", new THREE.BufferAttribute(order, 1));
  const lines = new THREE.LineSegments(geometry, material);
  lines.frustumCulled = false;
  lines.renderOrder = 4;
  return lines;
}

/** Draws the scene into the canvas. Throws if the browser has no WebGL. */
export function createFloodScene(canvas: HTMLCanvasElement, options: { level?: number; still?: boolean } = {}): FloodSceneHandle {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
  const random = randomFrom(20);
  const scene = new THREE.Scene();
  const fog = new THREE.Fog("#bcd6e2", 45, 150);
  scene.fog = fog;
  const camera = new THREE.PerspectiveCamera(42, 1, 0.5, 400);

  const sunDirection = new THREE.Vector3(-0.55, 0.62, -0.42).normalize();
  const sun = new THREE.DirectionalLight("#ffffff", 3);
  sun.position.copy(sunDirection).multiplyScalar(90);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.bias = -0.0006;
  sun.shadow.normalBias = 0.12;
  Object.assign(sun.shadow.camera, { left: -52, right: 52, top: 52, bottom: -52, near: 10, far: 190 });
  const fill = new THREE.HemisphereLight("#dcecf7", "#5a5a48", 1.2);
  scene.add(sun, fill, buildGround(), buildTown(random), buildTrees(random));

  const skyMaterial = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    uniforms: { uTop: { value: new THREE.Color() }, uLow: { value: new THREE.Color() }, uFlash: { value: 0 } },
    vertexShader: "varying vec3 vDir; void main() { vDir = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `uniform vec3 uTop, uLow; uniform float uFlash; varying vec3 vDir;
      void main() { float h = max(normalize(vDir).y, 0.0);
        gl_FragColor = vec4(mix(uLow, uTop, pow(smoothstep(0.0, 0.5, h), 0.75)) + uFlash * 0.12, 1.0);
        #include <colorspace_fragment>
      }`,
  });
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(220, 32, 16), skyMaterial));

  const waterMaterial = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: {
      uGround: { value: heightTexture() }, uTime: { value: 0 }, uRough: { value: 0 }, uFogNear: { value: 45 }, uFogFar: { value: 150 },
      uDeep: { value: new THREE.Color() }, uSky: { value: new THREE.Color() }, uHorizon: { value: new THREE.Color() },
      uFog: { value: new THREE.Color() }, uSun: { value: new THREE.Color() }, uSunDir: { value: sunDirection },
    },
    vertexShader: WATER_VERTEX, fragmentShader: WATER_FRAGMENT,
  });
  const water = new THREE.Mesh(new THREE.PlaneGeometry(SIZE, SIZE).rotateX(-Math.PI / 2), waterMaterial);
  water.renderOrder = 1;
  scene.add(water);

  const cloudMaterial = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: {
      uPuff: { value: puffTexture() }, uTime: { value: 0 }, uCover: { value: 0 }, uFlash: { value: 0 },
      uTop: { value: new THREE.Color() }, uUnder: { value: new THREE.Color() },
    },
    vertexShader: CLOUD_VERTEX, fragmentShader: CLOUD_FRAGMENT,
  });
  scene.add(buildClouds(random, cloudMaterial));

  const rainMaterial = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: { uTime: { value: 0 }, uAmount: { value: 0 } },
    vertexShader: `attribute float aTail, aOrder; uniform float uTime, uAmount; varying float vAlpha;
      void main() { vec3 p = position;
        p.y = mod(p.y - uTime * (27.0 + aOrder * 9.0), 34.0) - 2.0;
        p += aTail * vec3(0.14, 0.95 + uAmount * 0.5, 0.0);
        p.x -= p.y * 0.12;
        vAlpha = step(aOrder, uAmount) * mix(0.34, 0.05, aTail);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0); }`,
    fragmentShader: "varying float vAlpha; void main() { if (vAlpha < 0.01) discard; gl_FragColor = vec4(0.82, 0.88, 0.94, vAlpha); }",
  });
  scene.add(buildRain(random, rainMaterial));

  let goal = Math.min(3, Math.max(0, options.level ?? 0));
  let now = goal, time = 40, playing = !options.still, visible = true, frame = 0, last = 0, nextFlash = 45, flash = 0;
  const mix = new THREE.Color();

  function apply() {
    const i = Math.min(2, Math.floor(now)), t = now - i;
    const a = SKY[i], b = SKY[i + 1];
    const between = (k: "top" | "low" | "fog" | "sun" | "cloud" | "under" | "water") => mix.copy(a[k]).lerp(b[k], t);
    const number = (x: number, y: number) => x + (y - x) * t;
    skyMaterial.uniforms.uTop.value.copy(between("top"));
    waterMaterial.uniforms.uSky.value.copy(mix);
    skyMaterial.uniforms.uLow.value.copy(between("low"));
    waterMaterial.uniforms.uHorizon.value.copy(mix);
    fog.color.copy(between("fog"));
    waterMaterial.uniforms.uFog.value.copy(mix);
    sun.color.copy(between("sun"));
    sun.intensity = number(a.power, b.power) + flash * 1.4;
    waterMaterial.uniforms.uSun.value.copy(mix).multiplyScalar(sun.intensity / 3);
    fill.intensity = number(a.fill, b.fill);
    waterMaterial.uniforms.uDeep.value.copy(between("water"));
    cloudMaterial.uniforms.uTop.value.copy(between("cloud"));
    cloudMaterial.uniforms.uUnder.value.copy(between("under"));
    fog.near = waterMaterial.uniforms.uFogNear.value = 48 - now * 7;
    fog.far = waterMaterial.uniforms.uFogFar.value = 158 - now * 13;
    waterMaterial.uniforms.uRough.value = Math.max(0, (now - 0.6) / 2.4);
    cloudMaterial.uniforms.uCover.value = 0.1 + now * 0.31;
    rainMaterial.uniforms.uAmount.value = Math.max(0, (now - 0.55) / 2.45);
    cloudMaterial.uniforms.uFlash.value = skyMaterial.uniforms.uFlash.value = flash;
    water.position.y = number(WATER[i], WATER[i + 1]) + Math.sin(time * 0.9) * 0.04;
    for (const m of [waterMaterial, cloudMaterial, rainMaterial]) m.uniforms.uTime.value = time;
  }

  function resize() {
    const w = canvas.clientWidth || 1, h = canvas.clientHeight || 1;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, w < 700 ? 2 : 1.6));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const narrow = camera.aspect < 1.1;
    camera.fov = narrow ? 58 : camera.aspect > 3 ? 27 : 42;
    camera.updateProjectionMatrix();
  }

  function draw() {
    const narrow = camera.aspect < 1.1;
    const sway = options.still ? 0 : Math.sin(time * 0.07) * 2.2;
    // The river sits right of centre on wide screens, leaving room for words on the left.
    camera.position.set((narrow ? 5 : 1) + sway, 14.5, 45);
    camera.lookAt((narrow ? 7 : -5.5) + sway * 0.35, narrow ? 7.5 : camera.aspect > 3 ? 7 : 8.6, -12);
    apply();
    renderer.render(scene, camera);
  }

  function step(at: number) {
    frame = 0;
    const dt = Math.min(0.05, (at - last) / 1000 || 0.016);
    last = at;
    time += dt;
    now += Math.sign(goal - now) * Math.min(Math.abs(goal - now), dt * 0.55);
    // At Severe, a slow glow inside the clouds now and then: never a fast flash.
    if (now > 2.6 && time > nextFlash) { flash = 1; nextFlash = time + 9 + random() * 7; }
    flash = Math.max(0, flash - dt * 1.1);
    draw();
    run();
  }

  function run() {
    if (!frame && playing && visible && !document.hidden) frame = requestAnimationFrame(step);
  }

  const resizer = new ResizeObserver(() => { resize(); draw(); });
  resizer.observe(canvas);
  const watcher = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; last = performance.now(); run(); });
  watcher.observe(canvas);
  const onVisibility = () => { last = performance.now(); run(); };
  document.addEventListener("visibilitychange", onVisibility);
  resize();
  draw();
  run();

  return {
    setLevel(level) {
      goal = Math.min(3, Math.max(0, level));
      if (!playing) { now = goal; draw(); }
    },
    setPlaying(next) {
      playing = next;
      last = performance.now();
      if (!next) { now = goal; draw(); }
      run();
    },
    dispose() {
      cancelAnimationFrame(frame);
      playing = false;
      resizer.disconnect();
      watcher.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      scene.traverse((o) => {
        const mesh = o as THREE.Mesh;
        mesh.geometry?.dispose();
        for (const m of [mesh.material].flat()) m?.dispose();
      });
      waterMaterial.uniforms.uGround.value.dispose();
      cloudMaterial.uniforms.uPuff.value.dispose();
      renderer.dispose();
    },
  };
}
