"""导入编排: 条目 -> 图像数据块 + 材质 + 平面对象 + 时间轴配置。"""

import os
import bpy

from . import consts, fpsprobe
from .utils import (sync_scene_media_range, set_scene_fps, try_relpath,
                    image_bits_with_alpha, ensure_collection, link_object,
                    set_object_shadow, active_camera)
from .plane import create_plane, camera_placement, apply_billboard
from .material import build_material

DEFAULT_OPTIONS = {
    "start_frame": 1,
    "use_cyclic": False,
    "sync_scene_range": True,
    "sync_fps": True,
    "auto_offset": True,
    "orientation": 'STANDING',      # STANDING / FLOOR / CAMERA
    "scale_mode": 'WIDTH',          # WIDTH / FIT_CAMERA
    "width": 2.0,
    "camera_distance": 5.0,
    "fit_margin": 1.0,
    "place_at": 'CURSOR',           # CURSOR / ORIGIN
    "material_preset": 'UNLIT',
    "interpolation": 'Linear',
    "alpha_mode": 'AUTO',
    "only_camera": False,
    "cast_shadow": False,
    "billboard": False,
    "relative_path": True,
    "collection_name": "Alpha Sequences",
    "add_to_sequencer": False,
    "keep_data": False,
    "force_reload": False,
    "ffprobe_path": None,
}


class ImportReport:
    def __init__(self):
        self.objects = []
        self.warnings = []
        self.errors = []

    def warn(self, msg):
        if msg and msg not in self.warnings:
            self.warnings.append(msg)

    def error(self, msg):
        if msg:
            self.errors.append(msg)


def resolve_alpha_mode(entry_kind, ext, override):
    if override != 'AUTO':
        return override
    if entry_kind in ('SEQ', 'STILL') and ext.lower() in consts.PREMUL_EXTS:
        return 'PREMUL'
    return 'STRAIGHT'


def _norm(path):
    """Windows 反斜杠路径会让 SEQUENCE/MOVIE 的自动刷新重扫描失效, 统一正斜杠。"""
    return path.replace("\\", "/") if "\\" in path else path


def _load_seq_image(path, want_source, force_reload=False):
    """加载(或复用)图像数据块。

    注意: 不能用 bpy.data.images.load(check_existing=True) —— 实测(4.5/5.2)它与
    SEQUENCE+auto_refresh 组合会导致序列帧查找失效(渲染出占位灰板)。
    这里手动按 规范化绝对路径+source 复用, 语义与 check_existing 一致。
    """
    want_abs = os.path.normcase(os.path.abspath(path))
    for existing in bpy.data.images:
        if existing.source != want_source:
            continue
        try:
            if os.path.normcase(os.path.abspath(bpy.path.abspath(existing.filepath))) == want_abs:
                if force_reload:
                    try:
                        existing.reload()
                    except Exception:
                        pass
                return existing
        except (ValueError, OSError):
            continue
    img = bpy.data.images.load(path, check_existing=False)
    return img


def import_entries(context, entries, options=None):
    opts = dict(DEFAULT_OPTIONS)
    if options:
        opts.update(options)

    report = ImportReport()
    scene = context.scene
    collection = None
    if opts.get("collection_name"):
        collection, _ = ensure_collection(context, opts["collection_name"])

    cursor = tuple(scene.cursor.location) if opts["place_at"] == 'CURSOR' else (0.0, 0.0, 0.0)
    camera = active_camera(context)
    if opts["orientation"] == 'CAMERA' and camera is None:
        report.warn("场景中没有活动相机，已改用竖立(STANDING)朝向")
    if opts["scale_mode"] == 'FIT_CAMERA' and camera is None:
        report.warn("没有活动相机，无法适配视野，已回退为固定宽度")
    use_camera_orient = opts["orientation"] == 'CAMERA' and camera is not None
    use_fit = opts["scale_mode"] == 'FIT_CAMERA' and camera is not None

    offset_state = {"x": 0.0, "prev_half": 0.0}
    if camera is not None:
        context.view_layer.update()  # 确保相机 matrix_world 为最新

    for entry in entries:
        try:
            obj, width = _import_one(context, scene, entry, opts, report,
                                     collection, cursor, camera,
                                     use_camera_orient, use_fit)
            if obj is not None and len(entries) > 1 and opts["auto_offset"]:
                half = width * 0.5
                obj.location.x += offset_state["x"] + half
                offset_state["x"] += half + offset_state["prev_half"] + 0.1
                offset_state["prev_half"] = half
        except Exception as e:
            report.error("导入 [%s] 失败: %s" % (entry.name_hint, e))
    return report


