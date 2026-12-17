import * as THREE from 'three';
import {
  createIrisDiscGeometry,
  getFelineIrisTexture,
  getFurMicroBumpTexture,
  getNoseLeatherBumpTexture,
} from './catTextures';
import { createTaperedCurveGeometry } from './loftGeometry';

export interface FelineEyeOptions {
  radius: number;
  /** Sign of local +X pointing toward the nasal bridge (+1 or -1) */
  medialXSign: number;
  pupilScale?: [number, number, number];
  lidColor?: number;
  eyelinerColor?: number;
  furSheenColor?: number;
  /** Initial X rotation for upper lid (-0.82 wide open .. +0.24 squinted) */
  initialUpperRotX?: number;
  /** Initial X rotation for lower lid (+0.66 wide open .. -0.18 squinted) */
  initialLowerRotX?: number;
  /** Materials for ocular structures (sclera, iris, pupil, cornea) */
  registerDetailMat?: (mat: THREE.MeshPhysicalMaterial) => void;
  /** Opaque furred eyelid & caruncle materials */
  registerOpaqueDetailMat?: (mat: THREE.MeshPhysicalMaterial) => void;
}

export interface FelineEyeRig {
  group: THREE.Group;
  upperLid: THREE.Mesh;
  lowerLid: THREE.Mesh;
}

/**
 * Helper to tag opacity targets cleanly so glossy corneas aren't forced opaque
 * and cutaways fade ocular landmarks gracefully.
 */
function tagOpacityPreset(
  mat: THREE.Material,
  surfaceOpacity: number,
  glassOpacity: number,
  skeletalOpacity: number
): void {
  mat.userData.surfaceOpacity = surfaceOpacity;
  mat.userData.glassOpacity = glassOpacity;
  mat.userData.skeletalOpacity = skeletalOpacity;
}

/**
 * Builds an anatomical multi-layer British Shorthair eye assembly:
 * sclera globe, recessed 512px copper-amber radial-fiber iris, vertical feline pupil,
 * crystal wet cornea dome with catchlight, medial canthus caruncle, and curved furred
 * eyelids with dark mucosal rims that rotate naturally around the eye center.
 */
