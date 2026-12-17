import * as THREE from 'three';
import type { OrganId } from '../../types/feline';
import { createLoftedGeometry, createTaperedCurveGeometry, type LoftSlice } from './loftGeometry';
import { getCatMandibleGeometry, getCatSkullGeometry } from './catSkull';
import { getOrganTextures } from './organTextures';

export interface OrganMaterialEntry {
  material: THREE.MeshPhysicalMaterial;
  baseColor: THREE.Color;
  baseEmissive: THREE.Color;
  baseOpacity: number;
  organId: OrganId;
}

export interface OrganMaterialOpts {
  roughness?: number;
  metalness?: number;
  opacity?: number;
  clearcoat?: number;
  clearcoatRoughness?: number;
  map?: THREE.Texture;
  bumpMap?: THREE.Texture;
  bumpScale?: number;
  vertexColors?: boolean;
  doubleSided?: boolean;
}

export type RegisterOrganMatFn = (
  organId: OrganId,
  colorHex: string,
  emissiveHex: string,
  opts?: OrganMaterialOpts
) => THREE.MeshPhysicalMaterial;

export interface OrganRig {
  skeletonGroup: THREE.Group;
  skeletonTeethGroup: THREE.Group;
  tailBoneGroup: THREE.Group;
  heartPivot: THREE.Group;
  lungsPivot: THREE.Group;
  maleUrethraGroup: THREE.Group;
  femaleUrethraGroup: THREE.Group;
  narrowingRing: THREE.Mesh;
}

interface BuildContext {
  organGroup: THREE.Group;
  skeletonGroup: THREE.Group;
  skeletonTeethGroup: THREE.Group;
  raycastTargets: THREE.Object3D[];
  registerOrganMat: RegisterOrganMatFn;
}

function tagMesh(
  mesh: THREE.Mesh,
  organId: OrganId,
  label: string,
  raycastTargets: THREE.Object3D[]
): THREE.Mesh {
  mesh.userData.organId = organId;
  mesh.userData.organLabel = label;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  raycastTargets.push(mesh);
  return mesh;
}

function addBoneSpan(
  parent: THREE.Object3D,
  pts: [number, number, number][],
  radii: number[],
  material: THREE.Material,
  organId: OrganId,
  label: string,
  raycastTargets: THREE.Object3D[],
  radialSegments = 12,
  tubularSegments = 18
): THREE.Mesh {
  const geom = createTaperedCurveGeometry(pts, radii, tubularSegments, radialSegments);
  const mesh = new THREE.Mesh(geom, material);
  tagMesh(mesh, organId, label, raycastTargets);
  parent.add(mesh);
  return mesh;
}

function addCondyleKnob(
  parent: THREE.Object3D,
  pos: [number, number, number],
  scale: [number, number, number],
  material: THREE.Material,
  organId: OrganId,
  label: string,
  raycastTargets: THREE.Object3D[]
): THREE.Mesh {
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(1, 14, 10), material);
  mesh.position.set(pos[0], pos[1], pos[2]);
  mesh.scale.set(scale[0], scale[1], scale[2]);
  tagMesh(mesh, organId, label, raycastTargets);
  parent.add(mesh);
  return mesh;
}

function populateDentalArcade(
  parent: THREE.Object3D,
  enamelMat: THREE.Material,
  organId: OrganId,
  raycastTargets: THREE.Object3D[]
): void {
  const label = organId === 'musculoskeletal' ? 'Feline Cranial Dentition' : 'Fangs & Teeth';

  // 6 small upper + 6 small lower incisors across the rostral alveolar arch
  for (let i = 0; i < 6; i++) {
    const zPos = (i - 2.5) * 0.0056;
    const upperInc = new THREE.Mesh(new THREE.ConeGeometry(0.0023, 0.009, 8), enamelMat);
    upperInc.position.set(1.044 - Math.abs(i - 2.5) * 0.0012, 1.147, zPos);
    upperInc.rotation.set(Math.PI, 0, -0.14);
    tagMesh(upperInc, organId, label, raycastTargets);
    parent.add(upperInc);

    const lowerInc = new THREE.Mesh(new THREE.ConeGeometry(0.0021, 0.008, 8), enamelMat);
    lowerInc.position.set(1.036 - Math.abs(i - 2.5) * 0.0012, 1.135, zPos * 0.88);
    lowerInc.rotation.z = -0.12;
    tagMesh(lowerInc, organId, label, raycastTargets);
    parent.add(lowerInc);
  }

  // Bilateral canines, premolars & sectorial carnassials
  for (const side of [-1, 1] as const) {
    const upperCanine = addBoneSpan(
      parent,
      [
        [1.036, 1.149, side * 0.032],
        [1.038, 1.126, side * 0.0315],
        [1.034, 1.106, side * 0.030],
      ],
      [0.0062, 0.0042, 0.0011],
      enamelMat,
      organId,
      organId === 'musculoskeletal' ? 'Maxillary Canine' : 'Canine Fangs',
      raycastTargets,
      10,
      10
    );
    upperCanine.castShadow = true;

    addBoneSpan(
      parent,
      [
        [1.028, 1.132, side * 0.025],
        [1.031, 1.149, side * 0.0255],
        [1.029, 1.163, side * 0.025],
      ],
      [0.0055, 0.0038, 0.0010],
      enamelMat,
      organId,
      organId === 'musculoskeletal' ? 'Mandibular Canine' : 'Canine Fangs',
      raycastTargets,
      10,
      10
    );

    const upperCheekTeeth: Array<{ x: number; y: number; z: number; h: number; w: number }> = [
      { x: 1.008, y: 1.146, z: side * 0.044, h: 0.011, w: 0.0038 },
      { x: 0.986, y: 1.147, z: side * 0.052, h: 0.014, w: 0.0052 },
      { x: 0.962, y: 1.150, z: side * 0.058, h: 0.015, w: 0.0060 }, // P4 carnassial
      { x: 0.944, y: 1.153, z: side * 0.060, h: 0.008, w: 0.0035 },
    ];
    for (const t of upperCheekTeeth) {
      const crown = new THREE.Mesh(new THREE.ConeGeometry(t.w, t.h, 7), enamelMat);
      crown.position.set(t.x, t.y, t.z);
      crown.rotation.x = Math.PI;
      tagMesh(
        crown,
        organId,
        organId === 'musculoskeletal' ? 'Carnassial & Premolars' : 'Cheek Teeth',
        raycastTargets
      );
      parent.add(crown);
    }

    const lowerCheekTeeth: Array<{ x: number; y: number; z: number; h: number; w: number }> = [
      { x: 0.998, y: 1.136, z: side * 0.040, h: 0.010, w: 0.0035 },
      { x: 0.976, y: 1.138, z: side * 0.048, h: 0.013, w: 0.0046 },
      { x: 0.952, y: 1.140, z: side * 0.053, h: 0.014, w: 0.0055 }, // M1 carnassial
    ];
    for (const t of lowerCheekTeeth) {
      const crown = new THREE.Mesh(new THREE.ConeGeometry(t.w, t.h, 7), enamelMat);
      crown.position.set(t.x, t.y, t.z);
      tagMesh(
        crown,
        organId,
        organId === 'musculoskeletal' ? 'Carnassial & Premolars' : 'Cheek Teeth',
        raycastTargets
      );
      parent.add(crown);
    }
  }
}

function buildFelineSkullAndTeeth(
  ctx: BuildContext,
  skullBoneMat: THREE.Material,
  enamelMat: THREE.Material
): void {
  const cranium = new THREE.Mesh(getCatSkullGeometry(), skullBoneMat);
  tagMesh(cranium, 'musculoskeletal', 'Feline Cranium & Orbits', ctx.raycastTargets);
  ctx.skeletonGroup.add(cranium);

  const mandible = new THREE.Mesh(getCatMandibleGeometry(), skullBoneMat);
  tagMesh(mandible, 'musculoskeletal', 'Articulated Mandible', ctx.raycastTargets);
  ctx.skeletonGroup.add(mandible);

  populateDentalArcade(ctx.skeletonTeethGroup, enamelMat, 'musculoskeletal', ctx.raycastTargets);
  ctx.skeletonGroup.add(ctx.skeletonTeethGroup);
}

