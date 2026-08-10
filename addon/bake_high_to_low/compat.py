# -*- coding: utf-8 -*-
# 作者：晦冥
"""Blender 4.0+ / 5.x API 兼容辅助。"""
from __future__ import annotations

import bpy


def blender_version_tuple():
    return tuple(bpy.app.version[:3])


def is_blender_4_plus():
    return blender_version_tuple() >= (4, 0, 0)


def ensure_node_group_float_input(node_group, socket_name: str):
    """在 ShaderNodeTree 上确保存在名为 socket_name 的 float INPUT（4.0+ interface）。"""
    iface = getattr(node_group, "interface", None)
    if iface is None:
        # 极旧版本回退（3.x）：直接用 inputs.new
        if socket_name not in node_group.inputs:
            node_group.inputs.new("NodeSocketFloat", socket_name)
        return

    existing = None
    for item in iface.items_tree:
        if getattr(item, "name", None) == socket_name and getattr(item, "item_type", "") == "SOCKET":
            existing = item
            break
        # 部分版本 item_type 不同，仅比 name
        if getattr(item, "name", None) == socket_name and existing is None:
            existing = item

    if existing is None:
        iface.new_socket(socket_name, in_out="INPUT", socket_type="NodeSocketFloat")


def new_separate_color_node(nodes):
    """创建分离颜色节点：优先 SeparateColor（3.3+/4.x），否则 SeparateRGB。"""
    try:
        return nodes.new("ShaderNodeSeparateColor")
    except RuntimeError:
        return nodes.new("ShaderNodeSeparateRGB")


def set_image_colorspace(image, name: str):
    """安全设置颜色空间（不同版本枚举略有差异）。"""
    if image is None:
        return
    try:
        image.colorspace_settings.name = name
        return
    except Exception:
        pass
    # 常见别名回退
    aliases = {
        "Non-Color": ("Non-Color", "Non-Colour Data", "Linear", "Raw"),
        "sRGB": ("sRGB", "sRGB OETF"),
    }
    for cand in aliases.get(name, (name,)):
        try:
            image.colorspace_settings.name = cand
            return
        except Exception:
            continue


def safe_view_transform_candidates():
    """视口还原时的优先色管列表。"""
    return ("AgX", "Filmic", "Standard", "Raw")
