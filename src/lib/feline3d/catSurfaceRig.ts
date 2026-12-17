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

let cachedBritishBlueBodyGeom: THREE.BufferGeometry | null = null;

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)));
  return t * t * (3 - 2 * t);
}

/**
 * Signed distance field for an iconic, cobby British Shorthair (British Blue).
 * Faces +X, stands firmly on y = 0, centered symmetrically in Z.
 * Proportions match the CFA/GCCF breed standard (broad round apple head, wide
 * rounded ears, full jowls, short nasal stop, deep chest, sturdy bone, blunt tail)
 * while cleanly enclosing the entire internal skeleton and organ rigs.
 */
function evalBritishShorthairBodySdf(px: number, py: number, pz: number): number {
  const az = Math.abs(pz);

  // 1. Broad round British Shorthair "apple head", full jowls & compact plush muzzle
  const cranium = sdEllipsoid(px, py, pz, 0.84, 1.258, 0, 0.214, 0.208, 0.280);
  const brow = sdEllipsoid(px, py, pz, 0.920, 1.320, 0, 0.144, 0.098, 0.220);
  const jowl = sdEllipsoid(px, py, az, 0.865, 1.158, 0.176, 0.136, 0.106, 0.132);

  // Short straight nose bridge with gentle British Shorthair break + vertical chin alignment
  const nasalBridge = sdTaperedCapsule(
    px,
    py,
    pz,
    0.942,
    1.252,
    0,
    1.038,
    1.190,
    0,
    0.072,
    0.048
  );
  const muzzle = sdEllipsoid(px, py, pz, 1.008, 1.154, 0, 0.074, 0.064, 0.108);
  const whiskerPad = sdEllipsoid(px, py, az, 1.036, 1.148, 0.056, 0.052, 0.044, 0.052);
  const chin = sdEllipsoid(px, py, pz, 1.016, 1.096, 0, 0.054, 0.036, 0.058);

  let head = smin(cranium, brow, 0.055);
  head = smin(head, jowl, 0.072);
  head = smin(head, nasalBridge, 0.032);
  head = smin(head, muzzle, 0.042);
  head = smin(head, whiskerPad, 0.024);
  head = smin(head, chin, 0.026);

  // Delicate vertical philtrum groove & orbital sockets framing large round copper eyes
  const philtrum = sdTaperedCapsule(px, py, pz, 1.074, 1.168, 0, 1.066, 1.106, 0, 0.008, 0.008);
  head = smax(head, -philtrum, 0.009);

  const eyeSocket = sdEllipsoid(px, py, az, 1.008, 1.232, 0.100, 0.060, 0.052, 0.058);
  head = smax(head, -eyeSocket, 0.022);

  // Short-to-medium wide-set British Shorthair ears with rounded tips + Henry's pocket rim
  const ear = sdCatEar(
    px,
    py,
    az,
    0.79,
    1.35,
    0.150,
    0.81,
    1.535,
    0.192,
    0.90,
    0.14,
    0.42,
    0.102,
    0.038,
    { tipRoundness: 0.65 }
  );
  const henrysPocket = sdSphere(px, py, az, 0.77, 1.40, 0.244, 0.020);
  const sculptedEar = smax(ear, -henrysPocket, 0.012);
  head = smin(head, sculptedEar, 0.038);

  // 2. Short thick neck ruff & powerful cobby torso (deep broad chest + level back)
  const neck = sdTaperedCapsule(px, py, pz, 0.63, 1.03, 0, 0.80, 1.19, 0, 0.210, 0.188);
  const chestRuff = sdEllipsoid(px, py, pz, 0.54, 0.88, 0, 0.238, 0.236, 0.228);
  const ribcage = sdEllipsoid(px, py, pz, 0.21, 0.89, 0, 0.355, 0.248, 0.238);
  const waist = sdEllipsoid(px, py, pz, -0.17, 0.89, 0, 0.285, 0.228, 0.218);
  const rump = sdEllipsoid(px, py, pz, -0.54, 0.90, 0, 0.268, 0.232, 0.228);

  let body = smin(head, neck, 0.095);
  body = smin(body, chestRuff, 0.125);
  body = smin(body, ribcage, 0.15);
  body = smin(body, waist, 0.15);
  body = smin(body, rump, 0.14);

  const shoulder = sdEllipsoid(px, py, az, 0.49, 0.955, 0.134, 0.148, 0.174, 0.104);
  const thigh = sdEllipsoid(px, py, az, -0.53, 0.82, 0.146, 0.188, 0.220, 0.126);
  body = smin(body, shoulder, 0.095);
  body = smin(body, thigh, 0.095);

  // 3. Sturdy heavy-boned British Shorthair forelimbs & round paws
  const fUpper = sdTaperedCapsule(
    px,
    py,
    az,
    0.49,
    0.88,
    0.132,
    0.41,
    0.56,
    0.128,
    0.124,
    0.086
  );
  const fLower = sdTaperedCapsule(
    px,
    py,
    az,
    0.41,
    0.56,
    0.128,
    0.47,
    0.13,
    0.124,
    0.084,
    0.064
  );
  const fWrist = sdSphere(px, py, az, 0.475, 0.115, 0.124, 0.064);
  const fPaw = sdEllipsoid(px, py, az, 0.525, 0.048, 0.124, 0.088, 0.048, 0.070);

  let foreLeg = smin(fUpper, fLower, 0.036);
  foreLeg = smin(foreLeg, fWrist, 0.022);
  foreLeg = smin(foreLeg, fPaw, 0.028);

  for (let t = 0; t < 4; t++) {
    const zOff = (t - 1.5) * 0.026;
    const xBump = t === 1 || t === 2 ? 0.592 : 0.580;
    const toe = sdEllipsoid(px, py, az, xBump, 0.026, 0.124 + zOff, 0.030, 0.024, 0.020);
    foreLeg = smin(foreLeg, toe, 0.015);
  }
  body = smin(body, foreLeg, 0.085);

  // 4. Muscular hindlegs & rounded plush hind paws
  const hThigh = sdTaperedCapsule(
    px,
    py,
    az,
    -0.55,
    0.84,
    0.144,
    -0.38,
    0.57,
    0.142,
    0.150,
    0.100
  );
  const hCrus = sdTaperedCapsule(
    px,
    py,
    az,
    -0.38,
    0.57,
    0.142,
    -0.65,
    0.30,
    0.136,
    0.096,
    0.065
  );
  const hHock = sdSphere(px, py, az, -0.66, 0.295, 0.136, 0.065);
  const hMeta = sdTaperedCapsule(
    px,
    py,
    az,
    -0.65,
    0.30,
    0.136,
    -0.58,
    0.10,
    0.136,
    0.064,
    0.058
  );
  const hPaw = sdEllipsoid(px, py, az, -0.525, 0.048, 0.136, 0.088, 0.048, 0.070);

  let hindLeg = smin(hThigh, hCrus, 0.036);
  hindLeg = smin(hindLeg, hHock, 0.022);
  hindLeg = smin(hindLeg, hMeta, 0.028);
  hindLeg = smin(hindLeg, hPaw, 0.028);

  for (let t = 0; t < 4; t++) {
    const zOff = (t - 1.5) * 0.026;
    const xBump = t === 1 || t === 2 ? -0.460 : -0.472;
    const toe = sdEllipsoid(px, py, az, xBump, 0.026, 0.136 + zOff, 0.030, 0.024, 0.020);
    hindLeg = smin(hindLeg, toe, 0.015);
  }
  body = smin(body, hindLeg, 0.095);

  // 5. Medium-length thick plush blunt-ended British Shorthair tail
  const tail1 = sdTaperedCapsule(px, py, pz, -0.71, 0.95, 0, -0.94, 0.99, 0, 0.078, 0.070);
  const tail2 = sdTaperedCapsule(px, py, pz, -0.94, 0.99, 0, -1.09, 1.22, 0, 0.070, 0.062);
  const tail3 = sdTaperedCapsule(px, py, pz, -1.09, 1.22, 0, -1.10, 1.44, 0, 0.062, 0.054);
  const tail4 = sdTaperedCapsule(px, py, pz, -1.10, 1.44, 0, -1.00, 1.55, 0, 0.054, 0.048);

  let tail = smin(tail1, tail2, 0.042);
  tail = smin(tail, tail3, 0.042);
  tail = smin(tail, tail4, 0.038);
  body = smin(body, tail, 0.068);

  body = Math.max(body, -py);
  return body;
}

