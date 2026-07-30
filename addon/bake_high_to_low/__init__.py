# -*- coding: utf-8 -*-
# 作者：晦冥
"""Blender 高低模烘焙工具 — 插件入口。"""

bl_info = {
    "name": "Blender 高低模烘焙工具",
    "author": "晦冥",
    "version": (2, 3, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > Tool",
    "description": "高低模贴图烘焙：支持文件路径 / 场景物体、多格式导出与批处理",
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
