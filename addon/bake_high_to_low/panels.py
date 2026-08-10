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

        box = layout.box()
        box.label(text="模型拾取", icon="MESH_DATA")
        box.label(text="提示：同时选中两个网格可自动判定高低模", icon="INFO")
        box.prop(props, "high_object", text="高模")
        box.prop(props, "low_object", text="低模")

        # 显示当前选中面数提示
        meshes = [o for o in context.selected_objects if o and o.type == "MESH"]
        n_mesh = len(meshes)
        if n_mesh == 2:
            a, b = meshes[0], meshes[1]
            fa, fb = len(a.data.polygons), len(b.data.polygons)
            tip = box.column(align=True)
            tip.label(text=f"已选 2 个：{a.name}({fa}面) / {b.name}({fb}面)")
            hi = a.name if fa >= fb else b.name
            lo = b.name if fa >= fb else a.name
            tip.label(text=f"将判定 高={hi}  低={lo}")
        elif n_mesh == 1:
            m = meshes[0]
            box.label(text=f"已选 1 个：{m.name}（{len(m.data.polygons)}面）→ 可用自动/烘培低模")

        # 单选：自动低模 / 烘培低模；双选：烘培材质
        can_low_ops = (not props.is_baking) and n_mesh == 1
        can_bake_mat = (not props.is_baking) and n_mesh == 2

        auto_box = layout.box()
        auto_box.label(text="自动低模", icon="MOD_REMESH")
        auto_box.prop(props, "remesh_level")
        auto_box.prop(props, "merge_angle")
        col = auto_box.column(align=True)
        col.enabled = can_low_ops
        col.operator("bake_htl.auto_low", icon="MOD_DECIM")
        col.separator()
        col.scale_y = 1.3
        col.operator("bake_htl.bake_low", icon="RENDER_STILL")

        col = layout.column(align=True)
        col.enabled = can_bake_mat
        col.scale_y = 1.2
        col.operator("bake_htl.run", icon="TEXTURE")

        if props.is_baking:
            layout.label(text="烘焙进行中…（见鼠标旁进度）", icon="TIME")
        elif props.progress_text:
            layout.label(text=props.progress_text)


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
        box.prop(props, "align_objects")
        box.prop(props, "auto_cage")
        row = box.row()
        row.enabled = not props.auto_cage
        row.prop(props, "cage_extrusion")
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

        text = props.log_text or "（暂无日志）"
        box = layout.box()
        lines = text.splitlines()[-40:]
        col = box.column(align=True)
        for line in lines:
            col.label(text=line[:120])


CLASSES = (
    BAKE_PT_main,
    BAKE_PT_settings,
    BAKE_PT_log,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