export function createFelineEyeAssembly(opts: FelineEyeOptions): FelineEyeRig {
  const {
    radius,
    medialXSign,
    pupilScale = [0.34, 0.76, 0.18],
    lidColor = 0x4e5c70,
    eyelinerColor = 0x1a1e25,
    furSheenColor = 0x7b8da3,
    initialUpperRotX = -0.80,
    initialLowerRotX = 0.64,
    registerDetailMat,
    registerOpaqueDetailMat,
  } = opts;

  const group = new THREE.Group();
  const irisTex = getFelineIrisTexture();
  const furBump = getFurMicroBumpTexture();

  const scleraMat = new THREE.MeshPhysicalMaterial({
    color: 0xf4f0e8,
    roughness: 0.20,
    clearcoat: 0.78,
    transparent: Boolean(registerDetailMat),
    opacity: 1,
  });
  tagOpacityPreset(scleraMat, 1.0, 0.10, 0.0);
  registerDetailMat?.(scleraMat);

  const scleraGeom = new THREE.SphereGeometry(radius * 0.96, 26, 18);
  scleraGeom.scale(1.02, 1.0, 0.88);
  group.add(new THREE.Mesh(scleraGeom, scleraMat));

  // Rich British Shorthair copper-amber concave-convex iris disc
  const irisMat = new THREE.MeshPhysicalMaterial({
    map: irisTex,
    emissive: new THREE.Color(0x522106),
    emissiveIntensity: 0.14,
    roughness: 0.16,
    metalness: 0.02,
    clearcoat: 0.85,
    clearcoatRoughness: 0.06,
    transparent: Boolean(registerDetailMat),
    opacity: 1,
  });
  tagOpacityPreset(irisMat, 1.0, 0.14, 0.0);
  registerDetailMat?.(irisMat);

  const iris = new THREE.Mesh(
    createIrisDiscGeometry(radius * 0.92, radius * 0.16),
    irisMat
  );
  iris.position.set(0, 0, radius * 0.62);
  iris.renderOrder = 22;
  group.add(iris);

  // Glossy black feline vertical pupil
  const pupilMat = new THREE.MeshPhysicalMaterial({
    color: 0x060609,
    roughness: 0.08,
    clearcoat: 0.72,
    transparent: Boolean(registerDetailMat),
    opacity: 1,
  });
  tagOpacityPreset(pupilMat, 1.0, 0.14, 0.0);
  registerDetailMat?.(pupilMat);

  const pupil = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.45, 16, 14), pupilMat);
  pupil.position.set(0, 0, radius * 0.78);
  pupil.scale.set(...pupilScale);
  pupil.renderOrder = 23;
  group.add(pupil);

  // Crystal wet cornea dome (stays transparent — never set to 0.99 opaque!)
  const corneaMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff,
    roughness: 0.02,
    metalness: 0.0,
    clearcoat: 1.0,
    clearcoatRoughness: 0.02,
    ior: 1.48,
    reflectivity: 1.0,
    transparent: true,
    opacity: 0.15,
    depthWrite: false,
  });
  tagOpacityPreset(corneaMat, 0.15, 0.05, 0.0);
  registerDetailMat?.(corneaMat);

  const corneaGeom = new THREE.SphereGeometry(radius * 1.03, 24, 16);
  corneaGeom.scale(1.02, 1.0, 0.96);
  const cornea = new THREE.Mesh(corneaGeom, corneaMat);
  cornea.renderOrder = 24;
  group.add(cornea);

  const catchlightMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff,
    emissive: new THREE.Color(0xffffff),
    emissiveIntensity: 0.95,
    roughness: 0.05,
    transparent: true,
    opacity: 0.88,
    depthWrite: false,
  });
  tagOpacityPreset(catchlightMat, 0.88, 0.22, 0.0);
  registerDetailMat?.(catchlightMat);

  const catchlight = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 0.11, 10, 10),
    catchlightMat
  );
  catchlight.position.set(-medialXSign * radius * 0.28, radius * 0.28, radius * 0.96);
  catchlight.renderOrder = 26;
  group.add(catchlight);

  // Medial canthus dark tear caruncle
  const caruncleMat = new THREE.MeshPhysicalMaterial({
    color: 0x221b1f,
    roughness: 0.16,
    clearcoat: 0.85,
    transparent: Boolean(registerOpaqueDetailMat),
    opacity: 1,
  });
  tagOpacityPreset(caruncleMat, 1.0, 0.16, 0.0);
  registerOpaqueDetailMat?.(caruncleMat);

  const caruncle = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 0.16, 10, 10),
    caruncleMat
  );
  caruncle.position.set(medialXSign * radius * 0.84, -radius * 0.14, radius * 0.56);
  caruncle.scale.set(1.25, 0.85, 0.72);
  group.add(caruncle);

  // Furred British Blue upper/lower eyelids + clean front-hemisphere mucosal eyeliner margins
  const lidMat = new THREE.MeshPhysicalMaterial({
    color: lidColor,
    bumpMap: furBump,
    bumpScale: 0.004,
    roughness: 0.80,
    metalness: 0.0,
    clearcoat: 0.0,
    sheen: 0.45,
    sheenRoughness: 0.68,
    sheenColor: new THREE.Color(furSheenColor),
    side: THREE.FrontSide,
    transparent: Boolean(registerOpaqueDetailMat),
    opacity: 1,
  });
  tagOpacityPreset(lidMat, 1.0, 0.10, 0.0);
  registerOpaqueDetailMat?.(lidMat);

  const lidEdgeMat = new THREE.MeshPhysicalMaterial({
    color: eyelinerColor,
    roughness: 0.34,
    clearcoat: 0.25,
    transparent: Boolean(registerOpaqueDetailMat),
    opacity: 1,
  });
  tagOpacityPreset(lidEdgeMat, 1.0, 0.14, 0.0);
  registerOpaqueDetailMat?.(lidEdgeMat);

  const upperLid = new THREE.Mesh(
    new THREE.SphereGeometry(radius * 1.075, 28, 16, 0, Math.PI * 2, 0, Math.PI * 0.49),
    lidMat
  );
  const upperRim = new THREE.Mesh(
    new THREE.TorusGeometry(radius * 1.075, radius * 0.022, 10, 32, Math.PI),
    lidEdgeMat
  );
  upperRim.rotation.x = Math.PI / 2;
  upperLid.add(upperRim);
  upperLid.rotation.x = initialUpperRotX;
  group.add(upperLid);

  const lowerLid = new THREE.Mesh(
    new THREE.SphereGeometry(
      radius * 1.065,
      28,
      16,
      0,
      Math.PI * 2,
      Math.PI * 0.51,
      Math.PI * 0.49
    ),
    lidMat
  );
  const lowerRim = new THREE.Mesh(
    new THREE.TorusGeometry(radius * 1.065, radius * 0.018, 10, 32, Math.PI),
    lidEdgeMat
  );
  lowerRim.rotation.x = Math.PI / 2;
  lowerLid.add(lowerRim);
  lowerLid.rotation.x = initialLowerRotX;
  group.add(lowerLid);

  return { group, upperLid, lowerLid };
}

