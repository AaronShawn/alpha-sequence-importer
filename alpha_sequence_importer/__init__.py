"""Alpha Sequence Importer
一键导入透明背景 PNG 序列 / 透明视频(WebM VP9、ProRes 4444、QuickTime Animation、
APNG 等), 生成跟随 Blender 时间轴自动播放的透明平面。

One-click import of transparent PNG sequences and alpha videos as animated
planes that follow the Blender timeline.

兼容 Blender 3.6 - 5.x (legacy add-on 与 4.2+ extension 双模式打包)。
"""

if "bpy" in locals():
    # 开发热重载
    import importlib
    importlib.reload(consts)
    importlib.reload(utils)
    importlib.reload(seqscan)
    importlib.reload(fpsprobe)
    importlib.reload(material)
    importlib.reload(plane)
    importlib.reload(importer)
    importlib.reload(import_op)
    importlib.reload(manage)
    importlib.reload(panel)
    importlib.reload(menus)
    importlib.reload(prefs)
    importlib.reload(translations)
else:
    from .core import consts, utils, seqscan, fpsprobe, material, plane, importer
    from .ops import import_op, manage
    from .ui import panel, menus
    from . import prefs, translations

import bpy

bl_info = {
    "name": "Alpha Sequence Importer",
    "author": "Alpha Sequence Importer Contributors",
    "version": (1, 0, 0),
    "blender": (3, 6, 0),
    "location": "3D 视口 N 面板 'Alpha Import' / File > Import / Add 菜单",
    "description": "One-click import of transparent PNG sequences and alpha videos "
                   "(WebM VP9 / ProRes 4444 / QTRLE / APNG) as planes that follow the timeline",
    "doc_url": "https://github.com/AaronShawn/alpha-sequence-importer",
    "tracker_url": "https://github.com/AaronShawn/alpha-sequence-importer/issues",
    "category": "Import-Export",
}

_CLASSES = (
    *import_op.CLASSES,
    *manage.CLASSES,
    panel.ASIMP_PT_main,
    *prefs.CLASSES,
)


def register():
    for cls in _CLASSES:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            # 重复注册(热重载场景)时跳过
            pass
    translations.register()
    menus.register()
    _sync_translation_pref()


def unregister():
    menus.unregister()
    translations.unregister()
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except (ValueError, RuntimeError):
            pass


def _sync_translation_pref():
    try:
        addon = bpy.context.preferences.addons.get(__package__)
        if addon is not None and addon.preferences:
            translations.set_enabled(bool(addon.preferences.use_translations))
    except Exception:
        pass


if __name__ == "__main__":
    register()
