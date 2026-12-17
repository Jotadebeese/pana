import * as THREE from 'three';

export interface CatGlassShaderUniforms {
  uGlassMode: { value: number };
  uGlassCenterAlpha: { value: number };
  uGlassRimAlpha: { value: number };
  uRimGlowColor: { value: THREE.Color };
  uFurFreq: { value: number };
}

/**
 * Attaches the dual-mode British Blue plush velvet coat + Liquid Glass cutaway shader
 * to a MeshPhysicalMaterial.
 * - uGlassMode < 0.5: artifact-free 3D object-space finite-difference hair micro-normals
 *   with directional guard-hair grain, distance-clamped anti-aliasing, root-to-tip depth,
 *   and silver-blue velvet grazing rim fuzz.
 * - uGlassMode >= 0.5: optical frosted crystal shell with crisp Fresnel rim glow so
 *   internal bones and organs read clearly through the glass silhouette.
 */
export function applyBritishBlueCoatShader(
  mat: THREE.MeshPhysicalMaterial,
  uniforms: CatGlassShaderUniforms,
  cacheVariant = 'main'
): void {
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uGlassMode = uniforms.uGlassMode;
    shader.uniforms.uGlassCenterAlpha = uniforms.uGlassCenterAlpha;
    shader.uniforms.uGlassRimAlpha = uniforms.uGlassRimAlpha;
    shader.uniforms.uRimGlowColor = uniforms.uRimGlowColor;
    shader.uniforms.uFurFreq = uniforms.uFurFreq;

    shader.vertexShader = shader.vertexShader
      .replace(
        '#include <common>',
        `#include <common>
varying vec3 vObjPos;
varying vec3 vObjNormal;
varying vec3 vNormCol0;
varying vec3 vNormCol1;
varying vec3 vNormCol2;`
      )
      .replace(
        '#include <begin_vertex>',
        `#include <begin_vertex>
vObjPos = position;
vObjNormal = normalize(objectNormal);
vNormCol0 = normalMatrix[0];
vNormCol1 = normalMatrix[1];
vNormCol2 = normalMatrix[2];`
      );

    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
uniform float uGlassMode;
uniform float uGlassCenterAlpha;
uniform float uGlassRimAlpha;
uniform vec3 uRimGlowColor;
uniform float uFurFreq;
varying vec3 vObjPos;
varying vec3 vObjNormal;
varying vec3 vNormCol0;
varying vec3 vNormCol1;
varying vec3 vNormCol2;

float catHash31(vec3 p) {
  p = fract(p * 0.1031);
  p += dot(p, p.yzx + 33.33);
  return fract((p.x + p.y) * p.z);
}

float catValueNoise(vec3 x) {
  vec3 i = floor(x);
  vec3 f = fract(x);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(mix(catHash31(i + vec3(0.0, 0.0, 0.0)), catHash31(i + vec3(1.0, 0.0, 0.0)), f.x),
        mix(catHash31(i + vec3(0.0, 1.0, 0.0)), catHash31(i + vec3(1.0, 1.0, 0.0)), f.x), f.y),
    mix(mix(catHash31(i + vec3(0.0, 0.0, 1.0)), catHash31(i + vec3(1.0, 0.0, 1.0)), f.x),
        mix(catHash31(i + vec3(0.0, 1.0, 1.0)), catHash31(i + vec3(1.0, 1.0, 1.0)), f.x), f.y),
    f.z
  );
}

float catFurHeight(vec3 p) {
  float f = max(0.5, uFurFreq);
  vec3 pCoarse = vec3(p.x * 26.0, p.y * 48.0, p.z * 48.0) * f;
  vec3 pFine = vec3(p.x * 84.0, p.y * 158.0, p.z * 158.0) * f;
  float tuft = catValueNoise(pCoarse);
  float strand = catValueNoise(pFine + vec3(tuft * 0.65));
  return tuft * 0.36 + strand * 0.64;
}

vec3 catFurGradientObj(vec3 p, float h0) {
  float eps = 0.0018;
  float hx = catFurHeight(p + vec3(eps, 0.0, 0.0));
  float hy = catFurHeight(p + vec3(0.0, eps, 0.0));
  float hz = catFurHeight(p + vec3(0.0, 0.0, eps));
  return vec3(hx - h0, hy - h0, hz - h0) / eps;
}`
      )
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
float furSample = catFurHeight(vObjPos);
if (uGlassMode < 0.5) {
  float tuftVar = catValueNoise(vObjPos * (14.0 * max(0.5, uFurFreq)));
  float guardDepth = mix(0.93, 1.04, furSample);
  float macroPatch = mix(0.97, 1.02, tuftVar);
  diffuseColor.rgb *= guardDepth * macroPatch;
}`
      )
      .replace(
        '#include <normal_fragment_maps>',
        `#include <normal_fragment_maps>
if (uGlassMode < 0.5) {
  float pxSpan = length(fwidth(vObjPos)) * max(0.5, uFurFreq);
  float detailFade = 1.0 - smoothstep(0.008, 0.032, pxSpan);
  if (detailFade > 0.01) {
    vec3 objN = normalize(vObjNormal);
    vec3 gObj = catFurGradientObj(vObjPos, furSample);
    vec3 tangGradObj = gObj - objN * dot(gObj, objN);
    vec3 tangGradView =
      vNormCol0 * tangGradObj.x +
      vNormCol1 * tangGradObj.y +
      vNormCol2 * tangGradObj.z;
    float bumpAmp = 0.00075 * detailFade;
    normal = normalize(normal - tangGradView * bumpAmp);
  }
}`
      )
      .replace(
        '#include <opaque_fragment>',
        `if (uGlassMode < 0.5) {
  vec3 viewV = normalize(vViewPosition);
  float ndotvFur = abs(dot(normal, viewV));
  float fresnelFur = pow(clamp(1.0 - ndotvFur, 0.0, 1.0), 2.8);
  outgoingLight += vec3(0.40, 0.48, 0.58) * fresnelFur * 0.068;
}
#include <opaque_fragment>
if (uGlassMode >= 0.5) {
  vec3 viewDir = normalize(vViewPosition);
  vec3 nrm = normalize(normal);
  float ndotv = abs(dot(nrm, viewDir));
  float fresnel = pow(clamp(1.0 - ndotv, 0.0, 1.0), 2.85);
  float alpha = clamp(mix(uGlassCenterAlpha, uGlassRimAlpha, fresnel), 0.010, 0.72);
  vec3 glassRim = mix(uRimGlowColor * 0.65, uRimGlowColor, fresnel);
  glassRim += vec3(0.95) * pow(fresnel, 4.5) * 0.36;
  gl_FragColor = vec4(glassRim, alpha);
}`
      );
  };

  mat.customProgramCacheKey = () => `british-blue-velvet-glass-v6-${cacheVariant}`;
}
