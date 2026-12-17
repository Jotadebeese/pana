import * as THREE from 'three';
import {
  meshSdfSurfaceNets,
  sdEllipsoid,
  sdTaperedCapsule,
  smax,
  smin,
} from './sdfMesher';

let cachedSkullGeom: THREE.BufferGeometry | null = null;
let cachedMandibleGeom: THREE.BufferGeometry | null = null;

/**
 * Signed distance field of an anatomical domestic/British Shorthair feline cranium:
 * rounded neurocranium, temporal waist waisting, sagittal & nuchal crests,
 * sweeping flaring zygomatic arches, paired postorbital processes, deep hollow
 * orbital sockets framing the eyeballs, tympanic bullae, canine buttresses,
 * and carved anterior nasal & occipital apertures.
 */
function evalCatSkullSdf(x: number, y: number, z: number): number {
  const az = Math.abs(z);

  // Neurocranium & short rounded British Shorthair frontal dome
  const cranium = sdEllipsoid(x, y, z, 0.785, 1.274, 0, 0.142, 0.114, 0.128);
  const frontalDome = sdEllipsoid(x, y, z, 0.878, 1.298, 0, 0.092, 0.086, 0.098);
  let vault = smin(cranium, frontalDome, 0.028);

  // Dorsal sagittal crest & occipital nuchal ridge
  const sagittal = sdTaperedCapsule(x, y, z, 0.765, 1.376, 0, 0.652, 1.344, 0, 0.014, 0.011);
  const nuchal = sdTaperedCapsule(x, y, az, 0.654, 1.342, 0, 0.662, 1.258, 0.088, 0.014, 0.010);
  vault = smin(vault, sagittal, 0.012);
  vault = smin(vault, nuchal, 0.012);

  // Paired auditory tympanic bullae on base of skull
  const bulla = sdEllipsoid(x, y, az, 0.728, 1.178, 0.074, 0.036, 0.028, 0.032);
  const occCondyle = sdEllipsoid(x, y, az, 0.654, 1.196, 0.032, 0.022, 0.018, 0.018);
  vault = smin(vault, bulla, 0.012);
  vault = smin(vault, occCondyle, 0.012);

  // Short rostrum / nasal bridge & maxilla dental arcade
  const nasalBridge = sdTaperedCapsule(
    x,
    y,
    z,
    0.902,
    1.280,
    0,
    1.052,
    1.224,
    0,
    0.056,
    0.038
  );
  const maxillaR = sdTaperedCapsule(
    x,
    y,
    az,
    0.945,
    1.190,
    0.058,
    1.046,
    1.174,
    0.026,
    0.038,
    0.022
  );
  const canineButtress = sdTaperedCapsule(
    x,
    y,
    az,
    1.032,
    1.214,
    0.044,
    1.042,
    1.168,
    0.040,
    0.016,
    0.014
  );
  const palate = sdEllipsoid(x, y, z, 0.962, 1.173, 0, 0.094, 0.016, 0.056);
  let face = smin(nasalBridge, maxillaR, 0.018);
  face = smin(face, canineButtress, 0.010);
  face = smin(face, palate, 0.014);

  let d = smin(vault, face, 0.020);

  // Temporal fossa pinching behind the eye sockets (anatomical skull waist)
  const temporalCut = sdEllipsoid(x, y, az, 0.810, 1.272, 0.132, 0.068, 0.072, 0.048);
  d = smax(d, -temporalCut, 0.014);

  // Subtract deep hollow circular orbits so eyeballs sit authentically inside bony sockets
  const mainOrbit = sdEllipsoid(x, y, az, 0.992, 1.236, 0.092, 0.066, 0.058, 0.062);
  const lateralOrbit = sdEllipsoid(x, y, az, 0.955, 1.242, 0.118, 0.052, 0.052, 0.050);
  const orbits = smin(mainOrbit, lateralOrbit, 0.016);
  d = smax(d, -orbits, 0.010);

  // Add flaring cheek Zygomatic Arches + iconic incomplete feline Postorbital Ring spurs
  const zygomaFront = sdTaperedCapsule(
    x,
    y,
    az,
    0.946,
    1.194,
    0.082,
    0.858,
    1.212,
    0.148,
    0.015,
    0.016
  );
  const zygomaBack = sdTaperedCapsule(
    x,
    y,
    az,
    0.858,
    1.212,
    0.148,
    0.736,
    1.224,
    0.126,
    0.016,
    0.014
  );
  const postOrbUpper = sdTaperedCapsule(
    x,
    y,
    az,
    0.935,
    1.298,
    0.080,
    0.916,
    1.258,
    0.124,
    0.016,
    0.008
  );
  const postOrbLower = sdTaperedCapsule(
    x,
    y,
    az,
    0.902,
    1.206,
    0.136,
    0.908,
    1.234,
    0.132,
    0.013,
    0.007
  );

  let arches = smin(zygomaFront, zygomaBack, 0.014);
  arches = smin(arches, postOrbUpper, 0.008);
  arches = smin(arches, postOrbLower, 0.008);
  d = smin(d, arches, 0.010);

  // Anterior piriform nasal aperture & posterior foramen magnum openings
  const nasalHole = sdEllipsoid(x, y, z, 1.060, 1.204, 0, 0.026, 0.021, 0.021);
  const foramenMagnum = sdEllipsoid(x, y, z, 0.640, 1.206, 0, 0.028, 0.024, 0.022);
  d = smax(d, -smin(nasalHole, foramenMagnum, 0.006), 0.006);

  // Subtle bony median nasal septum inside anterior piriform opening
  const septum = sdTaperedCapsule(x, y, z, 1.030, 1.206, 0, 1.052, 1.198, 0, 0.0032, 0.0025);
  d = smin(d, septum, 0.004);

  return d;
}