function buildVertebralColumnAndTail(
  ctx: BuildContext,
  boneMat: THREE.Material,
  cartilageMat: THREE.Material
): THREE.Group {
  const spineGroup = new THREE.Group();
  const spineCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.75, 1.205, 0), // C1 occiput base
    new THREE.Vector3(0.68, 1.125, 0), // mid cervical
    new THREE.Vector3(0.58, 1.032, 0), // C7
    new THREE.Vector3(0.46, 0.992, 0), // cranial thoracic
    new THREE.Vector3(0.24, 0.996, 0), // mid thoracic
    new THREE.Vector3(0.02, 0.992, 0), // anticlinal T11
    new THREE.Vector3(-0.22, 0.986, 0), // lumbar
    new THREE.Vector3(-0.46, 0.976, 0), // L7
    new THREE.Vector3(-0.62, 0.960, 0), // Sacrum
  ]);

  const up = new THREE.Vector3(0, 1, 0);
  const vCount = 27; // C1..C7 (0..6), T1..T13 (7..19), L1..L7 (20..26)
  for (let i = 0; i < vCount; i++) {
    const t = (i / vCount) * 0.88;
    const pos = spineCurve.getPoint(t);
    const tangent = spineCurve.getTangent(t).normalize();
    const isCervical = i < 7;
    const isThoracic = i >= 7 && i < 20;
    const label = isCervical
      ? i === 0
        ? 'Atlas (C1) & Cervical Spine'
        : i === 1
          ? 'Axis (C2) & Cervical Spine'
          : 'Cervical Vertebrae (C1–C7)'
      : isThoracic
        ? 'Thoracic Vertebrae (T1–T13)'
        : 'Lumbar Vertebrae (L1–L7)';

    const q = new THREE.Quaternion().setFromUnitVectors(up, tangent);
    const vert = new THREE.Group();
    vert.position.copy(pos);
    vert.quaternion.copy(q);

    const bodyR = isCervical ? 0.020 : isThoracic ? 0.022 : 0.0255;
    const bodyH = isCervical ? 0.024 : isThoracic ? 0.021 : 0.026;
    const centrum = new THREE.Mesh(
      new THREE.CylinderGeometry(bodyR, bodyR * 0.92, bodyH, 12),
      boneMat
    );
    tagMesh(centrum, 'musculoskeletal', label, ctx.raycastTargets);
    vert.add(centrum);

    // Intervertebral fibrocartilage disc pad between adjacent vertebrae
    if (i < vCount - 1) {
      const disc = new THREE.Mesh(
        new THREE.CylinderGeometry(bodyR * 0.86, bodyR * 0.86, 0.0055, 12),
        cartilageMat
      );
      disc.position.y = -bodyH * 0.56;
      tagMesh(disc, 'musculoskeletal', 'Intervertebral Discs', ctx.raycastTargets);
      vert.add(disc);
    }

    // Region-specific vertebral processes in local frame (+Z lateral, dorsal roughly +X after neck pitch)
    const dorsalVec = new THREE.Vector3(0, 1, 0);
    // Project global +Y perpendicular to tangent for dorsal neural spine direction
    const globalY = new THREE.Vector3(0, 1, 0);
    const dorsalWorld = globalY.clone().addScaledVector(tangent, -globalY.dot(tangent)).normalize();
    const dorsalLocal = dorsalWorld.clone().applyQuaternion(q.clone().invert()).normalize();

    if (i === 0) {
      // C1 Atlas: flared alate lateral wings, low dorsal arch
      for (const side of [-1, 1] as const) {
        const wing = new THREE.Mesh(new THREE.BoxGeometry(0.012, 0.020, 0.032), boneMat);
        wing.position.set(0, 0, side * 0.028);
        tagMesh(wing, 'musculoskeletal', label, ctx.raycastTargets);
        vert.add(wing);
      }
    } else if (i === 1) {
      // C2 Axis: signature blade-like dorsal spinous crest
      const crest = new THREE.Mesh(new THREE.BoxGeometry(0.034, 0.034, 0.008), boneMat);
      crest.position.copy(dorsalLocal.clone().multiplyScalar(0.028));
      tagMesh(crest, 'musculoskeletal', label, ctx.raycastTargets);
      vert.add(crest);
    } else if (isThoracic) {
      // Tall spinous processes sloping caudally up to T11 anticlinal (i = 17), upright after
      const tIdx = i - 7;
      const spineLen = 0.032 + Math.sin((tIdx / 12) * Math.PI) * 0.026;
      const proc = new THREE.Mesh(new THREE.BoxGeometry(0.012, spineLen, 0.007), boneMat);
      const tiltAngle = tIdx < 10 ? 0.36 - tIdx * 0.02 : tIdx === 10 ? 0.0 : -0.18;
      proc.position.copy(dorsalLocal.clone().multiplyScalar(0.018 + spineLen * 0.45));
      proc.quaternion.setFromUnitVectors(up, dorsalLocal);
      proc.rotateZ(tiltAngle);
      tagMesh(proc, 'musculoskeletal', label, ctx.raycastTargets);
      vert.add(proc);
    } else if (!isCervical) {
      // Lumbar: stout dorsal spine + paired forward-swept cranioventral transverse processes
      const lSpine = new THREE.Mesh(new THREE.BoxGeometry(0.014, 0.030, 0.008), boneMat);
      lSpine.position.copy(dorsalLocal.clone().multiplyScalar(0.026));
      lSpine.quaternion.setFromUnitVectors(up, dorsalLocal);
      tagMesh(lSpine, 'musculoskeletal', label, ctx.raycastTargets);
      vert.add(lSpine);

      for (const side of [-1, 1] as const) {
        const trans = new THREE.Mesh(new THREE.BoxGeometry(0.009, 0.012, 0.036), boneMat);
        trans.position.set(0.004, 0.008, side * 0.032);
        trans.rotation.y = side * 0.34;
        tagMesh(trans, 'musculoskeletal', label, ctx.raycastTargets);
        vert.add(trans);
      }
    }

    spineGroup.add(vert);
  }

  // Fused triangular Sacrum (S1–S3) bridging lumbar column into pelvis & tail base
  const sacrum = addBoneSpan(
    spineGroup,
    [
      [-0.51, 0.972, 0],
      [-0.59, 0.962, 0],
      [-0.67, 0.952, 0],
    ],
    [0.034, 0.028, 0.022],
    boneMat,
    'musculoskeletal',
    'Fused Sacrum (S1–S3)',
    ctx.raycastTargets,
    12,
    10
  );
  for (const side of [-1, 1] as const) {
    addCondyleKnob(
      sacrum,
      [-0.54, 0.970, side * 0.036],
      [0.028, 0.020, 0.022],
      boneMat,
      'musculoskeletal',
      'Fused Sacrum (S1–S3)',
      ctx.raycastTargets
    );
  }

  ctx.skeletonGroup.add(spineGroup);

  // 20 articulated caudal vertebrae following British Shorthair blunt tail SDF curve
  const tailBoneGroup = new THREE.Group();
  const tailCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-0.70, 0.952, 0),
    new THREE.Vector3(-0.94, 0.992, 0),
    new THREE.Vector3(-1.09, 1.220, 0),
    new THREE.Vector3(-1.10, 1.440, 0),
    new THREE.Vector3(-1.00, 1.545, 0),
  ]);

  const tailCount = 20;
  for (let c = 0; c < tailCount; c++) {
    const u = c / (tailCount - 1);
    const p = tailCurve.getPoint(u);
    const tan = tailCurve.getTangent(u).normalize();
    const r = 0.020 * (1 - u * 0.68);
    const segLen = 0.036 * (1 - u * 0.34);

    const seg = new THREE.Group();
    seg.position.copy(p);
    seg.quaternion.setFromUnitVectors(up, tan);

    const shaft = new THREE.Mesh(
      new THREE.CylinderGeometry(r * 0.72, r * 0.86, segLen, 10),
      boneMat
    );
    tagMesh(shaft, 'musculoskeletal', 'Caudal Tail Vertebrae (Cd1–Cd20)', ctx.raycastTargets);
    seg.add(shaft);

    // Subtle articular proximal/distal hourglass epiphyses + proximal transverse processes
    for (const endSign of [-1, 1] as const) {
      const flare = new THREE.Mesh(new THREE.SphereGeometry(r * 0.98, 8, 6), boneMat);
      flare.position.y = endSign * segLen * 0.44;
      flare.scale.set(1.0, 0.65, 1.15);
      tagMesh(flare, 'musculoskeletal', 'Caudal Tail Vertebrae (Cd1–Cd20)', ctx.raycastTargets);
      seg.add(flare);
    }

    if (c < 5) {
      for (const side of [-1, 1] as const) {
        const wing = new THREE.Mesh(new THREE.BoxGeometry(0.006, 0.008, r * 1.9), boneMat);
        wing.position.set(0, -segLen * 0.12, side * r * 0.95);
        tagMesh(wing, 'musculoskeletal', 'Caudal Tail Vertebrae (Cd1–Cd20)', ctx.raycastTargets);
        seg.add(wing);
      }
    }

    if (c < tailCount - 1) {
      const cdDisc = new THREE.Mesh(
        new THREE.CylinderGeometry(r * 0.75, r * 0.75, 0.0045, 8),
        cartilageMat
      );
      cdDisc.position.y = segLen * 0.54;
      tagMesh(cdDisc, 'musculoskeletal', 'Intervertebral Discs', ctx.raycastTargets);
      seg.add(cdDisc);
    }

    tailBoneGroup.add(seg);
  }
  ctx.skeletonGroup.add(tailBoneGroup);

  return tailBoneGroup;
}

