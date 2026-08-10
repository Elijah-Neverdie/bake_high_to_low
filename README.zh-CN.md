**语言:** [English](README.md) | [中文](README.zh-CN.md)

# Blender 高低模自动烘焙工具

作者：晦冥 · 桌面 GUI **2.3** · Blender 插件 **2.7.8**

将高模材质烘焙到低模 UV，导出带 PBR 贴图的 GLB / FBX / OBJ。

## 仓库分支

| 分支 | 用途 |
|------|------|
| **main** | 完整源码（GUI + 插件 + 文档） |
| **gui** | 仅 Python 桌面 GUI，便于独立打包 / MCP CLI 批处理 |
| **addon** | 仅 Blender 内置插件，便于安装与 MCP `bpy.ops` 调用 |

面向 AI / MCP 的按钮语义、减面参数与批处理接口见：

→ **[docs/MCP_BATCH.md](docs/MCP_BATCH.md)**

## 目录结构（main）

```
.
├── README.md / README.zh-CN.md
├── run.bat                 # 启动桌面 GUI
├── docs/
│   └── MCP_BATCH.md        # 按钮 / 参数 / CLI / Operator 说明
├── src/                    # 桌面 GUI + bake_logic
│   ├── bake_launcher_gui.py
│   ├── bake_logic.py
│   └── requirements.txt
├── config/
│   └── config.ini          # 默认配置（含 remesh_level / merge_angle）
└── addon/
    └── bake_high_to_low/   # Blender 插件
```

## 三个动作按钮（摘要）

| 按钮 | 含义 | 典型输入 |
|------|------|----------|
| **自动低模** | 只减面：Remesh(Sharp)+Decimate(平面)，不烘焙 | 1 个高模 |
| **烘培低模** | 自动生成低模后立刻烘 PBR | 1 个高模 |
| **烘培材质** | 已有高低模，只烘焙贴图（旧称「开始烘焙」） | 高模 + 低模 |

### 减面参数

| UI 名称 | 配置键 | Blender 原始含义 | 对用户 |
|---------|--------|------------------|--------|
| **细分级别** | `remesh_level` | Remesh Sharp → `octree_depth` | 越大越精细、面数越高（默认 7） |
| **合并角度** | `merge_angle` | Decimate Planar → `angle_limit`（度） | 越大合并越多、面数越低（默认 30；过大易跨硬边） |

完整说明与伪代码见 [docs/MCP_BATCH.md](docs/MCP_BATCH.md)。

## 桌面版（Python）

1. 安装 [Python 3.10+](https://www.python.org/)（勾选 Tcl/Tk）与 [Blender 4.2+](https://www.blender.org/)
2. （可选）`pip install -r src/requirements.txt`
3. 双击根目录 `run.bat`
4. 在「设置」中指定本机 `blender.exe`，选择高低模后运行

也可检出 **gui** 分支后同样使用 `run.bat`。

### CLI 批处理示例

```bat
blender.exe --background --python src\bake_logic.py -- auto_low D:\hi.fbx D:\hi_Low.fbx 0,1,0
blender.exe --background --python src\bake_logic.py -- bake_low D:\hi.fbx - D:\out\hi_baked 1 1 0 1,0,0
blender.exe --background --python src\bake_logic.py -- bake D:\hi.fbx D:\lo.fbx D:\out\hi_baked 1 1 0 1,0,0
```

`remesh_level` / `merge_angle` 从 `config/config.ini` 的 `[bake_global]` 读取。

## Blender 插件

1. 将 `addon/bake_high_to_low` 打成 zip（zip 内根目录含 `__init__.py`），或直接使用 **addon** 分支根目录的 `bake_high_to_low/`
2. Blender → 编辑 → 偏好设置 → 插件 → 安装
3. 启用后：3D 视图按 **N** → 侧边栏 **Tool**

MCP 示例：

```python
bpy.context.scene.bake_htl.remesh_level = 7
bpy.context.scene.bake_htl.merge_angle = 30
bpy.ops.bake_htl.auto_low()   # 需选中 1 网格
bpy.ops.bake_htl.run()        # 需选中 2 网格
```

## 说明

- 烘焙使用 Cycles Selected-to-Active，并自动对齐高低模（处理 FBX/OBJ 位移、旋转、缩放差异）
- 应用自动低模后**不再强制三角化 n-gon**，面数与视口修改器评估一致
- Release 中的 EXE / 插件 zip 为预编译分发；本仓库以源码为主

## 许可证

按需使用；保留作者署名「晦冥」。
