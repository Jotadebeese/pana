# Pana — Build Roadmap & Sub-Stage Checklist

**App:** Pana (`com.jotadebeese.pana`) — Cozy real-time 3D native iOS, Android & Web multi-room pet house game + calm, zero-overwhelm pet owner guide (cats first, built to grow into all pets).
**Stack:** Flutter 3.50.3 + **`flutter_scene 0.25.1`** (Impeller Flutter GPU on iOS/Android, WebGL2 on Web) + **Blender 5.3.1** procedural glTF 2.0 3D asset pipeline (`tools/blender/`) · Lean Go API (Part 4+) in `server/`.

## Working Rule
Work in focused, verified sub-stages. Before marking any sub-stage `[x]`:
1. `flutter analyze` has **0 issues** and `flutter test` passes (`100%`).
2. Live `390×844` WebGL2 visual QA screenshots pass across every screen with zero errors, clipping, or truncation.
3. Juan tests the native build on his **iPhone 13 Pro** (`git pull && cd mobile && flutter run --release`) and signs off.

**Current Active Milestone:** `HD-2D Pana Engine (Pixel Art × Real-Time 3D) — 16-Frame Lit 3D Pixel Cats, 5 Full-Bleed Pixel-PBR 3D Japanese Rooms, 39 Pixel-PBR 3D Props, Tilt-Shift DoF & Obsidian 3D X-Ray Anatomy (132–164 FPS WebGL2 — Ready for iPhone 13 Pro Sign-Off)`

---

## Foundation
- [x] **0. Native Flutter Foundation & iPhone Pipeline** — Flutter 3.50.3 scaffold (`mobile/`), renamed to **Pana** (`com.jotadebeese.pana`), verified natively on iPhone 13 Pro (`FLTEnableFlutterGPU` enabled for iOS & Android).

## Part 1 — HD-2D Multi-Room House (Pixel Art × Real-Time 3D), Physics & Living Pets
- [ ] **1A. Full-Bleed HD-2D 3D Japanese Rooms** *(Built & WebGL2 QA verified at 132–164 FPS; awaiting iPhone sign-off)* — 5 full-bleed 3D Japanese interiors (`Kyoto Living`, `Sakura Garden`, `Tea Kitchen`, `Attic Loft`, `Moon Study`) in Blender 5.3.1 with `128×128 -> 512×512` Bayer-dithered warm Studio-Ghibli 16-bit pixel-art PBR textures, pixel-stepped normal maps, `'Closest'` (`NEAREST`) samplers, backface-culled ceilings, subtle tilt-shift miniature depth of field, tight `10.5 m` single-cascade shadows, half-res SAO, zero-cost `HemisphereLight`, practical room lamps, and sleek translucent glass HUD.
- [ ] **1B. 16-Frame HD-2D Lit 3D Pixel Cats & Real 3D Physics** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 4 handcrafted 16-bit coats (`Tabby`, `Calico`, `Tuxedo`, `British Blue`) packed into foot-aligned `512×512` (`4×4`) lossless atlases (`hd2d_cat_*.png`, 64 frames total) rendered as real lit `AlphaMode.mask` 3D cutout standees with nearest-neighbor pixel filtering, real-time 3D shadow casting, real 3D furniture occlusion (inside cardboard box, litter tray, atop 1.15 m cat tree), cylindrical camera billboarding, Paper-Mario-style 3D card-flip turns, 4-beat fluid walk/run loops, bow stretch, `Dig → Pee/Poop → Bury`, solid collision avoidance, and 3D bouncing/rolling toy & treat physics.
- [ ] **1C. Animated Litter Box (Pee & Poop) + 39 HD-2D Pixel-PBR 3D Props** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 31 cozy Japanese pixel-art 3D furniture items (`Cozy`, `Play`, `Care`, `Decor`) + roomy sage-cream `litter` (`0.66m × 0.51m`), pixel `litter_pee_clump`/`litter_poop`, `treat_fish`, and 5 shelf mementos (`100%` lossless PNG + `NEAREST` samplers, avg `62.6 KB`, `<= 4` draw calls); unobstructed Build Mode camera with collision ring; live 3-phase `Dig → Pee/Poop → Bury` spawning scoopable 3D litter messes.
- [ ] **1D. Time-of-Day HD-2D Atmosphere, Shader Trimming & Native SFX** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — Studio-Ghibli Morning/Sunset/Night filmic lighting, compile-time `lighting_features` shader trimming + `SceneFeatures.define(...)`, selective overlay repainting, adaptive render scale, and 12 bundled low-latency WAV SFX.

## Part 2 — Inside Your Cat (Obsidian 3D X-Ray Organs) & Calm Owner Guide
- [ ] **2A. Interactive 3D X-Ray "Inside My Cat" Organs Explorer (`Inside`)** *(Built & WebGL2 QA verified at 161 FPS; awaiting iPhone sign-off)* — 360° rotatable realistic domestic shorthair anatomy (`cat_anatomy.glb`, 16.7k tris, 318 KB, 100% BVH-verified) over a deep obsidian-slate studio backdrop with crystal-glass `BodyShell` opacity slider, live beating 3D Heart (synced to BPM), breathing Lungs, scaling Stomach/Intestines/Bladder synced to real feeding & hydration, direct 3D raycast tap-to-inspect for all 9 organ systems, and illustrated 2D Atlas Plate toggle.
- [ ] **2B. Visual Body Language Decoder (`Decode`)** *(Built & QA verified; awaiting iPhone sign-off)* — 8 illustrated Tail / Face / Posture cards → instant plain-English meaning & *"what to do right now"*.
- [ ] **2C. Calm Health Check & Feline Grimace Scale (`Checkup`)** *(Built & QA verified; awaiting iPhone sign-off)* — Illustrated 3-level Feline Grimace Scale face matcher + symptom triage + 1-tap ER red-flag card.
- [ ] **2D. Safe/Toxic Instant Lookup, Smart Bowls & Daily Tip (`Care`)** *(Built & QA verified; awaiting iPhone sign-off)* — Vetted `SAFE` / `CAUTION` / `TOXIC` instant search + tailored daily kcal/water targets + gentle Daily Micro-Tip.

## Part 3 — Game Depth & Progression
- [ ] **3A. Playable 120fps Mini-Game (*Taiyaki Catch*)** *(Built & QA verified; awaiting iPhone sign-off)* — 45s native GPU arcade game with combos, toxic-lily dodges, haptics, SFX, high scores, and Fish Coin rewards.
- [ ] **3B. Multi-Pet Life, Bond Milestones & Collectibles** — Multi-cat roaming across rooms, Bond XP unlocking physical 3D wall-shelf mementos, and room expansions.

## Part 4 — Custom Pet & Room Studio (`Go` Backend + AI)
- [ ] **4A. Lean Go API (`server/`)** — Go HTTP service (`net/http` / `chi`) for cloud backup & custom photo-to-3D coat/pet generation.
- [ ] **4B. Multi-Species Expansion** — Expand Pana cleanly beyond cats (dogs, bunnies, birds) on the shared 3D engine.

## Part 5 — Production Polish & Release
- [ ] **5A. Brand Icon, Splash Screen & Native Polish** — Custom 3D Pana app icon, seamless launch screen, edge-case device polish.
- [ ] **5B. 120fps Profiling & TestFlight** — Impeller Metal frame-time audit on iPhone 13 Pro, shader-variant trimming (`SceneFeatures`), and TestFlight release.
