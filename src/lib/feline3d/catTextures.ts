import * as THREE from 'three';

let cachedIrisTexture: THREE.CanvasTexture | null = null;
let cachedNoseBumpTexture: THREE.CanvasTexture | null = null;
let cachedFurMicroBumpTexture: THREE.CanvasTexture | null = null;

function hash2d(ix: number, iy: number, seed = 17): number {
  const n = Math.sin(ix * 127.1 + iy * 311.7 + seed * 74.7) * 43758.5453123;
  return n - Math.floor(n);
}

/**
 * Generates an iconic British Shorthair deep copper-amber radial-fiber iris
 * texture (512x512) with limbal ring, wavy collarette fibers, stroma crypts,
 * and subtle top eyelid ambient occlusion shading.
 */
export function getFelineIrisTexture(): THREE.CanvasTexture {
  if (cachedIrisTexture) return cachedIrisTexture;

  const size = 512;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');

  if (ctx) {
    const cx = size / 2;
    const cy = size / 2;
    const radius = size * 0.488;

    ctx.fillStyle = '#2a1207';
    ctx.fillRect(0, 0, size, size);

    // Warm translucent scleral rim -> deep limbal charcoal-bronze -> burnt copper -> amber gold
    const bgGrad = ctx.createRadialGradient(cx, cy, radius * 0.08, cx, cy, radius);
    bgGrad.addColorStop(0.0, '#f8be4a');
    bgGrad.addColorStop(0.24, '#e98b1e');
    bgGrad.addColorStop(0.56, '#c75811');
    bgGrad.addColorStop(0.84, '#7d2f0a');
    bgGrad.addColorStop(0.95, '#3b1506');
    bgGrad.addColorStop(1.0, '#180c06');

    ctx.fillStyle = bgGrad;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();

    // Fine organic radial iris stroma fibers (dense multilayered filaments)
    const fiberCount = 420;
    for (let i = 0; i < fiberCount; i++) {
      const angle = (i / fiberCount) * Math.PI * 2 + (hash2d(i, 3, 11) - 0.5) * 0.018;
      const rInner = radius * (0.12 + hash2d(i, 7, 19) * 0.14);
      const rOuter = radius * (0.76 + hash2d(i, 13, 29) * 0.19);
      const midR = (rInner + rOuter) * 0.52;
      const wave = (hash2d(i, 21, 37) - 0.5) * 0.06;

      const x1 = cx + Math.cos(angle) * rInner;
      const y1 = cy + Math.sin(angle) * rInner;
      const xMid = cx + Math.cos(angle + wave) * midR;
      const yMid = cy + Math.sin(angle + wave) * midR;
      const x2 = cx + Math.cos(angle + wave * 0.4) * rOuter;
      const y2 = cy + Math.sin(angle + wave * 0.4) * rOuter;

      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.quadraticCurveTo(xMid, yMid, x2, y2);

      const tone = hash2d(i, 41, 53);
      if (tone > 0.62) {
        ctx.strokeStyle = 'rgba(255, 212, 116, 0.34)';
      } else if (tone > 0.3) {
        ctx.strokeStyle = 'rgba(214, 108, 22, 0.30)';
      } else {
        ctx.strokeStyle = 'rgba(72, 24, 6, 0.30)';
      }
      ctx.lineWidth = 0.75 + hash2d(i, 59, 61) * 1.4;
      ctx.stroke();
    }

    // Subtle iris pigment flecks (micro-freckles characteristic of copper eyes)
    for (let i = 0; i < 65; i++) {
      const a = hash2d(i, 83, 97) * Math.PI * 2;
      const rr = radius * (0.28 + hash2d(i, 89, 101) * 0.56);
      const px = cx + Math.cos(a) * rr;
      const py = cy + Math.sin(a) * rr;
      ctx.fillStyle =
        i % 3 === 0 ? 'rgba(92, 34, 8, 0.36)' : 'rgba(255, 222, 140, 0.25)';
      ctx.beginPath();
      ctx.arc(px, py, 1.0 + hash2d(i, 91, 103) * 2.1, 0, Math.PI * 2);
      ctx.fill();
    }

    // Golden collarette ring around pupil zone + subtle central tapetum depth
    const collarette = ctx.createRadialGradient(
      cx,
      cy,
      radius * 0.14,
      cx,
      cy,
      radius * 0.44
    );
    collarette.addColorStop(0.0, 'rgba(255, 224, 132, 0.56)');
    collarette.addColorStop(0.55, 'rgba(244, 148, 36, 0.28)');
    collarette.addColorStop(1.0, 'rgba(180, 74, 12, 0)');
    ctx.fillStyle = collarette;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.46, 0, Math.PI * 2);
    ctx.fill();

    // Fine scalloped iris sphincter zone around vertical pupil axis
    const pupilHalo = ctx.createRadialGradient(cx, cy, radius * 0.04, cx, cy, radius * 0.24);
    pupilHalo.addColorStop(0.0, 'rgba(42, 16, 4, 0.65)');
    pupilHalo.addColorStop(0.5, 'rgba(192, 92, 14, 0.25)');
    pupilHalo.addColorStop(1.0, 'rgba(0, 0, 0, 0)');
    ctx.fillStyle = pupilHalo;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.24, 0, Math.PI * 2);
    ctx.fill();

    // Soft upper eyelid ambient shadow at top arc for natural ocular depth
    const lidShadow = ctx.createLinearGradient(0, cy - radius, 0, cy + radius * 0.15);
    lidShadow.addColorStop(0.0, 'rgba(14, 10, 8, 0.58)');
    lidShadow.addColorStop(0.32, 'rgba(14, 10, 8, 0.18)');
    lidShadow.addColorStop(1.0, 'rgba(14, 10, 8, 0)');
    ctx.fillStyle = lidShadow;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();

    // Outer limbal ring bevel
    const limbus = ctx.createRadialGradient(cx, cy, radius * 0.78, cx, cy, radius);
    limbus.addColorStop(0.0, 'rgba(24, 12, 8, 0)');
    limbus.addColorStop(0.7, 'rgba(34, 16, 10, 0.52)');
    limbus.addColorStop(1.0, 'rgba(16, 10, 8, 0.94)');
    ctx.fillStyle = limbus;
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.fill();
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  cachedIrisTexture = texture;
  return texture;
}