function buildRibcageSternumClavicles(
  ctx: BuildContext,
  boneMat: THREE.Material,
  cartilageMat: THREE.Material
): void {
  // Segmented sternum: manubrium + 6 bony sternebrae + xiphoid cartilage
  const sternalPoints: [number, number, number][] = [
    [0.515, 0.818, 0], // Manubrium cranial tip
    [0.455, 0.778, 0],
    [0.395, 0.754, 0],
    [0.335, 0.738, 0],
    [0.275, 0.728, 0],
    [0.215, 0.724, 0],
    [0.155, 0.726, 0],
    [0.095, 0.732, 0],
  ];

  const manubrium = addBoneSpan(
    ctx.skeletonGroup,
    [sternalPoints[0], sternalPoints[1]],
    [0.015, 0.012],
    boneMat,
    'musculoskeletal',
    'Manubrium & Segmented Sternum',
    ctx.raycastTargets,
    10,
    8
  );
  manubrium.castShadow = true;

  for (let s = 1; s < 7; s++) {
    const a = new THREE.Vector3(...sternalPoints[s]);
    const b = new THREE.Vector3(...sternalPoints[s + 1]);
    const mid = a.clone().lerp(b, 0.5);
    const len = a.distanceTo(b) * 0.76;
    const segMesh = new THREE.Mesh(
      new THREE.CylinderGeometry(0.010, 0.010, len, 10),
      boneMat
    );
    segMesh.position.copy(mid);
    segMesh.quaternion.setFromUnitVectors(
      new THREE.Vector3(0, 1, 0),
      b.clone().sub(a).normalize()
    );
    tagMesh(segMesh, 'musculoskeletal', 'Manubrium & Segmented Sternum', ctx.raycastTargets);
    ctx.skeletonGroup.add(segMesh);

    const synchondrosis = new THREE.Mesh(
      new THREE.SphereGeometry(0.0105, 8, 6),
      cartilageMat
    );
    synchondrosis.position.copy(b);
    tagMesh(
      synchondrosis,
      'musculoskeletal',
      'Costal Cartilages & Sternal Synchondroses',
      ctx.raycastTargets
    );
    ctx.skeletonGroup.add(synchondrosis);
  }

  // Xiphoid process cartilage paddle
  const xiphoid = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.014, 0.052, 10), cartilageMat);
  xiphoid.position.set(0.064, 0.736, 0);
  xiphoid.rotation.z = -1.42;
  xiphoid.scale.set(1.0, 1.0, 1.5);
  tagMesh(xiphoid, 'musculoskeletal', 'Xiphoid Process Cartilage', ctx.raycastTargets);
  ctx.skeletonGroup.add(xiphoid);

  // Free-floating vestigial feline clavicles ahead of shoulder joints
  for (const side of [-1, 1] as const) {
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [0.562, 0.905, side * 0.068],
        [0.548, 0.916, side * 0.095],
        [0.525, 0.922, side * 0.118],
      ],
      [0.0038, 0.0044, 0.0032],
      boneMat,
      'musculoskeletal',
      'Vestigial Free-Floating Clavicles',
      ctx.raycastTargets,
      8,
      10
    );
  }

  // 13 true pairs of feline ribs (Pairs 1-9 sternal, 10-12 costal arch, 13 floating)
  for (let i = 0; i < 13; i++) {
    const f = i / 12;
    const xVert = 0.48 - f * 0.48;
    const yVert = 0.988 - Math.abs(f - 0.35) * 0.008;
    const widthProfile = Math.sin((0.18 + f * 0.72) * Math.PI);
    const zMax = 0.094 + widthProfile * 0.072;
    const bellyDrop = 0.215 + widthProfile * 0.048;
    const xSweep = xVert - 0.032 - f * 0.036;

    for (const side of [-1, 1] as const) {
      // Bony vertebral rib curving dorsal -> lateral flank -> ventrolateral costochondral junction
      const costochondral: [number, number, number] = [
        xSweep - 0.015,
        yVert - bellyDrop * 0.84,
        side * zMax * 0.62,
      ];
      addBoneSpan(
        ctx.skeletonGroup,
        [
          [xVert, yVert, side * 0.018],
          [xVert - 0.012, yVert + 0.010, side * zMax * 0.54],
          [xSweep, yVert - bellyDrop * 0.46, side * zMax],
          costochondral,
        ],
        [0.0052, 0.0056, 0.0052, 0.0046],
        boneMat,
        'musculoskeletal',
        '13-Pair Thoracic Ribcage',
        ctx.raycastTargets,
        8,
        14
      );

      // Costal cartilages
      if (i < 9) {
        // True sternal ribs articulating directly into sternebrae 1..7
        const sternIdx = Math.min(7, Math.floor((i / 8) * 6.5) + 1);
        const target = sternalPoints[sternIdx];
        addBoneSpan(
          ctx.skeletonGroup,
          [
            costochondral,
            [
              (costochondral[0] + target[0]) * 0.5 + 0.012,
              target[1] - 0.006,
              side * zMax * 0.28,
            ],
            [target[0], target[1], side * 0.010],
          ],
          [0.0044, 0.0042, 0.0038],
          cartilageMat,
          'musculoskeletal',
          'Costal Cartilages & Costal Arch',
          ctx.raycastTargets,
          8,
          10
        );
      } else if (i < 12) {
        // Asternal ribs (10-12) curving forward into the hyaline costal arch
        addBoneSpan(
          ctx.skeletonGroup,
          [
            costochondral,
            [costochondral[0] + 0.055, 0.742, side * zMax * 0.45],
            [0.095 + (11 - i) * 0.025, 0.735, side * 0.032],
          ],
          [0.0042, 0.0038, 0.0032],
          cartilageMat,
          'musculoskeletal',
          'Costal Cartilages & Costal Arch',
          ctx.raycastTargets,
          8,
          10
        );
      } else {
        // Pair 13 floating rib free cartilage tip
        addBoneSpan(
          ctx.skeletonGroup,
          [
            costochondral,
            [costochondral[0] - 0.012, costochondral[1] - 0.016, side * zMax * 0.56],
          ],
          [0.0042, 0.0024],
          cartilageMat,
          'musculoskeletal',
          'Floating 13th Rib',
          ctx.raycastTargets,
          7,
          6
        );
      }
    }
  }
}

function createScapulaGeometry(): THREE.ExtrudeGeometry {
  const shape = new THREE.Shape();
  shape.moveTo(0.00, 0.00);
  shape.quadraticCurveTo(0.06, 0.05, 0.078, 0.14);
  shape.quadraticCurveTo(0.03, 0.18, -0.058, 0.15);
  shape.quadraticCurveTo(-0.072, 0.06, -0.018, 0.005);
  shape.closePath();
  return new THREE.ExtrudeGeometry(shape, {
    depth: 0.014,
    bevelEnabled: true,
    bevelSize: 0.004,
    bevelThickness: 0.004,
    bevelSegments: 2,
  });
}

function createPelvisBladeWithForamen(): THREE.ExtrudeGeometry {
  const shape = new THREE.Shape();
  // Dorsal iliac wing -> iliac crest -> acetabular narrow waist -> caudal ischial table -> pubis
  shape.moveTo(0.11, 0.055);
  shape.quadraticCurveTo(0.13, 0.095, 0.075, 0.092);
  shape.quadraticCurveTo(-0.02, 0.050, -0.098, 0.018);
  shape.quadraticCurveTo(-0.142, 0.002, -0.140, -0.038);
  shape.quadraticCurveTo(-0.100, -0.062, -0.028, -0.044);
  shape.quadraticCurveTo(0.040, -0.006, 0.11, 0.055);
  shape.closePath();

  // Genuine anatomical obturator foramen cutout in the caudal pubis-ischium loop
  const hole = new THREE.Path();
  hole.absellipse(-0.088, -0.020, 0.030, 0.018, 0, Math.PI * 2, false, -0.2);
  shape.holes.push(hole);

  return new THREE.ExtrudeGeometry(shape, {
    depth: 0.016,
    bevelEnabled: true,
    bevelSize: 0.004,
    bevelThickness: 0.004,
    bevelSegments: 2,
  });
}

