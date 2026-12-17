import * as THREE from 'three';

export interface OrganTextureSet {
  boneAlbedo: THREE.CanvasTexture;
  boneBump: THREE.CanvasTexture;
  brainAlbedo: THREE.CanvasTexture;
  brainBump: THREE.CanvasTexture;
  lungAlbedo: THREE.CanvasTexture;
  lungBump: THREE.CanvasTexture;
  heartAlbedo: THREE.CanvasTexture;
  liverAlbedo: THREE.CanvasTexture;
  kidneyAlbedo: THREE.CanvasTexture;
  intestineAlbedo: THREE.CanvasTexture;
  serosaBump: THREE.CanvasTexture;
  tongueAlbedo: THREE.CanvasTexture;
}

let cachedOrganTextures: OrganTextureSet | null = null;

function seededNoise(seed: number): () => number {
  let s = seed % 2147483647;
  if (s <= 0) s += 2147483646;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

function makeCanvas(size = 256): [HTMLCanvasElement, CanvasRenderingContext2D | null] {
  const c = document.createElement('canvas');
  c.width = size;
  c.height = size;
  return [c, c.getContext('2d')];
}

function toTexture(
  canvas: HTMLCanvasElement,
  isColor: boolean,
  repeat = 1
): THREE.CanvasTexture {
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeat, repeat);
  if (isColor) {
    tex.colorSpace = THREE.SRGBColorSpace;
  }
  tex.needsUpdate = true;
  return tex;
}

/**
 * Generates procedural histological albedo and bump maps for bones and wet viscera
 * so each internal structure reads with organic anatomical detail under PBR studio light.
 */
