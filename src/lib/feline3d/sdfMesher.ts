import * as THREE from 'three';

export type SdfEvaluator = (x: number, y: number, z: number) => number;

export function smin(a: number, b: number, k: number): number {
  if (k <= 0) return Math.min(a, b);
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - h * h * k * 0.25;
}

export function smax(a: number, b: number, k: number): number {
  return -smin(-a, -b, k);
}

export function sdSphere(
  px: number,
  py: number,
  pz: number,
  cx: number,
  cy: number,
  cz: number,
  r: number
): number {
  const dx = px - cx;
  const dy = py - cy;
  const dz = pz - cz;
  return Math.sqrt(dx * dx + dy * dy + dz * dz) - r;
}

export function sdEllipsoid(
  px: number,
  py: number,
  pz: number,
  cx: number,
  cy: number,
  cz: number,
  rx: number,
  ry: number,
  rz: number
): number {
  const qx = (px - cx) / rx;
  const qy = (py - cy) / ry;
  const qz = (pz - cz) / rz;
  const k0 = Math.sqrt(qx * qx + qy * qy + qz * qz);
  if (k0 < 1e-6) return -Math.min(rx, ry, rz);
  const gx = qx / rx;
  const gy = qy / ry;
  const gz = qz / rz;
  const k1 = Math.sqrt(gx * gx + gy * gy + gz * gz);
  return (k0 * (k0 - 1.0)) / k1;
}

/**
 * Signed distance to a smooth tapered capsule (round cone) from A(ra) to B(rb).
 */
export function sdTaperedCapsule(
  px: number,
  py: number,
  pz: number,
  ax: number,
  ay: number,
  az: number,
  bx: number,
  by: number,
  bz: number,
  ra: number,
  rb: number
): number {
  const bax = bx - ax;
  const bay = by - ay;
  const baz = bz - az;
  const pax = px - ax;
  const pay = py - ay;
  const paz = pz - az;

  const l2 = bax * bax + bay * bay + baz * baz;
  if (l2 < 1e-8) {
    return Math.sqrt(pax * pax + pay * pay + paz * paz) - Math.max(ra, rb);
  }
  const t = Math.max(0, Math.min(1, (pax * bax + pay * bay + paz * baz) / l2));
  const cx = pax - bax * t;
  const cy = pay - bay * t;
  const cz = paz - baz * t;
  const r = ra + (rb - ra) * t;
  return Math.sqrt(cx * cx + cy * cy + cz * cz) - r;
}

/**
 * Signed distance to a rounded triangular cat ear segment (oriented in 3D space).
 */
export function sdCatEar(
  px: number,
  py: number,
  pz: number,
  bx: number,
  by: number,
  bz: number,
  tx: number,
  ty: number,
  tz: number,
  nx: number,
  ny: number,
  nz: number,
  baseWidth: number,
  thickness: number,
  opts?: { tipRoundness?: number }
): number {
  const ux = tx - bx;
  const uy = ty - by;
  const uz = tz - bz;
  const len = Math.sqrt(ux * ux + uy * uy + uz * uz) || 1;
  const dirX = ux / len;
  const dirY = uy / len;
  const dirZ = uz / len;

  const nLen = Math.sqrt(nx * nx + ny * ny + nz * nz) || 1;
  const fnX = nx / nLen;
  const fnY = ny / nLen;
  const fnZ = nz / nLen;

  let latX = dirY * fnZ - dirZ * fnY;
  let latY = dirZ * fnX - dirX * fnZ;
  let latZ = dirX * fnY - dirY * fnX;
  const latLen = Math.sqrt(latX * latX + latY * latY + latZ * latZ) || 1;
  latX /= latLen;
  latY /= latLen;
  latZ /= latLen;

  const dx = px - bx;
  const dy = py - by;
  const dz = pz - bz;

  const h = dx * dirX + dy * dirY + dz * dirZ;
  const w = dx * latX + dy * latY + dz * latZ;
  const d = dx * fnX + dy * fnY + dz * fnZ;

  // Taper from broad triangular base; blend toward arched profile for British Shorthair rounded ears
  const roundness = Math.max(0, Math.min(1, opts?.tipRoundness ?? 0));
  const clampedH = Math.max(0, Math.min(len, h));
  const t = clampedH / len;
  const taperPointed = Math.pow(1 - t * 0.86, 1.05);
  const taperRounded = Math.pow(Math.max(0.05, 1 - Math.pow(t, 1.85) * 0.78), 0.72);
  const taper = taperPointed * (1 - roundness) + taperRounded * roundness;
  const halfW = Math.max(0.018, baseWidth * taper);
  const halfD = Math.max(0.016, thickness * (1 - t * (0.42 - roundness * 0.12)));

  // Parabolic cupped shell centerline: curls rims forward (+fn) & hollows center smoothly
  const wNorm = Math.min(1.2, Math.abs(w) / halfW);
  const cupAmp = 0.022 + roundness * 0.008;
  const cupCurve = cupAmp * Math.sin(t * Math.PI) * (wNorm * wNorm - 0.55);
  const dCupped = d - cupCurve;

  // Soft elliptical SDF in (w, dCupped) cross-section so Surface Nets stays butter-smooth
  const ew = w / halfW;
  const ed = dCupped / halfD;
  const radial = Math.sqrt(ew * ew + ed * ed);
  const rScale = Math.min(halfW, halfD);
  const crossDist = (radial - 1.0) * rScale;

  const endDist = Math.max(-h, h - len);
  const rawDist =
    endDist > 0 && crossDist > 0
      ? Math.sqrt(endDist * endDist + crossDist * crossDist)
      : Math.max(endDist, crossDist);

  return rawDist - (0.008 + roundness * 0.010);
}