function buildLimbGirdlesAndPaws(
  ctx: BuildContext,
  boneMat: THREE.Material
): void {
  const scapulaGeom = createScapulaGeometry();
  const pelvisGeom = createPelvisBladeWithForamen();

  for (const side of [-1, 1] as const) {
    // --- Pectoral Girdle & Forelimb (fitted cleanly inside British Shorthair forelimb SDF) ---
    const scap = new THREE.Mesh(scapulaGeom, boneMat);
    scap.position.set(0.505, 0.895, side * 0.130);
    scap.rotation.set(side * 0.10, 0, 0.24);
    tagMesh(scap, 'musculoskeletal', 'Scapula & Scapular Spine', ctx.raycastTargets);
    ctx.skeletonGroup.add(scap);

    // Raised lateral scapular spine & acromion ridge
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [0.445, 1.035, side * 0.146],
        [0.482, 0.968, side * 0.148],
        [0.508, 0.902, side * 0.144],
      ],
      [0.007, 0.009, 0.011],
      boneMat,
      'musculoskeletal',
      'Scapula & Scapular Spine',
      ctx.raycastTargets,
      8,
      10
    );

    // Humerus + greater tubercle shoulder joint + distal epicondyles
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [0.505, 0.885, side * 0.132],
        [0.468, 0.745, side * 0.134],
        [0.415, 0.568, side * 0.128],
      ],
      [0.025, 0.016, 0.023],
      boneMat,
      'musculoskeletal',
      'Humerus & Elbow Joint',
      ctx.raycastTargets,
      12,
      14
    );
    addCondyleKnob(
      ctx.skeletonGroup,
      [0.515, 0.892, side * 0.136],
      [0.028, 0.024, 0.024],
      boneMat,
      'musculoskeletal',
      'Humerus & Elbow Joint',
      ctx.raycastTargets
    );

    // Parallel Radius (cranial) + Ulna with projecting Olecranon elbow spur (caudal)
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [0.422, 0.562, side * 0.132],
        [0.445, 0.355, side * 0.130],
        [0.472, 0.142, side * 0.126],
      ],
      [0.016, 0.012, 0.017],
      boneMat,
      'musculoskeletal',
      'Radius & Ulna (w/ Olecranon)',
      ctx.raycastTargets,
      10,
      14
    );
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [0.376, 0.602, side * 0.124], // Olecranon process
        [0.402, 0.548, side * 0.124],
        [0.432, 0.350, side * 0.121],
        [0.466, 0.142, side * 0.120],
      ],
      [0.016, 0.014, 0.009, 0.011],
      boneMat,
      'musculoskeletal',
      'Radius & Ulna (w/ Olecranon)',
      ctx.raycastTargets,
      10,
      14
    );

    // Carpus + 4 Metacarpals & Digit Phalanges inside forepaw
    addCondyleKnob(
      ctx.skeletonGroup,
      [0.476, 0.122, side * 0.124],
      [0.022, 0.015, 0.024],
      boneMat,
      'musculoskeletal',
      'Carpus & Forepaw Digits',
      ctx.raycastTargets
    );
    for (let t = 0; t < 4; t++) {
      const zOff = (t - 1.5) * 0.019;
      const reach = t === 1 || t === 2 ? 0.585 : 0.574;
      addBoneSpan(
        ctx.skeletonGroup,
        [
          [0.482, 0.112, side * 0.124 + zOff * 0.65],
          [0.525, 0.050, side * 0.124 + zOff],
          [reach, 0.028, side * 0.124 + zOff],
        ],
        [0.0085, 0.0072, 0.0052],
        boneMat,
        'musculoskeletal',
        'Carpus & Forepaw Digits',
        ctx.raycastTargets,
        8,
        8
      );
    }

    // --- Pelvic Girdle & Hindlimb (Os Coxae w/ Obturator Foramen, Femur, Patella, Tibia/Fibula, Calcaneus) ---
    const pelv = new THREE.Mesh(pelvisGeom, boneMat);
    pelv.position.set(-0.555, 0.875, side * 0.088);
    pelv.rotation.set(side * -0.22, side * 0.16, 0.04);
    tagMesh(pelv, 'musculoskeletal', 'Pelvis & Obturator Foramen', ctx.raycastTargets);
    ctx.skeletonGroup.add(pelv);

    // Femur head, greater trochanter & shaft to distal condyles at stifle
    addCondyleKnob(
      ctx.skeletonGroup,
      [-0.568, 0.864, side * 0.146],
      [0.026, 0.028, 0.022],
      boneMat,
      'musculoskeletal',
      'Femur & Hip Joint',
      ctx.raycastTargets
    );
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [-0.550, 0.848, side * 0.120], // Acetabular femoral head
        [-0.548, 0.838, side * 0.144],
        [-0.462, 0.708, side * 0.144],
        [-0.382, 0.572, side * 0.142], // Distal condyles
      ],
      [0.024, 0.022, 0.017, 0.025],
      boneMat,
      'musculoskeletal',
      'Femur & Hip Joint',
      ctx.raycastTargets,
      12,
      16
    );

    // Floating cranial Patella (kneecap) sesamoid on stifle joint
    addCondyleKnob(
      ctx.skeletonGroup,
      [-0.352, 0.580, side * 0.142],
      [0.013, 0.018, 0.013],
      boneMat,
      'musculoskeletal',
      'Patella (Kneecap) & Stifle',
      ctx.raycastTargets
    );

    // Robust Tibia + slender lateral Fibula splint
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [-0.390, 0.558, side * 0.140],
        [-0.520, 0.432, side * 0.138],
        [-0.642, 0.308, side * 0.134],
      ],
      [0.022, 0.014, 0.018],
      boneMat,
      'musculoskeletal',
      'Tibia, Fibula & Hock Joint',
      ctx.raycastTargets,
      10,
      14
    );
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [-0.405, 0.552, side * 0.150],
        [-0.535, 0.422, side * 0.147],
        [-0.648, 0.308, side * 0.142],
      ],
      [0.0068, 0.0050, 0.0062],
      boneMat,
      'musculoskeletal',
      'Tibia, Fibula & Hock Joint',
      ctx.raycastTargets,
      8,
      12
    );

    // Projecting Calcaneus (hock point bone) + Tarsus + Metatarsals & 4 Hind Digits
    addBoneSpan(
      ctx.skeletonGroup,
      [
        [-0.692, 0.348, side * 0.135], // Calcaneal tuber
        [-0.654, 0.296, side * 0.135],
        [-0.630, 0.258, side * 0.136],
      ],
      [0.015, 0.018, 0.016],
      boneMat,
      'musculoskeletal',
      'Calcaneus (Hock Spur) & Hindpaw',
      ctx.raycastTargets,
      10,
      8
    );

    for (let t = 0; t < 4; t++) {
      const zOff = (t - 1.5) * 0.019;
      const reach = t === 1 || t === 2 ? -0.464 : -0.476;
      addBoneSpan(
        ctx.skeletonGroup,
        [
          [-0.638, 0.268, side * 0.136 + zOff * 0.55],
          [-0.578, 0.100, side * 0.136 + zOff * 0.85],
          [-0.525, 0.044, side * 0.136 + zOff],
          [reach, 0.028, side * 0.136 + zOff],
        ],
        [0.010, 0.0085, 0.0072, 0.0052],
        boneMat,
        'musculoskeletal',
        'Calcaneus (Hock Spur) & Hindpaw',
        ctx.raycastTargets,
        8,
        10
      );
    }
  }

  // Pelvic symphysis connecting left & right pubic rami
  addBoneSpan(
    ctx.skeletonGroup,
    [
      [-0.62, 0.818, -0.055],
      [-0.625, 0.810, 0],
      [-0.62, 0.818, 0.055],
    ],
    [0.010, 0.012, 0.010],
    boneMat,
    'musculoskeletal',
    'Pelvis & Obturator Foramen',
    ctx.raycastTargets,
    8,
    8
  );
}

function buildBrainAndInnerEar(
  ctx: BuildContext,
  textures: ReturnType<typeof getOrganTextures>
): void {
  const brainGroup = new THREE.Group();
  const brainMat = ctx.registerOrganMat('brain_ears', '#fff8f5', '#422018', {
    roughness: 0.34,
    metalness: 0.02,
    clearcoat: 0.68,
    clearcoatRoughness: 0.16,
    map: textures.brainAlbedo,
    bumpMap: textures.brainBump,
    bumpScale: 0.008,
  });
  const earCanalMat = ctx.registerOrganMat('brain_ears', '#edd5b8', '#422814', {
    roughness: 0.24,
    metalness: 0.05,
    clearcoat: 0.72,
  });
  const drumMat = ctx.registerOrganMat('brain_ears', '#f4ebe2', '#3d281c', {
    roughness: 0.22,
    clearcoat: 0.62,
    opacity: 0.72,
    doubleSided: true,
  });

  // Gyrencephalic cerebral hemispheres sized cleanly inside SDF cranial vault (X 0.72..0.90, no orbit protrusion)
  for (const side of [-1, 1] as const) {
    const hemisphere = new THREE.Mesh(new THREE.SphereGeometry(0.082, 26, 18), brainMat);
    hemisphere.position.set(0.814, 1.272, side * 0.036);
    hemisphere.scale.set(0.95, 0.72, 0.52);
    tagMesh(hemisphere, 'brain_ears', 'Cerebral Cortex', ctx.raycastTargets);
    brainGroup.add(hemisphere);

    // Paired olfactory bulbs seated in the rostral ethmoid fossa
    const olf = new THREE.Mesh(new THREE.SphereGeometry(0.024, 16, 12), brainMat);
    olf.position.set(0.896, 1.258, side * 0.018);
    olf.scale.set(1.25, 0.72, 0.62);
    tagMesh(olf, 'brain_ears', 'Olfactory Bulbs', ctx.raycastTargets);
    brainGroup.add(olf);

    // Inner ear vestibular balance semicircular canals + cochlea within petrous temporal bullae
    const earAnchor = new THREE.Group();
    earAnchor.position.set(0.738, 1.196, side * 0.070);

    const cochleaPts: [number, number, number][] = [];
    const cochleaR: number[] = [];
    for (let k = 0; k <= 16; k++) {
      const a = (k / 16) * Math.PI * 3.0;
      const rad = 0.014 * (1 - k / 22);
      cochleaPts.push([
        Math.cos(a) * rad,
        (k / 16) * 0.014 - 0.007,
        side * Math.sin(a) * rad,
      ]);
      cochleaR.push(0.0038 - (k / 16) * 0.0018);
    }
    const cochlea = new THREE.Mesh(
      createTaperedCurveGeometry(cochleaPts, cochleaR, 18, 8),
      earCanalMat
    );
    tagMesh(cochlea, 'brain_ears', 'Inner Ear Cochlea & Canals', ctx.raycastTargets);
    earAnchor.add(cochlea);

    const canalConfigs: Array<[number, number, number]> = [
      [0, 0, 0],
      [Math.PI * 0.45, Math.PI * 0.25, 0],
      [0, Math.PI * 0.5, Math.PI * 0.48],
    ];
    for (const rot of canalConfigs) {
      const loop = new THREE.Mesh(
        new THREE.TorusGeometry(0.014, 0.0024, 8, 20, Math.PI * 1.45),
        earCanalMat
      );
      loop.rotation.set(rot[0], rot[1], rot[2]);
      loop.position.set(-0.005, 0.012, side * 0.006);
      tagMesh(loop, 'brain_ears', 'Vestibular Semicircular Canals', ctx.raycastTargets);
      earAnchor.add(loop);
    }

    const drum = new THREE.Mesh(new THREE.CircleGeometry(0.016, 16), drumMat);
    drum.position.set(0.010, 0.014, side * 0.022);
    drum.rotation.y = side * 0.85;
    tagMesh(drum, 'brain_ears', 'Tympanic Membrane', ctx.raycastTargets);
    earAnchor.add(drum);

    brainGroup.add(earAnchor);
  }

  // Caudal foliated Cerebellum
  const cerebellum = new THREE.Mesh(new THREE.SphereGeometry(0.044, 22, 16), brainMat);
  cerebellum.position.set(0.736, 1.246, 0);
  cerebellum.scale.set(0.84, 0.72, 1.06);
  tagMesh(cerebellum, 'brain_ears', 'Cerebellum', ctx.raycastTargets);
  brainGroup.add(cerebellum);

  // Brainstem & descending spinal cord through cervical canal
  addBoneSpan(
    brainGroup,
    [
      [0.778, 1.228, 0],
      [0.728, 1.192, 0],
      [0.640, 1.100, 0],
      [0.440, 0.996, 0],
      [-0.440, 0.980, 0],
    ],
    [0.018, 0.014, 0.010, 0.009, 0.007],
    brainMat,
    'brain_ears',
    'Brainstem & Spinal Cord',
    ctx.raycastTargets,
    10,
    24
  );

  ctx.organGroup.add(brainGroup);
}

