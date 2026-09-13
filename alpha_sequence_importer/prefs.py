"""插件偏好。"""

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import AddonPreferences


def _on_translation_toggle(self, context):
    from . import translations
    translations.set_enabled(self.use_translations)


class ASIMP_Preferences(AddonPreferences):
    bl_idname = __package__

    ffprobe_path: StringProperty(
        name="ffprobe Path",
        subtype='FILE_PATH',
        description="Optional: path to ffprobe for precise video info (fps / alpha / codec). "
                    "Leave empty to auto-detect from PATH. Pure-Python probing works without it.",
        default="")
    use_translations: BoolProperty(
        name="Enable Chinese UI",
        default=True,
        description="Show Chinese translations for this add-on's interface (UI 语言: 中文/English)",
        update=_on_translation_toggle)

    def draw(self, context):
        layout = self.layout
        col = layout.column()
        col.prop(self, "ffprobe_path")
        col.prop(self, "use_translations")
        layout.separator()
        layout.label(text="Tip: WebM(VP9) / ProRes 4444 / QuickTime Animation keep transparency;",
                     icon='INFO')
        layout.label(text="H.264/H.265 MP4 do NOT support alpha.")


CLASSES = (ASIMP_Preferences,)
