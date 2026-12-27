"""主导入操作符: 文件浏览器多选 / 单文件 / 文件夹扫描 三种入口。

注意: Blender 2.8+ 要求属性以"类注解"形式声明, 不能动态塞进类字典。
"""

import os
import bpy
from bpy.props import (
    BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
    IntProperty, StringProperty,
)
from bpy.types import Operator, OperatorFileListElement
from bpy_extras.io_utils import ImportHelper

from ..core import importer
from ..core.consts import FILTER_GLOB
from ..core import seqscan


class ASIMP_Options:
    """导入选项(以注解形式声明, 供操作符与重做面板使用)。"""

    source_mode: EnumProperty(
        name="Source", default='SELECTED',
        items=(('SELECTED', "Selected Files",
                "Import the files selected in the browser (sequences are auto-grouped)"),
               ('FOLDER', "Scan Folder",
                "Scan the whole folder and import every sequence/video found")))
    folder_import_stills: BoolProperty(
        name="Include Single Images", default=False,
        description="Folder mode: also import single images (not numbered sequences) as still planes")
    auto_expand_sequence: BoolProperty(
        name="Expand Single Frame to Sequence", default=True,
        description="When only one frame of a numbered sequence is selected, pull in its sibling frames "
                    "from the same folder instead of importing a static still")
    start_frame: IntProperty(
        name="Start Frame", default=1, min=-100000, soft_min=1,
        description="Timeline frame where frame #1 of the sequence/video starts")
    use_cyclic: BoolProperty(
        name="Loop (Cyclic)", default=False,
        description="Loop the animation when the playhead passes the last frame")
    sync_scene_range: BoolProperty(
        name="Extend Scene Frame Range", default=True,
        description="Expand the scene frame range to cover the imported media")
    sync_fps: BoolProperty(
        name="Sync Video FPS to Scene", default=True,
        description="Match the scene playback rate to the video's frame rate (auto-detected)")
    auto_offset: BoolProperty(
        name="Offset Multiple Planes", default=True,
        description="Place multiple imported planes side by side instead of stacking")
    orientation: EnumProperty(
        name="Orientation", default='STANDING',
        items=(('STANDING', "Standing (Face -Y)", "Upright card, facing the default front view"),
               ('FLOOR', "Floor (Face +Z)", "Lying on the ground plane"),
               ('CAMERA', "Facing Camera", "Orient to the active camera")))
    scale_mode: EnumProperty(
        name="Scale", default='WIDTH',
        items=(('WIDTH', "Fixed Width", "Use the width below; height follows the image aspect"),
               ('FIT_CAMERA', "Fit Camera View", "Scale to fill the active camera frame")))
    width: FloatProperty(
        name="Width", default=2.0, min=0.001, soft_min=0.1, unit='LENGTH',
        description="Plane width in Blender units (height follows aspect)")
    camera_distance: FloatProperty(
        name="Camera Distance", default=5.0, min=0.1,
        description="Distance from the camera where the plane is placed (Fit Camera mode)")
    fit_margin: FloatProperty(
        name="Fit Margin", default=1.0, min=0.01, max=2.0,
        description="1.0 fills the camera frame exactly")
    place_at: EnumProperty(
        name="Place At", default='CURSOR',
        items=(('CURSOR', "3D Cursor", "Place the plane at the 3D cursor"),
               ('ORIGIN', "World Origin", "Place the plane at the world origin")))
    material_preset: EnumProperty(
        name="Material", default='UNLIT',
        items=(('UNLIT', "Unlit (Emission)",
                "Show raw pixels, unaffected by light - best for overlays / matte footage"),
               ('PRINCIPLED', "Principled BSDF", "Physically shaded - reacts to scene lighting"),
               ('DIFFUSE', "Diffuse", "Simple matte shading")))
    interpolation: EnumProperty(
        name="Interpolation", default='Linear',
        items=(('Linear', "Linear", "Smooth - general photos/videos"),
               ('Closest', "Closest (Pixel Art)", "No smoothing - crisp pixels for pixel art"),
               ('Cubic', "Cubic", "Smoother upscale")))
    alpha_mode: EnumProperty(
        name="Alpha Mode", default='AUTO',
        items=(('AUTO', "Auto", "Straight for most formats; premultiplied for EXR/DPX"),
               ('STRAIGHT', "Straight", "Alpha stored as-is"),
               ('PREMUL', "Premultiplied", "Color is premultiplied by alpha")))
    only_camera: BoolProperty(
        name="Only Camera Rays", default=False,
        description="Transparent to shadows/reflections/GI - the plane is only visible to the camera")
    cast_shadow: BoolProperty(
        name="Cast Shadow", default=False,
        description="Let the plane cast shadows (off by default for overlay footage)")
    billboard: BoolProperty(
        name="Always Face Camera", default=False,
        description="Add a Track-To constraint so the plane always faces the active camera")
    relative_path: BoolProperty(
        name="Relative Path", default=True,
        description="Convert the image path to relative when possible")
    collection_name: StringProperty(
        name="Collection", default="Alpha Sequences",
        description="Planes are organized into this collection (empty = current collection)")
    add_to_sequencer: BoolProperty(
        name="Also Add Video to Sequencer", default=False,
        description="Additionally create a strip in the Video Sequence Editor (videos only)")
    keep_data: BoolProperty(
        name="Protect Data-blocks", default=False,
        description="Set Fake User on images/materials so they survive after the plane is deleted")
    force_reload: BoolProperty(
        name="Force Reload", default=False,
        description="Re-read files from disk even if the image data-block already exists")


