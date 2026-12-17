import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

/**
 * Candidate artist-made cat assets inside `public/models/`.
 * Loaded in order; falls back to the procedural shell if none exist.
 *
 * `rotationY` orients the cat toward +X / front-3/4 (+X/+Z camera).
 * `DEFAULT_CAMERA_VIEW` in `anatomyData.ts` orbits around `[2.02, 1.48, 3.55]`.
 */
export const EXTERNAL_CAT_CANDIDATES = [
  {
    url: '/models/cat.glb',
    rotationY: 0,
    fitLengthX: 2.15,
    fitHeightY: 1.44,
    centerX: -0.02,
  },
  {
    url: '/models/sitting_catbritish_shorthair_blue_cat/scene.gltf',
    // Raw glTF faces -X; +1.22 rad (~70 deg CCW) turns chest/eyes front-3/4 toward DEFAULT_CAMERA_VIEW
    rotationY: 1.22,
    fitLengthX: 1.85,
    fitHeightY: 1.44,
    centerX: 0.0,
    fallbackAttribution: {
      title: 'Sitting cat(British Shorthair Blue Cat)',
      author: '3D Creator',
      license: 'CC-BY-4.0',
      source: 'https://sketchfab.com/3d-models/sitting-catbritish-shorthair-blue-cat-ee5dcbdd0c2b4c33adf83d4c6708e6ae',
    } as ExternalCatAttribution,
  },
] as const;

export interface ExternalCatAttribution {
  title: string;
  author: string;
  license: string;
  source?: string;
}

export interface ExternalCatRig {
  root: THREE.Group;
  mixer: THREE.AnimationMixer | null;
  attribution: ExternalCatAttribution | null;
}

function parseAttribution(extras: Record<string, unknown> | undefined): ExternalCatAttribution | null {
  if (!extras) return null;
  const rawAuthor = typeof extras.author === 'string' ? extras.author : '';
  const authorMatch = rawAuthor.match(/^([^(]+)\s*(?:\((https?:\/\/[^)]+)\))?/);
  const author = authorMatch ? authorMatch[1].trim() : rawAuthor;
  const title = typeof extras.title === 'string' ? extras.title : '3D Cat Model';
  const license = typeof extras.license === 'string' ? extras.license.split(' ')[0] : 'CC BY 4.0';
  const source =
    typeof extras.source === 'string'
      ? extras.source
      : authorMatch?.[2];
  if (!author) return null;
  return { title, author, license, source };
}

export async function loadExternalCatModel(): Promise<ExternalCatRig | null> {
  let chosen: (typeof EXTERNAL_CAT_CANDIDATES)[number] | null = null;
  for (const candidate of EXTERNAL_CAT_CANDIDATES) {
    try {
      const head = await fetch(candidate.url, { method: 'HEAD' });
      if (head.ok) {
        chosen = candidate;
        break;
      }
    } catch {
      // Try next candidate
    }
  }
  if (!chosen) return null;

  const gltf = await new GLTFLoader().loadAsync(chosen.url);
  const model = gltf.scene;
  model.rotation.y = chosen.rotationY;

  model.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh) return;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    // Never let the exterior shell block organ raycasting
    mesh.raycast = () => {};

    const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const mat of mats) {
      if (!mat) continue;
      if ('envMapIntensity' in mat) {
        (mat as THREE.MeshStandardMaterial).envMapIntensity = 0.72;
      }
      const stdMat = mat as THREE.MeshStandardMaterial;
      if (stdMat.map) stdMat.map.anisotropy = 8;
      if (stdMat.normalMap) stdMat.normalMap.anisotropy = 8;
      if (stdMat.roughnessMap) stdMat.roughnessMap.anisotropy = 8;
      mat.needsUpdate = true;
    }
  });

  // Fit cleanly into studio plinth space, paws grounded at y = 0
  const wrapper = new THREE.Group();
  wrapper.add(model);
  wrapper.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(wrapper);
  const size = box.getSize(new THREE.Vector3());
  const scale = Math.min(
    chosen.fitLengthX / Math.max(0.001, size.x),
    chosen.fitHeightY / Math.max(0.001, size.y)
  );
  model.scale.multiplyScalar(scale);

  wrapper.updateMatrixWorld(true);
  box.setFromObject(wrapper);
  const center = box.getCenter(new THREE.Vector3());
  model.position.x += chosen.centerX - center.x;
  model.position.z -= center.z;
  model.position.y -= box.min.y;

  const root = new THREE.Group();
  root.name = 'external-cat';
  root.add(wrapper);

  let mixer: THREE.AnimationMixer | null = null;
  if (gltf.animations.length > 0) {
    mixer = new THREE.AnimationMixer(model);
    const idle =
      gltf.animations.find((clip) => /idle|breath|stand|sit/i.test(clip.name)) ??
      gltf.animations[0];
    mixer.clipAction(idle).play();
  }

  const gltfMeta = gltf as unknown as {
    asset?: { extras?: Record<string, unknown> };
    parser?: { json?: { asset?: { extras?: Record<string, unknown> } } };
  };
  const extras = gltfMeta.asset?.extras ?? gltfMeta.parser?.json?.asset?.extras;
  const fallback =
    'fallbackAttribution' in chosen ? chosen.fallbackAttribution : null;
  const attribution = parseAttribution(extras) ?? fallback;

  return { root, mixer, attribution };
}
