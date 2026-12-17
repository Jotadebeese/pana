import * as THREE from 'three';
import {
  meshSdfSurfaceNets,
  sdCatEar,
  sdEllipsoid,
  sdSphere,
  sdTaperedCapsule,
  smax,
  smin,
} from './sdfMesher';
import {
  applyBritishBlueCoatShader,
  type CatGlassShaderUniforms,
} from './catCoatShader';
import {
  buildTaperingWhiskerRow,
  createFelineEyeAssembly,
  createFelineNoseAssembly,
} from './catFacialFeatures';

let cachedPainBustGeom: THREE.BufferGeometry | null = null;
let cachedPainHeadGeom: THREE.BufferGeometry | null = null;
let cachedPainEarGeom: THREE.BufferGeometry | null = null;

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
  return t * t * (3 - 2 * t);
}

/**
 * Broad British Shorthair neck ruff, scapulae, and rounded shoulders bust
 * sculpted specifically to cradle the Feline Grimace Scale head-height cue.
 */
function evalPainShoulderBustSdf(px: number, py: number, pz: number): number {
  const ax = Math.abs(px);

  const chestDome = sdEllipsoid(px, py, pz, 0, 0.22, -0.02, 0.46, 0.23, 0.32);
  const shoulderBlade = sdEllipsoid(ax, py, pz, 0.30, 0.34, -0.055, 0.22, 0.14, 0.21);
  const neckCollar = sdTaperedCapsule(px, py, pz, 0, 0.26, -0.02, 0, 0.56, -0.03, 0.225, 0.172);

  let d = smin(chestDome, shoulderBlade, 0.12);
  d = smin(d, neckCollar, 0.095);

  // Clean flat sculptural portrait bust pedestal slice at y = 0.04
  d = Math.max(d, 0.04 - py);
  return d;
}

/**
 * Signed distance field for a British Shorthair portrait head (+Z facing camera):
 * broad apple cranium, prominent chubby cheeks, short stout nasal stop, square
 * cushioned muzzle, firm chin aligned vertically with nose tip, and soft eye sockets.
 */
function evalPainHeadCoreSdf(px: number, py: number, pz: number): number {
  const ax = Math.abs(px);

  const cranium = sdEllipsoid(px, py, pz, 0, 0.155, -0.022, 0.280, 0.244, 0.252);
  const forehead = sdEllipsoid(px, py, pz, 0, 0.275, 0.068, 0.192, 0.098, 0.145);
  const jowl = sdEllipsoid(ax, py, pz, 0.174, 0.032, 0.032, 0.142, 0.114, 0.128);
  const cheekRuff = sdEllipsoid(px, py, pz, 0, -0.015, -0.048, 0.194, 0.135, 0.170);

  const noseBridge = sdTaperedCapsule(
    px,
    py,
    pz,
    0,
    0.194,
    0.152,
    0,
    0.132,
    0.246,
    0.068,
    0.048
  );
  const muzzle = sdEllipsoid(px, py, pz, 0, 0.068, 0.184, 0.116, 0.072, 0.092);
  const chin = sdEllipsoid(px, py, pz, 0, 0.008, 0.198, 0.060, 0.042, 0.056);

  let d = smin(cranium, forehead, 0.055);
  d = smin(d, jowl, 0.072);
  d = smin(d, cheekRuff, 0.065);
  d = smin(d, noseBridge, 0.032);
  d = smin(d, muzzle, 0.038);
  d = smin(d, chin, 0.028);

  const eyeSocket = sdEllipsoid(ax, py, pz, 0.114, 0.196, 0.214, 0.066, 0.058, 0.060);
  const philtrum = sdTaperedCapsule(px, py, pz, 0, 0.116, 0.268, 0, 0.038, 0.248, 0.008, 0.008);
  d = smax(d, -eyeSocket, 0.020);
  d = smax(d, -philtrum, 0.009);

  return d;
}

