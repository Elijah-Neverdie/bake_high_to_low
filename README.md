# Blender 高低模自动烘焙工具

作者：晦冥 · 版本 2.3

将高模材质烘焙到低模 UV，导出带 PBR 贴图的 GLB / FBX / OBJ。提供：

1. **桌面版 EXE**（Tkinter GUI，后台调用本机 Blender）
2. **Blender 插件**（3D 视图 → 侧边栏 **Tool**）

## 目录结构

```
BlenderBakeTool/
├── bake_launcher_gui.py      # EXE 图形界面
├── bake_logic.py             # 烘焙核心（Blender --python 入口）
├── config.ini                # 默认配置
├── BlenderBakeTool.spec      # PyInstaller 单文件规格
├── build_exe.bat             # 一键打包
├── run.bat                   # 开发模式启动 GUI
├── requirements.txt
├── dist/                     # 打包输出 BlenderBakeTool.exe
└── blender_addon/
    └── bake_high_to_low/     # Blender 插件包
```

## 桌面版 EXE

### 运行

1. 安装 [Blender](https://www.blender.org/) 4.2+（需 Cycles）
2. 下载 Release 中的 `BlenderBakeTool.exe`，或自行打包
3. 打开 EXE → 设置页指定 `blender.exe` → 选择高低模 → 运行

### 自行打包（单文件）

```bat
pip install -r requirements.txt
build_exe.bat
```

生成：`dist\BlenderBakeTool.exe`（`bake_logic.py` 已打入包内）。

### 开发运行

```bat
run.bat
```

## Blender 插件

### 安装

1. 将 `blender_addon/bake_high_to_low` 文件夹打成 zip（zip 内根目录为 `bake_high_to_low/__init__.py`）
2. Blender → 编辑 → 偏好设置 → 插件 → 安装 → 选 zip
3. 启用「Blender 高低模烘焙工具」
4. 3D 视图按 **N** → **Tool** 标签

也可直接把 `bake_high_to_low` 文件夹复制到 Blender 的 `scripts/addons/`。

### 功能

- **文件路径** 或 **场景物体** 两种输入
- 分辨率 / 笼外扩 / 自适应采样 / 各贴图后缀
- 导出 GLB、FBX、OBJ；可选保留贴图与 ORM
- 批处理：文件夹 + 高/低关键字配对

## 烘焙说明

- 使用 Cycles Selected-to-Active
- 导入后会自动 **对齐高低模**（应用变换、匹配包围盒缩放与中心），避免 FBX/OBJ 轴向与位移导致烘焙失败
- 输出 ORM（AO / Roughness / Metallic）与独立 Albedo、Normal

## 许可证

按需使用；保留作者署名「晦冥」。