export interface FelineNoseOptions {
  /** Uniform scale multiplier (1.0 for full cat, ~1.22 for Pain Check bust) */
  scale: number;
  /** British Blue standard requires slate-blue-grey rhinarium */
  noseColor?: number;
  cleftColor?: number;
  /** Optional sampler taking local (x, y) around nose center and returning surface +Z */
  probeLocalZ?: (localX: number, localY: number) => number;
  registerMat?: (mat: THREE.MeshPhysicalMaterial) => void;
}

/**
 * Builds an anatomical cat rhinarium leather nose: pebbled slate-blue-grey inverted
 * triangle pad, dark comma nostril slits, surface-hugging philtrum cleft, and
 * bilateral feline "W" upper-lip smile arcs.
 */
export function createFelineNoseAssembly(opts: FelineNoseOptions): THREE.Group {
  const {
    scale,
    noseColor = 0x576170,
    cleftColor = 0x20242c,
    probeLocalZ,
    registerMat,
  } = opts;

  const group = new THREE.Group();
  const noseBump = getNoseLeatherBumpTexture();

  const noseMat = new THREE.MeshPhysicalMaterial({
    color: noseColor,
    bumpMap: noseBump,
    bumpScale: 0.0085,
    roughness: 0.42,
    metalness: 0.02,
    clearcoat: 0.18,
    clearcoatRoughness: 0.32,
    transparent: Boolean(registerMat),
    opacity: 1,
  });
  tagOpacityPreset(noseMat, 1.0, 0.25, 0.06);
  registerMat?.(noseMat);

  const cleftMat = new THREE.MeshPhysicalMaterial({
    color: cleftColor,
    roughness: 0.36,
    clearcoat: 0.12,
    transparent: Boolean(registerMat),
    opacity: 1,
  });
  tagOpacityPreset(cleftMat, 1.0, 0.20, 0.0);
  registerMat?.(cleftMat);

  // Sculpted inverted-triangle/heart British Blue nose pad
  const nosePadGeom = new THREE.SphereGeometry(0.025 * scale, 22, 18);
  nosePadGeom.scale(1.18, 0.88, 0.72);
  const pos = nosePadGeom.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    const z = pos.getZ(i);
    const yn = y / (0.025 * scale * 0.88);
    const widthTaper = yn >= 0 ? 1.0 + yn * 0.22 : Math.max(0.32, 1.0 + yn * 0.65);
    pos.setX(i, x * widthTaper);
    if (yn < 0.35 && Math.abs(x) < 0.008 * scale) {
      pos.setZ(i, z - 0.0022 * scale * (1 - Math.abs(x) / (0.008 * scale)));
    }
  }
  nosePadGeom.computeVertexNormals();
  const nosePad = new THREE.Mesh(nosePadGeom, noseMat);
  nosePad.renderOrder = 24;
  group.add(nosePad);

  // Dark comma-shaped nostril slits curving down-inward
  for (const side of [-1, 1]) {
    const nostrilCurve = createTaperedCurveGeometry(
      [
        [side * 0.0145 * scale, 0.004 * scale, 0.0115 * scale],
        [side * 0.0115 * scale, -0.001 * scale, 0.0165 * scale],
        [side * 0.0075 * scale, -0.007 * scale, 0.015 * scale],
      ],
      [0.0032 * scale, 0.0044 * scale, 0.0022 * scale],
      10,
      8
    );
    const nostril = new THREE.Mesh(nostrilCurve, cleftMat);
    nostril.renderOrder = 25;
    group.add(nostril);
  }

  const zAt = (lx: number, ly: number, fallbackZ: number) =>
    probeLocalZ ? probeLocalZ(lx, ly) + 0.0012 : fallbackZ;

  // Vertical philtrum stem probing exact skin contour down to upper-lip apex
  const philtrumPts: Array<[number, number, number]> = [
    [0, -0.014 * scale, zAt(0, -0.014 * scale, 0.012 * scale)],
    [0, -0.028 * scale, zAt(0, -0.028 * scale, 0.009 * scale)],
    [0, -0.043 * scale, zAt(0, -0.043 * scale, 0.005 * scale)],
  ];
  const philtrumStem = new THREE.Mesh(
    createTaperedCurveGeometry(
      philtrumPts,
      [0.0025 * scale, 0.0023 * scale, 0.0018 * scale],
      10,
      8
    ),
    cleftMat
  );
  philtrumStem.renderOrder = 25;
  group.add(philtrumStem);

  // Bilateral feline "W" mouth smile creases wrapping flush along muzzle cushions
  for (const side of [-1, 1] as const) {
    const x1 = side * 0.018 * scale;
    const y1 = -0.050 * scale;
    const x2 = side * 0.036 * scale;
    const y2 = -0.047 * scale;
    const x3 = side * 0.052 * scale;
    const y3 = -0.036 * scale;
    const mouthArc = new THREE.Mesh(
      createTaperedCurveGeometry(
        [
          philtrumPts[2],
          [x1, y1, zAt(x1, y1, 0.002 * scale)],
          [x2, y2, zAt(x2, y2, -0.007 * scale)],
          [x3, y3, zAt(x3, y3, -0.019 * scale)],
        ],
        [0.0019 * scale, 0.0023 * scale, 0.0020 * scale, 0.0013 * scale],
        12,
        8
      ),
      cleftMat
    );
    mouthArc.renderOrder = 25;
    group.add(mouthArc);
  }

  return group;
}

