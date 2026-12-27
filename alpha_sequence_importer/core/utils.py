"""跨 Blender 版本(3.6 ~ 5.x)的 API 兼容工具。所有版本差异集中在这里防守。"""

import bpy
import re
import os
import math


def blender_version():
    return bpy.app.version  # (major, minor, patch)


def set_material_transparency(mat, mode="BLEND"):
    """设置材质透明模式，兼容 <=4.1 (blend_method) 与 4.2+ (surface_render_method)。

    4.2 EEVEE Next: Opaque/Alpha Clip -> DITHERED(deferred)，Alpha Blend -> BLENDED。
    """
    try:
        if hasattr(mat, "blend_method"):
            mat.blend_method = mode
    except Exception:
        pass
    try:
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED" if mode == "BLEND" else "DITHERED"
    except Exception:
        pass


def set_object_shadow(obj, cast=True):
    try:
        if hasattr(obj, "visible_shadow"):
            obj.visible_shadow = cast
    except Exception:
        pass


def scene_frame_range(scene):
    """读取场景帧范围。5.x 移除了 render.frame_start，改在 scene 上。"""
    if hasattr(scene, "frame_start"):
        return scene.frame_start, scene.frame_end
    return scene.render.frame_start, scene.render.frame_end


def set_scene_frame_range(scene, start=None, end=None):
    """设置场景帧范围；扩量同步(取并集)由调用方决定。"""
    cur_s, cur_e = scene_frame_range(scene)
    if start is not None:
        start = min(int(start), cur_s)
    if end is not None:
        end = max(int(end), cur_e)
    if hasattr(scene, "frame_start"):
        if start is not None:
            scene.frame_start = start
        if end is not None:
            scene.frame_end = end
    else:
        if start is not None:
            scene.render.frame_start = start
        if end is not None:
            scene.render.frame_end = end
    return scene_frame_range(scene)


def sync_scene_media_range(scene, start, end):
    """把场景范围对齐到媒体范围。

    场景仍是出厂默认(1-250, 没动过)时直接替换, 否则取并集扩展,
    避免默认场景下导入 60 帧素材却仍播放到 250 帧的困惑。
    """
    cur_s, cur_e = scene_frame_range(scene)
    if (cur_s, cur_e) == (1, 250):
        if hasattr(scene, "frame_start"):
            scene.frame_start = int(start)
            scene.frame_end = int(end)
        else:
            scene.render.frame_start = int(start)
            scene.render.frame_end = int(end)
        return scene_frame_range(scene)
    return set_scene_frame_range(scene, start, end)


def set_scene_fps(scene, fps):
    """按浮点帧率设置场景 (render.fps + fps_base)。有效帧率 = fps / fps_base。"""
    try:
        fps = float(fps)
        if fps <= 0 or fps != fps:  # <=0 或 NaN
            return False
        fps_int = max(1, int(round(fps)))
        base = fps_int / fps
        scene.render.fps = fps_int
        scene.render.fps_base = base
        return True
    except Exception:
        return False


def set_image_colorspace(img, linear):
    """按 8bit/线性 设置颜色空间；不同版本名称不同，逐个尝试。"""
    names = ["Linear Rec.709", "Linear"] if linear else ["sRGB"]
    for name in names:
        try:
            img.colorspace_settings.name = name
            return img.colorspace_settings.name
        except Exception:
            continue
    return None


def set_image_alpha_mode(img, mode):
    try:
        img.alpha_mode = mode
        return True
    except Exception:
        return False


def try_relpath(img):
    """转相对路径；没有保存的 .blend 或跨盘符时保留原路径。

    注意: 无 .blend 时 relpath 会产生错误结果导致序列失联, 必须守卫。
    """
    if not bpy.data.filepath:
        return
    try:
        img.filepath = bpy.path.relpath(img.filepath)
    except (ValueError, RuntimeError):
        pass


def natural_key(s):
    """自然排序键: 'img_10' 排在 'img_2' 之后。"""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def ensure_collection(context, name):
    """获取或创建集合；返回 (collection, created)。"""
    col = bpy.data.collections.get(name)
    if col is not None:
        # 确保已链接到当前场景（用户可能删了场景级链接）
        if col.name not in {c.name for c in context.scene.collection.children_recursive}:
            try:
                context.scene.collection.children.link(col)
            except RuntimeError:
                pass  # 已在子集合中
        return col, False
    col = bpy.data.collections.new(name)
    context.scene.collection.children.link(col)
    return col, True


def link_object(context, obj, collection=None):
    if collection is not None:
        collection.objects.link(obj)
    else:
        context.scene.collection.objects.link(obj)


def active_camera(context):
    scene = context.scene
    cam = scene.camera
    if cam is not None and cam.type == 'CAMERA':
        return cam
    return None


def camera_frame_size(cam_obj, distance, scene=None):
    """返回在指定距离处铺满相机视野的 (width, height)。

    用"渲染分辨率(含像素宽高比)"算画幅, 而不是 sensor_width/sensor_height:
    sensor_fit=AUTO 时 camera.angle 对应渲染画幅的较长边, 用 36x24 估高在 16:9 下会高估 18%。
    """
    cam = cam_obj.data
    angle = cam.angle
    fit = getattr(cam, "sensor_fit", 'AUTO')
    if scene is None:
        scene = bpy.context.scene
    rx = scene.render.resolution_x * getattr(scene.render, "pixel_aspect_x", 1.0)
    ry = scene.render.resolution_y * getattr(scene.render, "pixel_aspect_y", 1.0)
    aspect = (rx / ry) if ry else (16.0 / 9.0)
    if fit == 'VERTICAL' or (fit == 'AUTO' and aspect < 1.0):
        h = 2.0 * distance * math.tan(angle / 2.0)
        w = h * aspect
    else:  # HORIZONTAL, 或 AUTO 且横向画幅
        w = 2.0 * distance * math.tan(angle / 2.0)
        h = w / aspect
    return w, h


def image_bits_with_alpha(depth):
    """按 Image.depth 判断是否含 alpha 通道。
    32=RGBA8, 64=RGBA16, 128=RGBA32f；RGB 对应 24/48/96。"""
    return depth in (32, 64, 128)


def safe_report(report, levels):
    """(level, msg) 列表 -> operator.report，合并同类。"""
    for level, msg in levels:
        try:
            report(level, msg)
        except Exception:
            pass


def is_png_apng(path):
    """嗅探 PNG 是否为 APNG（含 acTL 块）。返回 (is_apng, frame_count)。"""
    try:
        with open(path, "rb") as f:
            sig = f.read(8)
            if sig != b"\x89PNG\r\n\x1a\n":
                return False, 0
            while True:
                header = f.read(8)
                if len(header) < 8:
                    return False, 0
                length = int.from_bytes(header[:4], "big")
                ctype = header[4:8]
                if ctype == b"acTL":
                    data = f.read(min(length, 8))
                    frames = int.from_bytes(data[0:4], "big")
                    return True, frames
                if ctype == b"IDAT":
                    # acTL 必须在 IDAT 之前
                    return False, 0
                f.seek(length + 4, 1)  # 数据+CRC
    except OSError:
        return False, 0


def png_is_interlaced(path):
    """嗅探 PNG 是否为 Adam7 交错（Blender 无法读取）。"""
    try:
        with open(path, "rb") as f:
            sig = f.read(8)
            if sig != b"\x89PNG\r\n\x1a\n":
                return False
            header = f.read(8)
            if len(header) < 8 or header[4:8] != b"IHDR":
                return False
            data = f.read(13)
            if len(data) < 13:
                return False
            return data[12] == 1
    except OSError:
        return False
