import * as THREE from 'three';
import type { OrganId } from '@/types/feline';
import { buildSculptedCatSurface } from './catGeometry';
import { buildSculptedOrgans, type OrganMaterialEntry, type RegisterOrganMatFn } from './organMeshes';

export function buildFelineScene(scene: THREE.Scene) {
  const root = new THREE.Group();
  scene.add(root);

  // Subtle translucent frosted-glass studio plinth + crisp silver-grey hairline ring
  const plinthGroup = new THREE.Group();
  root.add(plinthGroup);

  const plinthDisc = new THREE.Mesh(
    new THREE.CylinderGeometry(1.56, 1.59, 0.022, 72),
    new THREE.MeshPhysicalMaterial({
      color: new THREE.Color('#eef0f3'),
      roughness: 0.28,
      metalness: 0.02,
      clearcoat: 0.85,
      clearcoatRoughness: 0.16,
      transparent: true,
      opacity: 0.56,
    })
  );
  plinthDisc.position.y = -0.012;
  plinthDisc.receiveShadow = true;
  plinthGroup.add(plinthDisc);

  const shadowReceiver = new THREE.Mesh(
    new THREE.CircleGeometry(1.54, 64),
    new THREE.ShadowMaterial({ opacity: 0.15 })
  );
  shadowReceiver.rotation.x = -Math.PI / 2;
  shadowReceiver.position.y = 0.001;
  shadowReceiver.receiveShadow = true;
  plinthGroup.add(shadowReceiver);

  const accentRing = new THREE.Mesh(
    new THREE.RingGeometry(1.552, 1.564, 72),
    new THREE.MeshBasicMaterial({
      color: 0x94a3b8,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.34,
    })
  );
  accentRing.rotation.x = -Math.PI / 2;
  accentRing.position.y = 0.0015;
  plinthGroup.add(accentRing);

  const organEntries: OrganMaterialEntry[] = [];
  const raycastTargets: THREE.Object3D[] = [];

  const registerOrganMat: RegisterOrganMatFn = (
    organId,
    colorHex,
    emissiveHex,
    opts
  ) => {
    const baseColor = new THREE.Color(colorHex);
    const baseEmissive = new THREE.Color(emissiveHex);
    const baseOpacity = opts?.opacity ?? 0.96;
    const material = new THREE.MeshPhysicalMaterial({
      color: baseColor.clone(),
      emissive: baseEmissive.clone(),
      emissiveIntensity: 0.15,
      roughness: opts?.roughness ?? 0.3,
      metalness: opts?.metalness ?? 0.03,
      clearcoat: opts?.clearcoat ?? 0.45,
      clearcoatRoughness: opts?.clearcoatRoughness ?? 0.14,
      transparent: true,
      opacity: baseOpacity,
      depthWrite: true,
      ...(opts?.map ? { map: opts.map } : {}),
      ...(opts?.bumpMap
        ? { bumpMap: opts.bumpMap, bumpScale: opts.bumpScale ?? 0.008 }
        : {}),
      ...(opts?.vertexColors ? { vertexColors: true } : {}),
      ...(opts?.doubleSided ? { side: THREE.DoubleSide } : {}),
    });
    organEntries.push({ material, baseColor, baseEmissive, baseOpacity, organId });
    return material;
  };

  const surfaceRig = buildSculptedCatSurface();
  root.add(surfaceRig.surfaceGroup);

  const organRig = buildSculptedOrgans(root, registerOrganMat, raycastTargets);

  // Subtle hydration flow path synced to unified cat coordinates
  const flowGroup = new THREE.Group();
  root.add(flowGroup);

  const flowPath = new THREE.CatmullRomCurve3([
    new THREE.Vector3(1.01, 1.13, 0),
    new THREE.Vector3(0.76, 1.07, -0.014),
    new THREE.Vector3(0.09, 0.855, -0.036),
    new THREE.Vector3(-0.08, 0.805, 0.015),
    new THREE.Vector3(0.11, 0.89, 0.0),
    new THREE.Vector3(-0.23, 0.945, 0.092),
    new THREE.Vector3(-0.41, 0.85, 0.05),
    new THREE.Vector3(-0.54, 0.775, 0.0),
  ]);

  const dropletGeom = new THREE.SphereGeometry(0.014, 10, 10);
  const dropletMat = new THREE.MeshBasicMaterial({
    color: 0x38bdf8,
    transparent: true,
    opacity: 0.88,
  });

  const droplets: Array<{ mesh: THREE.Mesh; offset: number }> = [];
  const dropletCount = 16;
  for (let i = 0; i < dropletCount; i++) {
    const mesh = new THREE.Mesh(dropletGeom, dropletMat);
    flowGroup.add(mesh);
    droplets.push({ mesh, offset: i / dropletCount });
  }

  return {
    root,
    plinthDisc,
    accentRing,
    surfaceRig,
    organRig,
    flowGroup,
    flowPath,
    droplets,
    organEntries,
    raycastTargets,
  };
}
