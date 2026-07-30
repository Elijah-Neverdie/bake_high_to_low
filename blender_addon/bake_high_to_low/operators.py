# -*- coding: utf-8 -*-
# 作者：晦冥
import os
import traceback
from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import bake_core
from .properties import apply_global_resolution, build_config


_MESH_EXTS = {
    "*.glb",
    "*.gltf",
    "*.fbx",
    "*.obj",
    "*.blend",
    "*.dae",
    "*.abc",
    "*.ply",
    "*.stl",
}


def _props(context):
    return context.scene.bake_htl


def _append_log(props, msg: str, max_chars: int = 12000):
    line = str(msg).rstrip("\n")
    existing = props.log_text or ""
    text = (existing + ("\n" if existing else "") + line) if line else existing
    if len(text) > max_chars:
        text = text[-max_chars:]
    props.log_text = text


class BAKE_OT_browse_high(Operator, ImportHelper):
    bl_idname = "bake_htl.browse_high"
    bl_label = "选择高模文件"
    bl_description = "浏览选择高模模型文件"

    filter_glob: StringProperty(default=";".join(sorted(_MESH_EXTS)), options={"HIDDEN"})

    def execute(self, context):
        _props(context).high_path = self.filepath
        return {"FINISHED"}


class BAKE_OT_browse_low(Operator, ImportHelper):
    bl_idname = "bake_htl.browse_low"
    bl_label = "选择低模文件"
    bl_description = "浏览选择低模模型文件"

    filter_glob: StringProperty(default=";".join(sorted(_MESH_EXTS)), options={"HIDDEN"})

    def execute(self, context):
        _props(context).low_path = self.filepath
        return {"FINISHED"}


class BAKE_OT_browse_output(Operator, ExportHelper):
    bl_idname = "bake_htl.browse_output"
    bl_label = "选择输出路径"
    bl_description = "选择输出文件基路径（可不含扩展名）"
    filename_ext = ""

    filter_glob: StringProperty(default="*.*", options={"HIDDEN"})

    def execute(self, context):
        props = _props(context)
        path = self.filepath
        # 去掉用户可能带上的扩展名，作为 out_base
        stem = Path(path)
        if stem.suffix.lower() in {".glb", ".gltf", ".fbx", ".obj"}:
            path = str(stem.with_suffix(""))
        if props.source_mode == "SCENE":
            props.scene_output_path = path
        else:
            props.output_path = path
        return {"FINISHED"}


class BAKE_OT_browse_batch_folder(Operator):
    bl_idname = "bake_htl.browse_batch_folder"
    bl_label = "选择批处理文件夹"
    bl_description = "选择包含高低模配对的文件夹"

    directory: StringProperty(subtype="DIR_PATH")

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        _props(context).batch_folder = self.directory
        return {"FINISHED"}


class BAKE_OT_set_high_from_selection(Operator):
    bl_idname = "bake_htl.set_high_from_selection"
    bl_label = "选中设为高模"
    bl_description = "将当前活动网格物体设为高模"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = context.active_object
        if not obj or obj.type != "MESH":
            self.report({"ERROR"}, "请先选中一个网格物体作为高模")
            return {"CANCELLED"}
        _props(context).high_object = obj
        self.report({"INFO"}, f"高模: {obj.name}")
        return {"FINISHED"}


class BAKE_OT_set_low_from_selection(Operator):
    bl_idname = "bake_htl.set_low_from_selection"
    bl_label = "选中设为低模"
    bl_description = "将当前活动网格物体设为低模"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        obj = context.active_object
        if not obj or obj.type != "MESH":
            self.report({"ERROR"}, "请先选中一个网格物体作为低模")
            return {"CANCELLED"}
        _props(context).low_object = obj
        self.report({"INFO"}, f"低模: {obj.name}")
        return {"FINISHED"}


class BAKE_OT_apply_global_resolution(Operator):
    bl_idname = "bake_htl.apply_global_resolution"
    bl_label = "全局应用"
    bl_description = "将全局分辨率应用到所有贴图"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        apply_global_resolution(_props(context))
        self.report({"INFO"}, "已将全局分辨率应用到所有贴图")
        return {"FINISHED"}


class BAKE_OT_clear_log(Operator):
    bl_idname = "bake_htl.clear_log"
    bl_label = "清空日志"
    bl_description = "清空日志文本"

    def execute(self, context):
        props = _props(context)
        props.log_text = ""
        props.progress = 0.0
        props.progress_text = ""
        return {"FINISHED"}


def _validate_before_bake(props):
    if not (props.export_glb or props.export_fbx or props.export_obj):
        return "请至少勾选一种输出格式（GLB / FBX / OBJ）"

    if props.source_mode == "FILE":
        if not props.high_path or not os.path.isfile(bpy.path.abspath(props.high_path)):
            return "请指定有效的高模文件路径"
        if not props.low_path or not os.path.isfile(bpy.path.abspath(props.low_path)):
            return "请指定有效的低模文件路径"
        if not props.output_path:
            return "请指定输出路径"
    else:
        if not props.high_object or props.high_object.type != "MESH":
            return "请选择有效的高模网格物体"
        if not props.low_object or props.low_object.type != "MESH":
            return "请选择有效的低模网格物体"
        if props.high_object == props.low_object:
            return "高模与低模不能是同一物体"
        if not props.scene_output_path:
            return "请指定输出路径"
    return None