function buildOralAndSalivary(
  ctx: BuildContext,
  textures: ReturnType<typeof getOrganTextures>
): void {
  const tongueMat = ctx.registerOrganMat('oral_dental', '#fff4f6', '#4a1b24', {
    roughness: 0.30,
    clearcoat: 0.62,
    map: textures.tongueAlbedo,
    bumpMap: textures.serosaBump,
    bumpScale: 0.003,
  });
  const enamelMat = ctx.registerOrganMat('oral_dental', '#faf6ec', '#2f2718', {
    roughness: 0.14,
    metalness: 0.05,
    clearcoat: 0.90,
  });
  const gumMat = ctx.registerOrganMat('oral_dental', '#da7b87', '#441620', {
    roughness: 0.24,
    clearcoat: 0.78,
    opacity: 0.94,
  });
  const salivaryMat = ctx.registerOrganMat('oral_dental', '#edc7b4', '#40261c', {
    roughness: 0.32,
    clearcoat: 0.60,
  });

  // Muscular papillated tongue nestled cleanly between left & right mandibular arches
  const tongueSlices: LoftSlice[] = [
    { center: [0.895, 1.158, 0], rx: 0.022, ry: 0.011, bottomScale: 0.8 },
    { center: [0.945, 1.160, 0], rx: 0.025, ry: 0.011, bottomScale: 0.75 },
    { center: [0.995, 1.156, 0], rx: 0.022, ry: 0.0085, bottomScale: 0.7 },
    { center: [1.032, 1.148, 0], rx: 0.014, ry: 0.0045, bottomScale: 0.6 },
  ];
  const tongueMesh = new THREE.Mesh(
    createLoftedGeometry(tongueSlices, 20, { initialSide: new THREE.Vector3(0, 0, 1) }),
    tongueMat
  );
  tagMesh(tongueMesh, 'oral_dental', 'Papillated Tongue', ctx.raycastTargets);
  ctx.organGroup.add(tongueMesh);

  // Maxillary & mandibular gingival arches
  addBoneSpan(
    ctx.organGroup,
    [
      [0.942, 1.158, -0.058],
      [1.015, 1.153, -0.040],
      [1.046, 1.151, 0],
      [1.015, 1.153, 0.040],
      [0.942, 1.158, 0.058],
    ],
    [0.006, 0.0065, 0.007, 0.0065, 0.006],
    gumMat,
    'oral_dental',
    'Gingiva & Oral Mucosa',
    ctx.raycastTargets,
    10,
    16
  );

  // Complete interactive feline dentition (visible when soft organs mode is active)
  populateDentalArcade(ctx.organGroup, enamelMat, 'oral_dental', ctx.raycastTargets);

  // Bilateral parotid & mandibular salivary glands near angle of jaw
  for (const side of [-1, 1] as const) {
    addCondyleKnob(
      ctx.organGroup,
      [0.838, 1.170, side * 0.088],
      [0.028, 0.022, 0.014],
      salivaryMat,
      'oral_dental',
      'Parotid & Mandibular Salivary Glands',
      ctx.raycastTargets
    );
    addCondyleKnob(
      ctx.organGroup,
      [0.858, 1.132, side * 0.068],
      [0.022, 0.017, 0.014],
      salivaryMat,
      'oral_dental',
      'Parotid & Mandibular Salivary Glands',
      ctx.raycastTargets
    );
  }
}