function evalPainHeadVertexColor(
  x: number,
  y: number,
  z: number,
  _nx: number,
  _ny: number,
  _nz: number,
  ao: number
): [number, number, number] {
  const ax = Math.abs(x);

  // Rich British Blue coat linear RGB matching catSurfaceRig.ts
  let r = 0.068 + 0.036 * ao;
  let g = 0.086 + 0.044 * ao;
  let b = 0.122 + 0.056 * ao;

  // Very subtle undercoat lightness along chin & philtrum cushion only (not white)
  if (y < 0.08 && z > 0.08) {
    const softChin =
      (1 - smoothstep(-0.02, 0.08, y)) *
      smoothstep(0.08, 0.20, z) *
      (1 - smoothstep(0.03, 0.14, ax)) *
      0.34;
    r = r * (1 - softChin) + (0.092 + 0.026 * ao) * softChin;
    g = g * (1 - softChin) + (0.112 + 0.030 * ao) * softChin;
    b = b * (1 - softChin) + (0.148 + 0.038 * ao) * softChin;
  }

  // Dark slate orbital contour shadow
  const eyeDist = Math.hypot(ax - 0.114, y - 0.196, z - 0.214);
  if (eyeDist < 0.078) {
    const ring = (1 - smoothstep(0.044, 0.078, eyeDist)) * 0.42;
    r *= 1 - ring;
    g *= 1 - ring;
    b *= 1 - ring;
  }

  return [r, g, b];
}

function evalPainBustVertexColor(
  x: number,
  y: number,
  z: number,
  _nx: number,
  _ny: number,
  _nz: number,
  ao: number
): [number, number, number] {
  const ax = Math.abs(x);
  let r = 0.068 + 0.036 * ao;
  let g = 0.086 + 0.044 * ao;
  let b = 0.122 + 0.056 * ao;

  if (z > 0.12 && y < 0.46) {
    const chestSoft = smoothstep(0.12, 0.26, z) * (1 - smoothstep(0.03, 0.18, ax)) * 0.26;
    r = r * (1 - chestSoft) + (0.092 + 0.024 * ao) * chestSoft;
    g = g * (1 - chestSoft) + (0.112 + 0.028 * ao) * chestSoft;
    b = b * (1 - chestSoft) + (0.148 + 0.034 * ao) * chestSoft;
  }

  return [r, g, b];
}

function evalSingleBritishEarSdf(px: number, py: number, pz: number): number {
  const pinna = sdCatEar(
    px,
    py,
    pz,
    0,
    0,
    0,
    0.044,
    0.192,
    0.018,
    -0.14,
    0.08,
    0.98,
    0.108,
    0.040,
    { tipRoundness: 0.65 }
  );
  // Rounded articular ear root collar so rotating sideways never detaches from skull
  const rootCollar = sdSphere(px, py, pz, 0.01, -0.004, 0, 0.072);
  let d = smin(pinna, rootCollar, 0.025);

  // Subtle Henry's cutaneous pocket outer margin contour along lateral lower rim
  const henrysPocket = sdSphere(px, py, pz, 0.078, 0.052, 0.008, 0.018);
  d = smax(d, -henrysPocket, 0.010);
  return d;
}

function evalPainEarVertexColor(
  x: number,
  y: number,
  _z: number,
  _nx: number,
  _ny: number,
  nz: number,
  ao: number
): [number, number, number] {
  let r = 0.066 + 0.035 * ao;
  let g = 0.084 + 0.042 * ao;
  let b = 0.119 + 0.054 * ao;

  // Muted dusty silver-mauve inner ear fur inside forward concha bowl
  if (nz > 0.34 && x < 0.075 && y > 0.025 && y < 0.168) {
    const hollow =
      smoothstep(0.34, 0.80, nz) *
      smoothstep(0.025, 0.065, y) *
      (1 - smoothstep(0.140, 0.172, y));
    r = r * (1 - hollow) + 0.165 * hollow;
    g = g * (1 - hollow) + 0.140 * hollow;
    b = b * (1 - hollow) + 0.162 * hollow;
  }

  return [r, g, b];
}

