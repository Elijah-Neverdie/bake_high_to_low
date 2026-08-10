**Language:** [English](README.md) | [中文](README.zh-CN.md)

# Blender High-to-Low Bake Tool

Author: 晦冥 · Desktop GUI **2.3** · Blender add-on **2.7.8**

Bake high-poly materials onto low-poly UVs and export PBR-ready GLB / FBX / OBJ.

## Branches

| Branch | Purpose |
|--------|---------|
| **main** | Full repo (GUI + add-on + docs) |
| **gui** | Python desktop GUI only |
| **addon** | Blender add-on only |

For AI / MCP batch control (button semantics, remesh/decimate params, CLI & operators):

→ **[docs/MCP_BATCH.md](docs/MCP_BATCH.md)** (Chinese, detailed)

## Layout (main)

```
.
├── README.md / README.zh-CN.md
├── run.bat
├── docs/MCP_BATCH.md
├── src/          # desktop GUI + bake_logic CLI
├── config/       # default config.ini
└── addon/bake_high_to_low/
```

## Actions (summary)

| Button | Meaning | Typical input |
|--------|---------|---------------|
| **自动低模** (Auto Low) | Remesh(Sharp)+Decimate(Planar) only, no bake | 1 high mesh |
| **烘培低模** (Bake Low) | Auto-generate low, then bake PBR | 1 high mesh |
| **烘培材质** (Bake Materials) | Bake maps onto existing low (formerly “Start Bake”) | high + low |

| UI param | Config key | Blender meaning | User meaning |
|----------|------------|-----------------|--------------|
| 细分级别 | `remesh_level` | Remesh Sharp `octree_depth` | Higher → finer / more faces (default 7) |
| 合并角度 | `merge_angle` | Decimate Planar `angle_limit` (°) | Higher → more merge / fewer faces (default 30) |

## Desktop app

1. Install Python 3.10+ (Tcl/Tk) and Blender 4.2+
2. Optional: `pip install -r src/requirements.txt`
3. Double-click `run.bat`
4. Set `blender.exe` under Settings, then run

## Blender add-on

Zip `addon/bake_high_to_low` (or use the **addon** branch folder) → Preferences → Add-ons → Install → sidebar **Tool**.

## License

Free to use; keep author credit「晦冥」.
