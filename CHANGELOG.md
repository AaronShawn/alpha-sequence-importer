# Changelog

## 1.0.1 — 2026-12-28

Bug-fix release; full test suite 30/30 on Blender 4.5.13 LTS and 5.2.1 LTS.

- Fix plane anchor: `origin='BOTTOM'` / `'CENTER'` were swapped, so planes hovered half above/half below the 3D cursor instead of standing on it. Camera-facing / fit / billboard planes now use the center anchor.
- Fix "Only Camera Rays" material option: the Mix Shader inputs were reversed, making the plane invisible to the camera (`only_camera`).
- Fix "Always Face Camera" (billboard): `up_axis='UP_Y'` conflicted with `TRACK_NEGATIVE_Y`, so the Track To constraint never rotated; now uses `UP_Z` so the image stays upright while facing the camera.
- Fix "Start at Current Frame" for videos: `frame_offset` was moved negative, freezing video planes on frame 1; it is now recalculated so the current frame shows the video's first frame.
- Fix `camera_frame_size`: derive the frame aspect from the scene resolution instead of the 36×24 sensor guess (18% overshoot on 16:9 in Fit Camera mode).
- Fix MOV/MP4 sniffing on files whose first track is not video (e.g. `tmcd` timecode or audio): skip non-video tracks, read `stsd` width/height at the correct offset (40), and let the sniffer's fps/size win over ffprobe's `0/0` fallback.
- Fix GIF alpha detection being overwritten by ffprobe (`binary` alpha now preserved) and VP9 alpha being reported as "maybe" even when `tags.alpha_mode=1` confirms it.
- Fix `ffprobe path` preference never being read (`__package__` is `alpha_sequence_importer.ops`).
- Fix single-frame selection of a sequence importing a still instead of auto-expanding to the full sequence (README behaviour); add `expand_single` option.
- Fix ProRes 4444 with ffprobe present being labelled as generic `PRORES`.
- Fix `tests/assets_gen.py` on Blender 5.2 (`file_format='FFMPEG'` requires `media_type='VIDEO'` first).
- Build: `tools/build.py` now enforces matching versions between `bl_info` and `blender_manifest.toml`; add `tools/verify_dist.py` to check both zip layouts.
- CI: automated build workflow (GitHub Actions) validates the extension manifest with Blender 5.2.1, uploads both zips as artifacts on every push, and publishes a GitHub Release with both zips attached on `v*` tags.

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
