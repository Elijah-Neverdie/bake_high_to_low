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


class BakeHighToLowProperties(PropertyGroup):
    high_object: PointerProperty(
        name="高模物体",
        description="场景中的高模网格（也可双选网格后自动按面数判定）",
        type=bpy.types.Object,
        poll=lambda self, obj: obj.type == "MESH",
    )
    low_object: PointerProperty(
        name="低模物体",
        description="场景中的低模网格（也可双选网格后自动按面数判定）",
        type=bpy.types.Object,
        poll=lambda self, obj: obj.type == "MESH",
    )

    remesh_level: IntProperty(
        name="细分级别",
        description=(
            "Remesh（Sharp）八叉树深度 octree_depth。"
            "越大网格越细、面数越多；建筑硬边常用 6~9，默认 7"
        ),
        default=7,
        min=4,
        max=10,
    )
    merge_angle: FloatProperty(
        name="合并角度",
        description=(
            "Decimate 平面溶解 angle_limit（度）。"
            "越大合并越多、面数越少；过大易跨硬边成大面导致烘焙碎裂。默认 30，建议 10~30"
        ),
        default=30.0,
        min=2.0,
        max=45.0,
        precision=1,
    )

    resolution: EnumProperty(
        name="全局分辨率",
        description="烘焙贴图全局分辨率",
        items=_RES_ITEMS,
        default="2048",
    )
    cage_extrusion: FloatProperty(
        name="笼外扩",
        description="烘焙笼外扩距离（米）。关闭「自动笼外扩」时生效。过大易打穿薄壁导致碎裂；过小且未对齐会导致发黑",
        default=0.005,
        min=0.0,
        max=10.0,
        soft_max=0.2,
        precision=4,
    )
    align_objects: BoolProperty(
        name="烘焙前对齐高低模",
        description="Selected-to-Active 需要高低模世界空间重合。并排摆放对比时请开启；烘焙后会恢复高模原变换",
        default=True,
    )
    auto_cage: BoolProperty(
        name="自动笼外扩",
        description="按包围盒估算笼外扩（约 max边×1%，并限制不超过 min边×25%），避免打穿薄壁",
        default=True,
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

    is_baking: BoolProperty(name="正在烘焙", default=False)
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
        try:
            del bpy.types.Scene.bake_htl
        except Exception:
            pass
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
