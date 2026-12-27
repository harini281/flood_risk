// Real ground shape around a point, from the public AWS terrain tiles (Terrarium encoding).
// Used only by the simulation: scores and depths always use USGS ground heights.
const ZOOM = 14; // about 7 to 9 m per pixel in the lower 48 states
export const SIZE = 160; // pixels across the model
const FT = 3.28084;

export interface Terrain {
  /** Ground height in feet, row by row from the north west corner. */
  heights: Float32Array;
  size: number;
  /** Width of the model in feet. */
  widthFt: number;
  /** Ground height at the property, in the middle. */
  homeFt: number;
}

export const decode = (r: number, g: number, b: number) => (r * 256 + g + b / 256 - 32768) * FT;

/** Where a point falls in the world's grid of pixels at this zoom. */
export function worldPixel(lat: number, lon: number, zoom = ZOOM): [number, number] {
  const n = 256 * 2 ** zoom;
  const s = Math.sin((lat * Math.PI) / 180);
  return [((lon + 180) / 360) * n, (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n];
}

/** Share of the ground, 0 to 1, that is lower than a flat water surface at this height. */
export function shareUnder(heights: Float32Array, waterFt: number): number {
  let n = 0;
  for (const h of heights) if (h < waterFt) n++;
  return n / heights.length;
}

async function tile(x: number, y: number): Promise<ImageBitmap> {
  const r = await fetch(`https://s3.amazonaws.com/elevation-tiles-prod/terrarium/${ZOOM}/${x}/${y}.png`);
  if (!r.ok) throw new Error("terrain tile missing");
  // Colours carry heights here, so the browser must not adjust them.
  return createImageBitmap(await r.blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
}

export async function loadTerrain(lat: number, lon: number): Promise<Terrain> {
  const [px, py] = worldPixel(lat, lon);
  const left = Math.round(px) - SIZE / 2;
  const top = Math.round(py) - SIZE / 2;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIZE;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  if (!ctx) throw new Error("no canvas");
  const jobs: Promise<void>[] = [];
  for (let tx = Math.floor(left / 256); tx <= Math.floor((left + SIZE - 1) / 256); tx++)
    for (let ty = Math.floor(top / 256); ty <= Math.floor((top + SIZE - 1) / 256); ty++)
      jobs.push(tile(tx, ty).then((img) => ctx.drawImage(img, tx * 256 - left, ty * 256 - top)));
  await Promise.all(jobs);
  const { data } = ctx.getImageData(0, 0, SIZE, SIZE);
  const heights = new Float32Array(SIZE * SIZE);
  for (let i = 0; i < heights.length; i++) heights[i] = decode(data[i * 4], data[i * 4 + 1], data[i * 4 + 2]);
  const metresPerPixel = (40075016.7 * Math.cos((lat * Math.PI) / 180)) / (256 * 2 ** ZOOM);
  return { heights, size: SIZE, widthFt: SIZE * metresPerPixel * FT, homeFt: heights[(SIZE / 2) * SIZE + SIZE / 2] };
}
