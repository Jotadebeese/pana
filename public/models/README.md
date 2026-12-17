# Cat model

Put an artist-made cat here as `cat.glb` (glTF binary). The "Outside" view loads it automatically and falls back to the built-in cat when the file is missing.

- Nose should face +X. If it doesn't, change `rotationY` in `src/lib/feline3d/externalCatModel.ts`.
- If the file has an idle animation, it plays automatically.
- Keep it under ~10 MB (Draco/Meshopt compression or 2K textures).
- Credit the author in the app if the license is CC BY.
