# -*- coding: utf-8 -*-
# 作者：晦冥
import configparser

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import PropertyGroup


_RES_ITEMS = (
    ("256", "256", ""),
    ("512", "512", ""),
    ("1024", "1024", ""),
    ("2048", "2048", ""),
    ("4096", "4096", ""),
    ("8192", "8192", ""),
)

_MAP_RES_ITEMS = (("0", "继承全局", ""),) + _RES_ITEMS


def _update_save_temp(self, context):
    if not self.save_temp_images:
        self.save_composite = False
        self.save_separate = False


class BakeHighToLowProperties(PropertyGroup):
    # ---- 模式 ----
    source_mode: EnumProperty(
        name="输入模式",
        description="选择高/低模来源",
        items=(
            ("FILE", "文件路径", "从磁盘文件导入高低模"),
            ("SCENE", "场景物体", "使用当前场景中的网格物体"),
        ),
        default="SCENE",
    )

    # ---- 文件路径模式 ----
    high_path: StringProperty(
        name="高模路径",
        description="高模模型文件路径",
        default="",
        subtype="FILE_PATH",
    )
    low_path: StringProperty(
        name="低模路径",
        description="低模模型文件路径",
        default="",
        subtype="FILE_PATH",
    )
    output_path: StringProperty(
        name="输出路径",
        description="输出文件基路径（不含扩展名）",
        default="",
        subtype="FILE_PATH",
    )

    # ---- 场景物体模式 ----
    high_object: PointerProperty(
        name="高模物体",
        description="场景中的高模网格",
        type=bpy.types.Object,
        poll=lambda self, obj: obj.type == "MESH",
    )
    low_object: PointerProperty(
        name="低模物体",
        description="场景中的低模网格",
        type=bpy.types.Object,
        poll=lambda self, obj: obj.type == "MESH",
    )
    scene_output_path: StringProperty(
        name="输出路径",
        description="场景物体模式的输出基路径（不含扩展名）",
        default="",
        subtype="FILE_PATH",
    )

    # ---- 全局烘焙设置 ----
    resolution: EnumProperty(
        name="全局分辨率",
        description="烘焙贴图全局分辨率",
        items=_RES_ITEMS,
        default="2048",
    )
    cage_extrusion: FloatProperty(
        name="笼外扩",
        description="烘焙笼外扩距离（米）",
        default=0.1,
        min=0.0,
        max=10.0,
        soft_max=1.0,
        precision=4,
    )
    use_adaptive_sampling: BoolProperty(
        name="自适应采样",
        description="启用自适应采样以提高效率",
        default=True,
    )
    adaptive_threshold: FloatProperty(
        name="自适应阈值",
        description="自适应采样阈值",
        default=0.01,
        min=0.0,
        max=1.0,
        soft_max=0.1,
        precision=4,
    )

    # ---- 各贴图分辨率 / 后缀 ----
    color_resolution: EnumProperty(
        name="基础色分辨率", items=_MAP_RES_ITEMS, default="0"
    )
    color_suffix: StringProperty(name="基础色后缀", default="Albedo")

    normal_resolution: EnumProperty(
        name="法线分辨率", items=_MAP_RES_ITEMS, default="0"
    )
    normal_suffix: StringProperty(name="法线后缀", default="Normal")

    metal_resolution: EnumProperty(
        name="金属度分辨率", items=_MAP_RES_ITEMS, default="0"
    )
    metal_suffix: StringProperty(name="金属度后缀", default="Metallic")

    rough_resolution: EnumProperty(
        name="粗糙度分辨率", items=_MAP_RES_ITEMS, default="0"
    )
    rough_suffix: StringProperty(name="粗糙度后缀", default="Roughness")

    ao_resolution: EnumProperty(
        name="AO 分辨率", items=_MAP_RES_ITEMS, default="0"
    )
    ao_suffix: StringProperty(name="AO 后缀", default="ao")

    # ---- 输出格式 ----
    export_glb: BoolProperty(name="GLB", default=True)
    export_fbx: BoolProperty(name="FBX", default=False)
    export_obj: BoolProperty(name="OBJ", default=False)

    # ---- 贴图保留 ----
    save_temp_images: BoolProperty(
        name="保留烘焙贴图",
        description="保留烘焙过程中生成的贴图文件",
        default=True,
        update=_update_save_temp,
    )
    save_composite: BoolProperty(
        name="保留混合贴图",
        description="保留 ORM（AO/Roughness/Metallic）混合贴图",
        default=True,
    )
    save_separate: BoolProperty(
        name="保留拆分贴图",
        description="单独保存各通道贴图",
        default=False,
    )

    # ---- 批处理（可选）----
    batch_folder: StringProperty(
        name="批处理文件夹",
        description="包含高低模配对文件的文件夹",
        default="",
        subtype="DIR_PATH",
    )
    high_keywords: StringProperty(
        name="高模关键字",
        description="用于识别高模文件名的关键字（逗号分隔）",
        default="h,high,hi",
    )
    low_keywords: StringProperty(
        name="低模关键字",
        description="用于识别低模文件名的关键字（逗号分隔）",
        default="l,low,lo",
    )

    # ---- 进度 / 日志 ----
    is_baking: BoolProperty(name="正在烘焙", default=False)
    progress: FloatProperty(
        name="进度",
        description="烘焙进度百分比",
        default=0.0,
        min=0.0,
        max=100.0,
        subtype="PERCENTAGE",
    )
    progress_text: StringProperty(name="进度文本", default="")
    log_text: StringProperty(
        name="日志",
        description="烘焙运行日志",
        default="",
    )


def build_config(props) -> configparser.ConfigParser:
    """从场景属性构建与独立工具兼容的 ConfigParser。"""
    config = configparser.ConfigParser()
    global_res = props.resolution

    config["bake_global"] = {
        "resolution": global_res,
        "cage_extrusion": str(props.cage_extrusion),
        "use_adaptive_sampling": str(bool(props.use_adaptive_sampling)),
        "adaptive_threshold": str(props.adaptive_threshold),
    }

    def _map_section(res_enum: str, suffix: str) -> dict:
        data = {"suffix": suffix or ""}
        if res_enum and res_enum != "0":
            data["resolution"] = res_enum
        else:
            data["resolution"] = global_res
        return data

    config["map_基础色"] = _map_section(props.color_resolution, props.color_suffix)
    config["map_法线"] = _map_section(props.normal_resolution, props.normal_suffix)
    config["map_金属度"] = _map_section(props.metal_resolution, props.metal_suffix)
    config["map_粗糙度"] = _map_section(props.rough_resolution, props.rough_suffix)
    config["map_AO"] = _map_section(props.ao_resolution, props.ao_suffix)

    config["batch_process"] = {
        "high_keywords": props.high_keywords,
        "low_keywords": props.low_keywords,
    }
    return config


def apply_global_resolution(props):
    """将全局分辨率应用到所有贴图。"""
    res = props.resolution
    props.color_resolution = res
    props.normal_resolution = res
    props.metal_resolution = res
    props.rough_resolution = res
    props.ao_resolution = res


CLASSES = (BakeHighToLowProperties,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.bake_htl = PointerProperty(type=BakeHighToLowProperties)


def unregister():
    if hasattr(bpy.types.Scene, "bake_htl"):
        del bpy.types.Scene.bake_htl
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