def _import_one(context, scene, entry, opts, report, collection, cursor,
                camera, use_camera_orient, use_fit):
    if entry.kind == 'VIDEO':
        return _import_video(context, scene, entry, opts, report, collection,
                             cursor, camera, use_camera_orient, use_fit)

    from .seqscan import validate_entry
    for level, msg in validate_entry(entry):
        (report.warn if level == 'WARNING' else report.error)(msg)

    path = _norm(entry.first_path)
    name = entry.name_hint
    want_source = 'SEQUENCE' if entry.kind == 'SEQ' else 'FILE'

    img = _load_seq_image(path, want_source, opts.get("force_reload"))
    if img.source != want_source and img.users > 0:
        # 已有数据块用途不同(如先前作为静帧)，新建避免改坏
        img = bpy.data.images.load(path, check_existing=False)
    # 不要重命名图像数据块: 重命名会使 SEQUENCE 的文件查找缓存失效(4.5/5.2 实测 bug)

    # 尺寸与位深必须在 source='SEQUENCE' 之前读取(之后 size 失效为 0)。
    # 复用已有 SEQUENCE 数据块时其 size 已失效, 用临时 FILE 数据块探测。
    if img.source == 'SEQUENCE':
        probe_img = bpy.data.images.load(path, check_existing=False)
        size = tuple(probe_img.size)
        depth = probe_img.depth
        bpy.data.images.remove(probe_img)
    else:
        size = tuple(img.size)
        depth = img.depth
        if entry.kind == 'SEQ':
            img.source = 'SEQUENCE'
    # Windows 实测 bug: 反斜杠路径 + use_auto_refresh 会让序列重扫描失效(显示占位灰板),
    # 统一成正斜杠可稳定规避
    if "\\" in img.filepath:
        img.filepath = img.filepath.replace("\\", "/")

    if size == (0, 0):
        raise RuntimeError("无法读取图像尺寸(文件可能损坏或为交错 PNG)")

    has_alpha = image_bits_with_alpha(depth)
    if not has_alpha and consts.ALPHA_EXPECT.get(entry.ext.lower()) == "yes":
        has_alpha = True  # 位深读取异常时按扩展名经验兜底

    alpha_mode = resolve_alpha_mode(entry.kind, entry.ext, opts["alpha_mode"])
    mat, tex = build_material(name, img, has_alpha,
                              preset=opts["material_preset"],
                              interpolation=opts["interpolation"],
                              alpha_mode=alpha_mode,
                              linear_colorspace=(entry.ext.lower() in consts.LINEAR_EXTS),
                              only_camera=opts["only_camera"])

    duration = entry.frame_duration
    if entry.kind == 'SEQ':
        iu = tex.image_user
        iu.frame_start = int(opts["start_frame"])
        # 官方配方: 文件编号映射, offset = 首帧编号 - 时间轴起始帧
        iu.frame_offset = entry.numbers[0] - int(opts["start_frame"])
        iu.frame_duration = duration
        iu.use_auto_refresh = True  # 序列必须开启才能可靠刷新
        iu.use_cyclic = opts["use_cyclic"]

    width, height, location = _plane_size_placement(
        opts, size, cursor, camera, use_camera_orient, use_fit)
    obj = create_plane(name, width, height,
                       orientation='CAMERA' if use_camera_orient else opts["orientation"],
                       location=location,
                       camera=camera if use_camera_orient else None,
                       origin=plane_origin(use_camera_orient, use_fit, opts))
    obj.data.materials.append(mat)
    link_object(context, obj, collection)
    set_object_shadow(obj, opts["cast_shadow"])
    if opts["billboard"]:
        cam = camera or active_camera(context)
        if cam:
            apply_billboard(obj, cam)
        else:
            report.warn("[%s] 无相机，跳过始终朝向相机" % name)

    if opts["relative_path"]:
        try_relpath(img)
    if opts["keep_data"]:
        img.use_fake_user = True
        mat.use_fake_user = True

    obj["asimp"] = {"kind": entry.kind, "path": path, "frames": duration,
                    "start": int(opts["start_frame"]), "fps": 0.0,
                    "ext": entry.ext, "width": width, "height": height}

    if entry.kind == 'SEQ' and opts["sync_scene_range"]:
        sync_scene_media_range(scene, opts["start_frame"],
                               opts["start_frame"] + duration - 1)

    if opts["add_to_sequencer"]:
        _add_vse_image_strip(scene, entry, opts, report)
    report.objects.append(obj)
    return obj, width


