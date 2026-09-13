"""简体中文界面翻译。偏好设置中可关闭。"""

import bpy

_data = {
    ("*", "Import Alpha Sequence / Transparent Video"):
        "导入透明序列 / 透明视频",
    ("Operator", "Import Alpha Sequence / Transparent Video"):
        "导入透明序列 / 透明视频",
    ("*", "Import Sequence / Video"): "导入序列 / 视频",
    ("*", "Imported Planes (%d)"): "已导入平面 (%d)",
    ("*", "Nothing imported yet"): "尚未导入",
    ("*", "Selected Files"): "选中的文件",
    ("*", "Scan Folder"): "扫描文件夹",
    ("*", "Include Single Images"): "包含单张图片",
    ("*", "Start Frame"): "起始帧",
    ("*", "Loop (Cyclic)"): "循环播放",
    ("*", "Extend Scene Frame Range"): "扩展场景帧范围",
    ("*", "Sync Video FPS to Scene"): "同步视频帧率到场景",
    ("*", "Offset Multiple Planes"): "多个平面自动错开",
    ("*", "Orientation"): "朝向",
    ("*", "Standing (Face -Y)"): "竖立 (面朝 -Y)",
    ("*", "Floor (Face +Z)"): "平铺 (面朝 +Z)",
    ("*", "Facing Camera"): "面向相机",
    ("*", "Scale"): "尺寸",
    ("*", "Fixed Width"): "固定宽度",
    ("*", "Fit Camera View"): "适配相机视野",
    ("*", "Width"): "宽度",
    ("*", "Camera Distance"): "相机距离",
    ("*", "Fit Margin"): "适配边距",
    ("*", "Place At"): "放置位置",
    ("*", "3D Cursor"): "3D 游标",
    ("*", "World Origin"): "世界原点",
    ("*", "Always Face Camera"): "始终朝向相机",
    ("*", "Material"): "材质",
    ("*", "Unlit (Emission)"): "自发光 (不受光照)",
    ("*", "Principled BSDF"): "原则化 BSDF",
    ("*", "Diffuse"): "漫反射",
    ("*", "Interpolation"): "插值",
    ("*", "Closest (Pixel Art)"): "最近邻 (像素风)",
    ("*", "Alpha Mode"): "Alpha 模式",
    ("*", "Auto"): "自动",
    ("*", "Straight"): "直通 (Straight)",
    ("*", "Premultiplied"): "预乘 (Premultiplied)",
    ("*", "Only Camera Rays"): "仅相机可见",
    ("*", "Cast Shadow"): "投射阴影",
    ("*", "Collection"): "集合",
    ("*", "Relative Path"): "相对路径",
    ("*", "Also Add Video to Sequencer"): "同时加入视频序列编辑器",
    ("*", "Protect Data-blocks"): "保护数据块 (Fake User)",
    ("*", "Force Reload"): "强制重新加载",
    ("*", "Timeline"): "时间轴",
    ("*", "Placement"): "摆放",
    ("*", "Material & Display"): "材质与显示",
    ("*", "Advanced"): "高级",
    ("*", "Select Plane"): "选中平面",
    ("*", "Toggle Loop"): "切换循环",
    ("*", "Start at Current Frame"): "从当前帧开始",
    ("*", "Fix Not Animating"): "修复不播放",
    ("*", "Set Scene Range"): "设为场景范围",
    ("*", "Remove Plane"): "删除平面",
    ("*", "ffprobe Path"): "ffprobe 路径",
    ("*", "Enable Chinese UI"): "启用中文界面",
    ("*", "Select this plane in the viewport"): "在视口中选中该平面",
    ("*", "Toggle loop (cyclic) playback for this plane"): "切换该平面的循环播放",
    ("*", "Move this plane's animation start to the current timeline frame"):
        "把该平面的动画起始帧移动到当前时间轴帧",
    ("*", "Fix a plane that does not animate: re-read files and force auto refresh"):
        "修复不随时间轴播放的平面: 重新读取文件并强制自动刷新",
    ("*", "Set the scene frame range to this plane's animation range"):
        "把场景帧范围设置为该平面的动画范围",
    ("*", "Delete the plane and its (unused) image/material data"):
        "删除平面及其未使用的图像/材质数据",
    ("*", "Import transparent PNG sequences and alpha videos as animated planes that follow the timeline"):
        "一键导入透明 PNG 序列或透明视频, 生成跟随 Blender 时间轴自动播放的平面",
}

_enabled = True
_registered = False


def register():
    global _registered
    if _registered:
        return
    try:
        bpy.app.translations.register(__name__, _data if _enabled else {})
        _registered = True
    except Exception:
        _registered = False


def unregister():
    global _registered
    if not _registered:
        return
    try:
        bpy.app.translations.unregister(__name__)
    except Exception:
        pass
    _registered = False


def set_enabled(value):
    global _enabled
    if _enabled == value:
        return
    _enabled = bool(value)
    unregister()
    register()
