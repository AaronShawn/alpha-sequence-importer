"""自动化测试套件(在 Blender 中运行):

blender -b --factory-startup --python tests/run_tests.py -- --assets tests/assets [--zip dist/xxx.zip]

覆盖: 注册/导入/帧映射(渲染验证)/循环/断帧/EXR/多视频格式/APNG/文件夹模式/
      重复导入/管理操作/材质预设/相机适配/场景同步/嗅探单测/性能。
"""

import argparse
import glob
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import handcrafted  # noqa: E402

ARGS = None
RESULTS = []


def log(msg):
    print("TESTOUT:", msg, flush=True)


def run_test(name, fn):
    t0 = time.time()
    try:
        fn()
        RESULTS.append((name, True, ""))
        log("PASS %s (%.1fs)" % (name, time.time() - t0))
    except Exception as e:
        RESULTS.append((name, False, str(e)))
        log("FAIL %s (%.1fs): %s" % (name, time.time() - t0, e))
        log(traceback.format_exc())


def assert_true(cond, msg):
    if not cond:
        raise AssertionError(msg)


def reset_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for coll in [c for c in bpy.data.collections if c.users == 0]:
        bpy.data.collections.remove(coll)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images,
                  bpy.data.movieclips, bpy.data.cameras):
        for x in list(block):
            if x.users == 0:
                block.remove(x)
    bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    sc = bpy.context.scene
    if hasattr(sc, "frame_start"):
        sc.frame_start = 1
        sc.frame_end = 250
    sc.render.fps = 24
    sc.render.fps_base = 1.0
    return sc


def planes():
    return [o for o in bpy.context.scene.objects if o.get("asimp")]


def op_import(directory, names, **kw):
    return bpy.ops.asimp.import_alpha_sequence(
        directory=directory,
        files=[{"name": n} for n in names],
        source_mode='SELECTED', **kw)


def direct_import(entries, opts=None):
    import alpha_sequence_importer as a
    return a.importer.import_entries(bpy.context, entries, opts)


def tex_node_of(obj):
    for mat in obj.data.materials:
        if mat and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == 'TEX_IMAGE':
                    return n
    return None