def _opts_from_operator(op, context):
    opts = {k: getattr(op, k) for k in importer.DEFAULT_OPTIONS if hasattr(op, k)}
    opts["ffprobe_path"] = None
    opts["force_reload"] = op.force_reload
    opts["folder_import_stills"] = op.folder_import_stills
    try:
        # __package__ 在本模块里是 "alpha_sequence_importer.ops", 插件偏好注册键是顶层包名
        addon_id = __package__.partition('.')[0] or __package__
        prefs = context.preferences.addons.get(addon_id)
        if prefs is not None and prefs.preferences:
            opts["ffprobe_path"] = prefs.preferences.ffprobe_path or None
    except Exception:
        pass
    return opts


class ASIMP_OT_import_alpha_sequence(Operator, ImportHelper, ASIMP_Options):
    """Import transparent PNG sequences and alpha videos as animated planes that follow the timeline"""
    bl_idname = "asimp.import_alpha_sequence"
    bl_label = "Import Alpha Sequence / Transparent Video"
    bl_options = {'REGISTER', 'UNDO'}

    # ---- 文件浏览器 ----
    filepath: StringProperty(subtype='FILE_PATH')  # 来自 ImportHelper
    directory: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    files: CollectionProperty(type=OperatorFileListElement, options={'HIDDEN', 'SKIP_SAVE'})
    filter_glob: StringProperty(default=FILTER_GLOB, options={'HIDDEN'})
    filter_image: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    filter_movie: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        if not self.filepath and not self.files:
            context.window_manager.fileselect_add(self)
            return {'RUNNING_MODAL'}
        return self.execute(context)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "source_mode", text="")
        if self.source_mode == 'FOLDER':
            layout.prop(self, "folder_import_stills")
        else:
            layout.prop(self, "auto_expand_sequence")

        def section(label):
            box = layout.box()
            box.label(text=label)
            return box.column(align=True)

        c = section("Timeline")
        c.prop(self, "start_frame")
        c.prop(self, "use_cyclic")
        c.prop(self, "sync_scene_range")
        c.prop(self, "sync_fps")

        c = section("Placement")
        c.prop(self, "orientation")
        c.prop(self, "scale_mode")
        if self.scale_mode == 'WIDTH':
            c.prop(self, "width")
        else:
            c.prop(self, "camera_distance")
            c.prop(self, "fit_margin")
        c.prop(self, "place_at")
        c.prop(self, "billboard")
        c.prop(self, "auto_offset")

        c = section("Material & Display")
        c.prop(self, "material_preset")
        c.prop(self, "interpolation")
        c.prop(self, "alpha_mode")
        c.prop(self, "only_camera")
        c.prop(self, "cast_shadow")

        c = section("Advanced")
        c.prop(self, "collection_name")
        c.prop(self, "relative_path")
        c.prop(self, "add_to_sequencer")
        c.prop(self, "keep_data")
        c.prop(self, "force_reload")

    def execute(self, context):
        directory = bpy.path.abspath(self.directory or "")
        if not directory and self.filepath:
            directory = bpy.path.dirname(bpy.path.abspath(self.filepath))

        if self.source_mode == 'FOLDER':
            if not directory or not os.path.isdir(directory):
                self.report({'ERROR'}, "Folder mode needs a valid folder")
                return {'CANCELLED'}
            entries, notes = seqscan.scan_folder(
                directory, import_stills=self.folder_import_stills)
        else:
            names = [f.name for f in self.files]
            if not names and self.filepath:
                names = [os.path.basename(bpy.path.abspath(self.filepath))]
            if not names:
                self.report({'ERROR'}, "No files selected")
                return {'CANCELLED'}
            entries, notes = seqscan.entries_from_selection(
                directory, names, expand_single=self.auto_expand_sequence)

        if not entries:
            for _level, msg in notes:
                self.report({'WARNING'}, msg)
            self.report({'ERROR'}, "Nothing importable found")
            return {'CANCELLED'}

        opts = _opts_from_operator(self, context)
        report = importer.import_entries(context, entries, opts)

        if report.objects:
            self.report({'INFO'}, "Imported %d plane(s) from %d item(s)"
                        % (len(report.objects), len(entries)))
        for _level, msg in notes:
            self.report({'WARNING'}, msg)
        for w in report.warnings:
            self.report({'WARNING'}, w)
        for e in report.errors[:5]:
            self.report({'ERROR'}, e)
        if not report.objects:
            return {'CANCELLED'}
        return {'FINISHED'}


CLASSES = (ASIMP_OT_import_alpha_sequence,)