function probePainFaceZ(x: number, y: number, zStart = 0.32, zEnd = 0.16): number {
  let prevZ = zStart;
  const steps = 32;
  for (let i = 0; i <= steps; i++) {
    const z = zStart + ((zEnd - zStart) * i) / steps;
    if (evalPainHeadCoreSdf(x, y, z) <= 0) {
      return (prevZ + z) * 0.5;
    }
    prevZ = z;
  }
  return (zStart + zEnd) * 0.5;
}

function getPainBustGeometry(): THREE.BufferGeometry {
  if (!cachedPainBustGeom) {
    cachedPainBustGeom = meshSdfSurfaceNets(evalPainShoulderBustSdf, {
      boundsMin: [-0.54, 0.01, -0.38],
      boundsMax: [0.54, 0.62, 0.36],
      step: 0.016,
      smoothingPasses: 2,
      computeAO: true,
      evalColor: evalPainBustVertexColor,
    });
  }
  return cachedPainBustGeom;
}

function getPainHeadGeometry(): THREE.BufferGeometry {
  if (!cachedPainHeadGeom) {
    cachedPainHeadGeom = meshSdfSurfaceNets(evalPainHeadCoreSdf, {
      boundsMin: [-0.36, -0.22, -0.30],
      boundsMax: [0.36, 0.44, 0.32],
      step: 0.0125,
      smoothingPasses: 2,
      computeAO: true,
      evalColor: evalPainHeadVertexColor,
    });
  }
  return cachedPainHeadGeom;
}

function getPainEarGeometry(): THREE.BufferGeometry {
  if (!cachedPainEarGeom) {
    cachedPainEarGeom = meshSdfSurfaceNets(evalSingleBritishEarSdf, {
      boundsMin: [-0.14, -0.09, -0.09],
      boundsMax: [0.16, 0.25, 0.09],
      step: 0.0085,
      smoothingPasses: 2,
      computeAO: true,
      evalColor: evalPainEarVertexColor,
    });
  }
  return cachedPainEarGeom;
}

export interface PainCatHeadRig {
  root: THREE.Group;
  bustGroup: THREE.Group;
  headPivot: THREE.Group;
  earLeftPivot: THREE.Group;
  earRightPivot: THREE.Group;
  upperLidLeft: THREE.Mesh;
  upperLidRight: THREE.Mesh;
  lowerLidLeft: THREE.Mesh;
  lowerLidRight: THREE.Mesh;
  padLeft: THREE.Mesh;
  padRight: THREE.Mesh;
  whiskerGroupLeft: THREE.Group;
  whiskerGroupRight: THREE.Group;
  shoulderLineMat: THREE.MeshBasicMaterial;
  porcelainMaterial: THREE.MeshPhysicalMaterial;
}

/**
 * Builds an articulated 3D British Shorthair portrait bust for the Feline Grimace Scale (FGS),
 * rendered in continuous British Blue velvet fur with movable copper-amber eyes & eyelids,
 * slate pebbled nose, surface-probed "W" mouth smile, whisker cushions, and broad rounded ears.
 */