/**
 * Adds a staggered anatomical grid of feline whisker follicles (dark skin pores)
 * and gently arching tapered translucent bristles anchored flush to the muzzle pads.
 */
export function buildTaperingWhiskerRow(
  group: THREE.Group,
  opts: {
    side: -1 | 1;
    forwardAxis: 'plusZ' | 'plusX';
    scale: number;
    whiskerMat: THREE.Material;
    follicleMat: THREE.Material;
  }
): void {
  const { side, forwardAxis, scale, whiskerMat, follicleMat } = opts;

  const specs: Array<{ dy: number; df: number; dl: number; len: number; droop: number }> = [
    { dy: 0.012, df: 0.006, dl: 0.0, len: 0.155, droop: 0.036 },
    { dy: 0.004, df: 0.010, dl: 0.003, len: 0.175, droop: 0.044 },
    { dy: -0.004, df: 0.007, dl: 0.005, len: 0.168, droop: 0.052 },
    { dy: -0.012, df: 0.002, dl: 0.002, len: 0.148, droop: 0.058 },
    { dy: 0.008, df: -0.006, dl: 0.008, len: 0.132, droop: 0.042 },
  ];

  for (const w of specs) {
    const rootDepth = -0.005 * scale;
    const start: [number, number, number] =
      forwardAxis === 'plusZ'
        ? [side * w.dl * scale, w.dy * scale, w.df * scale]
        : [w.df * scale, w.dy * scale, side * w.dl * scale];
    const buriedStart: [number, number, number] =
      forwardAxis === 'plusZ'
        ? [start[0], start[1], start[2] + rootDepth]
        : [start[0] + rootDepth, start[1], start[2]];

    const follicle = new THREE.Mesh(
      new THREE.SphereGeometry(0.0014 * scale, 6, 6),
      follicleMat
    );
    follicle.position.set(...start);
    group.add(follicle);

    const pts: Array<[number, number, number]> =
      forwardAxis === 'plusZ'
        ? [
            buriedStart,
            [side * (w.dl + w.len * 0.42) * scale, (w.dy - w.droop * 0.25) * scale, (w.df + 0.018) * scale],
            [side * (w.dl + w.len) * scale, (w.dy - w.droop) * scale, (w.df + 0.008) * scale],
          ]
        : [
            buriedStart,
            [(w.df + 0.016) * scale, (w.dy - w.droop * 0.22) * scale, side * (w.dl + w.len * 0.45) * scale],
            [(w.df + 0.002) * scale, (w.dy - w.droop) * scale, side * (w.dl + w.len) * scale],
          ];

    const geom = createTaperedCurveGeometry(
      pts,
      [0.0012 * scale, 0.00068 * scale, 0.00026 * scale],
      10,
      6
    );
    group.add(new THREE.Mesh(geom, whiskerMat));
  }
}