function buildCardiorespiratorySystem(
  ctx: BuildContext,
  textures: ReturnType<typeof getOrganTextures>
): { heartPivot: THREE.Group; lungsPivot: THREE.Group } {
  const tracheaMat = ctx.registerOrganMat('heart_lungs', '#efcfd6', '#3d1d24', {
    roughness: 0.30,
    clearcoat: 0.56,
  });
  const ringMat = ctx.registerOrganMat('heart_lungs', '#d8e4ec', '#28323e', {
    roughness: 0.34,
    clearcoat: 0.44,
  });
  const lungMat = ctx.registerOrganMat('heart_lungs', '#fff5f7', '#581f29', {
    roughness: 0.28,
    clearcoat: 0.65,
    map: textures.lungAlbedo,
    bumpMap: textures.lungBump,
    bumpScale: 0.005,
  });
  const heartMat = ctx.registerOrganMat('heart_lungs', '#ffffff', '#63121a', {
    roughness: 0.18,
    clearcoat: 0.88,
    clearcoatRoughness: 0.08,
    map: textures.heartAlbedo,
    bumpMap: textures.serosaBump,
    bumpScale: 0.004,
  });
  const arteryMat = ctx.registerOrganMat('heart_lungs', '#c42b34', '#501018', {
    roughness: 0.22,
    clearcoat: 0.78,
  });
  const veinMat = ctx.registerOrganMat('heart_lungs', '#45608c', '#18243c', {
    roughness: 0.22,
    clearcoat: 0.78,
  });

  // Ringed Trachea & Bronchial Carina
  const tracheaPts: [number, number, number][] = [
    [0.745, 1.130, 0],
    [0.640, 1.045, 0],
    [0.520, 0.945, 0],
    [0.405, 0.882, 0],
  ];
  addBoneSpan(
    ctx.organGroup,
    tracheaPts,
    [0.017, 0.016, 0.0155, 0.015],
    tracheaMat,
    'heart_lungs',
    'Trachea & Bronchial Tree',
    ctx.raycastTargets,
    14,
    20
  );

  const tracheaCurve = new THREE.CatmullRomCurve3(tracheaPts.map((p) => new THREE.Vector3(...p)));
  const yAxis = new THREE.Vector3(0, 1, 0);
  for (let r = 0; r < 22; r++) {
    const t = 0.04 + (r / 21) * 0.92;
    const pt = tracheaCurve.getPoint(t);
    const tan = tracheaCurve.getTangent(t).normalize();
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.0175, 0.0026, 6, 16),
      ringMat
    );
    ring.position.copy(pt);
    ring.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), tan);
    tagMesh(ring, 'heart_lungs', 'Trachea & Cartilage Rings', ctx.raycastTargets);
    ctx.organGroup.add(ring);
  }

  for (const side of [-1, 1] as const) {
    addBoneSpan(
      ctx.organGroup,
      [
        [0.405, 0.882, 0],
        [0.345, 0.875, side * 0.042],
        [0.240, 0.872, side * 0.076],
      ],
      [0.012, 0.010, 0.006],
      tracheaMat,
      'heart_lungs',
      'Mainstem Bronchi',
      ctx.raycastTargets,
      10,
      10
    );
  }

  // Asymmetric Feline Lungs anchored at chest centroid for subtle respiratory scaling
  const lungsPivot = new THREE.Group();
  lungsPivot.position.set(0.26, 0.865, 0);

  const buildLobe = (
    name: string,
    slices: LoftSlice[],
    radialSegments = 20
  ): void => {
    const localSlices = slices.map((s) => ({
      ...s,
      center: [s.center[0] - 0.26, s.center[1] - 0.865, s.center[2]] as [
        number,
        number,
        number,
      ],
    }));
    const mesh = new THREE.Mesh(
      createLoftedGeometry(localSlices, radialSegments, {
        initialSide: new THREE.Vector3(0, 0, 1),
      }),
      lungMat
    );
    tagMesh(mesh, 'heart_lungs', name, ctx.raycastTargets);
    lungsPivot.add(mesh);
  };

  // RIGHT LUNG (+Z): 4 true feline lobes (Cranial, Middle, Caudal, Accessory)
  buildLobe('Right Cranial Lung Lobe', [
    { center: [0.325, 0.892, 0.064], rx: 0.044, ry: 0.048 },
    { center: [0.395, 0.890, 0.068], rx: 0.038, ry: 0.044 },
    { center: [0.465, 0.882, 0.056], rx: 0.022, ry: 0.026 },
  ]);
  buildLobe('Right Middle Lung Lobe', [
    { center: [0.225, 0.855, 0.080], rx: 0.046, ry: 0.046 },
    { center: [0.285, 0.822, 0.084], rx: 0.040, ry: 0.040 },
    { center: [0.340, 0.798, 0.072], rx: 0.022, ry: 0.022 },
  ]);
  buildLobe('Right Caudal Lung Lobe', [
    { center: [0.095, 0.875, 0.074], rx: 0.056, ry: 0.066 },
    { center: [0.168, 0.878, 0.082], rx: 0.058, ry: 0.068 },
    { center: [0.238, 0.875, 0.076], rx: 0.044, ry: 0.052 },
  ]);
  buildLobe('Right Accessory Lung Lobe', [
    { center: [0.125, 0.806, 0.022], rx: 0.026, ry: 0.028 },
    { center: [0.185, 0.808, 0.020], rx: 0.032, ry: 0.032 },
    { center: [0.235, 0.804, 0.016], rx: 0.018, ry: 0.020 },
  ]);

  // LEFT LUNG (-Z): 2 feline lobes — Bilobed Cranial (w/ cardiac notch) & Caudal
  buildLobe('Left Cranial Lung Lobe (with Cardiac Notch)', [
    { center: [0.255, 0.892, -0.072], rx: 0.044, ry: 0.046 },
    { center: [0.345, 0.888, -0.080], rx: 0.042, ry: 0.042 },
    { center: [0.448, 0.880, -0.058], rx: 0.024, ry: 0.028 },
  ]);
  buildLobe('Left Cranial-Ventral Segment', [
    { center: [0.285, 0.835, -0.086], rx: 0.028, ry: 0.032 },
    { center: [0.345, 0.818, -0.084], rx: 0.026, ry: 0.028 },
    { center: [0.390, 0.804, -0.072], rx: 0.016, ry: 0.018 },
  ]);
  buildLobe('Left Caudal Lung Lobe', [
    { center: [0.095, 0.875, -0.074], rx: 0.056, ry: 0.066 },
    { center: [0.168, 0.878, -0.082], rx: 0.058, ry: 0.068 },
    { center: [0.238, 0.875, -0.074], rx: 0.044, ry: 0.052 },
  ]);

  ctx.organGroup.add(lungsPivot);

  // 4-Chamber Striated Feline Heart tilted craniodorsal base -> caudoventral left apex
  const heartPivot = new THREE.Group();
  heartPivot.position.set(0.365, 0.822, -0.012);

  const heartSlices: LoftSlice[] = [
    { center: [0.028, 0.046, 0.010], rx: 0.052, ry: 0.048 }, // Base / atrioventricular sulcus
    { center: [0.008, 0.012, 0.002], rx: 0.054, ry: 0.050 }, // Mid ventricular body
    { center: [-0.016, -0.028, -0.008], rx: 0.038, ry: 0.036 },
    { center: [-0.032, -0.054, -0.015], rx: 0.018, ry: 0.018 }, // Caudoventral left apex
  ];
  const ventricles = new THREE.Mesh(
    createLoftedGeometry(heartSlices, 24, { initialSide: new THREE.Vector3(0, 0, 1) }),
    heartMat
  );
  tagMesh(ventricles, 'heart_lungs', '4-Chamber Feline Heart', ctx.raycastTargets);
  heartPivot.add(ventricles);

  // Left & Right Atrial Auricles crowning the heart base
  for (const side of [-1, 1] as const) {
    const auricle = new THREE.Mesh(new THREE.SphereGeometry(0.026, 16, 12), heartMat);
    auricle.position.set(0.024, 0.058, side * 0.030);
    auricle.scale.set(1.18, 0.72, 0.92);
    tagMesh(auricle, 'heart_lungs', 'Atria & Auricles', ctx.raycastTargets);
    heartPivot.add(auricle);
  }

  // Aortic Arch curving craniodorsally out of base -> Descending Thoracic/Abdominal Aorta
  addBoneSpan(
    heartPivot,
    [
      [0.024, 0.042, 0.002],
      [0.052, 0.095, 0.002],
      [0.018, 0.132, -0.006],
      [-0.085, 0.128, -0.008],
      [-0.320, 0.125, -0.008],
    ],
    [0.014, 0.0135, 0.0125, 0.011, 0.0095],
    arteryMat,
    'heart_lungs',
    'Aortic Arch & Descending Aorta',
    ctx.raycastTargets,
    12,
    20
  );

  // Pulmonary Trunk bifurcating dorsally + Cranial Vena Cava
  addBoneSpan(
    heartPivot,
    [
      [0.010, 0.046, -0.016],
      [0.015, 0.092, -0.012],
      [-0.025, 0.102, -0.036],
    ],
    [0.012, 0.011, 0.008],
    veinMat,
    'heart_lungs',
    'Pulmonary Trunk & Venae Cavae',
    ctx.raycastTargets,
    10,
    12
  );
  addBoneSpan(
    heartPivot,
    [
      [0.034, 0.054, 0.024],
      [0.120, 0.088, 0.020],
      [0.195, 0.118, 0.015],
    ],
    [0.012, 0.011, 0.009],
    veinMat,
    'heart_lungs',
    'Cranial Vena Cava',
    ctx.raycastTargets,
    10,
    10
  );

  ctx.organGroup.add(heartPivot);

  // Systemic Descending Abdominal Aorta + Caudal Vena Cava continuity along sublumbar roof
  addBoneSpan(
    ctx.organGroup,
    [
      [0.045, 0.945, -0.010],
      [-0.180, 0.940, -0.010],
      [-0.440, 0.925, -0.008],
    ],
    [0.009, 0.0082, 0.007],
    arteryMat,
    'heart_lungs',
    'Abdominal Aorta',
    ctx.raycastTargets,
    8,
    14
  );
  addBoneSpan(
    ctx.organGroup,
    [
      [0.340, 0.865, 0.016],
      [0.045, 0.892, 0.018],
      [-0.220, 0.916, 0.016],
      [-0.440, 0.908, 0.012],
    ],
    [0.012, 0.011, 0.010, 0.008],
    veinMat,
    'heart_lungs',
    'Caudal Vena Cava',
    ctx.raycastTargets,
    8,
    16
  );

  // Avoid unused lint variable while preserving clean reference
  void yAxis;
  return { heartPivot, lungsPivot };
}