/**
 * Generates an organic cellular pebbled skin bump texture (128x128)
 * representing the papillary epidermis of a cat's nasal rhinarium leather.
 */
export function getNoseLeatherBumpTexture(): THREE.CanvasTexture {
  if (cachedNoseBumpTexture) return cachedNoseBumpTexture;

  const size = 128;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');

  if (ctx) {
    const img = ctx.createImageData(size, size);
    const data = img.data;
    const grid = 14;

    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const gx = (x / size) * grid;
        const gy = (y / size) * grid;
        const ix = Math.floor(gx);
        const iy = Math.floor(gy);

        let d1 = 999;
        let d2 = 999;
        for (let oy = -1; oy <= 1; oy++) {
          for (let ox = -1; ox <= 1; ox++) {
            const cx = ((ix + ox) % grid + grid) % grid;
            const cy = ((iy + oy) % grid + grid) % grid;
            const fx = ix + ox + 0.18 + hash2d(cx, cy, 41) * 0.64;
            const fy = iy + oy + 0.18 + hash2d(cx, cy, 73) * 0.64;
            const dx = gx - fx;
            const dy = gy - fy;
            const dist = Math.sqrt(dx * dx + dy * dy);
            if (dist < d1) {
              d2 = d1;
              d1 = dist;
            } else if (dist < d2) {
              d2 = dist;
            }
          }
        }

        // Raised cobblestone dome with soft creases between epidermal papillae
        const edge = Math.min(1, Math.max(0, (d2 - d1) * 1.9));
        const dome = Math.pow(edge, 0.55);
        const micro = hash2d(x, y, 99) * 0.08;
        const val = Math.round(Math.min(255, Math.max(0, (dome * 0.88 + micro) * 255)));

        const idx = (y * size + x) * 4;
        data[idx] = val;
        data[idx + 1] = val;
        data[idx + 2] = val;
        data[idx + 3] = 255;
      }
    }
    ctx.putImageData(img, 0, 0);
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(2.2, 1.8);
  texture.needsUpdate = true;
  cachedNoseBumpTexture = texture;
  return texture;
}

/**
 * Generates a fine short-coat directional micro-hair bump texture (256x256)
 * used on UV-mapped plush facial bezels (muzzle cushions, eyelids) so their
 * tactile fur grain matches the main SDF GLSL British Blue velvet coat.
 */
export function getFurMicroBumpTexture(): THREE.CanvasTexture {
  if (cachedFurMicroBumpTexture) return cachedFurMicroBumpTexture;

  const size = 256;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');

  if (ctx) {
    ctx.fillStyle = '#787878';
    ctx.fillRect(0, 0, size, size);

    for (let i = 0; i < 2600; i++) {
      const x = hash2d(i, 1, 13) * size;
      const y = hash2d(i, 2, 27) * size;
      const len = 5 + hash2d(i, 3, 43) * 9;
      const tilt = (hash2d(i, 4, 61) - 0.5) * 2.2;
      const shade = Math.round(95 + hash2d(i, 5, 79) * 145);

      ctx.strokeStyle = `rgb(${shade}, ${shade}, ${shade})`;
      ctx.lineWidth = 0.65 + hash2d(i, 6, 97) * 0.65;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + tilt, y + len);
      ctx.stroke();
    }
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(3, 3);
  texture.needsUpdate = true;
  cachedFurMicroBumpTexture = texture;
  return texture;
}

/**
 * Builds a convex circular iris disc geometry so light catches the recessed
 * concave-convex cat iris inside a transparent cornea dome.
 */
export function createIrisDiscGeometry(
  radius = 0.044,
  curveDepth = 0.008
): THREE.BufferGeometry {
  const rings = 10;
  const segments = 32;
  const positions: number[] = [];
  const normals: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  for (let r = 0; r <= rings; r++) {
    const rt = r / rings;
    const rad = rt * radius;
    const zOffset = (1 - rt * rt) * curveDepth;
    for (let s = 0; s <= segments; s++) {
      const theta = (s / segments) * Math.PI * 2;
      const x = Math.cos(theta) * rad;
      const y = Math.sin(theta) * rad;
      positions.push(x, y, zOffset);

      const nx = Math.cos(theta) * rt * 0.25;
      const ny = Math.sin(theta) * rt * 0.25;
      const nz = 1.0;
      const len = Math.hypot(nx, ny, nz) || 1;
      normals.push(nx / len, ny / len, nz / len);

      uvs.push(0.5 + (Math.cos(theta) * rt) * 0.48, 0.5 + (Math.sin(theta) * rt) * 0.48);
    }
  }

  const rowStride = segments + 1;
  for (let r = 0; r < rings; r++) {
    for (let s = 0; s < segments; s++) {
      const a = r * rowStride + s;
      const b = (r + 1) * rowStride + s;
      const c = (r + 1) * rowStride + (s + 1);
      const d = r * rowStride + (s + 1);
      indices.push(a, b, d);
      indices.push(b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  return geo;
}