def plane_origin(use_camera_orient, use_fit, opts):
    """网格锚点: 普通竖立/平铺用底边中点(立在光标上), 面向相机/适配视野/朝向相机时用中心。"""
    if use_camera_orient or use_fit or opts.get("billboard"):
        return 'CENTER'
    return 'BOTTOM'


def _plane_size_placement(opts, size, cursor, camera, use_camera_orient, use_fit):
    iw, ih = (size[0], size[1]) if size[0] and size[1] else (1024, 1024)
    width = float(opts["width"])
    height = width * ih / iw
    if use_fit:
        width, height, location = camera_placement(
            camera, width, height, float(opts["camera_distance"]),
            fit=True, margin=float(opts["fit_margin"]))
    else:
        location = tuple(cursor)
    return width, height, location


def _import_video(context, scene, entry, opts, report, collection, cursor,
                  camera, use_camera_orient, use_fit):
    path = _norm(entry.first_path)
    name = entry.name_hint
    ext = entry.ext.lower()

    img = _load_seq_image(path, 'MOVIE', opts.get("force_reload"))
    if img.source != 'MOVIE' and img.users > 0:
        img = bpy.data.images.load(path, check_existing=False)
    # 同上: 不重命名
    if img.source != 'MOVIE':
        img.source = 'MOVIE'
    if "\\" in img.filepath:
        img.filepath = img.filepath.replace("\\", "/")
    # Blender 已知怪癖: frame_duration 需读两次才可靠
    _ = img.frame_duration
    duration = img.frame_duration or 0

    probe = fpsprobe.probe_video(path, ffprobe_path=opts.get("ffprobe_path"))
    for _level, msg in probe.get("notes", []):
        report.warn(msg)
    if not duration and probe.get("frames"):
        duration = probe["frames"]
    if not duration:
        duration = entry.apng_frames or 1

    if ext == ".png" and duration <= 1 and entry.apng_frames:
        report.warn("APNG 动画: Blender 只能解码其首帧，已导入为静态平面；"
                    "建议先用 ffmpeg 转成 WebM(VP9) 再导入获得完整动画")

    pa = probe.get("has_alpha")
    if pa == "no":
        has_alpha = False
        codec_label = probe.get("codec_label") or ext
        report.warn("视频 [%s] 编码为 %s，不含 alpha 通道，导入的是不透明画面；"
                    "需要透明请改用 WebM(VP9)、ProRes 4444 或 QuickTime Animation 编码"
                    % (name, codec_label))
    else:
        has_alpha = image_bits_with_alpha(img.depth) or pa in ("yes", "binary", "maybe")
        if pa == "maybe":
            report.warn("视频 [%s] 容器(%s)可能包含 alpha 但无法确证；"
                        "若导入结果不透明，请确认编码为 VP9/ProRes 4444/QTRLE"
                        % (name, ext))
        elif pa == "binary":
            report.warn("GIF 仅 1 位透明，已按 alpha 导入；建议转 WebM/APNG 获得平滑透明")

    alpha_mode = resolve_alpha_mode('VIDEO', ext, opts["alpha_mode"])
    mat, tex = build_material(name, img, has_alpha,
                              preset=opts["material_preset"],
                              interpolation=opts["interpolation"],
                              alpha_mode=alpha_mode,
                              linear_colorspace=False,
                              only_camera=opts["only_camera"])

    iu = tex.image_user
    iu.frame_start = int(opts["start_frame"])
    iu.frame_offset = 0
    iu.frame_duration = duration
    iu.use_auto_refresh = True
    iu.use_cyclic = opts["use_cyclic"]

    size = tuple(img.size)
    if size == (0, 0):
        size = (probe.get("width") or 0, probe.get("height") or 0)
    if size == (0, 0):
        raise RuntimeError("无法读取视频尺寸")

    width, height, location = _plane_size_placement(
        opts, size, cursor, camera, use_camera_orient, use_fit)
    obj = create_plane(name, width, height,
                       orientation='CAMERA' if use_camera_orient else opts["orientation"],
                       location=location,
                       camera=camera if use_camera_orient else None,
                       origin=plane_origin(use_camera_orient, use_fit, opts))
    obj.data.materials.append(mat)
    link_object(context, obj, collection)
    set_object_shadow(obj, opts["cast_shadow"])
    if opts["billboard"]:
        cam = camera or active_camera(context)
        if cam:
            apply_billboard(obj, cam)

    if opts["relative_path"]:
        try_relpath(img)
    if opts["keep_data"]:
        img.use_fake_user = True
        mat.use_fake_user = True

    fps = float(probe.get("fps") or 0.0)
    obj["asimp"] = {"kind": 'VIDEO', "path": path, "frames": duration,
                    "start": int(opts["start_frame"]), "fps": fps,
                    "ext": ext, "width": width, "height": height}

    if opts["sync_scene_range"]:
        sync_scene_media_range(scene, opts["start_frame"],
                               opts["start_frame"] + duration - 1)
    if opts["sync_fps"] and fps:
        if not set_scene_fps(scene, fps):
            report.warn("视频 [%s] 帧率(%g)无法同步到场景" % (name, fps))

    if opts["add_to_sequencer"]:
        _add_vse_movie_strip(scene, entry, opts, report)
    report.objects.append(obj)
    return obj, width