function buildDigestiveSystem(
  ctx: BuildContext,
  textures: ReturnType<typeof getOrganTextures>
): void {
  const esoMat = ctx.registerOrganMat('gi_tract', '#e2989e', '#401820', {
    roughness: 0.28,
    clearcoat: 0.65,
  });
  const liverMat = ctx.registerOrganMat('gi_tract', '#d8b0a8', '#42140a', {
    roughness: 0.16,
    clearcoat: 0.90,
    clearcoatRoughness: 0.08,
    map: textures.liverAlbedo,
    bumpMap: textures.serosaBump,
    bumpScale: 0.003,
  });
  const gbMat = ctx.registerOrganMat('gi_tract', '#3f6e34', '#162b12', {
    roughness: 0.16,
    clearcoat: 0.88,
  });
  const stomachMat = ctx.registerOrganMat('gi_tract', '#fae5dc', '#4a211b', {
    roughness: 0.22,
    clearcoat: 0.78,
    map: textures.intestineAlbedo,
    bumpMap: textures.serosaBump,
    bumpScale: 0.005,
  });
  const spleenMat = ctx.registerOrganMat('gi_tract', '#722332', '#350b14', {
    roughness: 0.18,
    clearcoat: 0.82,
  });
  const pancreasMat = ctx.registerOrganMat('gi_tract', '#efd2b4', '#403018', {
    roughness: 0.36,
    clearcoat: 0.45,
  });
  const gutMat = ctx.registerOrganMat('gi_tract', '#ffffff', '#482419', {
    roughness: 0.22,
    clearcoat: 0.76,
    map: textures.intestineAlbedo,
    bumpMap: textures.serosaBump,
    bumpScale: 0.006,
  });
  const colonMat = ctx.registerOrganMat('gi_tract', '#debca6', '#3d2216', {
    roughness: 0.26,
    clearcoat: 0.68,
    map: textures.intestineAlbedo,
    bumpMap: textures.serosaBump,
    bumpScale: 0.005,
  });

  // Esophagus dorsal to trachea -> cardia of stomach
  addBoneSpan(
    ctx.organGroup,
    [
      [0.720, 1.158, 0],
      [0.540, 0.992, 0],
      [0.240, 0.936, -0.018],
      [0.010, 0.892, -0.042],
    ],
    [0.011, 0.011, 0.011, 0.012],
    esoMat,
    'gi_tract',
    'Esophagus',
    ctx.raycastTargets,
    10,
    22
  );

  // True 6-Lobe Feline Liver nestled caudal to lungs (x = -0.01..0.14)
  const hepaticLobes: Array<{
    name: string;
    pos: [number, number, number];
    scale: [number, number, number];
    rot: [number, number, number];
  }> = [
    {
      name: 'Liver (Left Lateral Lobe)',
      pos: [0.044, 0.828, -0.072],
      scale: [0.068, 0.095, 0.040],
      rot: [0.16, 0.18, 0.24],
    },
    {
      name: 'Liver (Left Medial Lobe)',
      pos: [0.088, 0.798, -0.032],
      scale: [0.062, 0.084, 0.036],
      rot: [0.08, 0.12, 0.18],
    },
    {
      name: 'Liver (Quadrate Lobe)',
      pos: [0.096, 0.774, 0.014],
      scale: [0.056, 0.068, 0.032],
      rot: [0, 0, 0.12],
    },
    {
      name: 'Liver (Right Medial Lobe)',
      pos: [0.080, 0.808, 0.056],
      scale: [0.062, 0.086, 0.036],
      rot: [-0.10, -0.14, 0.18],
    },
    {
      name: 'Liver (Right Lateral Lobe)',
      pos: [0.032, 0.838, 0.082],
      scale: [0.068, 0.092, 0.040],
      rot: [-0.18, -0.22, 0.22],
    },
    {
      name: 'Liver (Caudate Lobe)',
      pos: [-0.016, 0.868, 0.058],
      scale: [0.056, 0.058, 0.036],
      rot: [-0.22, -0.15, 0.14],
    },
  ];
  for (const lobe of hepaticLobes) {
    const m = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 16), liverMat);
    m.position.set(lobe.pos[0], lobe.pos[1], lobe.pos[2]);
    m.scale.set(lobe.scale[0], lobe.scale[1], lobe.scale[2]);
    m.rotation.set(lobe.rot[0], lobe.rot[1], lobe.rot[2]);
    tagMesh(m, 'gi_tract', lobe.name, ctx.raycastTargets);
    ctx.organGroup.add(m);
  }

  // Olive-Emerald Pear Gallbladder nestled between Quadrate & Right Medial Lobes + Bile Duct
  addCondyleKnob(
    ctx.organGroup,
    [0.072, 0.766, 0.030],
    [0.022, 0.016, 0.016],
    gbMat,
    'gi_tract',
    'Gallbladder & Bile Duct',
    ctx.raycastTargets
  );
  addBoneSpan(
    ctx.organGroup,
    [
      [0.055, 0.768, 0.030],
      [0.018, 0.774, 0.036],
      [-0.024, 0.780, 0.042],
    ],
    [0.0042, 0.0034, 0.0030],
    gbMat,
    'gi_tract',
    'Gallbladder & Bile Duct',
    ctx.raycastTargets,
    8,
    10
  );

  // J-Shaped Feline Stomach (Large fundus left -Z -> body -> pyloric antrum crossing to +Z)
  const stomachSlices: LoftSlice[] = [
    { center: [-0.020, 0.878, -0.054], rx: 0.036, ry: 0.036 },
    { center: [-0.054, 0.835, -0.070], rx: 0.056, ry: 0.054 },
    { center: [-0.068, 0.780, -0.042], rx: 0.050, ry: 0.046 },
    { center: [-0.046, 0.762, 0.006], rx: 0.036, ry: 0.034 },
    { center: [-0.024, 0.778, 0.042], rx: 0.022, ry: 0.022 }, // Pylorus
  ];
  const stomachMesh = new THREE.Mesh(
    createLoftedGeometry(stomachSlices, 24, { initialSide: new THREE.Vector3(1, 0, 0) }),
    stomachMat
  );
  tagMesh(stomachMesh, 'gi_tract', 'J-Shaped Feline Stomach', ctx.raycastTargets);
  ctx.organGroup.add(stomachMesh);

  // Elongated strap-like Feline Spleen along the left greater curvature (-Z)
  addBoneSpan(
    ctx.organGroup,
    [
      [-0.042, 0.876, -0.106],
      [-0.088, 0.840, -0.114],
      [-0.132, 0.796, -0.104],
      [-0.148, 0.766, -0.080],
    ],
    [0.015, 0.022, 0.020, 0.012],
    spleenMat,
    'gi_tract',
    'Spleen (Left Flank)',
    ctx.raycastTargets,
    12,
    16
  );

  // Lobular V-shaped Pancreas tucked into duodenal loop
  addBoneSpan(
    ctx.organGroup,
    [
      [-0.098, 0.818, -0.022],
      [-0.035, 0.790, 0.034],
      [-0.145, 0.785, 0.068],
    ],
    [0.013, 0.015, 0.012],
    pancreasMat,
    'gi_tract',
    'Pancreas',
    ctx.raycastTargets,
    10,
    14
  );

  // Duodenal C-loop + Multi-coil Jejunum/Ileum Small Intestine
  const siPts: [number, number, number][] = [
    [-0.024, 0.778, 0.042], // Pylorus -> Descending Duodenum
    [-0.120, 0.770, 0.072],
    [-0.220, 0.760, 0.068],
    [-0.190, 0.728, 0.020],
    [-0.105, 0.725, -0.032],
    [-0.175, 0.752, -0.074],
    [-0.285, 0.778, -0.062],
    [-0.240, 0.808, 0.008],
    [-0.155, 0.800, 0.052],
    [-0.295, 0.742, 0.056],
    [-0.365, 0.752, -0.015],
    [-0.320, 0.802, -0.068],
    [-0.245, 0.822, 0.046], // Ileocecal junction
  ];
  const siRadii = siPts.map((_, idx) => (idx === 0 || idx === siPts.length - 1 ? 0.016 : 0.0185));
  addBoneSpan(
    ctx.organGroup,
    siPts,
    siRadii,
    gutMat,
    'gi_tract',
    'Small Intestine (Duodenum, Jejunum, Ileum)',
    ctx.raycastTargets,
    12,
    84
  );

  // Short Blind Feline Cecum + Ascending / Transverse / Descending Colon & Rectum
  addBoneSpan(
    ctx.organGroup,
    [
      [-0.242, 0.822, 0.052],
      [-0.215, 0.842, 0.074],
      [-0.205, 0.858, 0.082],
    ],
    [0.016, 0.014, 0.008],
    colonMat,
    'gi_tract',
    'Cecum',
    ctx.raycastTargets,
    10,
    8
  );

  addBoneSpan(
    ctx.organGroup,
    [
      [-0.242, 0.822, 0.048], // Ascending colon on +Z
      [-0.155, 0.855, 0.046],
      [-0.145, 0.870, 0.0], // Transverse colon
      [-0.185, 0.872, -0.046], // Descending colon on -Z
      [-0.360, 0.874, -0.028],
      [-0.540, 0.884, 0.0],
      [-0.655, 0.892, 0.0], // Rectum
    ],
    [0.022, 0.024, 0.024, 0.024, 0.025, 0.024, 0.021],
    colonMat,
    'gi_tract',
    'Colon & Rectum',
    ctx.raycastTargets,
    14,
    36
  );
}