export function getOrganTextures(): OrganTextureSet {
  if (cachedOrganTextures) return cachedOrganTextures;

  // 1. Cortical Bone: warm museum ivory with delicate Haversian porosity & mineral grain
  const [boneColC, boneColCtx] = makeCanvas(256);
  const [boneBmpC, boneBmpCtx] = makeCanvas(256);
  if (boneColCtx && boneBmpCtx) {
    const rand = seededNoise(4109);
    boneColCtx.fillStyle = '#ece5d6';
    boneColCtx.fillRect(0, 0, 256, 256);
    boneBmpCtx.fillStyle = '#808080';
    boneBmpCtx.fillRect(0, 0, 256, 256);

    for (let i = 0; i < 680; i++) {
      const x = rand() * 256;
      const y = rand() * 256;
      const len = 10 + rand() * 28;
      const alpha = 0.045 + rand() * 0.065;
      boneColCtx.strokeStyle =
        rand() > 0.5 ? `rgba(155, 138, 114, ${alpha})` : `rgba(255, 252, 246, ${alpha})`;
      boneColCtx.lineWidth = 0.8 + rand() * 1.1;
      boneColCtx.beginPath();
      boneColCtx.moveTo(x, y);
      boneColCtx.lineTo(x + len, y + (rand() - 0.5) * 4);
      boneColCtx.stroke();

      const shade = Math.floor(108 + rand() * 42);
      boneBmpCtx.strokeStyle = `rgba(${shade},${shade},${shade},0.36)`;
      boneBmpCtx.lineWidth = 1.2;
      boneBmpCtx.beginPath();
      boneBmpCtx.moveTo(x, y);
      boneBmpCtx.lineTo(x + len, y + (rand() - 0.5) * 4);
      boneBmpCtx.stroke();
    }
  }

  // 2. Cerebral Cortex: distinct folded gyri/sulci & fine pia vascular capillaries
  const [brainColC, brainColCtx] = makeCanvas(256);
  const [brainBmpC, brainBmpCtx] = makeCanvas(256);
  if (brainColCtx && brainBmpCtx) {
    const rand = seededNoise(8231);
    brainColCtx.fillStyle = '#eecdc0';
    brainColCtx.fillRect(0, 0, 256, 256);
    brainBmpCtx.fillStyle = '#a8a8a8';
    brainBmpCtx.fillRect(0, 0, 256, 256);

    for (let i = 0; i < 95; i++) {
      const sx = rand() * 256;
      const sy = rand() * 256;
      const cx1 = sx + (rand() - 0.5) * 80;
      const cy1 = sy + (rand() - 0.5) * 80;
      const ex = sx + (rand() - 0.5) * 110;
      const ey = sy + (rand() - 0.5) * 110;

      brainColCtx.strokeStyle = 'rgba(148, 76, 68, 0.44)';
      brainColCtx.lineWidth = 4.2;
      brainColCtx.lineCap = 'round';
      brainColCtx.beginPath();
      brainColCtx.moveTo(sx, sy);
      brainColCtx.quadraticCurveTo(cx1, cy1, ex, ey);
      brainColCtx.stroke();

      brainBmpCtx.strokeStyle = 'rgba(38, 38, 38, 0.62)';
      brainBmpCtx.lineWidth = 5.2;
      brainBmpCtx.lineCap = 'round';
      brainBmpCtx.beginPath();
      brainBmpCtx.moveTo(sx, sy);
      brainBmpCtx.quadraticCurveTo(cx1, cy1, ex, ey);
      brainBmpCtx.stroke();

      if (i % 3 === 0) {
        brainColCtx.strokeStyle = 'rgba(176, 48, 60, 0.28)';
        brainColCtx.lineWidth = 1.0;
        brainColCtx.stroke();
      }
    }
  }

  // 3. Lung Parenchyma: delicate polygonal secondary pulmonary lobules on rose-coral tissue
  const [lungColC, lungColCtx] = makeCanvas(256);
  const [lungBmpC, lungBmpCtx] = makeCanvas(256);
  if (lungColCtx && lungBmpCtx) {
    const rand = seededNoise(1923);
    lungColCtx.fillStyle = '#e08e99';
    lungColCtx.fillRect(0, 0, 256, 256);
    lungBmpCtx.fillStyle = '#929292';
    lungBmpCtx.fillRect(0, 0, 256, 256);

    const step = 22;
    for (let gy = -step; gy <= 256 + step; gy += step) {
      for (let gx = -step; gx <= 256 + step; gx += step) {
        const cx = gx + (rand() - 0.5) * 8;
        const cy = gy + (rand() - 0.5) * 8;
        const r = 8 + rand() * 5;
        const tint = rand();
        lungColCtx.fillStyle =
          tint > 0.5 ? 'rgba(242, 174, 184, 0.28)' : 'rgba(190, 96, 110, 0.20)';
        lungColCtx.strokeStyle = 'rgba(150, 72, 86, 0.34)';
        lungColCtx.lineWidth = 1.15;
        lungColCtx.beginPath();
        for (let k = 0; k < 6; k++) {
          const a = (k / 6) * Math.PI * 2 + rand() * 0.25;
          const px = cx + Math.cos(a) * r;
          const py = cy + Math.sin(a) * r;
          if (k === 0) lungColCtx.moveTo(px, py);
          else lungColCtx.lineTo(px, py);
        }
        lungColCtx.closePath();
        lungColCtx.fill();
        lungColCtx.stroke();

        lungBmpCtx.strokeStyle = 'rgba(58, 58, 58, 0.45)';
        lungBmpCtx.lineWidth = 1.6;
        lungBmpCtx.beginPath();
        lungBmpCtx.arc(cx, cy, r * 0.85, 0, Math.PI * 2);
        lungBmpCtx.stroke();
      }
    }
  }

  // 4. Myocardium / Heart: rich striated crimson cardiac muscle + coronary sulcus & vessels
  const [heartColC, heartColCtx] = makeCanvas(256);
  if (heartColCtx) {
    const rand = seededNoise(5543);
    heartColCtx.fillStyle = '#b43036';
    heartColCtx.fillRect(0, 0, 256, 256);

    for (let i = 0; i < 420; i++) {
      const y = rand() * 256;
      heartColCtx.strokeStyle =
        rand() > 0.5 ? 'rgba(142, 28, 34, 0.28)' : 'rgba(208, 74, 78, 0.22)';
      heartColCtx.lineWidth = 1.0;
      heartColCtx.beginPath();
      heartColCtx.moveTo(0, y);
      heartColCtx.bezierCurveTo(
        85,
        y + (rand() - 0.5) * 14,
        170,
        y + (rand() - 0.5) * 14,
        256,
        y
      );
      heartColCtx.stroke();
    }

    for (let v = 0; v < 8; v++) {
      const x = 24 + v * 30;
      heartColCtx.strokeStyle = 'rgba(240, 206, 174, 0.28)';
      heartColCtx.lineWidth = 4.2;
      heartColCtx.beginPath();
      heartColCtx.moveTo(x, 0);
      heartColCtx.quadraticCurveTo(x + (rand() - 0.5) * 40, 128, x + (rand() - 0.5) * 28, 256);
      heartColCtx.stroke();

      heartColCtx.strokeStyle = 'rgba(72, 16, 24, 0.58)';
      heartColCtx.lineWidth = 1.6;
      heartColCtx.stroke();
    }
  }

  // 5. Hepatic Liver Lobules: warm deep mahogany marbled lobule texture
  const [liverColC, liverColCtx] = makeCanvas(256);
  if (liverColCtx) {
    const rand = seededNoise(7717);
    liverColCtx.fillStyle = '#8b3523';
    liverColCtx.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 900; i++) {
      const x = rand() * 256;
      const y = rand() * 256;
      const r = 1.2 + rand() * 2.4;
      liverColCtx.fillStyle =
        rand() > 0.45 ? 'rgba(156, 62, 42, 0.24)' : 'rgba(96, 28, 18, 0.26)';
      liverColCtx.beginPath();
      liverColCtx.arc(x, y, r, 0, Math.PI * 2);
      liverColCtx.fill();
    }
  }

  // 6. Feline Kidney Cortex: rich plum-russet with hallmark feline subcapsular stellate veins
  const [kidneyColC, kidneyColCtx] = makeCanvas(256);
  if (kidneyColCtx) {
    const rand = seededNoise(3301);
    kidneyColCtx.fillStyle = '#9c4352';
    kidneyColCtx.fillRect(0, 0, 256, 256);

    for (let s = 0; s < 16; s++) {
      const sx = 20 + rand() * 216;
      const sy = 20 + rand() * 216;
      const arms = 4 + Math.floor(rand() * 3);
      for (let a = 0; a < arms; a++) {
        const ang = (a / arms) * Math.PI * 2 + rand() * 0.5;
        const len = 14 + rand() * 26;
        kidneyColCtx.strokeStyle = 'rgba(54, 16, 30, 0.58)';
        kidneyColCtx.lineWidth = 1.45;
        kidneyColCtx.beginPath();
        kidneyColCtx.moveTo(sx, sy);
        kidneyColCtx.quadraticCurveTo(
          sx + Math.cos(ang + 0.25) * len * 0.5,
          sy + Math.sin(ang + 0.25) * len * 0.5,
          sx + Math.cos(ang) * len,
          sy + Math.sin(ang) * len
        );
        kidneyColCtx.stroke();
      }
    }
  }

  // 7. Mesenteric / Visceral Serosa (Stomach & Gut capillary network)
  const [gutColC, gutColCtx] = makeCanvas(256);
  if (gutColCtx) {
    const rand = seededNoise(6619);
    gutColCtx.fillStyle = '#e5aa91';
    gutColCtx.fillRect(0, 0, 256, 256);

    for (let i = 0; i < 42; i++) {
      const x = rand() * 256;
      const y = rand() * 256;
      gutColCtx.strokeStyle =
        i % 2 === 0 ? 'rgba(182, 74, 72, 0.22)' : 'rgba(252, 224, 206, 0.24)';
      gutColCtx.lineWidth = 0.9 + rand() * 0.8;
      gutColCtx.beginPath();
      gutColCtx.moveTo(x, y);
      gutColCtx.bezierCurveTo(
        x + (rand() - 0.5) * 44,
        y + (rand() - 0.5) * 32,
        x + (rand() - 0.5) * 52,
        y + (rand() - 0.5) * 40,
        x + (rand() - 0.5) * 70,
        y + (rand() - 0.5) * 52
      );
      gutColCtx.stroke();
    }
  }

  // 8. Smooth Visceral Serosa Micro-Bump & Papillated Tongue
  const [serosaBmpC, serosaBmpCtx] = makeCanvas(256);
  if (serosaBmpCtx) {
    const rand = seededNoise(9907);
    serosaBmpCtx.fillStyle = '#808080';
    serosaBmpCtx.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 72; i++) {
      const y = (i / 72) * 256;
      serosaBmpCtx.strokeStyle = `rgba(${104 + Math.floor(rand() * 44)}, 128, 128, 0.34)`;
      serosaBmpCtx.lineWidth = 2.2;
      serosaBmpCtx.beginPath();
      serosaBmpCtx.moveTo(0, y);
      serosaBmpCtx.lineTo(256, y + (rand() - 0.5) * 4);
      serosaBmpCtx.stroke();
    }
  }

  const [tongueColC, tongueColCtx] = makeCanvas(256);
  if (tongueColCtx) {
    const rand = seededNoise(2187);
    tongueColCtx.fillStyle = '#d46676';
    tongueColCtx.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 950; i++) {
      const x = rand() * 256;
      const y = rand() * 256;
      tongueColCtx.fillStyle =
        rand() > 0.5 ? 'rgba(246, 184, 194, 0.38)' : 'rgba(165, 58, 76, 0.30)';
      tongueColCtx.beginPath();
      tongueColCtx.arc(x, y, 1.3, 0, Math.PI * 2);
      tongueColCtx.fill();
    }
  }

  cachedOrganTextures = {
    boneAlbedo: toTexture(boneColC, true, 2),
    boneBump: toTexture(boneBmpC, false, 2),
    brainAlbedo: toTexture(brainColC, true, 1),
    brainBump: toTexture(brainBmpC, false, 1),
    lungAlbedo: toTexture(lungColC, true, 2),
    lungBump: toTexture(lungBmpC, false, 2),
    heartAlbedo: toTexture(heartColC, true, 1),
    liverAlbedo: toTexture(liverColC, true, 1),
    kidneyAlbedo: toTexture(kidneyColC, true, 1),
    intestineAlbedo: toTexture(gutColC, true, 3),
    serosaBump: toTexture(serosaBmpC, false, 2),
    tongueAlbedo: toTexture(tongueColC, true, 2),
  };
  return cachedOrganTextures;
}