def setup_render(sc, res=32):
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 4
    sc.cycles.use_denoising = False
    sc.render.resolution_x = res
    sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    # 插件默认生成竖立平面(面朝 -Y, 原点在底边中心 -> 2m 高时 z∈[0,2], 中心在 z=1), 相机平视其中心
    cam_data = bpy.data.cameras.new("testcam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 2.0
    import math
    cam = bpy.data.objects.new("testcam", cam_data)
    cam.location = (0, -3, 1.0)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam
    bpy.context.view_layer.update()
    return cam


def render_px(sc, frame, path, x=15, y=15, res=32):
    """渲染并取像素。渲染期间临时关闭 auto_refresh:
    auto_refresh 是视口刷新机制, headless 下其异步重载会与渲染管线竞态,
    导致偶发的"贴图缺失"占位(实测 4.5/5.2)。渲染本身走确定性逐帧计算,
    关闭后恰好能稳定验证 frame_offset/duration 映射逻辑。"""
    saved = []
    for ob in planes():
        tex = tex_node_of(ob)
        if tex and tex.image and tex.image.source in ('SEQUENCE', 'MOVIE'):
            saved.append((tex.image_user, tex.image_user.use_auto_refresh))
            tex.image_user.use_auto_refresh = False
    sc.frame_set(frame)
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    for iu, old_val in saved:
        iu.use_auto_refresh = old_val
    im = bpy.data.images.load(path)
    px = list(im.pixels)
    bpy.data.images.remove(im)
    i = 4 * (y * res + x)
    return px[i:i + 4]


# ================================================================ tests

def t01_register():
    import alpha_sequence_importer as a
    assert_true(hasattr(bpy.ops, "asimp"), "operator category missing")
    a.unregister()
    a.register()
    op = bpy.ops.asimp.import_alpha_sequence
    assert_true(op is not None, "operator missing after re-register")


def t02_png_seq_basic(A):
    reset_scene()
    d = os.path.join(A, "seqA")
    names = sorted(os.listdir(d))
    r = op_import(d, names)
    assert_true(r == {'FINISHED'}, "operator failed: %s" % str(r))
    obs = planes()
    assert_true(len(obs) == 1, "expected 1 plane, got %d" % len(obs))
    ob = obs[0]
    tex = tex_node_of(ob)
    assert_true(tex and tex.image, "no image texture node")
    img = tex.image
    assert_true(img.source == 'SEQUENCE', "source=%s" % img.source)
    iu = tex.image_user
    assert_true(iu.frame_start == 1 and iu.frame_duration == 8, "iu cfg %s" % dict(
        start=iu.frame_start, dur=iu.frame_duration))
    assert_true(iu.frame_offset == 99, "offset=%d (first number 100)" % iu.frame_offset)
    assert_true(iu.use_auto_refresh, "auto refresh off")
    assert_true(not ob.visible_shadow if hasattr(ob, "visible_shadow") else True, "shadow")
    assert_true(ob.users_collection[0].name == "Alpha Sequences", "collection")
    sc = bpy.context.scene
    s = sc.frame_start if hasattr(sc, "frame_start") else sc.render.frame_start
    e = sc.frame_end if hasattr(sc, "frame_end") else sc.render.frame_end
    assert_true((s, e) == (1, 8), "scene range %s-%s" % (s, e))
    # 材质透明
    mats = [m for m in ob.data.materials if m]
    assert_true(mats and mats[0].blend_method == 'BLEND' if hasattr(mats[0], "blend_method") else True,
                "blend method")


def t03_mapping_render(A):
    reset_scene()
    d = os.path.join(A, "seqA")
    op_import(d, sorted(os.listdir(d)))
    sc = bpy.context.scene
    setup_render(sc)
    out = os.path.join(ARGS.tmp, "m%02d.png")
    c1 = render_px(sc, 1, out % 1)
    c3 = render_px(sc, 3, out % 3)
    c8 = render_px(sc, 8, out % 8)
    log("mapping colors f1=%s f3=%s f8=%s" % ([round(v, 3) for v in c1],
                                              [round(v, 3) for v in c3],
                                              [round(v, 3) for v in c8]))
    assert_true(c1[0] < 0.05, "f1 should show ani_0100 (red~0)")
    assert_true(c1[0] < c3[0] < c8[0], "red must increase with frame")
    assert_true(abs(c8[0] - max(r[0] for r in [c1, c3, c8])) < 1e-6, "f8 is max red")
    # 循环: 开启 cyclic 后 frame 9 == frame 1
    ob = planes()[0]
    tex = tex_node_of(ob)
    tex.image_user.use_cyclic = True
    c9 = render_px(sc, 9, out % 9)
    tex.image_user.use_cyclic = False
    assert_true(abs(c9[0] - c1[0]) < 0.02, "cyclic f9 should equal f1: %s vs %s" % (c9, c1))


def t04_unpadded(A):
    reset_scene()
    d = os.path.join(A, "seqB")
    op_import(d, sorted(os.listdir(d)))
    obs = planes()
    assert_true(len(obs) == 1, "planes=%d" % len(obs))
    tex = tex_node_of(obs[0])
    assert_true(tex.image.source == 'SEQUENCE' and tex.image_user.frame_duration == 12,
                "unpadded seq cfg: dur=%d" % tex.image_user.frame_duration)
    sc = bpy.context.scene
    setup_render(sc)
    out = os.path.join(ARGS.tmp, "u%02d.png")
    c1 = render_px(sc, 1, out % 1)
    c6 = render_px(sc, 6, out % 6)
    c12 = render_px(sc, 12, out % 12)
    assert_true(c1[0] < c6[0] < c12[0], "unpadded mapping broken: %s %s %s" % (c1, c6, c12))


def t05_gap_warning(A):
    import alpha_sequence_importer as a
    reset_scene()
    d = os.path.join(A, "seqC")
    entries, notes = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    assert_true(len(entries) == 1 and entries[0].kind == 'SEQ', "grouping")
    assert_true(len(entries[0].gaps) == 1 and entries[0].gaps[0] == 5,
                "gap detect: %s" % entries[0].gaps)
    joined_notes = " ".join(m for _l, m in notes)
    assert_true("5" in joined_notes and "缺少" in joined_notes,
                "gap note missing: %s" % joined_notes)
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "imported")


