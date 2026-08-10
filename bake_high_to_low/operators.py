# -*- coding: utf-8 -*-
# 作者：晦冥
import traceback

import bpy
from bpy.props import EnumProperty, FloatProperty
from bpy.types import Operator

from . import auto_low
from . import bake_core
from . import mesh_prep
from .properties import apply_global_resolution, build_config


def _props(context):
    return context.scene.bake_htl


def _append_log(props, msg: str, max_chars: int = 12000):
    line = str(msg).rstrip("\n")
    existing = props.log_text or ""
    text = (existing + ("\n" if existing else "") + line) if line else existing
    if len(text) > max_chars:
        text = text[-max_chars:]
    props.log_text = text


class _WmProgress:
    """用 WindowManager 鼠标旁进度条显示烘焙进度。"""

    def __init__(self, wm, min_val=0, max_val=100):
        self.wm = wm
        self.min_val = int(min_val)
        self.max_val = int(max_val)
        self._active = False

    def begin(self):
        try:
            self.wm.progress_begin(self.min_val, self.max_val)
            self._active = True
        except Exception:
            self._active = False

    def update(self, val):
        if not self._active:
            return
        try:
            v = int(max(self.min_val, min(self.max_val, float(val))))
            self.wm.progress_update(v)
        except Exception:
            pass

    def end(self):
        if not self._active:
            return
        try:
            self.wm.progress_end()
        except Exception:
            pass
        self._active = False


def _resolve_high_low(context, props, log=None, allow_panel=True):
    """双选优先自动判定；否则用面板指针。"""
    high, low, autoed = auto_low.assign_high_low_from_selection(context, props, log=log)
    if high and low:
        return high, low, autoed
    if allow_panel and props.high_object and props.low_object:
        return props.high_object, props.low_object, False
    return None, None, False


def _validate_pair(high, low):
    if not high or high.type != "MESH":
        return "请选择有效的高模网格物体（或同时选中两个网格）"
    if not low or low.type != "MESH":
        return "请选择有效的低模网格物体（或同时选中两个网格）"
    if high == low:
        return "高模与低模不能是同一物体"
    return None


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
        props.progress_text = ""
        return {"FINISHED"}


class BAKE_OT_auto_low(Operator):
    """为选中网格添加 Remesh(平滑)+Decimate(平面) 修改器。"""

    bl_idname = "bake_htl.auto_low"
    bl_label = "自动低模"
    bl_description = "选中 1 个网格时可用：添加 Remesh（Sharp）与 Decimate（平面）修改器"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "bake_htl", None)
        if props is not None and props.is_baking:
            return False
        meshes = [o for o in context.selected_objects if o and o.type == "MESH"]
        return len(meshes) == 1

    def execute(self, context):
        props = _props(context)
        targets = auto_low.selected_mesh_objects(context)
        if not targets and context.active_object and context.active_object.type == "MESH":
            targets = [context.active_object]
        if len(targets) != 1:
            self.report({"ERROR"}, "请只选中 1 个网格物体")
            return {"CANCELLED"}

        def log_cb(msg):
            _append_log(props, msg)

        try:
            for obj in targets:
                auto_low.add_auto_low_modifiers(
                    obj,
                    octree_depth=props.remesh_level,
                    merge_angle_deg=props.merge_angle,
                    log=log_cb,
                )
            self.report({"INFO"}, f"已为 {len(targets)} 个物体添加自动低模修改器")
            return {"FINISHED"}
        except Exception as e:
            _append_log(props, f"✖ 自动低模失败: {e}\n{traceback.format_exc()}")
            self.report({"ERROR"}, f"自动低模失败: {e}")
            return {"CANCELLED"}


class BAKE_OT_bake_low(Operator):
    """选中 1 个高模：复制并 Remesh 生成低模后烘焙。"""

    bl_idname = "bake_htl.bake_low"
    bl_label = "烘培低模"
    bl_description = "选中 1 个高模时可用：复制并 Remesh 生成低模后烘培材质"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "bake_htl", None)
        if props is not None and props.is_baking:
            return False
        meshes = [o for o in context.selected_objects if o and o.type == "MESH"]
        return len(meshes) == 1

    def invoke(self, context, event):
        props = _props(context)
        if props.is_baking:
            self.report({"WARNING"}, "烘焙正在进行中")
            return {"CANCELLED"}

        props.log_text = ""
        _append_log(props, "▶ 烘培低模…")

        def log_cb(msg):
            _append_log(props, msg)

        meshes = auto_low.selected_mesh_objects(context)
        if len(meshes) != 1:
            self.report({"ERROR"}, "请只选中 1 个高模网格")
            return {"CANCELLED"}

        try:
            high = meshes[0]
            props.high_object = high
            low = auto_low.duplicate_as_low(high, log=log_cb)
            props.low_object = low
            auto_low.add_auto_low_modifiers(
                low,
                octree_depth=props.remesh_level,
                merge_angle_deg=props.merge_angle,
                log=log_cb,
            )
            high.select_set(True)
            low.select_set(True)
            context.view_layer.objects.active = low
        except Exception as e:
            _append_log(props, f"✖ 烘培低模准备失败: {e}\n{traceback.format_exc()}")
            self.report({"ERROR"}, f"烘培低模准备失败: {e}")
            return {"CANCELLED"}

        # 转入与「烘培材质」相同的预处理/确认流程
        return bpy.ops.bake_htl.run("INVOKE_DEFAULT")

    def execute(self, context):
        return self.invoke(context, None)


