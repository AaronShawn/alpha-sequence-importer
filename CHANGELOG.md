# Changelog

## 1.0.0 — 2026-09-14

Initial release.

- One-click import of transparent PNG/TGA/TIFF/EXR/DPX/JP2/WebP image sequences as animated planes.
- One-click import of alpha videos: WebM (VP9/VP8), MOV (ProRes 4444 / QuickTime Animation / PNG), MKV, AVI and more.
- APNG support (first frame + guidance warning; Blender itself decodes only frame 1 of APNG).
- Automatic sequence detection: groups selected files or whole folders by name pattern, handles unpadded numbers, mixed padding, gaps (with warnings) and Chinese/Unicode paths.
- Frame-rate auto-detection chain: pure-Python container sniffing (MP4/MOV, MKV/WebM, GIF, APNG) → ffprobe (optional) → Blender MovieClip, with optional scene FPS sync.
- Alpha intelligence: per-codec/channel heuristics with actionable warnings for alpha-less codecs (H.264/H.265).
- Timeline integration: start frame, loop (cyclic), scene range sync (factory-range replacement / union expansion), offset formula compatible with the official Import Images as Plans.
- Three material presets (Unlit/Emission, Principled, Diffuse), alpha-mode auto (Straight/Premultiplied by format), linear colorspace for EXR/DPX, pixel-art interpolation.
- Placement: standing / floor / facing camera, fixed width or fit-to-camera, billboard (Track-To), auto-offset for multiple imports, dedicated collection.
- N-panel manager: select / move start frame / toggle loop / set scene range / fix-not-animating / remove.
- Optional: add videos to the VSE, protect data-blocks (fake user), relative paths.
- Bilingual UI (English / 简体中文), Blender 3.6–5.x compatible, single zip works as legacy add-on and as 4.2+ extension.
- 30 automated end-to-end tests (render-verified) passing on Blender 4.5.13 LTS and 5.2.1 LTS.

Field-tested Blender quirks handled (see docs/development.md): renaming SEQUENCE image data-blocks breaks frame lookup; `bpy.data.images.load(check_existing=True)` can break sequence playback; backslash paths + auto-refresh can break sequence re-scan on Windows; `image.update()` corrupts freshly-switched SEQUENCE sources; `image.size` is invalid after switching source to SEQUENCE.
