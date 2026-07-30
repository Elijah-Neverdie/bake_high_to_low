# -*- mode: python ; coding: utf-8 -*-
# 单文件打包：GUI + bake_logic.py + 默认 config.ini

a = Analysis(
    ['bake_launcher_gui.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('bake_logic.py', '.'),
        ('config.ini', '.'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='BlenderBakeTool',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