/**
 * Airbrushes linear vertex colors calibrated for an authentic solid British Blue coat:
 * uniform slate-blue-grey clear to the roots, subtle crease AO in folds,
 * muted slate-mauve inner ear furnishings, and dark charcoal eyeliner contours.
 */
function evalBritishBlueVertexColor(
  x: number,
  y: number,
  z: number,
  nx: number,
  ny: number,
  _nz: number,
  ao: number
): [number, number, number] {
  const az = Math.abs(z);

  // Authentic rich British Blue coat (linear RGB calibrated to velvety #536073 .. #6f8096 in studio light)
  const dorsalWeight = smoothstep(0.68, 1.18, y) * Math.max(0.25, ny * 0.5 + 0.5);
  let r = 0.068 + 0.036 * ao - 0.008 * dorsalWeight;
  let g = 0.086 + 0.044 * ao - 0.008 * dorsalWeight;
  let b = 0.122 + 0.056 * ao - 0.006 * dorsalWeight;

  // Very gentle undercoat softness under chin & belly without bright white bib markings
  const bellyMask =
    (1 - smoothstep(0.56, 0.88, y)) * smoothstep(-0.62, 0.68, x) * (1 - smoothstep(0.06, 0.21, az));
  const chinMask =
    smoothstep(0.75, 1.00, x) * (1 - smoothstep(1.06, 1.15, y)) * (1 - smoothstep(0.02, 0.10, az));
  const softBlend = Math.min(1, Math.max(bellyMask * 0.26, chinMask * 0.34));
  if (softBlend > 0.001) {
    r = r * (1 - softBlend) + (0.092 + 0.026 * ao) * softBlend;
    g = g * (1 - softBlend) + (0.112 + 0.030 * ao) * softBlend;
    b = b * (1 - softBlend) + (0.148 + 0.038 * ao) * softBlend;
  }

  // Muted dusty silver-mauve inner ear skin/furnishings inside forward concha hollow
  if (y > 1.35 && x > 0.72 && az > 0.12 && nx > 0.32) {
    const earInterior =
      smoothstep(0.32, 0.76, nx) *
      smoothstep(1.35, 1.44, y) *
      (1 - smoothstep(1.48, 1.54, y));
    r = r * (1 - earInterior) + 0.165 * earInterior;
    g = g * (1 - earInterior) + 0.140 * earInterior;
    b = b * (1 - earInterior) + 0.162 * earInterior;
  }

  // Subtle darker slate eyeliner shadow around orbital pockets
  const eyeDist = Math.hypot(x - 1.008, y - 1.232, az - 0.100);
  if (eyeDist < 0.076) {
    const ring = (1 - smoothstep(0.042, 0.076, eyeDist)) * 0.38;
    r *= 1 - ring;
    g *= 1 - ring;
    b *= 1 - ring;
  }

  // Subtle deeper charcoal-blue tipping on tail end & nose bridge crest
  if (x < -0.96 && y > 1.32) {
    const tipMask = smoothstep(-0.96, -1.06, x) * smoothstep(1.32, 1.54, y) * 0.22;
    r *= 1 - tipMask;
    g *= 1 - tipMask;
    b *= 1 - tipMask;
  }

  return [r, g, b];
}

