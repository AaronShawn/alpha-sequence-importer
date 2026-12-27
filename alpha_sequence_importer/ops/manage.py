"""N 面板管理工具: 选中/循环开关/起始帧/修复不播放/同步场景范围/删除。"""

import bpy
from bpy.props import IntProperty, StringProperty, BoolProperty
from bpy.types import Operator


def asimp_objects(context):
    """场景中由本插件导入的平面(以场景对象顺序)。"""
    return [ob for ob in context.scene.objects if ob.get("asimp")]


def _get_tex_node(obj):
    try:
        for mat in obj.data.materials:
            if not mat or not mat.node_tree:
                continue
            for node in mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE':
                    return node
    except Exception:
        pass
    return None


class ASIMP_OT_select_plane(Operator):
    """Select this plane in the viewport"""
    bl_idname = "asimp.select_plane"
    bl_label = "Select Plane"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=0)

    def execute(self, context):
        obs = asimp_objects(context)
        if 0 <= self.index < len(obs):
            bpy.ops.object.select_all(action='DESELECT')
            obs[self.index].select_set(True)
            context.view_layer.objects.active = obs[self.index]
        return {'FINISHED'}


class ASIMP_OT_toggle_cyclic(Operator):
    """Toggle loop (cyclic) playback for this plane"""
    bl_idname = "asimp.toggle_cyclic"
    bl_label = "Toggle Loop"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=0)

    def execute(self, context):
        obs = asimp_objects(context)
        if 0 <= self.index < len(obs):
            tex = _get_tex_node(obs[self.index])
            if tex:
                tex.image_user.use_cyclic = not tex.image_user.use_cyclic
        return {'FINISHED'}


class ASIMP_OT_set_plane_start(Operator):
    """Move this plane's animation start to the current timeline frame"""
    bl_idname = "asimp.set_plane_start"
    bl_label = "Start at Current Frame"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=0)

    def execute(self, context):
        obs = asimp_objects(context)
        if 0 <= self.index < len(obs):
            obj = obs[self.index]
            tex = _get_tex_node(obj)
            if tex:
                frame = context.scene.frame_current
                old_start = tex.image_user.frame_start
                delta = frame - old_start
                tex.image_user.frame_start = frame
                # 序列: 偏移跟着改, 保持"首帧文件编号"映射不变;
                # 视频: 索引 = 帧 - frame_start + frame_offset, offset 必须保持 0,
                #       否则(旧实现)会得到负偏移, 视频被冻结在首帧。
                if tex.image is None or tex.image.source != 'MOVIE':
                    tex.image_user.frame_offset -= delta
                info = obj.get("asimp")
                if info is not None:
                    try:
                        info["start"] = frame
                    except Exception:
                        pass
        return {'FINISHED'}


class ASIMP_OT_fix_refresh(Operator):
    """Fix a plane that does not animate: re-read files and force auto refresh"""
    bl_idname = "asimp.fix_refresh"
    bl_label = "Fix Not Animating"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=-1, description="-1 = all planes")

    def execute(self, context):
        obs = asimp_objects(context)
        targets = obs if self.index < 0 else [obs[self.index]] if self.index < len(obs) else []
        fixed = 0
        for obj in targets:
            tex = _get_tex_node(obj)
            if not tex or not tex.image:
                continue
            iu = tex.image_user
            iu.use_auto_refresh = True
            try:
                tex.image.reload()
            except Exception:
                pass
            try:
                tex.image.update()
            except Exception:
                pass
            # 触发一次视图更新
            context.view_layer.update()
            fixed += 1
        self.report({'INFO'}, "Refreshed %d plane(s)" % fixed)
        return {'FINISHED'}


class ASIMP_OT_sync_scene_range(Operator):
    """Set the scene frame range to this plane's animation range"""
    bl_idname = "asimp.sync_scene_range"
    bl_label = "Set Scene Range"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=0)

    def execute(self, context):
        obs = asimp_objects(context)
        if 0 <= self.index < len(obs):
            info = obs[self.index].get("asimp")
            if info is not None:
                try:
                    start = int(info.get("start", 1) if isinstance(info, dict) else info["start"])
                    frames = int(info.get("frames", 1) if isinstance(info, dict) else info["frames"])
                except Exception:
                    start, frames = 1, 1
                if hasattr(context.scene, "frame_start"):
                    context.scene.frame_start = start
                    context.scene.frame_end = start + frames - 1
                else:
                    context.scene.render.frame_start = start
                    context.scene.render.frame_end = start + frames - 1
        return {'FINISHED'}


class ASIMP_OT_remove_plane(Operator):
    """Delete the plane and its (unused) image/material data"""
    bl_idname = "asimp.remove_plane"
    bl_label = "Remove Plane"
    bl_options = {'REGISTER', 'UNDO'}

    index: IntProperty(default=0)

    def execute(self, context):
        obs = asimp_objects(context)
        if 0 <= self.index < len(obs):
            obj = obs[self.index]
            mats = list(obj.data.materials)
            imgs = []
            for mat in mats:
                if mat and mat.node_tree:
                    for node in mat.node_tree.nodes:
                        if node.type == 'TEX_IMAGE' and node.image:
                            imgs.append(node.image)
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data.users == 0:
                bpy.data.meshes.remove(data)
            for mat in mats:
                if mat.users == 0:
                    bpy.data.materials.remove(mat)
            for img in imgs:
                if img.users == 0 and not img.use_fake_user:
                    bpy.data.images.remove(img)
        return {'FINISHED'}


CLASSES = (ASIMP_OT_select_plane, ASIMP_OT_toggle_cyclic, ASIMP_OT_set_plane_start,
           ASIMP_OT_fix_refresh, ASIMP_OT_sync_scene_range, ASIMP_OT_remove_plane)