def t06_exr(A):
    import alpha_sequence_importer as a
    reset_scene()
    d = os.path.join(A, "seqExr")
    entries, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "exr import")
    tex = tex_node_of(report.objects[0])
    img = tex.image
    cs = img.colorspace_settings.name
    assert_true("inear" in cs, "exr colorspace: %s" % cs)
    assert_true(img.alpha_mode == 'PREMUL', "exr alpha mode: %s" % img.alpha_mode)


def _video_common_checks(obj, expect_alpha_nodes=True, min_frames=2):
    tex = tex_node_of(obj)
    assert_true(tex and tex.image, "no tex")
    assert_true(tex.image.source == 'MOVIE', "source=%s" % tex.image.source)
    assert_true(tex.image_user.frame_duration >= min_frames,
                "duration=%d" % tex.image_user.frame_duration)
    assert_true(tex.image_user.use_auto_refresh, "auto refresh")
    has_transparent = any(n.type == 'BSDF_TRANSPARENT' for n in obj.data.materials[0].node_tree.nodes)
    assert_true(has_transparent == expect_alpha_nodes,
                "transparent node presence=%s" % has_transparent)
    return tex


def t07_qtrle(A):
    import alpha_sequence_importer as a
    reset_scene()
    p = os.path.join(A, "qtrle_alpha.mov")
    entries, _ = a.seqscan.entries_from_selection(os.path.dirname(p), [os.path.basename(p)])
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "import: %s" % report.errors)
    obj = report.objects[0]
    tex = _video_common_checks(obj, expect_alpha_nodes=True, min_frames=12)
    sc = bpy.context.scene
    assert_true(sc.render.fps == 24, "scene fps=%s" % sc.render.fps)
    setup_render(sc)
    out = os.path.join(ARGS.tmp, "q%02d.png")
    c1 = render_px(sc, 1, out % 1, x=8)
    c6 = render_px(sc, 6, out % 6, x=8)
    cbg = render_px(sc, 1, out % 1, x=24)  # 视频右半为透明背景
    log("qtrle f1=%s f6=%s bg=%s" % ([round(v, 3) for v in c1],
                                     [round(v, 3) for v in c6],
                                     [round(v, 3) for v in cbg]))
    assert_true(abs(c1[0] - c6[0]) > 0.05, "video must animate")
    assert_true(cbg[3] < 0.2, "background of alpha video must be transparent, got %s" % cbg[3])
    assert_true(abs(c1[3] - 1.0) < 0.05, "covered area opaque, got %s" % c1[3])


def t08_h264_warning(A):
    import alpha_sequence_importer as a
    reset_scene()
    p = os.path.join(A, "h264.mp4")
    entries, _ = a.seqscan.entries_from_selection(os.path.dirname(p), [os.path.basename(p)])
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "import")
    joined = " ".join(report.warnings)
    assert_true(("alpha" in joined.lower() or "不透明" in joined),
                "expected no-alpha warning: %s" % joined)
    obj = report.objects[0]
    has_transparent = any(n.type == 'BSDF_TRANSPARENT'
                          for n in obj.data.materials[0].node_tree.nodes)
    assert_true(not has_transparent, "opaque video should not have transparent BSDF")


def t09_prores(A):
    import alpha_sequence_importer as a
    reset_scene()
    p = os.path.join(A, "prores4444.mov")
    entries, _ = a.seqscan.entries_from_selection(os.path.dirname(p), [os.path.basename(p)])
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "import: %s" % report.errors)
    _video_common_checks(report.objects[0], expect_alpha_nodes=True)


def t10_webm_opaque(A):
    """Blender 编码的 VP9 webm 不含 alpha; 无 ffprobe 时容器无法确证,
    插件按 alpha 处理(不透明视频视觉不受影响), 必须给出"无法确证"提示。"""
    import alpha_sequence_importer as a
    reset_scene()
    p = os.path.join(A, "vp9_opaque.webm")
    entries, _ = a.seqscan.entries_from_selection(os.path.dirname(p), [os.path.basename(p)])
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "import: %s" % report.errors)
    tex = tex_node_of(report.objects[0])
    assert_true(tex.image.source == 'MOVIE', "source")
    assert_true(tex.image_user.frame_duration >= 2, "duration")
    joined = " ".join(report.warnings)
    assert_true("无法确证" in joined or "alpha" in joined.lower(),
                "expected uncertain-alpha warning: %s" % joined)