def _start_bake_modal(op, context):
    """进入烘焙模态。"""
    props = _props(context)
    props.is_baking = True
    props.progress_text = "准备中…"
    if not (props.log_text or "").strip():
        props.log_text = ""
        _append_log(props, "▶ 烘培材质…")
    op._started = False
    op._wm_progress = _WmProgress(context.window_manager, 0, 100)
    op._wm_progress.begin()
    op._wm_progress.update(0)
    wm = context.window_manager
    op._timer = wm.event_timer_add(0.1, window=context.window)
    wm.modal_handler_add(op)
    context.window.cursor_set("WAIT")
    return {"RUNNING_MODAL"}


class BAKE_OT_uv_overlap_confirm(Operator):
    """UV 重叠警告：选择继续烘焙或重新展 UV 后再烘焙。"""

    bl_idname = "bake_htl.uv_overlap_confirm"
    bl_label = "UV 重叠警告"
    bl_description = "低模 UV 存在重叠，请选择处理方式"
    bl_options = {"REGISTER"}

    overlap_rate: FloatProperty(name="重叠率", default=0.0, min=0.0, max=100.0)
    action: EnumProperty(
        name="处理方式",
        description="UV 重叠时的处理",
        items=(
            ("CONTINUE", "继续烘焙", "保留当前 UV，直接烘焙（重叠区域可能发花）"),
            ("REUNWRAP", "重新展 UV 后烘焙", "自动 Smart Project 展开不重叠 UV，再烘焙"),
            ("CANCEL", "取消", "取消本次烘焙"),
        ),
        default="REUNWRAP",
    )

    def draw(self, context):
        layout = self.layout
        layout.label(text=f"当前 UV 重叠率：{self.overlap_rate:.2f}%", icon="ERROR")
        layout.label(text="重叠会导致烘焙结果冲突、发花或发黑。")
        layout.separator()
        layout.label(text="请选择：")
        layout.prop(self, "action", expand=True)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        props = _props(context)
        low_obj = props.low_object
        if self.action == "CANCEL":
            _append_log(props, "✖ 用户取消：UV 重叠未处理")
            props.progress_text = "已取消"
            self.report({"WARNING"}, "已取消烘焙")
            return {"CANCELLED"}

        def log_cb(msg):
            _append_log(props, msg)

        try:
            if self.action == "REUNWRAP":
                info = mesh_prep.prepare_low_mesh(
                    low_obj, force_reunwrap=True, log=log_cb
                )
                _append_log(
                    props,
                    f"🧭 重展后重叠率约 {info['overlap_rate'] * 100:.2f}%",
                )
            else:
                _append_log(
                    props,
                    f"⚠️ 用户选择在重叠率 {self.overlap_rate:.2f}% 下继续烘焙",
                )
        except Exception as e:
            tb = traceback.format_exc()
            _append_log(props, f"✖ UV 处理失败: {e}\n{tb}")
            self.report({"ERROR"}, f"UV 处理失败: {e}")
            return {"CANCELLED"}

        def _deferred():
            try:
                bpy.ops.bake_htl.run_exec("INVOKE_DEFAULT")
            except Exception as e:
                _append_log(props, f"✖ 启动烘焙失败: {e}")
            return None

        bpy.app.timers.register(_deferred, first_interval=0.05)
        return {"FINISHED"}