def _resolve_bake_args(props):
    config = build_config(props)
    options = {
        "clear_scene": False,
        "save_temp_image": bool(props.save_temp_images),
        "save_composite_image": bool(props.save_composite),
        "save_separate_image": bool(props.save_separate),
        "export_glb": bool(props.export_glb),
        "export_fbx": bool(props.export_fbx),
        "export_obj": bool(props.export_obj),
    }

    if props.source_mode == "FILE":
        high_path = bpy.path.abspath(props.high_path)
        low_path = bpy.path.abspath(props.low_path)
        out_base = bpy.path.abspath(props.output_path)
        # 去掉扩展名
        out_p = Path(out_base)
        if out_p.suffix.lower() in {".glb", ".gltf", ".fbx", ".obj"}:
            out_base = str(out_p.with_suffix(""))
        return high_path, low_path, out_base, config, options

    high_obj = props.high_object
    low_obj = props.low_object
    out_base = bpy.path.abspath(props.scene_output_path)
    out_p = Path(out_base)
    if out_p.suffix.lower() in {".glb", ".gltf", ".fbx", ".obj"}:
        out_base = str(out_p.with_suffix(""))

    options["high_obj"] = high_obj
    options["low_obj"] = low_obj
    # 路径可为物体名占位；真实实现可优先使用 high_obj/low_obj
    high_path = high_obj.name
    low_path = low_obj.name
    return high_path, low_path, out_base, config, options


class BAKE_OT_run(Operator):
    """模态定时器：首帧执行烘焙，避免界面完全无反馈。"""

    bl_idname = "bake_htl.run"
    bl_label = "开始烘焙"
    bl_description = "运行高低模烘焙"
    bl_options = {"REGISTER"}

    _timer = None
    _started = False

    def invoke(self, context, event):
        props = _props(context)
        if props.is_baking:
            self.report({"WARNING"}, "烘焙正在进行中")
            return {"CANCELLED"}

        err = _validate_before_bake(props)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}

        props.is_baking = True
        props.progress = 0.0
        props.progress_text = "准备中…"
        props.log_text = ""
        _append_log(props, "▶ 开始烘焙…")
        self._started = False

        wm = context.window_manager
        self._timer = wm.event_timer_add(0.1, window=context.window)
        wm.modal_handler_add(self)
        context.window.cursor_set("WAIT")
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        props = _props(context)

        if event.type == "ESC":
            self._finish(context, cancelled=True)
            self.report({"WARNING"}, "已取消（若烘焙已开始可能仍在收尾）")
            return {"CANCELLED"}

        if event.type == "TIMER" and not self._started:
            self._started = True
            self._do_bake(context)
            self._finish(context, cancelled=False)
            return {"FINISHED"}

        return {"PASS_THROUGH"}

    def _do_bake(self, context):
        props = _props(context)

        def log_cb(msg):
            _append_log(props, msg)
            try:
                self.report({"INFO"}, str(msg)[:200])
            except Exception:
                pass

        def progress_cb(val, text=""):
            try:
                props.progress = float(val)
            except Exception:
                pass
            if text:
                props.progress_text = str(text)

        try:
            high_path, low_path, out_base, config, options = _resolve_bake_args(props)
            options["log_callback"] = log_cb
            options["progress_callback"] = progress_cb

            log_cb(f"模式: {'文件' if props.source_mode == 'FILE' else '场景物体'}")
            log_cb(f"输出: {out_base}")
            props.progress_text = "烘焙中…"

            bake_core.run_bake(high_path, low_path, out_base, config, **options)

            props.progress = 100.0
            props.progress_text = "完成"
            log_cb("✔ 烘焙完成")
            self.report({"INFO"}, "烘焙完成")
        except NotImplementedError as e:
            msg = str(e) or "bake_core.run_bake 尚未实现"
            _append_log(props, f"✖ {msg}")
            props.progress_text = "未实现"
            self.report({"ERROR"}, msg)
        except Exception as e:
            tb = traceback.format_exc()
            _append_log(props, f"✖ 错误: {e}\n{tb}")
            props.progress_text = "失败"
            self.report({"ERROR"}, f"烘焙失败: {e}")

    def _finish(self, context, cancelled=False):
        props = _props(context)
        props.is_baking = False
        if cancelled and props.progress_text == "准备中…":
            props.progress_text = "已取消"
        wm = context.window_manager
        if self._timer is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None
        try:
            context.window.cursor_set("DEFAULT")
        except Exception:
            pass


