"""菜单入口: 文件 > 导入 与 3D 视口 Add 菜单。"""

import bpy


def _file_import_draw(self, context):
    self.layout.operator("asimp.import_alpha_sequence",
                         text="Alpha Sequence / Transparent Video",
                         icon='SEQUENCE')


def _view3d_add_draw(self, context):
    self.layout.operator("asimp.import_alpha_sequence",
                         text="Alpha Sequence / Transparent Video",
                         icon='SEQUENCE')


def register():
    bpy.types.TOPBAR_MT_file_import.append(_file_import_draw)
    add_menu = getattr(bpy.types, "VIEW3D_MT_add", None)
    if add_menu is not None:
        add_menu.append(_view3d_add_draw)


def unregister():
    try:
        bpy.types.TOPBAR_MT_file_import.remove(_file_import_draw)
    except Exception:
        pass
    add_menu = getattr(bpy.types, "VIEW3D_MT_add", None)
    if add_menu is not None:
        try:
            add_menu.remove(_view3d_add_draw)
        except Exception:
            pass
