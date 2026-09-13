# Development notes | 开发笔记

## Architecture | 架构

```
alpha_sequence_importer/
├── __init__.py          # bl_info + registration (legacy add-on + 4.2+ extension)
├── core/
│   ├── consts.py        # format tables: extensions, alpha expectations, codec maps
│   ├── utils.py         # version guards (3.6–5.x): blend API, frame range, colorspace…
│   ├── seqscan.py       # sequence detection / grouping / gap & padding validation
│   ├── fpsprobe.py      # video intelligence: container sniffing → ffprobe → MovieClip
│   ├── material.py      # node material builder (Unlit / Principled / Diffuse)
│   ├── plane.py         # bmesh plane + orientations + camera fit + billboard
│   └── importer.py      # orchestration: entries → image + material + plane + timeline
├── ops/
│   ├── import_op.py     # main operator (file browser multi-select / folder scan)
│   └── manage.py        # N-panel management operators
├── ui/                  # N-panel + menu entries
├── prefs.py             # add-on preferences (ffprobe path, 中文 UI toggle)
└── translations.py      # zh_HANS translations
```

## Core recipe | 核心配方 (verified against 4.5.13 & 5.2.1)

```python
img = bpy.data.images.load(first_frame_path, check_existing=False)
size = tuple(img.size)          # MUST read before switching source (invalid after!)
img.source = 'SEQUENCE'
tex = nodes.new('ShaderNodeTexImage'); tex.image = img
iu  = tex.image_user            # the node's ImageUser drives playback
iu.frame_start = start_frame
iu.frame_offset = first_number - start_frame   # file-NUMBER mapping (not list index)
iu.frame_duration = count
iu.use_auto_refresh = True      # required for viewport playback
iu.use_cyclic = loop
```

`frame_offset` maps **file numbers**, not list positions: timeline frame *t* shows the file numbered *t + offset* (missing numbers render the media-placeholder checker — the add-on warns about gaps).

## Field guide: Blender quirks found while building this | 踩坑实录

Each of these was reproduced in isolation on Blender 4.5.13 LTS and 5.2.1 LTS (Windows):

1. **Renaming a SEQUENCE image data-block permanently breaks frame lookup** — renders show the media-placeholder checker even after `reload()`. The add-on therefore never renames sequence images.
2. **`bpy.data.images.load(path, check_existing=True)`** can leave sequence images unable to load frames (placeholder) — the add-on reuses data-blocks by normalized absolute path instead and always loads with `check_existing=False`.
3. **Backslash file paths + `use_auto_refresh`** can break the sequence directory re-scan on Windows — paths are normalized to forward slashes.
4. **`image.update()` on a freshly-switched SEQUENCE source** raises "no image data" and corrupts the source — never call it.
5. **`image.size` / `image.depth` are invalid after switching to `SEQUENCE`** — always read them before the switch; for already-sequence data-blocks, probe via a temporary `FILE`-source load.
6. **Headless render + `use_auto_refresh` can race the render** (async reload) showing placeholders on first frames — auto refresh stays on for viewport playback; the test suite disables it around render assertions.
7. **API drift**: `material.blend_method` → `surface_render_method` (4.2, both kept), `shadow_method` removed (4.2), `Image.use_alpha` removed, `render.frame_start` moved to `scene.frame_start` (4.5), `render.ffmpeg_format` → `render.ffmpeg.format` (4.5), VSE `sequences` → `strips` (5.x), EEVEE engine id `BLENDER_EEVEE` → `BLENDER_EEVEE_NEXT` (4.2). All guarded centrally in `core/utils.py` / at call sites.

## Video intelligence | 视频探测

`core/fpsprobe.py` tries, in order:
1. **Pure-Python container sniffing** — MP4/MOV (`moov→trak→mdia→mdhd/stts/stsz/stsd`: timescale, tick sum, sample count, codec fourcc, dimensions), MKV/WebM (EBML: `TimecodeScale`, `Duration`, `DefaultDuration`, `PixelWidth/Height`, `CodecID`), GIF (GCE delays), APNG (`acTL`/`fcTL`). No dependencies, works offline.
2. **ffprobe** (PATH or preference) — precise `avg_frame_rate`, `pix_fmt` alpha keywords; VP9/VP8/AV1 are left to the container sniff because their alpha travels in WebM `BlockAdditional`, invisible in `pix_fmt`.
3. **Blender `MovieClip`** — authoritative frame count/size when Blender can decode.

Alpha verdicts: `yes` / `no` / `maybe` / `binary` per codec (`CODEC_ALPHA` map: ProRes 4444 `ap4h/ap4x`, QTRLE, PNG-in-MOV → yes; AVC/HEVC/MPEG → no; VP9 → maybe) with actionable warnings.

## Tests | 测试

`tests/run_tests.py` — 30 cases, executed headless; mapping/alpha tests are **render-verified** (32px Cycles renders, pixel-sampled):

- registration, sequence config, frame-offset mapping (rendered), cyclic wrap (rendered), unpadded numbers (rendered), gap warnings, EXR colorspace/alpha
- videos: QTRLE (rendered alpha), H.264 no-alpha warning, ProRes 4444, WebM VP9 opaque, VP9 alpha (rendered), ProRes4444 alpha (rendered), QTRLE-ffmpeg (rendered), APNG
- folder scan, multi-import offset, Unicode paths, duplicate-import reuse, management operators, material presets, camera fit (numeric), billboard, only-camera rays, fake-user, VSE strip, container-sniffing unit tests (hand-crafted GIF/MKV + real MP4/APNG), FPS math, scene-range semantics, 240-frame performance

Assets are generated deterministically (`tests/assets_gen.py` via Blender render, `tests/ffmpeg_gen.py` via FFmpeg; the suite degrades gracefully when optional assets are absent).