export function buildSculptedCatPainHead(): PainCatHeadRig {
  const root = new THREE.Group();

  const coatUniforms: CatGlassShaderUniforms = {
    uGlassMode: { value: 0.0 },
    uGlassCenterAlpha: { value: 0.04 },
    uGlassRimAlpha: { value: 0.8 },
    uRimGlowColor: { value: new THREE.Color(0x94a3b8) },
    uFurFreq: { value: 1.55 },
  };

  const coatMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(0xffffff),
    vertexColors: true,
    roughness: 0.80,
    metalness: 0.0,
    clearcoat: 0.0,
    clearcoatRoughness: 0.08,
    sheen: 0.42,
    sheenRoughness: 0.72,
    sheenColor: new THREE.Color(0x7b8da3),
    ior: 1.48,
  });
  applyBritishBlueCoatShader(coatMat, coatUniforms, 'pain-bust');

  // Matching velvet fur material for dynamic FGS whisker pad cushions (no vertex color attr)
  const padMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(0x4e5c70),
    roughness: 0.80,
    metalness: 0.0,
    clearcoat: 0.0,
    sheen: 0.42,
    sheenRoughness: 0.72,
    sheenColor: new THREE.Color(0x7b8da3),
    ior: 1.48,
  });
  applyBritishBlueCoatShader(padMat, coatUniforms, 'pain-pads');

  const bustGroup = new THREE.Group();
  bustGroup.position.set(0, -0.42, 0);
  root.add(bustGroup);

  const bustMesh = new THREE.Mesh(getPainBustGeometry(), coatMat);
  bustMesh.castShadow = true;
  bustMesh.receiveShadow = true;
  bustGroup.add(bustMesh);

  // Subtle anatomical shoulder-height reference guide for FGS Cue 5 ("Head Height")
  const shoulderLineMat = new THREE.MeshBasicMaterial({
    color: 0xd97706,
    transparent: true,
    opacity: 0.55,
  });
  const dashCount = 26;
  for (let i = 0; i < dashCount; i++) {
    if (i % 2 === 1) continue;
    const t = i / (dashCount - 1);
    const dash = new THREE.Mesh(new THREE.BoxGeometry(0.036, 0.005, 0.005), shoulderLineMat);
    dash.position.set(THREE.MathUtils.lerp(-0.46, 0.46, t), 0.36, -0.06);
    bustGroup.add(dash);
  }
  for (const side of [-1, 1]) {
    const tick = new THREE.Mesh(new THREE.BoxGeometry(0.008, 0.022, 0.008), shoulderLineMat);
    tick.position.set(side * 0.44, 0.36, -0.06);
    bustGroup.add(tick);
  }

  const headPivot = new THREE.Group();
  headPivot.position.set(0, 0.11, 0.03);
  root.add(headPivot);

  const headMesh = new THREE.Mesh(getPainHeadGeometry(), coatMat);
  headMesh.castShadow = true;
  headMesh.receiveShadow = true;
  headPivot.add(headMesh);

  // Mirror right ear geometry cleanly while preserving outward triangle winding
  const earGeom = getPainEarGeometry();
  const mirroredEarGeom = earGeom.clone();
  const mPos = mirroredEarGeom.attributes.position;
  for (let i = 0; i < mPos.count; i++) {
    mPos.setX(i, -mPos.getX(i));
  }
  const mIdx = mirroredEarGeom.getIndex();
  if (mIdx) {
    const arr = mIdx.array as Uint32Array | Uint16Array;
    for (let i = 0; i < arr.length; i += 3) {
      const tmp = arr[i + 1];
      arr[i + 1] = arr[i + 2];
      arr[i + 2] = tmp;
    }
    mIdx.needsUpdate = true;
  }
  mirroredEarGeom.computeVertexNormals();

  // Wide-set, lower-positioned British Shorthair rounded ears
  const earLeftPivot = new THREE.Group();
  earLeftPivot.position.set(-0.168, 0.312, -0.018);
  const earLeftMesh = new THREE.Mesh(mirroredEarGeom, coatMat);
  earLeftMesh.castShadow = true;
  earLeftPivot.add(earLeftMesh);
  headPivot.add(earLeftPivot);

  const earRightPivot = new THREE.Group();
  earRightPivot.position.set(0.168, 0.312, -0.018);
  const earRightMesh = new THREE.Mesh(earGeom, coatMat);
  earRightMesh.castShadow = true;
  earRightPivot.add(earRightMesh);
  headPivot.add(earRightPivot);

  // Calmer, friendly copper-amber feline eyes with rounded almond pupils & soft eyelids
  const leftEye = createFelineEyeAssembly({
    radius: 0.047,
    medialXSign: 1,
    pupilScale: [0.54, 0.72, 0.18],
    lidColor: 0x4c5a6d,
    eyelinerColor: 0x1a1e25,
    furSheenColor: 0x7b8da3,
    initialUpperRotX: -0.78,
    initialLowerRotX: 0.62,
  });
  leftEye.group.position.set(-0.114, 0.196, 0.214);
  leftEye.group.rotation.order = 'YXZ';
  leftEye.group.rotation.set(0, -0.22, -0.08);
  headPivot.add(leftEye.group);

  const rightEye = createFelineEyeAssembly({
    radius: 0.047,
    medialXSign: -1,
    pupilScale: [0.54, 0.72, 0.18],
    lidColor: 0x4c5a6d,
    eyelinerColor: 0x1a1e25,
    furSheenColor: 0x7b8da3,
    initialUpperRotX: -0.78,
    initialLowerRotX: 0.62,
  });
  rightEye.group.position.set(0.114, 0.196, 0.214);
  rightEye.group.rotation.order = 'YXZ';
  rightEye.group.rotation.set(0, 0.22, 0.08);
  headPivot.add(rightEye.group);

  // Cushioned British Blue whisker pads (proportioned cleanly so Cue 3 morphs vividly without protruding awkwardly)
  const padGeom = new THREE.SphereGeometry(0.052, 22, 18);
  const padZ = probePainFaceZ(0.056, 0.068) - 0.022;
  const padLeft = new THREE.Mesh(padGeom, padMat);
  padLeft.position.set(-0.056, 0.068, padZ);
  padLeft.scale.set(1.02, 0.84, 0.68);
  headPivot.add(padLeft);

  const padRight = new THREE.Mesh(padGeom, padMat);
  padRight.position.set(0.056, 0.068, padZ);
  padRight.scale.set(1.02, 0.84, 0.68);
  headPivot.add(padRight);

  // Pebbled British Blue slate-grey nose leather, nostrils, surface-probed philtrum & "W" smile
  const noseY = 0.118;
  const noseZ = probePainFaceZ(0, noseY) + 0.004;
  const noseGroup = createFelineNoseAssembly({
    scale: 1.24,
    noseColor: 0x46505e,
    cleftColor: 0x1e222b,
    probeLocalZ: (lx, ly) => probePainFaceZ(lx, noseY + ly) - noseZ,
  });
  noseGroup.position.set(0, noseY, noseZ);
  headPivot.add(noseGroup);

  // Bilateral tapering feline whiskers + dark follicle pores
  const wMat = new THREE.MeshPhysicalMaterial({
    color: 0xdbe3eb,
    roughness: 0.38,
    transparent: true,
    opacity: 0.92,
  });
  const follicleMat = new THREE.MeshPhysicalMaterial({
    color: 0x262c35,
    roughness: 0.72,
  });

  const buildWhiskers = (side: -1 | 1): THREE.Group => {
    const group = new THREE.Group();
    const wZ = probePainFaceZ(side * 0.074, 0.066);
    group.position.set(side * 0.074, 0.066, wZ - 0.002);
    buildTaperingWhiskerRow(group, {
      side,
      forwardAxis: 'plusZ',
      scale: 1.24,
      whiskerMat: wMat,
      follicleMat,
    });
    return group;
  };

  const whiskerGroupLeft = buildWhiskers(-1);
  const whiskerGroupRight = buildWhiskers(1);
  headPivot.add(whiskerGroupLeft);
  headPivot.add(whiskerGroupRight);

  return {
    root,
    bustGroup,
    headPivot,
    earLeftPivot,
    earRightPivot,
    upperLidLeft: leftEye.upperLid,
    upperLidRight: rightEye.upperLid,
    lowerLidLeft: leftEye.lowerLid,
    lowerLidRight: rightEye.lowerLid,
    padLeft,
    padRight,
    whiskerGroupLeft,
    whiskerGroupRight,
    shoulderLineMat,
    porcelainMaterial: coatMat,
  };
}
