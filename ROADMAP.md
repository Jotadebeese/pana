# Pana — Build Roadmap & Sub-Stage Checklist

**App:** Pana (`com.jotadebeese.pana`) — Cozy native iOS & Android multi-room pet house game + calm, zero-overwhelm pet owner guide (cats first, built to grow into all pets).
**Stack:** Flutter (Dart + Impeller Metal/Vulkan) in `mobile/` · Lean Go API (Part 4+) in `server/`. *(Root Next.js app is archived prototype/art reference only.)*

## Working Rule
Work in focused, verified sub-stages. Before marking any sub-stage `[x]`:
1. `flutter analyze` has **0 issues** and `flutter test` passes.
2. Visual QA screenshots at `390×844` pass with zero clutter, clipping, or floating artifacts.
3. Juan tests the native build on his **iPhone 13 Pro** (`git pull && cd mobile && flutter run --release`) and signs off.

**Current Active Sprint:** `Parts 1A–1D + 2A–2D + 3A (Multi-Room House, Huge Decor Catalog, Tactile Living World, Cozy Audio, Illustrated Cat Guide & Taiyaki Catch Mini-Game)`

---

## Foundation
- [x] **0. Native Flutter Foundation & iPhone Pipeline** — Flutter 3.50.3 scaffold (`mobile/`), renamed to **Pana** (`com.jotadebeese.pana`), verified natively on iPhone 13 Pro.

## Part 1 — Multi-Room House, Best-in-Market Art & Game Feel
- [ ] **1A. Full-Bleed Multi-Room House & Calm HUD** — Expandable 2-story Japanese cat house (6 unlockable rooms with per-room saved layouts & House Blueprint map), tall full-bleed 9:16 museum-grade 16-bit rooms, minimal floating HUD, crisp typography (`Silkscreen` headers/badges + `Nunito` UI).
- [ ] **1B. Huge Inventory, Decorate Mode & Tactile Interactions** — 28+ categorized furniture/decor items (`Cozy`, `Play`, `Care`, `Decor`), rub-to-pet directly on pets (building purr haptics → slow-blink + hearts), drop/pour treats & food, flick rolling toys, polished drag/snap Decorate Mode.
- [ ] **1C. Living Atmosphere, Time-of-Day & Shelf Mementos** — Automatic local time-of-day lighting (morning → afternoon → sunset → lantern night + manual preview), richer idle pet life, multi-room roaming, and physical pixel-art mementos displayed on the room's wooden shelf.
- [ ] **1D. Cozy Native Sound Design** — Bundled low-latency cozy SFX (purr, chirps, wooden UI taps, kibble crunch, water bloop, coin chime) with 1-tap mute toggle.

## Part 2 — Know Your Cat (Illustrated, Zero Overwhelm)
- [ ] **2A. Visual Body Language Decoder (`Decode`)** — Bespoke 16-bit illustrated Tail / Ears / Eyes / Posture cards → instant 1-line meaning + *"what to do right now"*.
- [ ] **2B. Calm Health Check & Feline Grimace Scale (`Checkup`)** — 2-tap calm symptom check + illustrated 3-level Feline Grimace Scale face matcher → Green / Watch / Vet Now guidance + 1-tap ER red-flag card.
- [ ] **2C. Safe/Toxic Instant Lookup & Smart Bowls (`Care`)** — 60+ vetted foods/plants/items instant search (`SAFE` / `CAUTION` / `TOXIC`) + tailored daily wet/dry food & water targets from age & weight.
- [ ] **2D. Daily Micro-Tip in the Room** — Gentle optional daily thought bubble from your pet sharing a memorable care insight naturally inside the world.

## Part 3 — Game Depth & Progression
- [ ] **3A. Playable 120fps Mini-Game (*Taiyaki Catch*)** — Juicy 45s native GPU arcade game with combos, toxic-lily dodges, haptics, SFX, high scores, and Fish Coin rewards to fund house expansion & furniture.
- [ ] **3B. Richer Furniture Interactions & Multi-Pet Life** — Distinct pet animations per item + multi-pet social moments across rooms.
- [ ] **3C. Gentle Daily Rhythm & Collectibles** — Non-guilt daily care loop, Bond milestones unlocking physical shelf mementos, personality quirks, and room expansions.

## Part 4 — Custom Pet & Room Studio (`Go` Backend + AI)
- [ ] **4A. Lean Go API (`server/`)** — Go HTTP service (`net/http` / `chi`) wrapping Gemini Nano Banana 2.1 with validation, rate limiting, and transparent 2×2 sprite-sheet slicing.
- [ ] **4B. Photo → Animated Multi-Frame Pixel Pet** — Upload/shoot a real pet photo → true 4-frame animated pixel sprite (`sit`, `walk1`, `walk2`, `sleep`) saved locally as binary files (`path_provider`).
- [ ] **4C. Custom AI Room & Multi-Species Foundation** — Upload room photo → clean empty-floor 16-bit room with walkable floor bounds; clean species model so Pana expands beyond cats cleanly.

## Part 5 — Production Polish & Release
- [ ] **5A. Brand Icon, Splash Screen & Native Polish** — Custom 16-bit Pana app icon, seamless launch screen, edge-case device polish.
- [ ] **5B. 120fps Profiling & TestFlight** — Impeller frame-time audit on iPhone 13 Pro, offline soak test, and TestFlight release.