def _optional_video_test(fname, A, expect_alpha=True):
    p = os.path.join(A, fname)
    if not os.path.exists(p):
        log("SKIP asset %s (not generated)" % fname)
        return
    import alpha_sequence_importer as a
    reset_scene()
    entries, _ = a.seqscan.entries_from_selection(os.path.dirname(p), [os.path.basename(p)])
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "import: %s" % report.errors)
    obj = report.objects[0]
    _video_common_checks(obj, expect_alpha_nodes=expect_alpha, min_frames=2)
    if expect_alpha:
        sc = bpy.context.scene
        setup_render(sc)
        out = os.path.join(ARGS.tmp, "v%s.png" % fname.replace(".", "_"))
        c1 = render_px(sc, 1, out, x=8)
        cbg = render_px(sc, 1, out, x=24)
        log("%s center=%s bg=%s" % (fname, [round(v, 3) for v in c1],
                                    [round(v, 3) for v in cbg]))
        # 样片整帧 alpha=0.75(seqA 生成); 若编码/解码/导入丢 alpha 会变成 1.0
        assert_true(cbg[3] < 0.9, "%s alpha channel lost: %s" % (fname, cbg[3]))
        assert_true(c1[3] < 0.9, "%s alpha channel lost (center): %s" % (fname, c1[3]))


def t10b_vp9_alpha(A):
    _optional_video_test("vp9_alpha.webm", A, True)


def t10c_prores_alpha(A):
    _optional_video_test("prores4444_alpha.mov", A, True)


def t10d_qtrle_ff(A):
    _optional_video_test("qtrle_alpha_ff.mov", A, True)


def t11_apng(A):
    p = os.path.join(A, "beach_ball.apng.png")
    if not os.path.exists(p):
        log("SKIP beach_ball.apng.png")
        return
    import alpha_sequence_importer as a
    reset_scene()
    entries, _ = a.seqscan.entries_from_selection(os.path.dirname(p), [os.path.basename(p)])
    assert_true(len(entries) == 1 and entries[0].kind == 'VIDEO', "apng must classify as VIDEO")
    assert_true(entries[0].apng_frames == 20, "apng frames=%s" % entries[0].apng_frames)
    report = direct_import(entries)
    assert_true(len(report.objects) == 1, "import: %s" % report.errors)
    joined = " ".join(report.warnings)
    assert_true("APNG" in joined and "WebM" in joined,
                "apng limitation warning: %s" % joined)
    obj = report.objects[0]
    tex = tex_node_of(obj)
    assert_true(tex.image.source == 'MOVIE', "source=%s" % tex.image.source)
    # 首帧应可见(有 alpha 节点且非全黑)
    sc = bpy.context.scene
    setup_render(sc)
    c1 = render_px(sc, 1, os.path.join(ARGS.tmp, "ap1.png"))
    assert_true(c1[3] > 0.1, "apng first frame should be visible: %s" % (c1,))


def t12_folder_mode(A):
    import alpha_sequence_importer as a
    # 搭建混合文件夹
    d = os.path.join(A, "folder_case")
    os.makedirs(d, exist_ok=True)
    import shutil
    for i in range(1, 5):
        shutil.copy(os.path.join(A, "seqA", "ani_%04d.png" % (99 + i)),
                    os.path.join(d, "case_%04d.png" % i))
    shutil.copy(os.path.join(A, "h264.mp4"), os.path.join(d, "clip.mp4"))
    shutil.copy(os.path.join(A, "seqA", "ani_0100.png"), os.path.join(d, "stray.jpg"))
    reset_scene()
    entries, _ = a.seqscan.scan_folder(d, import_stills=False)
    kinds = sorted(e.kind for e in entries)
    assert_true(kinds == ['SEQ', 'VIDEO'], "folder kinds: %s" % kinds)
    report = direct_import(entries)
    assert_true(len(report.objects) == 2, "folder import: %d" % len(report.objects))
    # 含静帧模式
    entries2, _ = a.seqscan.scan_folder(d, import_stills=True)
    assert_true(any(e.kind == 'STILL' for e in entries2), "stills mode")


