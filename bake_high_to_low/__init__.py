# -*- coding: utf-8 -*-
# 作者：晦冥
"""Blender 高低模烘焙工具 — 插件入口。"""

bl_info = {
    "name": "Blender 高低模烘焙工具",
    "author": "晦冥",
    "version": (2, 7, 8),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > Tool",
    "description": "高低模烘焙：双选自动判定、自动低模（Remesh+Decimate）、鼠标进度条",
    "category": "Bake",
}

from . import operators, panels, properties


def register():
    properties.register()
    operators.register()
    panels.register()


def unregister():
    panels.unregister()
    operators.unregister()
    properties.unregister()


if __name__ == "__main__":
    register()
