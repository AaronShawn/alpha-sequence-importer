"""生成测试资产(在 Blender 中运行, 建议 4.5+):

blender -b --factory-startup --python tests/assets_gen.py -- --out tests/assets

生成:
- png 序列 A(首帧编号 0100) / B(非补位) / C(缺帧) / 大序列(240帧, 按需)
- EXR 序列
- 中文路径序列
- Blender 渲染视频: QTRLE(RGBA) / ProRes4444 / H.264 / WebM-VP9
"""

import argparse
import os
import sys
import tempfile

import bpy

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def make_png(path, w, h, rgba):
    im = bpy.data.images.new("gen", w, h, alpha=True)
    im.pixels = list(rgba) * (w * h)
    im.filepath_raw = path
    im.file_format = 'PNG'
    im.save()
    bpy.data.images.remove(im)


def make_exr(path, w, h, rgba):
    im = bpy.data.images.new("gen", w, h, alpha=True, float_buffer=True)
    im.pixels = list(rgba) * (w * h)
    im.filepath_raw = path
    im.file_format = 'OPEN_EXR'
    im.save()
    bpy.data.images.remove(im)


def gen_seq(dirname, pattern, count, first_num, ext='PNG', w=16, h=16):
    d = os.path.join(OUT, dirname)
    os.makedirs(d, exist_ok=True)
    paths = []
    for i in range(count):
        p = os.path.join(d, pattern % (first_num + i))
        col = (i / max(1, count - 1), 0.0, 0.0, 0.75)
        if ext == 'OPEN_EXR':
            make_exr(p, w, h, col)
        else:
            make_png(p, w, h, col)
        paths.append(p)
    return d, paths


def setup_render_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 4
    sc.cycles.use_denoising = False
    sc.render.resolution_x = 32
    sc.render.resolution_y = 32
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.fps = 24
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 2.0
    cam = bpy.data.objects.new("cam", cam_data)
    cam.location = (0, 0, 3)
    sc.collection.objects.link(cam)
    sc.camera = cam
    # 左半平面, 颜色随帧变化
    me = bpy.data.meshes.new("p")
    me.from_pydata([(-1, -1, 0), (0, -1, 0), (0, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.new("p", me)
    sc.collection.objects.link(ob)
    mat = bpy.data.materials.new("m")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(em.outputs["Emission"], o.inputs["Surface"])
    ob.data.materials.append(mat)
    sc.frame_start = 1
    sc.frame_end = 12
    for f in range(1, 13):
        em.inputs["Color"].default_value = (f / 12, 0, 0.5, 1)
        em.inputs["Color"].keyframe_insert("default_value", frame=f)
    return sc


def render_video(sc, filepath, fmt, codec, extra=None, rgba=True):
    # Blender 5.2+: image_settings.media_type 需先切到 VIDEO, 否则 file_format 枚举里没有 FFMPEG
    if hasattr(sc.render.image_settings, "media_type"):
        sc.render.image_settings.media_type = 'VIDEO'
    sc.render.image_settings.file_format = 'FFMPEG'
    # 4.5+: render.ffmpeg(F FmpegSettings).format/codec; <=4.4: render.ffmpeg_format
    if hasattr(sc.render, "ffmpeg") and hasattr(sc.render.ffmpeg, "format"):
        sc.render.ffmpeg.format = fmt
        sc.render.ffmpeg.codec = codec
        if extra:
            extra(sc.render.ffmpeg)
    else:
        sc.render.ffmpeg_format = fmt
        sc.render.ffmpeg_codec = codec
        if extra:
            extra(sc.render)
    sc.render.image_settings.color_mode = 'RGBA' if rgba else 'RGB'
    sc.render.filepath = filepath
    bpy.ops.render.render(animation=True)
    print("ASSET:", filepath, os.path.getsize(filepath))


def main():
    global OUT
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args(argv)
    OUT = args.out
    os.makedirs(OUT, exist_ok=True)

    gen_seq("seqA", "ani_%04d.png", 8, 100)            # 首帧编号 100
    gen_seq("seqB", "pad_%d.png", 12, 1)               # 非补位
    # 缺帧序列: 0001-0004, 0006-0008
    d = os.path.join(OUT, "seqC")
    os.makedirs(d, exist_ok=True)
    for i in [1, 2, 3, 4, 6, 7, 8]:
        make_png(os.path.join(d, "gap_%04d.png" % i), 16, 16, (i / 8.0, 0, 0, 0.75))

    gen_seq("seqExr", "ex_%04d.exr", 6, 1, ext='OPEN_EXR')

    # 中文路径
    d = os.path.join(OUT, "序列测试")
    os.makedirs(d, exist_ok=True)
    for i in range(1, 6):
        make_png(os.path.join(d, "中文_%04d.png" % i), 16, 16, (i / 5.0, 0.2, 0, 0.75))

    # 大序列 240 帧
    gen_seq("seqBig", "big_%04d.png", 240, 1, w=4, h=4)

    # 视频资产
    sc = setup_render_scene()
    render_video(sc, os.path.join(OUT, "qtrle_alpha.mov"), 'QUICKTIME', 'QTRLE')
    render_video(sc, os.path.join(OUT, "prores4444.mov"), 'QUICKTIME', 'PRORES',
                 extra=lambda r: setattr(r, "ffmpeg_prores_profile", '4444'))
    render_video(sc, os.path.join(OUT, "h264.mp4"), 'MPEG4', 'H264', rgba=False)
    render_video(sc, os.path.join(OUT, "vp9_opaque.webm"), 'WEBM', 'WEBM', rgba=False)

    print("ASSETS DONE:", OUT)


if __name__ == "__main__":
    main()