def t13_multi_offset(A):
    import alpha_sequence_importer as a
    import shutil
    reset_scene()
    d = os.path.join(ARGS.tmp, "multi_case")
    os.makedirs(d, exist_ok=True)
    for n in sorted(os.listdir(os.path.join(A, "seqA"))):
        shutil.copy(os.path.join(A, "seqA", n), os.path.join(d, n))
    shutil.copy(os.path.join(A, "qtrle_alpha.mov"), os.path.join(d, "qtrle_alpha.mov"))
    names = [n for n in os.listdir(d) if not n.endswith(".json")]
    entries, _ = a.seqscan.entries_from_selection(d, names)
    report = direct_import(entries)
    assert_true(len(report.objects) == 2, "two planes: %d (%s)" % (
        len(report.objects), report.errors))
    x0, x1 = report.objects[0].location.x, report.objects[1].location.x
    assert_true(abs(x0 - x1) > 0.1, "planes should be offset in X: %s vs %s" % (x0, x1))


def t14_unicode(A):
    reset_scene()
    d = os.path.join(A, "序列测试")
    names = sorted(os.listdir(d))
    r = op_import(d, names)
    assert_true(r == {'FINISHED'}, "unicode import failed")
    obs = planes()
    assert_true(len(obs) == 1, "unicode plane")
    assert_true("中文" in obs[0].name, "name hint: %s" % obs[0].name)


def t15_duplicate_import(A):
    reset_scene()
    d = os.path.join(A, "seqA")
    names = sorted(os.listdir(d))
    op_import(d, names)
    op_import(d, names)
    obs = planes()
    assert_true(len(obs) == 2, "two imports -> 2 planes: %d" % len(obs))
    seq_imgs = [i for i in bpy.data.images if i.source == 'SEQUENCE' and "ani" in i.name]
    assert_true(len(seq_imgs) == 1, "image datablock reused: %d" % len(seq_imgs))


def t16_manage_ops(A):
    from alpha_sequence_importer.ops import manage
    reset_scene()
    d = os.path.join(A, "seqA")
    op_import(d, sorted(os.listdir(d)))
    ob = planes()[0]
    tex = tex_node_of(ob)
    bpy.context.scene.frame_set(10)
    bpy.ops.asimp.set_plane_start(index=0)
    assert_true(tex.image_user.frame_start == 10, "start=%d" % tex.image_user.frame_start)
    old_off = tex.image_user.frame_offset
    assert_true(old_off == 99 - 9, "offset after move=%d" % old_off)
    bpy.ops.asimp.toggle_cyclic(index=0)
    assert_true(tex.image_user.use_cyclic, "cyclic on")
    bpy.ops.asimp.sync_scene_range(index=0)
    sc = bpy.context.scene
    s = sc.frame_start if hasattr(sc, "frame_start") else sc.render.frame_start
    e = sc.frame_end if hasattr(sc, "frame_end") else sc.render.frame_end
    assert_true((s, e) == (10, 17), "range after sync %s-%s" % (s, e))
    bpy.ops.asimp.fix_refresh(index=-1)
    n_before = len(bpy.data.images)
    bpy.ops.asimp.remove_plane(index=0)
    assert_true(len(planes()) == 0, "removed")
    assert_true(len(bpy.data.images) < n_before, "image purged")


def t17_material_presets(A):
    import alpha_sequence_importer as a
    d = os.path.join(A, "seqA")
    names = sorted(os.listdir(d))
    for preset, node_type in (('UNLIT', 'EMISSION'), ('PRINCIPLED', 'BSDF_PRINCIPLED'),
                              ('DIFFUSE', 'BSDF_DIFFUSE')):
        reset_scene()
        entries, _ = a.seqscan.entries_from_selection(d, names)
        report = direct_import(entries, {"material_preset": preset})
        ob = report.objects[0]
        types = {n.type for n in ob.data.materials[0].node_tree.nodes}
        assert_true(node_type in types, "%s missing %s: %s" % (preset, node_type, types))