function buildRenalSystem(
  ctx: BuildContext,
  textures: ReturnType<typeof getOrganTextures>
): {
  maleUrethraGroup: THREE.Group;
  femaleUrethraGroup: THREE.Group;
  narrowingRing: THREE.Mesh;
} {
  const kidneyMat = ctx.registerOrganMat('urinary_kidneys', '#ffffff', '#4f1b24', {
    roughness: 0.16,
    clearcoat: 0.90,
    clearcoatRoughness: 0.08,
    map: textures.kidneyAlbedo,
    bumpMap: textures.serosaBump,
    bumpScale: 0.004,
  });
  const adrenalMat = ctx.registerOrganMat('urinary_kidneys', '#e4bd76', '#4a3818', {
    roughness: 0.28,
    clearcoat: 0.62,
  });
  const arteryMat = ctx.registerOrganMat('urinary_kidneys', '#c62b34', '#4d1016', {
    roughness: 0.22,
    clearcoat: 0.78,
  });
  const veinMat = ctx.registerOrganMat('urinary_kidneys', '#45608c', '#18243c', {
    roughness: 0.22,
    clearcoat: 0.78,
  });
  const ureterMat = ctx.registerOrganMat('urinary_kidneys', '#edd8cc', '#3b2c26', {
    roughness: 0.26,
    clearcoat: 0.68,
  });
  const bladderMat = ctx.registerOrganMat('urinary_kidneys', '#dde6f2', '#1f364e', {
    roughness: 0.14,
    clearcoat: 0.92,
    clearcoatRoughness: 0.06,
    opacity: 0.90,
  });
  const urethraMat = ctx.registerOrganMat('urinary_kidneys', '#c48ea4', '#3d1f2d', {
    roughness: 0.22,
    clearcoat: 0.76,
  });
  const prostateMat = ctx.registerOrganMat('urinary_kidneys', '#dfb49a', '#3d281c', {
    roughness: 0.28,
    clearcoat: 0.64,
  });

  // Authentic Asymmetric Feline Kidneys: Right (+Z) more CRANIAL, Left (-Z) more CAUDAL
  const kidneys: Array<{
    side: -1 | 1;
    pos: [number, number, number];
    name: string;
  }> = [
    { side: 1, pos: [-0.142, 0.908, 0.068], name: 'Right Kidney (Cranial Position)' },
    { side: -1, pos: [-0.232, 0.892, -0.068], name: 'Left Kidney (Caudal Position)' },
  ];

  for (const k of kidneys) {
    const bean = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 18), kidneyMat);
    bean.position.set(k.pos[0], k.pos[1], k.pos[2]);
    bean.scale.set(0.056, 0.036, 0.034);
    bean.rotation.set(k.side * 0.20, k.side * -0.12, 0.06);
    tagMesh(bean, 'urinary_kidneys', k.name, ctx.raycastTargets);
    ctx.organGroup.add(bean);

    // Craniomedial Adrenal Gland ahead of each kidney
    addCondyleKnob(
      ctx.organGroup,
      [k.pos[0] + 0.066, k.pos[1] + 0.012, k.side * 0.034],
      [0.014, 0.010, 0.009],
      adrenalMat,
      'urinary_kidneys',
      'Adrenal Glands',
      ctx.raycastTargets
    );

    // Renal Artery (from Aorta) & Renal Vein (to Caudal Vena Cava)
    addBoneSpan(
      ctx.organGroup,
      [
        [k.pos[0] + 0.006, 0.938, -0.008],
        [k.pos[0] + 0.004, k.pos[1] + 0.010, k.pos[2] * 0.65],
      ],
      [0.0055, 0.0048],
      arteryMat,
      'urinary_kidneys',
      'Renal Arteries & Veins',
      ctx.raycastTargets,
      8,
      8
    );
    addBoneSpan(
      ctx.organGroup,
      [
        [k.pos[0] - 0.004, 0.916, 0.016],
        [k.pos[0] - 0.002, k.pos[1] - 0.004, k.pos[2] * 0.65],
      ],
      [0.0062, 0.0052],
      veinMat,
      'urinary_kidneys',
      'Renal Arteries & Veins',
      ctx.raycastTargets,
      8,
      8
    );

    // Retroperitoneal Ureter sweeping caudoventrally from renal hilum into bladder trigone
    addBoneSpan(
      ctx.organGroup,
      [
        [k.pos[0], k.pos[1] - 0.006, k.side * 0.044],
        [-0.290, 0.848, k.side * 0.038],
        [-0.375, 0.796, k.side * 0.022],
        [-0.435, 0.782, k.side * 0.010],
      ],
      [0.0050, 0.0042, 0.0038, 0.0036],
      ureterMat,
      'urinary_kidneys',
      'Ureters',
      ctx.raycastTargets,
      8,
      16
    );
  }

  // Pearl-opalescent Urinary Bladder in caudoventral abdomen
  const bladder = new THREE.Mesh(new THREE.SphereGeometry(0.056, 24, 18), bladderMat);
  bladder.position.set(-0.415, 0.774, 0);
  bladder.scale.set(1.24, 0.88, 0.92);
  bladder.rotation.z = 0.22;
  tagMesh(bladder, 'urinary_kidneys', 'Urinary Bladder', ctx.raycastTargets);
  ctx.organGroup.add(bladder);

  // Male Urethra: long curved pelvic-to-penile route + prostate + Cowper's gland + narrowing band
  const maleUrethraGroup = new THREE.Group();
  addBoneSpan(
    maleUrethraGroup,
    [
      [-0.460, 0.762, 0],
      [-0.550, 0.768, 0],
      [-0.635, 0.790, 0],
      [-0.678, 0.832, 0],
    ],
    [0.009, 0.0075, 0.0055, 0.0040],
    urethraMat,
    'urinary_kidneys',
    'Male Penile Urethra (Narrowed)',
    ctx.raycastTargets,
    10,
    18
  );
  addCondyleKnob(
    maleUrethraGroup,
    [-0.515, 0.766, 0],
    [0.015, 0.014, 0.016],
    prostateMat,
    'urinary_kidneys',
    'Prostate Gland',
    ctx.raycastTargets
  );
  for (const side of [-1, 1] as const) {
    addCondyleKnob(
      maleUrethraGroup,
      [-0.618, 0.788, side * 0.012],
      [0.009, 0.009, 0.009],
      prostateMat,
      'urinary_kidneys',
      'Bulbourethral Glands',
      ctx.raycastTargets
    );
  }

  const narrowMat = ctx.registerOrganMat('urinary_kidneys', '#e11d48', '#881337', {
    roughness: 0.24,
    clearcoat: 0.82,
  });
  const narrowingRing = new THREE.Mesh(new THREE.TorusGeometry(0.010, 0.0032, 10, 22), narrowMat);
  narrowingRing.position.set(-0.654, 0.808, 0);
  narrowingRing.rotation.set(0.1, Math.PI * 0.5, 0.55);
  tagMesh(
    narrowingRing,
    'urinary_kidneys',
    'Urethral Narrowing Risk Zone',
    ctx.raycastTargets
  );
  maleUrethraGroup.add(narrowingRing);
  ctx.organGroup.add(maleUrethraGroup);

  // Female Urethra: shorter, straight, visibly wider lumen
  const femaleUrethraGroup = new THREE.Group();
  addBoneSpan(
    femaleUrethraGroup,
    [
      [-0.460, 0.762, 0],
      [-0.555, 0.794, 0],
      [-0.642, 0.832, 0],
    ],
    [0.013, 0.012, 0.011],
    urethraMat,
    'urinary_kidneys',
    'Female Urethra (Short & Wide)',
    ctx.raycastTargets,
    12,
    12
  );
  ctx.organGroup.add(femaleUrethraGroup);

  return { maleUrethraGroup, femaleUrethraGroup, narrowingRing };
}

/**
 * Builds the anatomically authentic feline internal skeleton (SDF skull, mandible,
 * craniodental arcade, differentiated cervical/thoracic/lumbar/sacral spine, 20-segment
 * caudal tail, 13-pair ribcage + segmented sternum + floating clavicles, pectoral & pelvic
 * girdles w/ obturator foramen & patella/calcaneus) alongside wet-tissue internal organs.
 */
export function buildSculptedOrgans(
  organGroup: THREE.Group,
  registerOrganMat: RegisterOrganMatFn,
  raycastTargets: THREE.Object3D[]
): OrganRig {
  const textures = getOrganTextures();
  const skeletonGroup = new THREE.Group();
  const skeletonTeethGroup = new THREE.Group();

  // Skull meshes emit position/normal/color (AO baked per vertex, no UV map)
  const skullBoneMat = registerOrganMat('musculoskeletal', '#f1ebde', '#261e14', {
    roughness: 0.44,
    metalness: 0.02,
    clearcoat: 0.14,
    vertexColors: true,
  });
  // Parametric limb/rib/vertebral geometries have full UVs for cortical Haversian grain
  const boneMat = registerOrganMat('musculoskeletal', '#ffffff', '#241c13', {
    roughness: 0.44,
    metalness: 0.02,
    clearcoat: 0.16,
    map: textures.boneAlbedo,
    bumpMap: textures.boneBump,
    bumpScale: 0.004,
  });
  const cartilageMat = registerOrganMat('musculoskeletal', '#dce6f2', '#1c2633', {
    roughness: 0.34,
    metalness: 0.01,
    clearcoat: 0.34,
    opacity: 0.88,
  });
  const skeletonEnamelMat = registerOrganMat('musculoskeletal', '#fbf8ee', '#2c2416', {
    roughness: 0.14,
    metalness: 0.05,
    clearcoat: 0.90,
  });

  const ctx: BuildContext = {
    organGroup,
    skeletonGroup,
    skeletonTeethGroup,
    raycastTargets,
    registerOrganMat,
  };

  buildFelineSkullAndTeeth(ctx, skullBoneMat, skeletonEnamelMat);
  const tailBoneGroup = buildVertebralColumnAndTail(ctx, boneMat, cartilageMat);
  buildRibcageSternumClavicles(ctx, boneMat, cartilageMat);
  buildLimbGirdlesAndPaws(ctx, boneMat);

  organGroup.add(skeletonGroup);

  buildBrainAndInnerEar(ctx, textures);
  buildOralAndSalivary(ctx, textures);
  const { heartPivot, lungsPivot } = buildCardiorespiratorySystem(ctx, textures);
  buildDigestiveSystem(ctx, textures);
  const { maleUrethraGroup, femaleUrethraGroup, narrowingRing } = buildRenalSystem(
    ctx,
    textures
  );

  return {
    skeletonGroup,
    skeletonTeethGroup,
    tailBoneGroup,
    heartPivot,
    lungsPivot,
    maleUrethraGroup,
    femaleUrethraGroup,
    narrowingRing,
  };
}
