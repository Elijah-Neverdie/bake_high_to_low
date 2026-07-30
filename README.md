**Language:** [English](README.md) | [中文](README.zh-CN.md)

# Blender High-to-Low Bake Tool

Author: 晦冥 · Version 2.3

Bake high-poly materials onto low-poly UVs and export PBR-ready GLB / FBX / OBJ.

## Layout

```
.
├── README.md
├── run.bat                 # launch desktop GUI
├── src/                    # source code
│   ├── bake_launcher_gui.py
│   ├── bake_logic.py
│   └── requirements.txt
├── config/
│   └── config.ini          # default settings
└── addon/
    └── bake_high_to_low/   # Blender add-on
```

## Desktop app (Python)

1. Install [Python 3.10+](https://www.python.org/) (enable Tcl/Tk) and [Blender 4.2+](https://www.blender.org/)
2. (Optional) `pip install -r src/requirements.txt`
3. Double-click `run.bat` in the repo root
4. In **Settings**, point to your local `blender.exe`, pick high/low meshes, then run

## Blender add-on

1. Zip `addon/bake_high_to_low` (zip root must contain `__init__.py`)
2. Blender → Edit → Preferences → Add-ons → Install
3. After enabling: 3D Viewport → **N** → sidebar **Tool**

You can also copy `addon/bake_high_to_low` into Blender's `scripts/addons/`.

## Notes

- Baking uses Cycles Selected-to-Active and auto-aligns high/low meshes (FBX/OBJ offset, rotation, scale)
- Config lives at `config/config.ini` and can be edited from the GUI
- Release assets (EXE / add-on zip) are prebuilt; this repo keeps source only

## License

Use freely; keep author credit「晦冥」.