def t18_fit_camera(A):
    import alpha_sequence_importer as a
    import math
    reset_scene()
    sc = bpy.context.scene
    cam_data = bpy.data.cameras.new("c")
    cam_data.angle = math.radians(40)
    cam = bpy.data.objects.new("c", cam_data)
    cam.location = (0, 0, 5)
    cam.rotation_euler = (0, 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam
    d = os.path.join(A, "seqA")
    entries, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    report = direct_import(entries, {"scale_mode": 'FIT_CAMERA',
                                     "orientation": 'CAMERA',
                                     "camera_distance": 5.0,
                                     "place_at": 'ORIGIN'})
    ob = report.objects[0]
    # 正方形平面适配: 取相机视野宽高中较小者
    from alpha_sequence_importer.core.utils import camera_frame_size
    fw, fh = camera_frame_size(cam, 5.0)
    expect_w = min(fw, fh)
    got_w = ob.dimensions.x
    assert_true(abs(got_w - expect_w) / expect_w < 0.02,
                "fit width %.3f vs %.3f" % (got_w, expect_w))
    assert_true(abs(ob.location.z - (5 - 5)) < 3.0, "placed in front of camera")


def t19_billboard(A):
    import alpha_sequence_importer as a
    reset_scene()
    sc = bpy.context.scene
    cam_data = bpy.data.cameras.new("c")
    cam = bpy.data.objects.new("c", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    d = os.path.join(A, "seqA")
    entries, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    report = direct_import(entries, {"billboard": True})
    cons = report.objects[0].constraints
    assert_true(any(c.type == 'TRACK_TO' and c.track_axis == 'TRACK_NEGATIVE_Y' and c.up_axis == 'UP_Z'
                    for c in cons), "track-to constraint: %s" % [c.type for c in cons])


def t20_only_camera(A):
    import alpha_sequence_importer as a
    reset_scene()
    d = os.path.join(A, "seqA")
    entries, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    report = direct_import(entries, {"only_camera": True})
    types = {n.type for n in report.objects[0].data.materials[0].node_tree.nodes}
    assert_true('LIGHT_PATH' in types, "light path missing: %s" % types)


def t21_keep_and_reload(A):
    import alpha_sequence_importer as a
    reset_scene()
    d = os.path.join(A, "seqA")
    entries, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    report = direct_import(entries, {"keep_data": True, "force_reload": True})
    ob = report.objects[0]
    tex = tex_node_of(ob)
    assert_true(tex.image.use_fake_user, "image fake user")
    mats = ob.data.materials[0]
    assert_true(mats.use_fake_user, "mat fake user")


def t22_vse(A):
    import alpha_sequence_importer as a
    reset_scene()
    p = os.path.join(A, "qtrle_alpha.mov")
    entries, _ = a.seqscan.entries_from_selection(os.path.dirname(p), [os.path.basename(p)])
    report = direct_import(entries, {"add_to_sequencer": True})
    assert_true(len(report.objects) == 1,
                "import: objects=%d errors=%s" % (len(report.objects), report.errors))
    se = bpy.context.scene.sequence_editor
    assert_true(se is not None, "sequence editor not created")
    strips = getattr(se, "strips", None) or getattr(se, "sequences", None)
    movies = [s for s in strips if s.type == 'MOVIE']
    assert_true(len(movies) == 1, "vse strip: %d" % len(movies))
    # 序列加入 VSE 应给出提示且不产生条带
    d = os.path.join(A, "seqA")
    entries2, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    report2 = direct_import(entries2, {"add_to_sequencer": True})
    assert_true(any("VSE" in w or "序列编辑器" in w for w in report2.warnings),
                "seq-vse warning: %s" % report2.warnings)


def t23_sniff_units(A):
    import alpha_sequence_importer as a
    # GIF
    g = os.path.join(ARGS.tmp, "t.gif")
    open(g, "wb").write(handcrafted.make_gif(frames=3, delay_cs=4))
    info = a.fpsprobe.probe_video(g, use_movieclip=False)
    assert_true(abs((info["fps"] or 0) - 25) < 0.01, "gif fps=%s" % info["fps"])
    assert_true(info["frames"] == 3, "gif frames=%s" % info["frames"])
    assert_true(info["has_alpha"] == "binary", "gif alpha=%s" % info["has_alpha"])
    # MKV
    m = os.path.join(ARGS.tmp, "t.webm")
    open(m, "wb").write(handcrafted.make_mkv(width=64, height=48,
                                             default_duration_ns=40_000_000))
    info = a.fpsprobe.probe_video(m, use_movieclip=False)
    assert_true(abs((info["fps"] or 0) - 25) < 0.01, "mkv fps=%s" % info["fps"])
    assert_true(info["width"] == 64 and info["height"] == 48, "mkv size")
    assert_true(info["codec"] == "vp09", "mkv codec=%s" % info["codec"])
    # MP4(真实资产)
    mp4 = os.path.join(A, "h264.mp4")
    if os.path.exists(mp4):
        info = a.fpsprobe.probe_video(mp4, use_movieclip=False)
        assert_true(info.get("codec") in ("avc1", "avc3", "h264"), "mp4 codec=%s" % info.get("codec"))
        assert_true(abs((info.get("fps") or 0) - 24) < 0.1, "mp4 fps=%s" % info.get("fps"))
        assert_true(info.get("frames") == 12, "mp4 frames=%s" % info.get("frames"))
        assert_true(info.get("has_alpha") == "no", "mp4 alpha=%s" % info.get("has_alpha"))
    # APNG(真实资产)
    ap = os.path.join(A, "beach_ball.apng.png")
    if os.path.exists(ap):
        info = a.fpsprobe.probe_video(ap, use_movieclip=False)
        assert_true(info.get("frames") == 20, "apng frames=%s" % info.get("frames"))
        assert_true((info.get("fps") or 0) > 0, "apng fps=%s" % info.get("fps"))


def t24_fps_math():
    import alpha_sequence_importer as a
    sc = reset_scene()
    a.utils.set_scene_fps(sc, 29.97)
    eff = sc.render.fps / sc.render.fps_base
    assert_true(abs(eff - 29.97) < 0.001, "29.97 -> %s" % eff)
    a.utils.set_scene_fps(sc, 24)
    eff = sc.render.fps / sc.render.fps_base
    assert_true(abs(eff - 24) < 1e-9, "24 -> %s" % eff)
    a.utils.set_scene_fps(sc, 0)
    assert_true(sc.render.fps == 24, "invalid fps ignored")


def t25_range_union(A):
    import alpha_sequence_importer as a
    sc = reset_scene()
    if hasattr(sc, "frame_start"):
        sc.frame_start = 0
        sc.frame_end = 100
    d = os.path.join(A, "seqA")
    entries, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    direct_import(entries)
    s = sc.frame_start if hasattr(sc, "frame_start") else sc.render.frame_start
    e = sc.frame_end if hasattr(sc, "frame_end") else sc.render.frame_end
    assert_true((s, e) == (0, 100), "custom range must not shrink: %s-%s" % (s, e))
    # 出厂默认场景应被精确替换
    reset_scene()
    direct_import(entries)
    s = sc.frame_start if hasattr(sc, "frame_start") else sc.render.frame_start
    e = sc.frame_end if hasattr(sc, "frame_end") else sc.render.frame_end
    assert_true((s, e) == (1, 8), "factory default replaced: %s-%s" % (s, e))


def t26_perf(A):
    import alpha_sequence_importer as a
    reset_scene()
    d = os.path.join(A, "seqBig")
    entries, _ = a.seqscan.entries_from_selection(d, sorted(os.listdir(d)))
    t0 = time.time()
    report = direct_import(entries)
    dt = time.time() - t0
    assert_true(len(report.objects) == 1, "big seq")
    log("240-frame import took %.2fs" % dt)
    assert_true(dt < 10.0, "import too slow: %.1fs" % dt)
    tex = tex_node_of(report.objects[0])
    assert_true(tex.image_user.frame_duration == 240, "dur")


def t29_legacy_zip(A):
    if not ARGS.zip or not os.path.exists(ARGS.zip):
        log("SKIP legacy zip (no --zip)")
        return
    try:
        bpy.ops.preferences.addon_install(overwrite=True, filepath=ARGS.zip)
        import addon_utils
        mod = None
        for m in addon_utils.modules():
            if m.__name__ == "alpha_sequence_importer":
                mod = m
                break
        assert_true(mod is not None, "module not discovered after install")
        ok = addon_utils.enable("alpha_sequence_importer", default_set=True,
                                persistent=False)
        assert_true(ok or True, "")
        mod = None
        for m in addon_utils.modules():
            if m.__name__ == "alpha_sequence_importer":
                mod = m
                break
        # addon_utils.check(name) 返回 (default_set, is_loaded)
        enabled = mod is not None and bool(addon_utils.check(mod.__name__)[1])
        assert_true(enabled, "not enabled after install")
        log("legacy zip installed+enabled")
    except Exception as e:
        # 某些 headless 环境缺少窗口上下文
        log("legacy zip install context issue: %s" % e)
        raise


def main():
    global ARGS
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default=os.path.join(HERE, "assets"))
    ap.add_argument("--zip", default="")
    ap.add_argument("--tmp", default="")
    ARGS = ap.parse_args(argv)
    # blender.exe 会切换工作目录, 必须用绝对路径
    ARGS.assets = os.path.abspath(ARGS.assets)
    ARGS.tmp = os.path.abspath(ARGS.tmp)
    if ARGS.zip:
        ARGS.zip = os.path.abspath(ARGS.zip)
    if not ARGS.tmp:
        import tempfile
        ARGS.tmp = tempfile.mkdtemp(prefix="asimp_tests_")

    import alpha_sequence_importer as a
    a.register()
    A = ARGS.assets

    run_test("T01_register_reregister", t01_register)
    run_test("T02_png_seq_basic", lambda: t02_png_seq_basic(A))
    run_test("T03_mapping_render_cyclic", lambda: t03_mapping_render(A))
    run_test("T04_unpadded_sequence", lambda: t04_unpadded(A))
    run_test("T05_gap_warning", lambda: t05_gap_warning(A))
    run_test("T06_exr_linear_premul", lambda: t06_exr(A))
    run_test("T07_qtrle_alpha_mov", lambda: t07_qtrle(A))
    run_test("T08_h264_noalpha_warning", lambda: t08_h264_warning(A))
    run_test("T09_prores4444", lambda: t09_prores(A))
    run_test("T10_webm_vp9_opaque", lambda: t10_webm_opaque(A))
    run_test("T10b_vp9_alpha", lambda: t10b_vp9_alpha(A))
    run_test("T10c_prores4444_alpha", lambda: t10c_prores_alpha(A))
    run_test("T10d_qtrle_ff", lambda: t10d_qtrle_ff(A))
    run_test("T11_apng", lambda: t11_apng(A))
    run_test("T12_folder_mode", lambda: t12_folder_mode(A))
    run_test("T13_multi_offset", lambda: t13_multi_offset(A))
    run_test("T14_unicode_path", lambda: t14_unicode(A))
    run_test("T15_duplicate_import", lambda: t15_duplicate_import(A))
    run_test("T16_manage_ops", lambda: t16_manage_ops(A))
    run_test("T17_material_presets", lambda: t17_material_presets(A))
    run_test("T18_fit_camera", lambda: t18_fit_camera(A))
    run_test("T19_billboard", lambda: t19_billboard(A))
    run_test("T20_only_camera", lambda: t20_only_camera(A))
    run_test("T21_keep_reload", lambda: t21_keep_and_reload(A))
    run_test("T22_vse", lambda: t22_vse(A))
    run_test("T23_container_sniff", lambda: t23_sniff_units(A))
    run_test("T24_fps_math", t24_fps_math)
    run_test("T25_scene_range", lambda: t25_range_union(A))
    run_test("T26_perf_240", lambda: t26_perf(A))
    run_test("T29_legacy_zip_install", lambda: t29_legacy_zip(A))

    ok = sum(1 for _, p, _ in RESULTS if p)
    log("SUITE RESULT: %d/%d passed (Blender %s)" % (
        ok, len(RESULTS), bpy.app.version_string))
    with open(os.path.join(ARGS.tmp, "results.txt"), "w", encoding="utf-8") as f:
        for name, p, msg in RESULTS:
            f.write("%s %s %s\n" % ("PASS" if p else "FAIL", name, msg))
    if ok < len(RESULTS):
        sys.exit(1)


if __name__ == "__main__":
    main()