export type SdfColorEvaluator = (
  x: number,
  y: number,
  z: number,
  nx: number,
  ny: number,
  nz: number,
  ao: number
) => [number, number, number];

export interface MeshSdfOptions {
  boundsMin: [number, number, number];
  boundsMax: [number, number, number];
  step: number;
  smoothingPasses?: number;
  computeAO?: boolean;
  baseColor?: [number, number, number];
  shadowColor?: [number, number, number];
  evalColor?: SdfColorEvaluator;
}

const CORNER_OFFSETS = [
  [0, 0, 0],
  [1, 0, 0],
  [0, 1, 0],
  [1, 1, 0],
  [0, 0, 1],
  [1, 0, 1],
  [0, 1, 1],
  [1, 1, 1],
] as const;

const EDGE_CORNERS: ReadonlyArray<[number, number]> = [
  [0, 1],
  [2, 3],
  [4, 5],
  [6, 7],
  [0, 2],
  [1, 3],
  [4, 6],
  [5, 7],
  [0, 4],
  [1, 5],
  [2, 6],
  [3, 7],
];

/**
 * Generates a watertight, silky-smooth organic BufferGeometry from an SDF
 * using Naive Surface Nets + Taubin smoothing + analytical SDF gradient normals
 * + optional SDF ambient occlusion vertex coloring.
 */