class BAKE_OT_batch_run(Operator):
    """简化批处理：按关键字在文件夹内配对并依次烘焙。"""

    bl_idname = "bake_htl.batch_run"
    bl_label = "批量烘焙"
    bl_description = "在批处理文件夹中按关键字配对高低模并依次烘焙"
    bl_options = {"REGISTER"}

    _timer = None
    _started = False

    def invoke(self, context, event):
        props = _props(context)
        if props.is_baking:
            self.report({"WARNING"}, "烘焙正在进行中")
            return {"CANCELLED"}

        folder = bpy.path.abspath(props.batch_folder) if props.batch_folder else ""
        if not folder or not os.path.isdir(folder):
            self.report({"ERROR"}, "请指定有效的批处理文件夹")
            return {"CANCELLED"}
        if not (props.export_glb or props.export_fbx or props.export_obj):
            self.report({"ERROR"}, "请至少勾选一种输出格式")
            return {"CANCELLED"}

        props.is_baking = True
        props.progress = 0.0
        props.progress_text = "批处理准备中…"
        props.log_text = ""
        _append_log(props, "▶ 开始批量烘焙…")
        self._started = False

        wm = context.window_manager
        self._timer = wm.event_timer_add(0.1, window=context.window)
        wm.modal_handler_add(self)
        context.window.cursor_set("WAIT")
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type == "ESC":
            self._finish(context)
            self.report({"WARNING"}, "批处理已取消")
            return {"CANCELLED"}
        if event.type == "TIMER" and not self._started:
            self._started = True
            self._do_batch(context)
            self._finish(context)
            return {"FINISHED"}
        return {"PASS_THROUGH"}

    def _do_batch(self, context):
        props = _props(context)
        folder = Path(bpy.path.abspath(props.batch_folder))
        high_kw = [k.strip().lower() for k in props.high_keywords.split(",") if k.strip()]
        low_kw = [k.strip().lower() for k in props.low_keywords.split(",") if k.strip()]
        mesh_exts = {".glb", ".gltf", ".fbx", ".obj", ".dae", ".abc", ".ply", ".stl"}

        files = [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in mesh_exts]

        def has_kw(name: str, kws):
            n = name.lower()
            return any(k in n for k in kws)

        highs = [f for f in files if has_kw(f.stem, high_kw)]
        lows = [f for f in files if has_kw(f.stem, low_kw)]

        def strip_kw(stem: str, kws):
            s = stem.lower()
            for k in sorted(kws, key=len, reverse=True):
                s = s.replace(k, "")
            return s.strip("_- .")

        pairs = []
        used_low = set()
        for h in highs:
            base = strip_kw(h.stem, high_kw)
            match = None
            for low in lows:
                if id(low) in used_low:
                    continue
                if strip_kw(low.stem, low_kw) == base or base in low.stem.lower():
                    match = low
                    break
            if match:
                used_low.add(id(match))
                pairs.append((h, match))

        if not pairs:
            _append_log(props, "✖ 未找到可配对的高低模文件")
            props.progress_text = "无配对"
            self.report({"ERROR"}, "未找到可配对的高低模文件")
            return

        out_dir = folder / "baked_output"
        out_dir.mkdir(parents=True, exist_ok=True)
        config = build_config(props)

        def log_cb(msg):
            _append_log(props, msg)

        def progress_cb(val, text=""):
            props.progress = float(val)
            if text:
                props.progress_text = str(text)

        ok = 0
        for i, (high, low) in enumerate(pairs):
            base_name = strip_kw(low.stem, low_kw) or low.stem
            out_base = str(out_dir / f"{base_name}_baked")
            progress_cb((i / len(pairs)) * 100.0, f"批次 {i + 1}/{len(pairs)}")
            log_cb(f"── [{i + 1}/{len(pairs)}] {high.name} → {low.name}")
            try:
                bake_core.run_bake(
                    str(high),
                    str(low),
                    out_base,
                    config,
                    clear_scene=False,
                    save_temp_image=bool(props.save_temp_images),
                    save_composite_image=bool(props.save_composite),
                    save_separate_image=bool(props.save_separate),
                    export_glb=bool(props.export_glb),
                    export_fbx=bool(props.export_fbx),
                    export_obj=bool(props.export_obj),
                    log_callback=log_cb,
                    progress_callback=progress_cb,
                )
                ok += 1
            except NotImplementedError as e:
                log_cb(f"✖ {e}")
                props.progress_text = "未实现"
                self.report({"ERROR"}, str(e))
                return
            except Exception as e:
                log_cb(f"✖ 失败: {e}\n{traceback.format_exc()}")

        props.progress = 100.0
        props.progress_text = f"完成 {ok}/{len(pairs)}"
        log_cb(f"✔ 批处理结束：成功 {ok}/{len(pairs)}，输出: {out_dir}")
        self.report({"INFO"}, f"批处理完成 {ok}/{len(pairs)}")

    def _finish(self, context):
        props = _props(context)
        props.is_baking = False
        wm = context.window_manager
        if self._timer is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None
        try:
            context.window.cursor_set("DEFAULT")
        except Exception:
            pass


CLASSES = (
    BAKE_OT_browse_high,
    BAKE_OT_browse_low,
    BAKE_OT_browse_output,
    BAKE_OT_browse_batch_folder,
    BAKE_OT_set_high_from_selection,
    BAKE_OT_set_low_from_selection,
    BAKE_OT_apply_global_resolution,
    BAKE_OT_clear_log,
    BAKE_OT_run,
    BAKE_OT_batch_run,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
