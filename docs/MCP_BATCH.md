# MCP / AI 批处理控制说明

作者：晦冥 · 插件版本 2.7.8 · GUI 2.3

本文供 **Cursor / MCP / 自研 Agent** 调用本工具时使用：说明三个动作按钮的语义、减面参数含义，以及 CLI / Blender Operator 入口。

仓库分支：

| 分支 | 内容 |
|------|------|
| [`main`](../README.zh-CN.md) | 完整仓库（桌面 GUI + Blender 插件 + 本文档） |
| [`gui`](https://github.com/Elijah-Neverdie/bake_high_to_low/tree/gui) | 仅 Python 桌面 GUI（`src/`、`config/`、`run.bat`） |
| [`addon`](https://github.com/Elijah-Neverdie/bake_high_to_low/tree/addon) | 仅 Blender 插件（`bake_high_to_low/`） |

---

## 1. 三个按钮 = 三种任务模式

UI 文案可能写作「烘培」；代码与日志中「烘焙 / 烘培」同义。  
「烘培材质」即旧版「开始烘焙 / 运行」。

### 1.1 自动低模

| 项目 | 说明 |
|------|------|
| **用户意图** | 只生成低模拓扑，**不烘焙贴图** |
| **何时可用（插件）** | 恰好选中 **1** 个网格 |
| **何时可用（GUI）** | 单文件模式且只填了有效 **高模**（低模路径为空或不存在） |
| **Blender Operator** | `bpy.ops.bake_htl.auto_low()` |
| **GUI / CLI mode** | `auto_low` |
| **核心函数** | `add_auto_low_modifiers()` → Remesh(SHARP) + Decimate(DISSOLVE) |
| **插件行为** | 在选中物体上**添加修改器**（不应用），可继续手调 |
| **GUI 行为** | 后台 Blender：复制高模 → 加修改器 → **应用** → 导出 `*_Low.fbx` 等 |

伪代码：

```text
input: high_mesh, remesh_level, merge_angle
low = duplicate(high)                 # GUI；插件可直接改原物体
add Remesh(mode=SHARP, octree_depth=remesh_level)
add Decimate(type=DISSOLVE, angle_limit=merge_angle°)
# 插件：停在这里（可调参）
# GUI：apply modifiers → export low mesh
```

### 1.2 烘培低模

| 项目 | 说明 |
|------|------|
| **用户意图** | **没有可用低模时**：自动生成低模，再立刻烘材质 |
| **何时可用（插件）** | 恰好选中 **1** 个高模网格 |
| **何时可用（GUI）** | 单文件模式且只有高模（无有效低模路径） |
| **Blender Operator** | `bpy.ops.bake_htl.bake_low()` |
| **GUI / CLI mode** | `bake_low` |
| **流程** | `duplicate_as_low` → `add_auto_low_modifiers` →（应用）→ 转入「烘培材质」 |

注意：

- **已有高低模时不要用此按钮**（插件/GUI 会禁用）。请用「烘培材质」。
- CLI 若传入已存在的 `low` 路径，会**跳过 Remesh**，只用该低模烘焙（兼容旧脚本）。

### 1.3 烘培材质（原「开始烘焙」）

| 项目 | 说明 |
|------|------|
| **用户意图** | 已有高模 + 低模，只做 **PBR 贴图烘焙**（不减面） |
| **何时可用（插件）** | 恰好选中 **2** 个网格（按面数自动判高低模） |
| **何时可用（GUI）** | 高低模路径均有效；批处理页也可 |
| **Blender Operator** | `bpy.ops.bake_htl.run()` → 预处理后 `bake_htl.run_exec` |
| **GUI / CLI mode** | `bake`（默认） |
| **核心函数** | `bake_core.run_bake(...)` / `bake_logic.run_bake(...)` |

流程要点：

1. 可选：对齐高模到低模（Selected-to-Active 需要重合）
2. 低模预处理：应用已有修改器、无 UV 则 Smart Project（**不**再强制三角化 n-gon）
3. Cycles 烘焙：基础色 / 法线 / 金属度 / 粗糙度 / AO
4. 打包贴图并赋给低模材质；GUI 可再导出 GLB/FBX/OBJ

---

## 2. 减面参数：细分级别 & 合并角度

二者**只影响「自动低模 / 烘培低模」**；「烘培材质」忽略它们。

### 2.1 细分级别 `remesh_level`

| 项目 | 值 |
|------|-----|
| **配置键** | `[bake_global] remesh_level` |
| **插件属性** | `scene.bake_htl.remesh_level`（Int 4~10，默认 **7**） |
| **Blender 原始含义** | `Modifier.Remesh.octree_depth`（Remesh → Sharp → Octree Depth） |
| **本工具用法** | Remesh **Sharp** 模式的八叉树深度 |

对用户（减面 / 精细程度）的含义：

- **越大 → 网格越密、细节越多、面数越高、越慢**
- **越小 → 越粗糙、面数越低**
- Remesh 按物体**包围盒**剖分：同样深度下，物体尺寸越大，绝对面数通常越多
- 经验（建筑硬边）：`6` 较粗，`7` 默认，`8~9` 更精细，`10` 很重

AI 批处理建议：

```text
先用 remesh_level=7 试跑 → 看导出低模面数
面太少/糊：+1；面太多/太慢：-1
```

### 2.2 合并角度 `merge_angle`

| 项目 | 值 |
|------|-----|
| **配置键** | `[bake_global] merge_angle`（度） |
| **插件属性** | `scene.bake_htl.merge_angle`（Float 2~45，默认 **30**） |
| **Blender 原始含义** | `modifier.Decimate.angle_limit`（Decimate → Planar → Angle Limit） |
| **本工具用法** | Decimate **平面溶解（DISSOLVE）** 的角度阈值（内部转弧度） |

对用户的含义：

- **越大 → 共面合并越狠 → 面数越少**（n-gon 更大）
- **越小 → 保留越多折角 → 面数越高**
- **过大（如 >35°）** 易把硬边两侧溶成一张大面 → 法线烘焙易「碎裂 / 花」
- 经验：硬边建筑 `10~20`；整体块面可到 `30`；慎用 `40+`

划界（插件/GUI 默认）：`NORMAL + SHARP + SEAM + MATERIAL`，减少跨硬边溶解。

### 2.3 参数组合直觉

| remesh_level | merge_angle | 典型效果 |
|--------------|-------------|----------|
| 6 | 30 | 更低面、更快，细节弱 |
| 7 | 30 | 默认平衡 |
| 9 | 30 | 细节高；面数明显高于 7 |
| 7 | 10 | 同 Remesh 下保留更多折边，面数偏高 |
| 9 | 10 | 高细节 + 少合并 = 面数最高档之一 |

面数统计注意：Decimate 平面结果含 **n-gon**；视口「面数」按多边形计数。导出 FBX 后顶点可能因平滑组拆分而增多，属正常。

---

## 3. 桌面 GUI / CLI（`gui` 分支与 `main` 的 `src/`）

依赖：本机安装 Blender 4.2+，在配置或 GUI「设置」中指定 `blender.exe`。

### 3.1 配置文件

查找顺序：

1. `src/config.ini`（若存在）
2. `config/config.ini`（仓库默认）

关键键：

```ini
[bake_global]
resolution = 2048
remesh_level = 7
merge_angle = 30
cage_extrusion = 0.005
auto_cage = True
align_objects = True
margin = 8

[blender]
exe_path = C:\Path\To\blender.exe
```

### 3.2 CLI 调用格式

```bat
blender.exe --background --python src\bake_logic.py -- MODE ARGS...
```

#### `auto_low` — 自动低模

```bat
blender --background --python src\bake_logic.py -- auto_low HIGH_PATH OUT_LOW [glb,fbx,obj]
```

- `OUT_LOW`：如 `D:\out\foo_Low.fbx`
- 格式串默认 `0,1,0`（仅 FBX）；`1,1,0` = GLB+FBX

#### `bake_low` — 烘培低模

```bat
blender --background --python src\bake_logic.py -- bake_low HIGH_PATH LOW_OR_- OUT_BASE SAVE_TEMP SAVE_COMP SAVE_SEP FORMAT
```

- `LOW_OR_-`：已有低模路径；没有则写 `-`
- `OUT_BASE`：无扩展名输出基名
- `SAVE_*`：`0/1`
- `FORMAT`：`glb,fbx,obj` 如 `1,0,0`

#### `bake` — 烘培材质

```bat
blender --background --python src\bake_logic.py -- bake HIGH_PATH LOW_PATH OUT_BASE SAVE_TEMP SAVE_COMP SAVE_SEP FORMAT
```

### 3.3 Agent 批处理伪代码

```python
# 仅高模：先减面再烘焙
run("bake_low", high=p, low="-", out=out_base, remesh_level=7, merge_angle=30)

# 已有高低模：只烘材质
run("bake", high=high, low=low, out=out_base)

# 只要低模网格
run("auto_low", high=p, out_low=p.with_name(p.stem + "_Low.fbx"))
```

改 `remesh_level` / `merge_angle`：写入 `config/config.ini` 的 `[bake_global]` 后启动 Blender（CLI 从该配置读取）。

---

## 4. Blender 插件（`addon` 分支）

安装：将 `bake_high_to_low` 文件夹放入 `scripts/addons/` 并启用。  
面板：3D 视图 → **N** → **Tool** →「高低模烘焙」。

### 4.1 MCP 推荐调用

```python
import bpy

props = bpy.context.scene.bake_htl
props.remesh_level = 7          # 细分级别
props.merge_angle = 30.0        # 合并角度（度）
props.resolution = "2048"
props.align_objects = True
props.auto_cage = True

# 自动低模：先只选中 1 个高模
bpy.ops.object.select_all(action="DESELECT")
high = bpy.data.objects["MyHigh"]
high.select_set(True)
bpy.context.view_layer.objects.active = high
bpy.ops.bake_htl.auto_low()

# 烘培低模：1 个高模
bpy.ops.bake_htl.bake_low()     # invoke；会生成低模并进入烘焙

# 烘培材质：选中高+低两个网格
bpy.ops.object.select_all(action="DESELECT")
high.select_set(True)
low.select_set(True)
bpy.context.view_layer.objects.active = low
bpy.ops.bake_htl.run("INVOKE_DEFAULT")
```

### 4.2 Operator 一览

| bl_idname | 标签 | poll |
|-----------|------|------|
| `bake_htl.auto_low` | 自动低模 | 选中 1 网格且未在烘焙 |
| `bake_htl.bake_low` | 烘培低模 | 选中 1 网格且未在烘焙 |
| `bake_htl.run` | 烘培材质 | 选中 2 网格且未在烘焙 |
| `bake_htl.run_exec` | （内部）执行烘焙模态 | 由 `run` / 确认框拉起 |

相关模块：

- `auto_low.add_auto_low_modifiers` — Remesh + Decimate
- `mesh_prep.prepare_low_mesh` — 应用修改器 / UV
- `bake_core.run_bake` — Cycles 烘焙主流程

### 4.3 场景属性（供 Agent 读写）

```text
scene.bake_htl.high_object
scene.bake_htl.low_object
scene.bake_htl.remesh_level      # int 4..10
scene.bake_htl.merge_angle       # float degrees
scene.bake_htl.resolution        # enum "256".."8192"
scene.bake_htl.align_objects
scene.bake_htl.auto_cage
scene.bake_htl.cage_extrusion
scene.bake_htl.is_baking
scene.bake_htl.log_text
```

---

## 5. 选择规则速查（插件与 GUI 对齐）

| 输入状态 | 自动低模 | 烘培低模 | 烘培材质 |
|----------|----------|----------|----------|
| 0 个网格 / 无高模 | 禁用 | 禁用 | 禁用 |
| 仅 1 高模 | ✅ | ✅ | 禁用 |
| 高模 + 低模 | 禁用 | 禁用 | ✅ |

批处理（GUI）：仅「烘培材质」类任务（成对高低模）。

---

## 6. 常见误区

1. **GUI 面数远高于视口修改器**：旧版会在应用后强制三角化 n-gon；≥2.3 / 插件 ≥2.7.7 已取消，面数应接近视口评估值。  
2. **有低模仍点「烘培低模」**：会重新 Remesh，毁掉手调拓扑。请用「烘培材质」。  
3. **Remesh 深度相同但面数不同**：物体世界尺寸 / 未应用缩放不同 → 八叉树绝对分辨率不同。  
4. **合并角过大导致烘焙碎**：先降 `merge_angle` 到 10~20，而不是盲目加笼外扩。

---

## 7. 版本

- Blender 插件 `bl_info.version`：**2.7.8**
- 桌面 GUI 线：**2.3**（与 `bake_logic.py` 同目录迭代）