export function meshSdfSurfaceNets(
  evalSdf: SdfEvaluator,
  opts: MeshSdfOptions
): THREE.BufferGeometry {
  const { boundsMin, boundsMax, step } = opts;
  const pad = step * 2;
  const minX = boundsMin[0] - pad;
  const minY = boundsMin[1] - pad;
  const minZ = boundsMin[2] - pad;
  const maxX = boundsMax[0] + pad;
  const maxY = boundsMax[1] + pad;
  const maxZ = boundsMax[2] + pad;

  const nx = Math.max(4, Math.ceil((maxX - minX) / step) + 1);
  const ny = Math.max(4, Math.ceil((maxY - minY) / step) + 1);
  const nz = Math.max(4, Math.ceil((maxZ - minZ) / step) + 1);

  const strideY = nx;
  const strideZ = nx * ny;
  const field = new Float32Array(nx * ny * nz);

  for (let iz = 0; iz < nz; iz++) {
    const z = minZ + iz * step;
    const zOff = iz * strideZ;
    for (let iy = 0; iy < ny; iy++) {
      const y = minY + iy * step;
      const yOff = zOff + iy * strideY;
      for (let ix = 0; ix < nx; ix++) {
        const x = minX + ix * step;
        field[yOff + ix] = evalSdf(x, y, z);
      }
    }
  }

  const cnx = nx - 1;
  const cny = ny - 1;
  const cnz = nz - 1;
  const cellVerts = new Int32Array(cnx * cny * cnz).fill(-1);
  const positions: number[] = [];

  const cornerVals = new Float32Array(8);

  for (let iz = 0; iz < cnz; iz++) {
    for (let iy = 0; iy < cny; iy++) {
      for (let ix = 0; ix < cnx; ix++) {
        let mask = 0;
        for (let c = 0; c < 8; c++) {
          const [ox, oy, oz] = CORNER_OFFSETS[c];
          const v = field[(iz + oz) * strideZ + (iy + oy) * strideY + (ix + ox)];
          cornerVals[c] = v;
          if (v < 0) mask |= 1 << c;
        }
        if (mask === 0 || mask === 255) continue;

        let sx = 0;
        let sy = 0;
        let sz = 0;
        let crossings = 0;

        for (let e = 0; e < 12; e++) {
          const [c0, c1] = EDGE_CORNERS[e];
          const v0 = cornerVals[c0];
          const v1 = cornerVals[c1];
          if ((v0 < 0) === (v1 < 0)) continue;

          const denom = v0 - v1;
          const t = Math.abs(denom) > 1e-8 ? v0 / denom : 0.5;
          const o0 = CORNER_OFFSETS[c0];
          const o1 = CORNER_OFFSETS[c1];
          sx += o0[0] + (o1[0] - o0[0]) * t;
          sy += o0[1] + (o1[1] - o0[1]) * t;
          sz += o0[2] + (o1[2] - o0[2]) * t;
          crossings++;
        }

        const inv = crossings > 0 ? 1 / crossings : 0.5;
        const vid = positions.length / 3;
        positions.push(
          minX + (ix + sx * inv) * step,
          minY + (iy + sy * inv) * step,
          minZ + (iz + sz * inv) * step
        );
        cellVerts[(iz * cny + iy) * cnx + ix] = vid;
      }
    }
  }

  const indices: number[] = [];
  const getCellVert = (ix: number, iy: number, iz: number) =>
    cellVerts[(iz * cny + iy) * cnx + ix];

  // Emit quads for sign-changing grid edges
  for (let iz = 0; iz < nz; iz++) {
    for (let iy = 0; iy < ny; iy++) {
      for (let ix = 0; ix < nx; ix++) {
        const v0 = field[iz * strideZ + iy * strideY + ix];
        const in0 = v0 < 0;

        // X-edge
        if (ix < cnx && iy >= 1 && iy < cny && iz >= 1 && iz < cnz) {
          const v1 = field[iz * strideZ + iy * strideY + (ix + 1)];
          if (in0 !== (v1 < 0)) {
            const c00 = getCellVert(ix, iy - 1, iz - 1);
            const c10 = getCellVert(ix, iy, iz - 1);
            const c11 = getCellVert(ix, iy, iz);
            const c01 = getCellVert(ix, iy - 1, iz);
            if (c00 >= 0 && c10 >= 0 && c11 >= 0 && c01 >= 0) {
              if (in0) {
                indices.push(c00, c10, c11, c00, c11, c01);
              } else {
                indices.push(c00, c11, c10, c00, c01, c11);
              }
            }
          }
        }

        // Y-edge
        if (iy < cny && ix >= 1 && ix < cnx && iz >= 1 && iz < cnz) {
          const v1 = field[iz * strideZ + (iy + 1) * strideY + ix];
          if (in0 !== (v1 < 0)) {
            const c00 = getCellVert(ix - 1, iy, iz - 1);
            const c10 = getCellVert(ix - 1, iy, iz);
            const c11 = getCellVert(ix, iy, iz);
            const c01 = getCellVert(ix, iy, iz - 1);
            if (c00 >= 0 && c10 >= 0 && c11 >= 0 && c01 >= 0) {
              if (in0) {
                indices.push(c00, c10, c11, c00, c11, c01);
              } else {
                indices.push(c00, c11, c10, c00, c01, c11);
              }
            }
          }
        }

        // Z-edge
        if (iz < cnz && ix >= 1 && ix < cnx && iy >= 1 && iy < cny) {
          const v1 = field[(iz + 1) * strideZ + iy * strideY + ix];
          if (in0 !== (v1 < 0)) {
            const c00 = getCellVert(ix - 1, iy - 1, iz);
            const c10 = getCellVert(ix, iy - 1, iz);
            const c11 = getCellVert(ix, iy, iz);
            const c01 = getCellVert(ix - 1, iy, iz);
            if (c00 >= 0 && c10 >= 0 && c11 >= 0 && c01 >= 0) {
              if (in0) {
                indices.push(c00, c10, c11, c00, c11, c01);
              } else {
                indices.push(c00, c11, c10, c00, c01, c11);
              }
            }
          }
        }
      }
    }
  }

  const vertCount = positions.length / 3;
  const posArr = new Float32Array(positions);

  // Build vertex neighbor adjacency for shrink-free Taubin smoothing
  const smoothingPasses = opts.smoothingPasses ?? 2;
  if (smoothingPasses > 0 && vertCount > 0) {
    const neighbors: Array<number[]> = Array.from({ length: vertCount }, () => []);
    for (let i = 0; i < indices.length; i += 3) {
      const a = indices[i];
      const b = indices[i + 1];
      const c = indices[i + 2];
      neighbors[a].push(b, c);
      neighbors[b].push(a, c);
      neighbors[c].push(a, b);
    }

    const temp = new Float32Array(posArr.length);
    const applyPass = (factor: number) => {
      for (let v = 0; v < vertCount; v++) {
        const nList = neighbors[v];
        if (nList.length === 0) {
          temp[v * 3] = posArr[v * 3];
          temp[v * 3 + 1] = posArr[v * 3 + 1];
          temp[v * 3 + 2] = posArr[v * 3 + 2];
          continue;
        }
        let ax = 0;
        let ay = 0;
        let az = 0;
        for (let k = 0; k < nList.length; k++) {
          const nb = nList[k];
          ax += posArr[nb * 3];
          ay += posArr[nb * 3 + 1];
          az += posArr[nb * 3 + 2];
        }
        const inv = 1 / nList.length;
        const px = posArr[v * 3];
        const py = posArr[v * 3 + 1];
        const pz = posArr[v * 3 + 2];
        temp[v * 3] = px + factor * (ax * inv - px);
        temp[v * 3 + 1] = py + factor * (ay * inv - py);
        temp[v * 3 + 2] = pz + factor * (az * inv - pz);
      }
      posArr.set(temp);
    };

    for (let p = 0; p < smoothingPasses; p++) {
      applyPass(0.45);
      applyPass(-0.47);
    }
  }

  // Analytical gradient normals + SDF Ambient Occlusion / anatomical vertex colors
  const normals = new Float32Array(posArr.length);
  const colors = opts.computeAO || opts.evalColor ? new Float32Array(posArr.length) : null;
  const eps = step * 0.45;
  const baseCol = opts.baseColor ?? [0.97, 0.965, 0.955];
  const shadCol = opts.shadowColor ?? [0.76, 0.74, 0.72];

  for (let v = 0; v < vertCount; v++) {
    const px = posArr[v * 3];
    const py = posArr[v * 3 + 1];
    const pz = posArr[v * 3 + 2];

    const gx = evalSdf(px + eps, py, pz) - evalSdf(px - eps, py, pz);
    const gy = evalSdf(px, py + eps, pz) - evalSdf(px, py - eps, pz);
    const gz = evalSdf(px, py, pz + eps) - evalSdf(px, py, pz - eps);
    const gLen = Math.sqrt(gx * gx + gy * gy + gz * gz) || 1;
    const nxv = gx / gLen;
    const nyv = gy / gLen;
    const nzv = gz / gLen;

    normals[v * 3] = nxv;
    normals[v * 3 + 1] = nyv;
    normals[v * 3 + 2] = nzv;

    if (colors) {
      // Classic Inigo Quilez SDF ambient occlusion along normal
      let occ = 0;
      let weight = 1.0;
      for (let s = 1; s <= 4; s++) {
        const h = 0.025 * s * s;
        const d = evalSdf(px + nxv * h, py + nyv * h, pz + nzv * h);
        occ += Math.max(0, h - d) * weight;
        weight *= 0.55;
      }
      const ao = Math.max(0.24, Math.min(1, 1 - occ * 2.15));
      if (opts.evalColor) {
        const custom = opts.evalColor(px, py, pz, nxv, nyv, nzv, ao);
        colors[v * 3] = custom[0];
        colors[v * 3 + 1] = custom[1];
        colors[v * 3 + 2] = custom[2];
      } else {
        colors[v * 3] = shadCol[0] + (baseCol[0] - shadCol[0]) * ao;
        colors[v * 3 + 1] = shadCol[1] + (baseCol[1] - shadCol[1]) * ao;
        colors[v * 3 + 2] = shadCol[2] + (baseCol[2] - shadCol[2]) * ao;
      }
    }
  }

  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.BufferAttribute(posArr, 3));
  geom.setAttribute('normal', new THREE.BufferAttribute(normals, 3));
  if (colors) {
    geom.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  }
  geom.setIndex(indices);
  return geom;
}
