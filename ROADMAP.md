# Pana — Build Roadmap & Sub-Stage Checklist

**App:** Pana (`com.jotadebeese.pana`) — Cozy real-time 3D native iOS, Android & Web multi-room pet house game + calm, zero-overwhelm pet owner guide (cats first, built to grow into all pets).
**Stack:** Flutter 3.50.3 + **`flutter_scene 0.25.1`** (Impeller Flutter GPU on iOS/Android, WebGL2 on Web) + **Blender 5.3.1** procedural glTF 2.0 3D asset pipeline (`tools/blender/`) · Lean Go API (Part 4+) in `server/`.

## Working Rule
Work in focused, verified sub-stages. Before marking any sub-stage `[x]`:
1. `flutter analyze` has **0 issues** and `flutter test` passes (`100%`).
2. Live `390×844` WebGL2 visual QA screenshots pass across every screen with zero errors, clipping, or truncation.
3. Juan tests the native build on his **iPhone 13 Pro** (`git pull && cd mobile && flutter run --release`) and signs off.

**Current Active Milestone:** `Real-Time 3D Pana Engine — Complete 3D House, 14-Animation Rigged Cats, Physics, Poop/Pee Litter Cycle, 3D X-Ray Organs Explorer & Full Care Suite (Ready for iPhone 13 Pro Sign-Off)`

---

## Foundation
- [x] **0. Native Flutter Foundation & iPhone Pipeline** — Flutter 3.50.3 scaffold (`mobile/`), renamed to **Pana** (`com.jotadebeese.pana`), verified natively on iPhone 13 Pro (`FLTEnableFlutterGPU` enabled for iOS & Android).

## Part 1 — Real-Time 3D Multi-Room House, Physics & Living Pets
- [ ] **1A. Real-Time 3D Multi-Room Japanese Diorama House** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 5 sculpted 3D cutaway Japanese diorama rooms (`Kyoto Living`, `Sakura Garden`, `Tea Kitchen`, `Attic Loft`, `Moon Study`) in Blender 5.3.1, unified camera, shadows, GTAO ambient occlusion, bloom, orbit/pinch-to-zoom, Close-Up Follow cam, and 2-story House Blueprint map.
- [ ] **1B. 14-Animation Rigged 3D Cats & Real 3D Physics** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 4 sculpted 29-bone rigged 3D coats (`Tabby`, `Calico`, `Tuxedo`, `British Blue`) with 14 smooth 30fps skeletal animations (`Idle`, `Walk`, `Run`, `Sit`, `Sleep`, `Eat`, `Drink`, `Play`, `Scratch`, `Stretch`, `Dig`, `Pee`, `Poop`, `Bury`), solid furniture collision avoidance, cat-to-cat separation, and 3D bouncing/rolling toy & treat physics.
- [ ] **1C. Animated Litter Box (Pee & Poop) + 39-Prop 3D Build Catalog** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 31 categorized 3D furniture items (`Cozy`, `Play`, `Care`, `Decor`) + `litter_pee_clump`, `litter_poop`, `treat_fish` & 5 3D wall-shelf mementos; Architect Top-Down 3D Build Mode with green/red collision indicator; live 3-phase `Dig → Pee/Poop → Bury` spawning scoopable 3D litter messes.
- [ ] **1D. Time-of-Day Atmosphere & Cozy Native SFX** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — Morning/Sunset/Night lighting with warm point-light glows on lanterns/kotatsu/hibachi + 12 bundled low-latency WAV SFX (including litter dig, scoop sparkle, and heartbeat) with mute toggle.

## Part 2 — Inside Your Cat (3D X-Ray Organs) & Calm Owner Guide
- [ ] **2A. Interactive 3D X-Ray "Inside My Cat" Organs Explorer (`Inside`)** *(Built & WebGL2 QA verified; awaiting iPhone sign-off)* — 360° rotatable sculpted 3D feline anatomy (`cat_anatomy.glb`) with translucent `BodyShell` opacity slider, live beating 3D Heart (synced to BPM), breathing 3D Lungs, scaling Stomach/Intestines/Bladder synced to real feeding & hydration, direct 3D raycast tap-to-inspect for all 9 organ systems, and illustrated 2D Atlas Plate toggle.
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
