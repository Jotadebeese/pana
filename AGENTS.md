# Pana Agent Instructions

- **Roadmap & Active Sub-Stage:** Read `ROADMAP.md` first. Work strictly on the current active sub-stage; never mark a sub-stage `[x]` or advance until Juan tests natively on iPhone and signs off.
- **Active Codebase:** Production mobile app lives in `mobile/` (Flutter 3.50+, `package:material_ui/material_ui.dart`, MVVM + Repository). Backend (Part 4+) goes in `server/` (Go). Root Next.js app is archived reference only.
- **Verify Mobile (mandatory before push):**
  ```bash
  cd mobile && flutter analyze && flutter test
  ```
- **iOS Native Run (macOS):**
  ```bash
  cd mobile && flutter pub get && flutter run --release
  ```
- **Product Bar:** Calm, uncluttered, zero-overwhelm UX for pet owners + tactile 60/120fps native game feel.
