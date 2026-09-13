"""3D 视口 N 面板: 一键导入 + 已导入平面管理。"""

import bpy
from bpy.types import Panel

from ..ops.manage import asimp_objects

MAX_LIST_ROWS = 10


class ASIMP_PT_main(Panel):
    bl_label = "Alpha Sequence Importer"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Alpha Import"

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 1.4
        col.operator("asimp.import_alpha_sequence",
                     text="Import Sequence / Video", icon='SEQUENCE')
        layout.separator()

        obs = asimp_objects(context)
        box = layout.box()
        row = box.row(align=True)
        row.label(text="Imported Planes (%d)" % len(obs), icon='IMAGE_DATA')
        row.operator("asimp.fix_refresh", text="", icon='FILE_REFRESH').index = -1

        if not obs:
            box.label(text="Nothing imported yet", icon='INFO')
            return

        shown = 0
        for i, ob in enumerate(obs):
            if shown >= MAX_LIST_ROWS:
                box.label(text="... and %d more" % (len(obs) - shown), icon='DOT')
                break
            row = box.row(align=True)
            row.operator("asimp.select_plane", text=ob.name,
                         icon='RESTRICT_SELECT_OFF').index = i
            row.operator("asimp.set_plane_start", text="", icon='PLAY').index = i
            row.operator("asimp.toggle_cyclic", text="", icon='LOOP_BACK').index = i
            row.operator("asimp.sync_scene_range", text="", icon='VIEW_RANGE').index = i
            row.operator("asimp.remove_plane", text="", icon='X').index = i
            shown += 1