/** Traces +X outward->inward against SDF to seat nose, smile & whiskers flush on skin */
function probeFrontSurfaceX(xStart: number, xEnd: number, y: number, z: number): number {
  let prevX = xStart;
  const steps = 32;
  for (let i = 0; i <= steps; i++) {
    const x = xStart + ((xEnd - xStart) * i) / steps;
    if (evalBritishShorthairBodySdf(x, y, z) <= 0) {
      return (prevX + x) * 0.5;
    }
    prevX = x;
  }
  return (xStart + xEnd) * 0.5;
}

function getBritishShorthairBodyGeometry(): THREE.BufferGeometry {
  if (!cachedBritishBlueBodyGeom) {
    cachedBritishBlueBodyGeom = meshSdfSurfaceNets(evalBritishShorthairBodySdf, {
      boundsMin: [-1.18, -0.02, -0.35],
      boundsMax: [1.15, 1.66, 0.35],
      step: 0.0155,
      smoothingPasses: 2,
      computeAO: true,
      evalColor: evalBritishBlueVertexColor,
    });
  }
  return cachedBritishBlueBodyGeom;
}

export interface SurfaceCatRig {
  surfaceGroup: THREE.Group;
  headGroup: THREE.Group;
  bodyMesh: THREE.Mesh;
  tailPivot: THREE.Group;
  earPivots: THREE.Group[];
  coatMaterials: THREE.MeshPhysicalMaterial[];
  detailSurfaceMaterials: THREE.MeshPhysicalMaterial[];
  opaqueDetailMaterials: THREE.MeshPhysicalMaterial[];
  glassUniforms: CatGlassShaderUniforms;
}

/**
 * Builds the seamless SDF sculpted British Shorthair (British Blue) exterior cat
 * with GLSL velvet fur micro-normals / dual-mode crystal cutaway + multi-layer copper eyes.
 */
