**语言:** [English](README.md) | [中文](README.zh-CN.md)

# Blender 高低模自动烘焙工具

作者：晦冥 · 版本 2.3

将高模材质烘焙到低模 UV，导出带 PBR 贴图的 GLB / FBX / OBJ。

## 目录结构

```
.
├── README.md
├── run.bat                 # 启动桌面 GUI
├── src/                    # 源代码
│   ├── bake_launcher_gui.py
│   ├── bake_logic.py
│   └── requirements.txt
├── config/
│   └── config.ini          # 默认配置
└── addon/
    └── bake_high_to_low/   # Blender 插件
```

## 桌面版（Python）

1. 安装 [Python 3.10+](https://www.python.org/)（勾选 Tcl/Tk）与 [Blender 4.2+](https://www.blender.org/)
2. （可选）`pip install -r src/requirements.txt`
3. 双击根目录 `run.bat`
4. 在「设置」中指定本机 `blender.exe`，选择高低模后运行

## Blender 插件

1. 将 `addon/bake_high_to_low` 打成 zip（zip 内根目录含 `__init__.py`）
2. Blender → 编辑 → 偏好设置 → 插件 → 安装
3. 启用后：3D 视图按 **N** → 侧边栏 **Tool**

也可直接复制 `addon/bake_high_to_low` 到 Blender 的 `scripts/addons/`。

## 说明

- 烘焙使用 Cycles Selected-to-Active，并自动对齐高低模（处理 FBX/OBJ 位移、旋转、缩放差异）
- 配置文件位于 `config/config.ini`，运行后可在 GUI 中修改并写回
- Release 中的 EXE / 插件 zip 为预编译分发；本仓库只保留源码

## 许可证

按需使用；保留作者署名「晦冥」。
