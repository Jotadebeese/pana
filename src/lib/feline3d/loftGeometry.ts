import * as THREE from 'three';

export interface LoftSlice {
  center: [number, number, number];
  /** Half-width along the binormal/lateral axis */
  rx: number;
  /** Half-height along the local up axis */
  ry: number;
  /** Optional scale multiplier for top half (sin > 0) vs bottom half */
  topScale?: number;
  bottomScale?: number;
  /** Optional vertical shift applied to top ridge or bottom belly */
  flattenBottom?: number;
}

/**
 * Generates a watertight, smooth-normal BufferGeometry by lofting elliptical
 * cross-sections along an ordered list of 3D slices using parallel transport frames.
 */
export function createLoftedGeometry(
  slices: LoftSlice[],
  radialSegments = 24,
  opts?: {
    capStart?: boolean;
    capEnd?: boolean;
    initialSide?: THREE.Vector3;
  }
): THREE.BufferGeometry {
  const capStart = opts?.capStart ?? true;
  const capEnd = opts?.capEnd ?? true;
  const count = slices.length;

  const centers = slices.map((s) => new THREE.Vector3(...s.center));
  const tangents: THREE.Vector3[] = [];
  for (let i = 0; i < count; i++) {
    const prev = centers[Math.max(0, i - 1)];
    const next = centers[Math.min(count - 1, i + 1)];
    const tan = new THREE.Vector3().subVectors(next, prev);
    if (tan.lengthSq() < 1e-8) {
      tan.set(1, 0, 0);
    } else {
      tan.normalize();
    }
    tangents.push(tan);
  }

  const sides: THREE.Vector3[] = [];
  const ups: THREE.Vector3[] = [];

  let side = (opts?.initialSide ? opts.initialSide.clone() : new THREE.Vector3(0, 0, 1)).normalize();
  side.addScaledVector(tangents[0], -side.dot(tangents[0]));
  if (side.lengthSq() < 1e-6) {
    side.set(0, 1, 0).cross(tangents[0]);
  }
  side.normalize();

  for (let i = 0; i < count; i++) {
    const tan = tangents[i];
    if (i > 0) {
      const rotAxis = new THREE.Vector3().crossVectors(tangents[i - 1], tan);
      if (rotAxis.lengthSq() > 1e-8) {
        rotAxis.normalize();
        const angle = Math.acos(THREE.MathUtils.clamp(tangents[i - 1].dot(tan), -1, 1));
        side = side.clone().applyAxisAngle(rotAxis, angle);
      }
      side.addScaledVector(tan, -side.dot(tan)).normalize();
    }
    const up = new THREE.Vector3().crossVectors(side, tan).normalize();
    sides.push(side.clone());
    ups.push(up);
  }

  const positions: number[] = [];
  const uvs: number[] = [];
  const indices: number[] = [];

  const ringStride = radialSegments + 1;

  for (let i = 0; i < count; i++) {
    const s = slices[i];
    const c = centers[i];
    const sd = sides[i];
    const up = ups[i];
    const vCoord = count > 1 ? i / (count - 1) : 0;

    for (let j = 0; j < ringStride; j++) {
      const uCoord = j / radialSegments;
      const theta = uCoord * Math.PI * 2;
      const cosT = Math.cos(theta);
      const sinT = Math.sin(theta);

      let widthScale = 1;
      if (sinT > 0 && s.topScale !== undefined) {
        widthScale = THREE.MathUtils.lerp(1, s.topScale, sinT);
      } else if (sinT < 0 && s.bottomScale !== undefined) {
        widthScale = THREE.MathUtils.lerp(1, s.bottomScale, -sinT);
      }

      let localY = sinT * s.ry;
      if (sinT < 0 && s.flattenBottom) {
        localY *= 1 - s.flattenBottom * -sinT;
      }
      const localX = cosT * s.rx * widthScale;

      const px = c.x + sd.x * localX + up.x * localY;
      const py = c.y + sd.y * localX + up.y * localY;
      const pz = c.z + sd.z * localX + up.z * localY;

      positions.push(px, py, pz);
      uvs.push(uCoord, vCoord);
    }
  }

  for (let i = 0; i < count - 1; i++) {
    for (let j = 0; j < radialSegments; j++) {
      const a = i * ringStride + j;
      const b = (i + 1) * ringStride + j;
      const c = (i + 1) * ringStride + (j + 1);
      const d = i * ringStride + (j + 1);

      indices.push(a, b, d);
      indices.push(b, c, d);
    }
  }

  if (capStart && count > 0) {
    const startCenterIdx = positions.length / 3;
    const c0 = centers[0];
    positions.push(c0.x, c0.y, c0.z);
    uvs.push(0.5, 0);
    for (let j = 0; j < radialSegments; j++) {
      indices.push(startCenterIdx, j + 1, j);
    }
  }

  if (capEnd && count > 0) {
    const endCenterIdx = positions.length / 3;
    const cLast = centers[count - 1];
    const base = (count - 1) * ringStride;
    positions.push(cLast.x, cLast.y, cLast.z);
    uvs.push(0.5, 1);
    for (let j = 0; j < radialSegments; j++) {
      indices.push(endCenterIdx, base + j, base + j + 1);
    }
  }

  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geom.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geom.setIndex(indices);
  geom.computeVertexNormals();
  return geom;
}

/**
 * Generates a smooth variable-radius tube along a CatmullRomCurve3.
 */
export function createTaperedCurveGeometry(
  points: Array<[number, number, number]>,
  radii: number[],
  tubularSegments = 28,
  radialSegments = 14,
  opts?: { flattenRatio?: number; initialSide?: THREE.Vector3 }
): THREE.BufferGeometry {
  const curve = new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(...p)));
  const flatten = opts?.flattenRatio ?? 1;
  const slices: LoftSlice[] = [];

  for (let i = 0; i <= tubularSegments; i++) {
    const t = i / tubularSegments;
    const pt = curve.getPoint(t);
    const rPos = t * (radii.length - 1);
    const r0 = radii[Math.floor(rPos)];
    const r1 = radii[Math.min(radii.length - 1, Math.ceil(rPos))];
    const r = THREE.MathUtils.lerp(r0, r1, rPos - Math.floor(rPos));
    slices.push({
      center: [pt.x, pt.y, pt.z],
      rx: r,
      ry: r * flatten,
    });
  }

  return createLoftedGeometry(slices, radialSegments, {
    capStart: true,
    capEnd: true,
    initialSide: opts?.initialSide,
  });
}