export function buildSculptedCatSurface(): SurfaceCatRig {
  const surfaceGroup = new THREE.Group();
  const coatMaterials: THREE.MeshPhysicalMaterial[] = [];
  const detailSurfaceMaterials: THREE.MeshPhysicalMaterial[] = [];
  const opaqueDetailMaterials: THREE.MeshPhysicalMaterial[] = [];

  const glassUniforms: CatGlassShaderUniforms = {
    uGlassMode: { value: 0.0 },
    uGlassCenterAlpha: { value: 0.042 },
    uGlassRimAlpha: { value: 0.80 },
    uRimGlowColor: { value: new THREE.Color(0x94a3b8) },
    uFurFreq: { value: 1.0 },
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
    transparent: false,
    opacity: 1,
    depthWrite: true,
  });
  applyBritishBlueCoatShader(coatMat, glassUniforms, 'full-body');
  coatMaterials.push(coatMat);

  const bodyMesh = new THREE.Mesh(getBritishShorthairBodyGeometry(), coatMat);
  bodyMesh.castShadow = true;
  bodyMesh.receiveShadow = true;
  bodyMesh.renderOrder = 20;
  surfaceGroup.add(bodyMesh);

  const headGroup = new THREE.Group();
  surfaceGroup.add(headGroup);

  const tailPivot = new THREE.Group();
  surfaceGroup.add(tailPivot);

  const earPivots: THREE.Group[] = [];

  // Slate-blue-grey British Blue nose leather + surface-probed philtrum & "W" mouth smile
  const noseY = 1.184;
  const noseSurfaceX = probeFrontSurfaceX(1.12, 0.98, noseY, 0);
  const noseAnchorX = noseSurfaceX + 0.004;

  const noseGroup = createFelineNoseAssembly({
    scale: 1.0,
    noseColor: 0x46505e,
    cleftColor: 0x1e222b,
    probeLocalZ: (lx, ly) => {
      // With Ry = +PI/2, local (lx, ly, lz) -> world (noseAnchorX + lz, noseY + ly, -lx)
      const wx = probeFrontSurfaceX(1.12, 0.98, noseY + ly, -lx);
      return wx - noseAnchorX;
    },
    registerMat: (mat) => detailSurfaceMaterials.push(mat),
  });
  noseGroup.position.set(noseAnchorX, noseY, 0);
  noseGroup.rotation.order = 'YXZ';
  noseGroup.rotation.set(0.05, Math.PI / 2, 0);
  headGroup.add(noseGroup);

  // Large round copper-amber British Shorthair eyes + real curved British Blue furred eyelids
  for (const side of [-1, 1] as const) {
    const eyeRig = createFelineEyeAssembly({
      radius: 0.045,
      medialXSign: side === 1 ? 1 : -1,
      pupilScale: [0.35, 0.74, 0.18],
      lidColor: 0x4c5a6d,
      eyelinerColor: 0x1a1e25,
      furSheenColor: 0x7b8da3,
      initialUpperRotX: -1.04,
      initialLowerRotX: 0.86,
      registerDetailMat: (mat) => detailSurfaceMaterials.push(mat),
      registerOpaqueDetailMat: (mat) => opaqueDetailMaterials.push(mat),
    });
    eyeRig.group.position.set(1.016, 1.228, side * 0.100);
    eyeRig.group.rotation.order = 'YXZ';
    eyeRig.group.rotation.set(-0.03, Math.PI / 2 - side * 0.24, side * 0.03);
    headGroup.add(eyeRig.group);
  }

  // Bilateral tapering whisker clusters & dark follicle pores embedded flush in cheek cushions
  const whiskerMat = new THREE.MeshPhysicalMaterial({
    color: 0xdbe2ea,
    roughness: 0.42,
    transparent: true,
    opacity: 0.92,
  });
  whiskerMat.userData = { surfaceOpacity: 0.92, glassOpacity: 0.24, skeletalOpacity: 0.0 };
  detailSurfaceMaterials.push(whiskerMat);

  const follicleMat = new THREE.MeshPhysicalMaterial({
    color: 0x262c35,
    roughness: 0.75,
    transparent: true,
    opacity: 0.86,
  });
  follicleMat.userData = { surfaceOpacity: 0.86, glassOpacity: 0.18, skeletalOpacity: 0.0 };
  detailSurfaceMaterials.push(follicleMat);

  const padSurfaceX = probeFrontSurfaceX(1.12, 0.98, 1.148, 0.056);
  for (const side of [-1, 1] as const) {
    const whiskerSide = new THREE.Group();
    whiskerSide.position.set(padSurfaceX - 0.002, 1.148, side * 0.056);
    buildTaperingWhiskerRow(whiskerSide, {
      side,
      forwardAxis: 'plusX',
      scale: 0.96,
      whiskerMat,
      follicleMat,
    });
    headGroup.add(whiskerSide);
  }

  return {
    surfaceGroup,
    headGroup,
    bodyMesh,
    tailPivot,
    earPivots,
    coatMaterials,
    detailSurfaceMaterials,
    opaqueDetailMaterials,
    glassUniforms,
  };
}