class BAKE_OT_run(Operator):
    """检查低模（修改器/UV）后启动烘焙；若 UV 重叠则先弹确认框。"""

    bl_idname = "bake_htl.run"
    bl_label = "烘培材质"
    bl_description = "选中高模+低模两个网格时可用：烘焙贴图并应用到低模材质"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "bake_htl", None)
        if props is not None and props.is_baking:
            return False
        # 烘培低模流程中会临时双选高低模再转入本算子，故双选可用；
        # 单选时禁用（请用「烘培低模」）
        meshes = [o for o in context.selected_objects if o and o.type == "MESH"]
        return len(meshes) == 2

    def invoke(self, context, event):
        props = _props(context)
        if props.is_baking:
            self.report({"WARNING"}, "烘焙正在进行中")
            return {"CANCELLED"}

        def log_cb(msg):
            _append_log(props, msg)

        # 若日志不是由「烘培低模」刚写入，则清一次
        if not (props.log_text or "").startswith("▶ 烘培低模"):
            props.log_text = ""
            _append_log(props, "▶ 烘培材质…")

        high, low, autoed = _resolve_high_low(context, props, log=log_cb)
        err = _validate_pair(high, low)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        props.high_object = high
        props.low_object = low
        if autoed:
            self.report(
                {"INFO"},
                f"自动判定 高模={high.name} / 低模={low.name}",
            )

        props.progress_text = "检查低模…"

        try:
            prep = mesh_prep.prepare_low_mesh(
                props.low_object, force_reunwrap=False, log=log_cb
            )
        except Exception as e:
            tb = traceback.format_exc()
            _append_log(props, f"✖ 低模预处理失败: {e}\n{tb}")
            props.progress_text = "失败"
            self.report({"ERROR"}, f"低模预处理失败: {e}")
            return {"CANCELLED"}

        if prep.get("needs_user_confirm"):
            rate_pct = float(prep["overlap_rate"]) * 100.0
            _append_log(props, f"⚠️ UV 重叠率 {rate_pct:.2f}% > 0，等待用户确认…")
            props.progress_text = "等待确认 UV"
            return bpy.ops.bake_htl.uv_overlap_confirm(
                "INVOKE_DEFAULT", overlap_rate=rate_pct
            )

        return bpy.ops.bake_htl.run_exec("INVOKE_DEFAULT")

    def execute(self, context):
        return self.invoke(context, None)


class BAKE_OT_run_exec(Operator):
    """模态定时器：首帧执行烘焙；进度走鼠标旁 WM progress。"""

    bl_idname = "bake_htl.run_exec"
    bl_label = "执行烘焙"
    bl_description = "执行高低模烘焙"
    bl_options = {"REGISTER", "INTERNAL"}

    _timer = None
    _started = False
    _wm_progress = None

    def invoke(self, context, event):
        props = _props(context)
        if props.is_baking:
            self.report({"WARNING"}, "烘焙正在进行中")
            return {"CANCELLED"}
        high, low, _ = _resolve_high_low(context, props)
        err = _validate_pair(high, low)
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        props.high_object = high
        props.low_object = low
        return _start_bake_modal(self, context)

    def modal(self, context, event):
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
        prog = self._wm_progress

        def log_cb(msg):
            _append_log(props, msg)
            try:
                self.report({"INFO"}, str(msg)[:200])
            except Exception:
                pass

        def progress_cb(val, text=""):
            if text:
                props.progress_text = str(text)
            if prog is not None:
                prog.update(val)

        try:
            high_obj = props.high_object
            low_obj = props.low_object
            config = build_config(props)

            log_cb(f"高模: {high_obj.name}")
            log_cb(f"低模: {low_obj.name}")
            props.progress_text = "烘焙中…"
            if prog is not None:
                prog.update(1)

            bake_core.run_bake(
                high_obj.name,
                low_obj.name,
                None,
                config,
                clear_scene=False,
                high_obj=high_obj,
                low_obj=low_obj,
                align=bool(props.align_objects),
                restore_high_transform=True,
                auto_cage=bool(props.auto_cage),
                export_glb=False,
                export_fbx=False,
                export_obj=False,
                save_temp_image=False,
                save_composite_image=False,
                save_separate_image=False,
                pack_images=True,
                log_callback=log_cb,
                progress_callback=progress_cb,
            )

            if prog is not None:
                prog.update(100)
            props.progress_text = "完成"
            log_cb("✔ 烘焙完成，材质已应用到低模")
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
        if cancelled and props.progress_text in ("准备中…", "检查低模…", "等待确认 UV"):
            props.progress_text = "已取消"
        if self._wm_progress is not None:
            self._wm_progress.end()
            self._wm_progress = None
        wm = context.window_manager
        if self._timer is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None
        try:
            context.window.cursor_set("DEFAULT")
        except Exception:
            pass


CLASSES = (
    BAKE_OT_apply_global_resolution,
    BAKE_OT_clear_log,
    BAKE_OT_auto_low,
    BAKE_OT_bake_low,
    BAKE_OT_uv_overlap_confirm,
    BAKE_OT_run,
    BAKE_OT_run_exec,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
