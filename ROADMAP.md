# Pana — Build Roadmap & Sub-Stage Checklist

**App:** Pana (`com.jotadebeese.pana`) — Cozy real-time 3D native iOS, Android & Web multi-room pet house game + calm, zero-overwhelm pet owner guide (cats first, built to grow into all pets).
**Stack:** Flutter 3.50.3 + **`flutter_scene 0.25.1`** (Impeller Flutter GPU on iOS/Android, WebGL2 on Web) + **Blender 5.3.1** procedural glTF 2.0 3D asset pipeline (`tools/blender/`) · Lean Go API (Part 4+) in `server/`.

## Working Rule
Work in focused, verified sub-stages. Before marking any sub-stage `[x]`:
1. `flutter analyze` has **0 issues** and `flutter test` passes (`100%`).
2. Live `390×844` WebGL2 visual QA screenshots pass across every screen with zero errors, clipping, or truncation.
3. Juan tests the native build on his **iPhone 13 Pro** (`git pull && cd mobile && flutter run --release`) and signs off.

**Current Active Milestone:** `Photorealistic Stray-Inspired 3D Pana Engine — Full-Bleed Japanese Interiors, Realistic Rigged Domestic Shorthair Cats, 39 Designer PBR Props, Obsidian Studio 3D X-Ray Anatomy & Full Shader/GPU Optimization (109–161 FPS WebGL2 — Ready for iPhone 13 Pro Sign-Off)`

---

## Foundation
- [x] **0. Native Flutter Foundation & iPhone Pipeline** — Flutter 3.50.3 scaffold (`mobile/`), renamed to **Pana** (`com.jotadebeese.pana`), verified natively on iPhone 13 Pro (`FLTEnableFlutterGPU` enabled for iOS & Android).

## Part 1 — Real-Time Photorealistic 3D Multi-Room House, Physics & Living Pets
- [ ] **1A. Full-Bleed *Stray*-Inspired 3D Japanese Apartments** *(Built & WebGL2 QA verified at 109–137 FPS; awaiting iPhone sign-off)* — 5 photorealistic full-bleed Japanese interiors (`Kyoto Living`, `Sakura Garden`, `Tea Kitchen`, `Attic Loft`, `Moon Study`) in Blender 5.3.1 with synced 512×512 BaseColor/Normal/ORM PBR maps, backface-culled timber ceilings, individual-petal botanical sakura, intimate portrait-calibrated 72° cinema camera, tight 10.5 m single-cascade shadows, half-res SAO, zero-cost `HemisphereLight`, practical room lamps, and sleek translucent glass HUD.
- [ ] **1B. Photorealistic 14-Animation Rigged 3D Cats & Real 3D Physics** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 4 realistic domestic shorthair coats (`Tabby`, `Calico`, `Tuxedo`, `British Blue`, `7,740` tris, 3 draw calls, pure core glTF 2.0 PBR with 1024×1024 agouti fur + directional combed fur normal/roughness + fibrous almond eyes & wet cornea) rigged on 29 digitigrade bones with 14 smooth 30fps skeletal animations (`Idle`, `Walk`, `Run`, `Sit`, `Sleep`, `Eat`, `Drink`, `Play`, `Scratch`, `Stretch`, `Dig`, `Pee`, `Poop`, `Bury`), solid collision avoidance, and rolling/bouncing 3D toy & treat physics.
- [ ] **1C. Animated Litter Box (Pee & Poop) + 39 Designer PBR 3D Props** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 31 realistic Japanese studio/Muji furniture items (`Cozy`, `Play`, `Care`, `Decor`) + granular bentonite `litter` & organic `litter_pee_clump`/`litter_poop`, `treat_fish`, and 5 shelf mementos (`<= 4` draw calls, `< 132 KB` each); unobstructed Build Mode camera with collision ring; live 3-phase `Dig → Pee/Poop → Bury` spawning scoopable 3D litter messes.
- [ ] **1D. Time-of-Day Filmic Atmosphere, Shader Trimming & Native SFX** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — ACES filmic Morning/Sunset/Night lighting, compile-time `lighting_features` shader trimming + `SceneFeatures.define(...)`, selective overlay repainting, adaptive render scale, and 12 bundled low-latency WAV SFX.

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
