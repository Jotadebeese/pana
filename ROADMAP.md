# Pana — Build Roadmap & Sub-Stage Checklist

**App:** Pana (`com.jotadebeese.pana`) — Cozy native iOS & Android pet companion game + calm, zero-overwhelm pet owner guide (cats first, built to grow into all pets).
**Stack:** Flutter (Dart + Impeller Metal/Vulkan) in `mobile/` · Lean Go API (Part 4+) in `server/`. *(Root Next.js app is archived prototype/art reference only.)*

## Working Rule
Work on **one sub-stage at a time**. Do not mark a sub-stage `[x]` or start the next one until:
1. `flutter analyze` has **0 issues** and `flutter test` passes.
2. Visual QA / screenshots pass with zero clutter or layout overflow.
3. Juan tests the native build on his **iPhone 13 Pro** (`git pull && cd mobile && flutter run --release`) and signs off.

**Current Active Sub-Stage:** `1A — Full-Bleed Layout & Visual Breathing Room`

---

## Foundation
- [x] **0. Native Flutter Foundation & iPhone Pipeline** — Flutter 3.50.3 scaffold (`mobile/`), renamed to **Pana** (`com.jotadebeese.pana`), 57 16-bit WebP sprites bundled, initial GPU living room + perspective floor + rolling toy physics verified natively on iPhone 13 Pro.

## Part 1 — Home Screen, World & Game Feel
- [ ] **1A. Full-Bleed Layout & Visual Breathing Room** — Remove home-screen clutter (~18 pills/duplicate buttons). Full-bleed living room (~75–80% of screen), minimal floating HUD, crisp typography hierarchy (pixel display font for headers/badges only; clean readable font everywhere else).
- [ ] **1B. Tactile Interactions & Haptics** — Rub/stroke finger directly on pet to pet (building purr haptics → slow-blink + hearts), pour/drop food & treats directly onto bowl/tatami, flick toys with momentum, polished Decorate Mode drag/snap feel.
- [ ] **1C. Living Atmosphere & Idle Life** — Local time-of-day lighting (morning → midday → sunset → lantern night, plus manual override), richer pet micro-animations (ear twitches, tail swishes, kneading, stretching, rubbing furniture), and earned mementos physically displayed on the room's wooden wall shelf.
- [ ] **1D. Cozy Sound Design** — Low-latency native SFX (soft purr while petting, chirps/meows, wooden taps, kibble/water sounds, chimes) + optional room ambience with 1-tap mute toggle.

## Part 2 — Know Your Cat (Useful, Zero Overwhelm)
- [ ] **2A. Visual Body Language Decoder (`Decode`)** — Tap illustrated Tail / Ears / Eyes / Posture cues → instant 1-line meaning + *"what to do right now"*.
- [ ] **2B. Calm Health Check & Feline Grimace Scale (`Checkup`)** — 2-tap calm symptom check + illustrated Feline Grimace Scale face matcher → Green / Watch / Vet Now guidance + 1-tap ER sheet.
- [ ] **2C. Safe/Toxic Instant Lookup & Smart Bowls (`Care`)** — 1-second food/plant safety search (`SAFE` / `CAUTION` / `TOXIC`) + daily wet/dry food & water targets from age & weight.
- [ ] **2D. Daily Micro-Tip in the Room** — Optional 1-a-day thought bubble from your cat teaching one memorable behavior/care insight naturally inside the world.

## Part 3 — Game Depth & Progression
- [ ] **3A. Playable 120fps Mini-Game (*Taiyaki Catch*)** — Juicy 45s native arcade mini-game with combos, toxic-lily dodges, haptics, SFX, high scores, and Fish Coin rewards.
- [ ] **3B. Richer Furniture & Multi-Pet Life** — Distinct pet animations per furniture piece + multi-pet social moments (grooming, sharing sunbeams, playful chase).
- [ ] **3C. Gentle Daily Rhythm & Collectibles** — Non-guilt daily care rhythm, Bond milestones unlocking physical shelf mementos, personality quirks, and room themes.

## Part 4 — Custom Pet & Room Studio (`Go` Backend + AI)
- [ ] **4A. Lean Go API (`server/`)** — Go HTTP service (`net/http` / `chi`) wrapping Gemini Nano Banana 2.1 with validation, rate limiting, and transparent 2×2 sprite-sheet slicing.
- [ ] **4B. Photo → Animated Multi-Frame Pixel Pet** — Upload/shoot a real pet photo → true 4-frame animated pixel sprite (`sit`, `walk1`, `walk2`, `sleep`) saved locally as binary files (`path_provider`).
- [ ] **4C. Custom AI Room & Multi-Species Foundation** — Upload room photo → clean empty-floor 16-bit room with walkable floor bounds; clean species model so Pana expands beyond cats cleanly.

## Part 5 — Production Polish & Release
- [ ] **5A. Brand Icon, Splash Screen & Native Polish** — Custom 16-bit Pana app icon, seamless launch screen, edge-case device polish.
- [ ] **5B. 120fps Profiling & TestFlight** — Impeller frame-time audit on iPhone 13 Pro, offline soak test, and TestFlight release.