/**
 * Signed distance field of an articulated L-shaped feline mandible with chin symphysis,
 * tooth-bearing horizontal body, condyloid hinge process, and tall coronoid ramus.
 */
function evalCatMandibleSdf(x: number, y: number, z: number): number {
  const az = Math.abs(z);

  // Horizontal jaw ramus curving symmetrically from anterior chin back to masseter fossa
  const bodyFront = sdTaperedCapsule(
    x,
    y,
    az,
    1.046,
    1.132,
    0.016,
    0.955,
    1.126,
    0.048,
    0.015,
    0.016
  );
  const bodyBack = sdTaperedCapsule(
    x,
    y,
    az,
    0.955,
    1.126,
    0.048,
    0.822,
    1.134,
    0.082,
    0.016,
    0.017
  );
  const symphysis = sdEllipsoid(x, y, z, 1.044, 1.132, 0, 0.016, 0.017, 0.024);

  // Rising vertical coronoid process (tucks neatly behind zygomatic arch!) & hinge condyle
  const coronoid = sdTaperedCapsule(
    x,
    y,
    az,
    0.834,
    1.140,
    0.080,
    0.798,
    1.224,
    0.086,
    0.020,
    0.012
  );
  const condyle = sdTaperedCapsule(
    x,
    y,
    az,
    0.818,
    1.158,
    0.082,
    0.764,
    1.192,
    0.098,
    0.013,
    0.012
  );
  const angular = sdTaperedCapsule(
    x,
    y,
    az,
    0.822,
    1.134,
    0.082,
    0.768,
    1.126,
    0.086,
    0.014,
    0.008
  );

  let d = smin(bodyFront, bodyBack, 0.012);
  d = smin(d, symphysis, 0.012);
  d = smin(d, coronoid, 0.012);
  d = smin(d, condyle, 0.010);
  d = smin(d, angular, 0.008);
  return d;
}

/**
 * Generates (and caches) a high-definition organic feline cranium mesh
 * aligned directly in unified world coordinates (`0.86, 1.24, 0` head anchor).
 */
export function getCatSkullGeometry(): THREE.BufferGeometry {
  if (cachedSkullGeom) return cachedSkullGeom;
  cachedSkullGeom = meshSdfSurfaceNets(evalCatSkullSdf, {
    boundsMin: [0.60, 1.11, -0.19],
    boundsMax: [1.10, 1.42, 0.19],
    step: 0.010,
    smoothingPasses: 2,
    computeAO: true,
    baseColor: [0.98, 0.96, 0.90],
    shadowColor: [0.58, 0.52, 0.44],
  });
  return cachedSkullGeom;
}

/**
 * Generates (and caches) an articulated L-shaped feline mandible mesh
 * aligned directly with the skull's temporomandibular joint & lower incisors.
 */
export function getCatMandibleGeometry(): THREE.BufferGeometry {
  if (cachedMandibleGeom) return cachedMandibleGeom;
  cachedMandibleGeom = meshSdfSurfaceNets(evalCatMandibleSdf, {
    boundsMin: [0.73, 1.09, -0.13],
    boundsMax: [1.09, 1.26, 0.13],
    step: 0.0095,
    smoothingPasses: 2,
    computeAO: true,
    baseColor: [0.97, 0.95, 0.89],
    shadowColor: [0.56, 0.50, 0.42],
  });
  return cachedMandibleGeom;
}