def _vse_strips(scene):
    se = scene.sequence_editor_create()
    # 5.x 叫 strips, 4.x 叫 sequences(4.5 两者都有); 注意空集合为假值, 不能用 or 链
    strips = getattr(se, "strips", None)
    if strips is None:
        strips = getattr(se, "sequences", None)
    return strips


def _add_vse_movie_strip(scene, entry, opts, report):
    try:
        strips = _vse_strips(scene)
        if strips is None:
            return
        strip = strips.new_movie(name=entry.name_hint,
                                 filepath=entry.first_path,
                                 channel=1, frame_start=int(opts["start_frame"]))
        strip.blend_type = 'ALPHA_OVER'
    except Exception as e:
        report.warn("加入视频序列编辑器失败: %s" % e)


def _add_vse_image_strip(scene, entry, opts, report):
    """VSE 的单图条带不带逐帧动画, 因此多帧序列不加入(数据 API 无法逐帧建条带)。"""
    try:
        if entry.kind == 'SEQ':
            report.warn("图像序列暂不支持一键加入视频序列编辑器(VSE 数据 API 限制)")
            return
        strips = _vse_strips(scene)
        if strips is None:
            return
        strip = strips.new_image(name=entry.name_hint,
                                 filepath=entry.first_path,
                                 channel=1, frame_start=int(opts["start_frame"]))
        strip.blend_type = 'ALPHA_OVER'
    except Exception as e:
        report.warn("加入视频序列编辑器失败: %s" % e)
