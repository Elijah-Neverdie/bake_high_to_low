# -*- coding: utf-8 -*-
# 作者：晦冥
"""自动低模：Remesh(Sharp) + Decimate(平面)。"""
from __future__ import annotations

import math

import bpy


AUTO_REMESH_NAME = "BakeHTL_Remesh"
AUTO_DECIMATE_NAME = "BakeHTL_Decimate"


def mesh_face_count(obj) -> int:
    if obj is None or obj.type != "MESH" or obj.data is None:
        return 0
    return len(obj.data.polygons)


def selected_mesh_objects(context):
    return [o for o in context.selected_objects if o and o.type == "MESH"]


def assign_high_low_from_selection(context, props, log=None):
    """
    恰好选中 2 个网格时，按面数自动指定高模/低模。
    返回 (high, low, auto_assigned: bool) 或抛出说明性错误。
    """
    meshes = selected_mesh_objects(context)
    if len(meshes) == 2:
        a, b = meshes[0], meshes[1]
        fa, fb = mesh_face_count(a), mesh_face_count(b)
        if fa >= fb:
            high, low = a, b
        else:
            high, low = b, a
        props.high_object = high
        props.low_object = low
        if log:
            log(
                f"🎯 双选自动判定：高模={high.name}（{mesh_face_count(high)} 面），"
                f"低模={low.name}（{mesh_face_count(low)} 面）"
            )
        return high, low, True

    # 未双选时沿用面板指针
    high = props.high_object
    low = props.low_object
    if high and low and high != low and high.type == "MESH" and low.type == "MESH":
        return high, low, False
    return None, None, False


def remove_existing_auto_modifiers(obj):
    if obj is None:
        return
    for name in (AUTO_REMESH_NAME, AUTO_DECIMATE_NAME):
        mod = obj.modifiers.get(name)
        if mod:
            obj.modifiers.remove(mod)


def add_auto_low_modifiers(obj, *, octree_depth=7, merge_angle_deg=10.0, log=None):
    """
    为物体添加自动低模修改器：
    - Remesh：Sharp 模式，八叉树深度=细分级别（利于建筑硬边）
    - Decimate：平面模式，角度限制=合并角度（度）
      默认较小角度 + NORMAL/SHARP/SEAM/MATERIAL 划界，减少跨硬边大面
    """
    if obj is None or obj.type != "MESH":
        raise RuntimeError("自动低模需要网格物体")

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    remove_existing_auto_modifiers(obj)

    remesh = obj.modifiers.new(AUTO_REMESH_NAME, "REMESH")
    # Sharp 更利于建筑硬边；Smooth 会抹圆转角并鼓起表面，导致烘焙碎裂
    remesh.mode = "SHARP"
    remesh.octree_depth = int(octree_depth)
    try:
        remesh.scale = 0.9
    except Exception:
        pass
    try:
        remesh.use_remove_disconnected = True
    except Exception:
        pass
    try:
        remesh.threshold = 1.0
    except Exception:
        pass
    try:
        remesh.sharpness = 1.0
    except Exception:
        pass
    try:
        remesh.use_smooth_shade = False
    except Exception:
        pass

    decimate = obj.modifiers.new(AUTO_DECIMATE_NAME, "DECIMATE")
    decimate.decimate_type = "DISSOLVE"  # 平面
    decimate.angle_limit = math.radians(float(merge_angle_deg))
    try:
        # 多条件划界，避免溶解跨过硬边/缝
        decimate.delimit = {"NORMAL", "SHARP", "SEAM", "MATERIAL"}
    except Exception:
        try:
            decimate.delimit = {"NORMAL"}
        except Exception:
            pass
    try:
        decimate.use_dissolve_boundaries = False
    except Exception:
        pass

    if log:
        log(
            f"🧩 已为 {obj.name} 添加自动低模修改器："
            f"Remesh(SHARP) 细分级别={octree_depth}，"
            f"Decimate 合并角度={merge_angle_deg:.0f}°"
        )
    return remesh, decimate


def duplicate_as_low(high_obj, log=None):
    """复制高模作为低模物体（同位置，便于 Selected-to-Active）。"""
    bpy.ops.object.select_all(action="DESELECT")
    high_obj.select_set(True)
    bpy.context.view_layer.objects.active = high_obj
    bpy.ops.object.duplicate(linked=False)
    low = bpy.context.active_object
    low.name = f"{high_obj.name}_Low"
    # 清掉副本上可能残留的自动修改器名冲突
    remove_existing_auto_modifiers(low)
    if log:
        log(f"📄 已复制高模为低模: {low.name}")
    return low
