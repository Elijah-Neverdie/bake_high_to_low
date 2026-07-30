# -*- coding: utf-8 -*-
# 作者：晦冥
import bpy
from bpy.types import Panel


class BAKE_PT_main(Panel):
    bl_label = "高低模烘焙"
    bl_idname = "BAKE_PT_htl_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Tool"

    def draw(self, context):
        layout = self.layout
        props = context.scene.bake_htl

        layout.prop(props, "source_mode", expand=True)

        box = layout.box()
        if props.source_mode == "FILE":
            box.label(text="文件路径", icon="FILE_FOLDER")
            row = box.row(align=True)
            row.prop(props, "high_path", text="高模")
            row.operator("bake_htl.browse_high", text="", icon="FILEBROWSER")

            row = box.row(align=True)
            row.prop(props, "low_path", text="低模")
            row.operator("bake_htl.browse_low", text="", icon="FILEBROWSER")

            row = box.row(align=True)
            row.prop(props, "output_path", text="输出")
            row.operator("bake_htl.browse_output", text="", icon="FILE_TICK")
        else:
            box.label(text="场景物体", icon="MESH_DATA")
            row = box.row(align=True)
            row.prop(props, "high_object", text="高模")
            row.operator("bake_htl.set_high_from_selection", text="", icon="EYEDROPPER")

            row = box.row(align=True)
            row.prop(props, "low_object", text="低模")
            row.operator("bake_htl.set_low_from_selection", text="", icon="EYEDROPPER")

            row = box.row(align=True)
            row.prop(props, "scene_output_path", text="输出")
            row.operator("bake_htl.browse_output", text="", icon="FILE_TICK")

        # 输出格式
        fmt = layout.box()
        fmt.label(text="输出格式")
        row = fmt.row(align=True)
        row.prop(props, "export_glb", toggle=True)
        row.prop(props, "export_fbx", toggle=True)
        row.prop(props, "export_obj", toggle=True)

        keep = layout.box()
        keep.label(text="贴图保留")
        keep.prop(props, "save_temp_images")
        col = keep.column()
        col.enabled = props.save_temp_images
        col.prop(props, "save_composite")
        col.prop(props, "save_separate")

        # 运行
        col = layout.column(align=True)
        col.enabled = not props.is_baking
        col.scale_y = 1.4
        col.operator("bake_htl.run", icon="RENDER_STILL")

        # 进度
        prog = layout.box()
        prog.label(text="进度")
        row = prog.row()
        row.prop(props, "progress", text="", slider=True)
        if props.progress_text:
            prog.label(text=props.progress_text)
        if props.is_baking:
            prog.label(text="烘焙进行中…", icon="TIME")


class BAKE_PT_settings(Panel):
    bl_label = "烘焙参数"
    bl_idname = "BAKE_PT_htl_settings"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Tool"
    bl_parent_id = "BAKE_PT_htl_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        props = context.scene.bake_htl

        box = layout.box()
        box.label(text="全局设置")
        row = box.row(align=True)
        row.prop(props, "resolution", text="分辨率")
        row.operator("bake_htl.apply_global_resolution", text="全局应用")
        box.prop(props, "cage_extrusion")
        box.prop(props, "use_adaptive_sampling")
        row = box.row()
        row.enabled = props.use_adaptive_sampling
        row.prop(props, "adaptive_threshold")

        maps = (
            ("基础色", "color_resolution", "color_suffix"),
            ("法线", "normal_resolution", "normal_suffix"),
            ("金属度", "metal_resolution", "metal_suffix"),
            ("粗糙度", "rough_resolution", "rough_suffix"),
            ("AO", "ao_resolution", "ao_suffix"),
        )
        box = layout.box()
        box.label(text="各贴图分辨率 / 后缀")
        for label, res_attr, suf_attr in maps:
            row = box.row(align=True)
            row.label(text=label)
            row.prop(props, res_attr, text="")
            row.prop(props, suf_attr, text="")


class BAKE_PT_batch(Panel):
    bl_label = "批处理"
    bl_idname = "BAKE_PT_htl_batch"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Tool"
    bl_parent_id = "BAKE_PT_htl_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        props = context.scene.bake_htl

        row = layout.row(align=True)
        row.prop(props, "batch_folder", text="")
        row.operator("bake_htl.browse_batch_folder", text="", icon="FILE_FOLDER")

        layout.prop(props, "high_keywords")
        layout.prop(props, "low_keywords")

        col = layout.column()
        col.enabled = not props.is_baking
        col.operator("bake_htl.batch_run", icon="SEQ_SPLITVIEW")


class BAKE_PT_log(Panel):
    bl_label = "日志"
    bl_idname = "BAKE_PT_htl_log"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Tool"
    bl_parent_id = "BAKE_PT_htl_main"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        props = context.scene.bake_htl

        row = layout.row()
        row.operator("bake_htl.clear_log", icon="TRASH")

        # StringProperty 在面板中用多行显示有限；分段展示末尾日志
        text = props.log_text or "（暂无日志）"
        box = layout.box()
        lines = text.splitlines()[-40:]
        col = box.column(align=True)
        for line in lines:
            col.label(text=line[:120])


CLASSES = (
    BAKE_PT_main,
    BAKE_PT_settings,
    BAKE_PT_batch,
    BAKE_PT_log,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
