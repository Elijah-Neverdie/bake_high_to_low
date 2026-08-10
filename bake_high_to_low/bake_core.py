# -*- coding: utf-8 -*-
# 作者：晦冥
import bpy, sys, os, traceback, configparser, time, shutil
from pathlib import Path

try:
    from .compat import (
        ensure_node_group_float_input,
        new_separate_color_node,
        set_image_colorspace,
        safe_view_transform_candidates,
    )
except ImportError:
    from compat import (  # type: ignore
        ensure_node_group_float_input,
        new_separate_color_node,
        set_image_colorspace,
        safe_view_transform_candidates,
    )

save_temp_image = False
save_composite_image = False
save_separate_image = False

_log_callback = None
_progress_callback = None

def log(msg):
    text = f"[BAKE] {msg}"
    print(text, flush=True)
    if _log_callback:
        try:
            _log_callback(str(msg))
        except Exception:
            pass

def set_main_prog(val):
    print(f"[PROGRESS]:{val}", flush=True)
    if _progress_callback:
        try:
            _progress_callback(float(val), "")
        except Exception:
            pass

def set_sub_prog(val):
    print(f"[SUB]:{val}", flush=True)

def save_image(img, output_path: Path):
    img.filepath_raw = str(output_path)
    img.file_format = 'PNG'
    bpy.context.scene.render.image_settings.color_depth = '16'
    img.save()
    log(f"→ 已保存: {output_path.name}")

def export_model(low_obj, export_path: Path, file_format: str):
    bpy.ops.object.select_all(action='DESELECT')
    low_obj.select_set(True)
    bpy.context.view_layer.objects.active = low_obj
    
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH' and obj != low_obj:
            obj.hide_render = True
            obj.hide_viewport = True
    
    export_path_str = str(export_path)
    
    if file_format.lower() == 'glb':
        log(f"📦 正在导出GLB文件: {export_path.name}")
        bpy.ops.export_scene.gltf(filepath=export_path_str, use_selection=True, export_format='GLB', export_materials='EXPORT', export_yup=True)
        log(f"✅ GLB导出完成: {export_path.name}")
    elif file_format.lower() == 'fbx':
        log(f"📦 正在导出FBX文件: {export_path.name}")
        bpy.ops.export_scene.fbx(filepath=export_path_str, use_selection=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='-Z', axis_up='Y', bake_anim=False, use_mesh_modifiers=True, add_leaf_bones=False)
        log(f"✅ FBX导出完成: {export_path.name}")
    elif file_format.lower() == 'obj':
        log(f"📦 正在导出OBJ文件: {export_path.name}")
        try:
            bpy.ops.object.select_all(action='DESELECT')
            low_obj.select_set(True)
            bpy.context.view_layer.objects.active = low_obj
            bpy.ops.wm.obj_export(filepath=export_path_str, export_selected_objects=True, forward_axis='NEGATIVE_Z', up_axis='Y', apply_modifiers=True, export_materials=True, export_triangulated_mesh=True)
            log(f"✅ OBJ导出完成: {export_path.name}")
        except Exception as e:
            log(f"❌ OBJ导出失败: {e}")
            try:
                bpy.ops.wm.obj_export(filepath=export_path_str)
                log(f"✅ OBJ导出完成（最简参数）: {export_path.name}")
            except Exception as e2:
                log(f"❌ 所有OBJ导出尝试都失败: {e2}")
    
    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH' and obj != low_obj:
            obj.hide_render = False
            obj.hide_viewport = False

def setup_render_engine(config):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    try:
        scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"

    global_sec = config["bake_global"]
    use_adaptive = global_sec.getboolean("use_adaptive_sampling", fallback=True)
    adaptive_thresh = float(global_sec.get("adaptive_threshold", 0.01))
    cage_extrusion = float(global_sec.get("cage_extrusion", 0.005))
    # Remesh/SmartUV 后 ADJACENT_FACES margin 会在 generate_margin 空指针崩溃
    margin = int(global_sec.get("margin", 8))

    scene.cycles.use_adaptive_sampling = use_adaptive
    scene.cycles.adaptive_threshold = adaptive_thresh
    scene.render.bake.margin = margin
    try:
        scene.render.bake.margin_type = "EXTEND"
    except Exception:
        pass

    # 烘焙用 Raw，避免 Filmic 压暗；结束后必须还原
    cm_backup = {
        "view_transform": scene.view_settings.view_transform,
        "look": scene.view_settings.look,
    }
    scene.view_settings.view_transform = "Raw"
    scene.view_settings.look = "None"

    return cage_extrusion, cm_backup, margin


def safe_object_bake(bake_type, *, cage_extrusion, margin, normal_space=None):
    """执行 bpy.ops.object.bake，优先 EXTEND margin，避免 ADJACENT_FACES 崩溃。"""
    scene = bpy.context.scene
    try:
        scene.render.bake.margin_type = "EXTEND"
    except Exception:
        pass
    scene.render.bake.margin = int(margin)

    bake_params = {
        "use_selected_to_active": True,
        "cage_extrusion": float(cage_extrusion),
        "margin": int(margin),
    }
    # Blender 3+/4+ 支持 margin_type；旧版忽略
    try:
        bake_params["margin_type"] = "EXTEND"
    except Exception:
        pass
    if normal_space:
        bake_params["normal_space"] = normal_space

    try:
        bpy.ops.object.bake(type=bake_type, **bake_params)
        return
    except TypeError:
        # 去掉不支持的参数重试
        bake_params.pop("margin_type", None)
        try:
            bpy.ops.object.bake(type=bake_type, **bake_params)
            return
        except Exception:
            pass
    except Exception as e:
        log(f"⚠️ 烘焙失败(margin={margin}): {e}，尝试 margin=0…")

    # 最后回退：无 margin（最稳）
    bake_params["margin"] = 0
    scene.render.bake.margin = 0
    bake_params.pop("margin_type", None)
    bpy.ops.object.bake(type=bake_type, **bake_params)


def restore_color_management(cm_backup):
    if not cm_backup:
        return
    scene = bpy.context.scene
    try:
        vt = cm_backup.get("view_transform", "Standard")
        look = cm_backup.get("look", "None")
        try:
            scene.view_settings.view_transform = vt
        except Exception:
            for cand in safe_view_transform_candidates():
                try:
                    scene.view_settings.view_transform = cand
                    break
                except Exception:
                    continue
        try:
            scene.view_settings.look = look
        except Exception:
            scene.view_settings.look = "None"
        log(
            f"🔧 已还原色管: {scene.view_settings.view_transform} / {scene.view_settings.look}"
        )
    except Exception as e:
        log(f"⚠️ 还原色管失败: {e}")

def setup_high_poly_source(obj, attr_name):
    if not obj.data.materials:
        return []

    saved_states = []
    for mat in obj.data.materials:
        if not mat or not mat.use_nodes:
            continue

        nodes = mat.node_tree.nodes
        links = mat.node_tree.links

        bsdf_nodes = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
        if not bsdf_nodes:
            continue

        bsdf = bsdf_nodes[0]
        output_nodes = [n for n in nodes if n.type == "OUTPUT_MATERIAL"]
        if not output_nodes:
            continue

        output = output_nodes[0]
        # 若上次烘焙未还原，先把 Output 接回 Principled，再记录
        if output.inputs[0].is_linked:
            from_node = output.inputs[0].links[0].from_node
            if from_node.type == "EMISSION" and from_node.get("bake_htl_temp"):
                for link in list(output.inputs[0].links):
                    links.remove(link)
                links.new(bsdf.outputs[0], output.inputs[0])
                nodes.remove(from_node)

        orig_from = None
        if output.inputs[0].is_linked:
            orig_from = output.inputs[0].links[0].from_socket

        emit = nodes.new("ShaderNodeEmission")
        emit.name = f"BakeHTL_Emit_{attr_name or 'BSDF'}"
        emit.label = "BakeHTL Temp"
        emit["bake_htl_temp"] = True
        emit.location = (bsdf.location.x + 250, bsdf.location.y)

        if attr_name:
            target = bsdf.inputs.get(attr_name)
            if target and target.is_linked:
                links.new(target.links[0].from_socket, emit.inputs[0])
            elif target:
                v = target.default_value
                if isinstance(v, float):
                    emit.inputs[0].default_value = (v, v, v, 1.0)
                elif len(v) == 3:
                    emit.inputs[0].default_value = (v[0], v[1], v[2], 1.0)
                elif len(v) == 4:
                    emit.inputs[0].default_value = v
        else:
            links.new(bsdf.outputs[0], emit.inputs[0])

        if output.inputs[0].is_linked:
            for link in list(output.inputs[0].links):
                links.remove(link)
        links.new(emit.outputs[0], output.inputs[0])
        saved_states.append(
            {
                "mat": mat,
                "emit_node_name": emit.name,
                "orig_from": orig_from,
                "bsdf": bsdf,
            }
        )

    return saved_states if saved_states else None


def restore_high_poly_source(obj, saved_states):
    if not saved_states:
        return

    for state in saved_states:
        mat = state["mat"]
        if not mat or not mat.use_nodes:
            continue

        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        emit_name = state.get("emit_node_name")
        orig_from = state.get("orig_from")
        bsdf = state.get("bsdf")

        emit_node = nodes.get(emit_name) if emit_name else None
        if emit_node is None:
            # 兼容旧状态或重命名：清理带标记的临时 Emission
            for n in list(nodes):
                if n.type == "EMISSION" and n.get("bake_htl_temp"):
                    emit_node = n
                    break

        output_nodes = [n for n in nodes if n.type == "OUTPUT_MATERIAL"]
        output = output_nodes[0] if output_nodes else None

        if emit_node:
            try:
                nodes.remove(emit_node)
            except Exception:
                pass

        # 再清一遍残留临时 Emission，避免 Output 仍挂在坏节点上
        for n in list(nodes):
            if n.type == "EMISSION" and n.get("bake_htl_temp"):
                try:
                    nodes.remove(n)
                except Exception:
                    pass

        if not output:
            continue

        if output.inputs[0].is_linked:
            for link in list(output.inputs[0].links):
                links.remove(link)

        restored = False
        if orig_from is not None:
            try:
                links.new(orig_from, output.inputs[0])
                restored = True
            except Exception:
                restored = False

        if not restored:
            if bsdf is None:
                bsdfs = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
                bsdf = bsdfs[0] if bsdfs else None
            if bsdf:
                links.new(bsdf.outputs[0], output.inputs[0])


def cleanup_bake_temp_emissions(obj):
    """保险：清掉高模上所有烘焙临时 Emission，并确保 Output 接回 Principled。"""
    if not obj or not obj.data.materials:
        return
    for mat in obj.data.materials:
        if not mat or not mat.use_nodes:
            continue
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        for n in list(nodes):
            if n.type == "EMISSION" and (
                n.get("bake_htl_temp") or n.name.startswith("BakeHTL_Emit_")
            ):
                try:
                    nodes.remove(n)
                except Exception:
                    pass
        outs = [n for n in nodes if n.type == "OUTPUT_MATERIAL"]
        bsdfs = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
        if not outs or not bsdfs:
            continue
        output = outs[0]
        if output.inputs[0].is_linked:
            from_node = output.inputs[0].links[0].from_node
            if from_node.type == "EMISSION":
                for link in list(output.inputs[0].links):
                    links.remove(link)
                links.new(bsdfs[0].outputs[0], output.inputs[0])
                try:
                    nodes.remove(from_node)
                except Exception:
                    pass
        else:
            links.new(bsdfs[0].outputs[0], output.inputs[0])


def load_mesh(p):
    ext = p.suffix.lower()
    if ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(p))
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(p))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(p))

    mesh_objects = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    return mesh_objects[0] if mesh_objects else None


def world_bbox_info(obj):
    from mathutils import Vector

    mw = obj.matrix_world
    corners = [mw @ Vector(c) for c in obj.bound_box]
    xs = [v.x for v in corners]
    ys = [v.y for v in corners]
    zs = [v.z for v in corners]
    mn = Vector((min(xs), min(ys), min(zs)))
    mx = Vector((max(xs), max(ys), max(zs)))
    dims = mx - mn
    center = (mn + mx) * 0.5
    return center, dims


def apply_object_transforms(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)


def objects_roughly_overlap(high_obj, low_obj, cage_extrusion):
    """用包围盒判断高低模是否足够接近，可供射线命中。"""
    high_center, high_dims = world_bbox_info(high_obj)
    low_center, low_dims = world_bbox_info(low_obj)
    center_dist = (high_center - low_center).length
    avg_half = (max(high_dims) + max(low_dims)) * 0.25
    limit = avg_half + float(cage_extrusion) * 2.0 + 1e-4
    return center_dist <= limit, center_dist, limit


def estimate_cage_extrusion(high_obj, low_obj, manual_cage=None):
    """按模型尺寸估算笼外扩（米）。

    建筑薄壁常见厚度远小于包围盒，笼过大易打穿到背面导致碎裂贴图。
    估算约取 max 边长的 0.5%，夹在 [0.001, 0.02]，且不超过 min 边的 15%。
    自动笼模式应直接使用返回值，勿再与偏大的手动默认值取 max。
    """
    _, high_dims = world_bbox_info(high_obj)
    _, low_dims = world_bbox_info(low_obj)
    dims = [max(float(a), float(b)) for a, b in zip(high_dims, low_dims)]
    max_dim = max(max(dims), 1e-6)
    min_dim = max(min(dims), 1e-6)
    auto = max_dim * 0.005
    auto = max(0.001, min(auto, 0.02))
    auto = min(auto, min_dim * 0.15)
    auto = max(0.001, float(auto))
    return auto, auto


def align_high_to_low(high_obj, low_obj, scale_tol=0.02, restore_transform=False):
    """将高模对齐到低模。

    restore_transform=True（场景模式）：只改 matrix_world，不 Apply，便于烘焙后还原并排位置。
    restore_transform=False（导入/CLI）：Apply 变换并写入网格，适合一次性烘焙导出。
    """
    from mathutils import Matrix, Vector

    if restore_transform:
        original_matrix = high_obj.matrix_world.copy()
        bpy.context.view_layer.update()
        high_center, high_dims = world_bbox_info(high_obj)
        low_center, low_dims = world_bbox_info(low_obj)

        high_max = max(high_dims)
        low_max = max(low_dims)
        scale_factor = 1.0
        if high_max > 1e-8 and low_max > 1e-8:
            scale_factor = low_max / high_max
            if abs(scale_factor - 1.0) > scale_tol:
                # 绕包围盒中心均匀缩放，不破坏网格数据
                t = Matrix.Translation(high_center)
                s = Matrix.Scale(scale_factor, 4)
                high_obj.matrix_world = t @ s @ t.inverted() @ high_obj.matrix_world
                bpy.context.view_layer.update()
                high_center, high_dims = world_bbox_info(high_obj)
                log(f"🔧 高模临时缩放: ×{scale_factor:.4f}")
            else:
                scale_factor = 1.0

        delta = low_center - high_center
        if delta.length > 1e-6:
            high_obj.matrix_world.translation += delta
            bpy.context.view_layer.update()
            log(
                f"🔧 高模临时对齐到低模中心, 位移: ({delta.x:.4f}, {delta.y:.4f}, {delta.z:.4f})"
            )
        else:
            log("🔧 高低模中心已重合，无需位移")

        high_center, high_dims = world_bbox_info(high_obj)
        low_center, low_dims = world_bbox_info(low_obj)
        log(f"📏 临时对齐后高模尺寸: ({high_dims.x:.4f}, {high_dims.y:.4f}, {high_dims.z:.4f})")
        log(f"📏 低模尺寸: ({low_dims.x:.4f}, {low_dims.y:.4f}, {low_dims.z:.4f})")
        log(f"📍 中心偏差: {(high_center - low_center).length:.6f}")
        return {"scale_factor": scale_factor, "original_matrix": original_matrix}

    # CLI / 导入模式：永久 Apply
    apply_object_transforms(high_obj)
    apply_object_transforms(low_obj)
    bpy.context.view_layer.update()

    high_center, high_dims = world_bbox_info(high_obj)
    low_center, low_dims = world_bbox_info(low_obj)

    high_max = max(high_dims)
    low_max = max(low_dims)
    scale_factor = 1.0
    if high_max > 1e-8 and low_max > 1e-8:
        scale_factor = low_max / high_max
        if abs(scale_factor - 1.0) > scale_tol:
            high_obj.scale = Vector((scale_factor, scale_factor, scale_factor))
            apply_object_transforms(high_obj)
            bpy.context.view_layer.update()
            high_center, high_dims = world_bbox_info(high_obj)
            log(f"🔧 高模已按低模尺寸缩放: ×{scale_factor:.4f}")
        else:
            scale_factor = 1.0

    delta = low_center - high_center
    if delta.length > 1e-6:
        high_obj.location = delta
        apply_object_transforms(high_obj)
        bpy.context.view_layer.update()
        log(f"🔧 高模已对齐到低模中心, 位移: ({delta.x:.4f}, {delta.y:.4f}, {delta.z:.4f})")
    else:
        log("🔧 高低模中心已重合，无需位移")

    high_center, high_dims = world_bbox_info(high_obj)
    low_center, low_dims = world_bbox_info(low_obj)
    log(f"📏 对齐后高模尺寸: ({high_dims.x:.4f}, {high_dims.y:.4f}, {high_dims.z:.4f})")
    log(f"📏 对齐后低模尺寸: ({low_dims.x:.4f}, {low_dims.y:.4f}, {low_dims.z:.4f})")
    log(f"📍 中心偏差: {(high_center - low_center).length:.6f}")
    return {"scale_factor": scale_factor, "original_matrix": None}


def restore_object_matrix(obj, matrix_world):
    if obj is None or matrix_world is None:
        return
    obj.matrix_world = matrix_world
    bpy.context.view_layer.update()
    log(f"🔧 已恢复高模原始变换: {obj.name}")


def default_config():
    cfg = configparser.ConfigParser()
    cfg.read_string("""
[bake_global]
resolution = 2048
cage_extrusion = 0.005
use_adaptive_sampling = True
adaptive_threshold = 0.01

[map_基础色]
suffix = Albedo

[map_法线]
suffix = Normal

[map_金属度]
suffix = Metallic

[map_粗糙度]
suffix = Roughness

[map_AO]
suffix = ao
""")
    return cfg


def run_bake(
    high_path,
    low_path,
    out_base,
    config=None,
    *,
    save_temp_image=False,
    save_composite_image=False,
    save_separate_image=False,
    export_glb=False,
    export_fbx=False,
    export_obj=False,
    clear_scene=True,
    high_obj=None,
    low_obj=None,
    log_callback=None,
    progress_callback=None,
    align=True,
    restore_high_transform=True,
    auto_cage=True,
    pack_images=True,
):
    """执行高低模烘焙。可供 Blender CLI 脚本与插件共用。

    场景物体模式：传入 high_obj/low_obj，out_base 可为 None，不导出文件，
    烘焙贴图打包后直接赋给低模材质。
    """
    global _log_callback, _progress_callback
    _log_callback = log_callback
    _progress_callback = progress_callback

    # localize flags used by cleanup logic below
    _save_temp = bool(save_temp_image)
    _save_composite = bool(save_composite_image)
    _save_separate = bool(save_separate_image)
    _pack_images = bool(pack_images)
    do_export = bool(export_glb or export_fbx or export_obj)
    _restore_high_transform = bool(restore_high_transform)
    _auto_cage = bool(auto_cage)

    if config is None:
        config = default_config()
    elif not isinstance(config, configparser.ConfigParser):
        # allow dict-like from addon
        if hasattr(config, "sections"):
            config = config
        else:
            raise TypeError("config must be ConfigParser")

    if "bake_global" not in config:
        raise RuntimeError("config 缺少 [bake_global] 段")

    if clear_scene:
        try:
            bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
        except Exception:
            bpy.ops.wm.read_factory_settings(use_empty=True)

    cage_extrusion, cm_backup, bake_margin = setup_render_engine(config)

    if do_export:
        log(f"📤 导出格式设置 - GLB:{export_glb}, FBX:{export_fbx}, OBJ:{export_obj}")
    else:
        log("📤 不导出文件，烘焙结果直接应用到低模材质")

    high_p = Path(high_path) if high_path else Path("high")
    low_p = Path(low_path) if low_path else Path("low")
    low_p_filename = low_p.stem if low_obj is None else low_obj.name

    if out_base:
        out_base = Path(out_base)
        out_dir = out_base.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        temp_dir = out_dir / f"{low_p_filename}_texture"
    else:
        import tempfile

        out_base = None
        temp_dir = Path(tempfile.mkdtemp(prefix=f"bake_htl_{low_p_filename}_"))
    temp_dir.mkdir(parents=True, exist_ok=True)
    log(f"📁 临时贴图目录: {temp_dir}")
    default_tasks_def = [
        {"k": "Color", "attr": "Base Color", "type": "EMIT", "is_c": True},
        {"k": "Metal", "attr": "Metallic", "type": "EMIT", "is_c": False},
        {"k": "Rough", "attr": "Roughness", "type": "EMIT", "is_c": False},
        {"k": "Normal", "attr": "", "type": "NORMAL", "is_c": False},
        {"k": "AO", "attr": "", "type": "AO", "is_c": False},
    ]

    tasks = []
    for task_def in default_tasks_def:
        map_key = task_def["k"]
        section_map = {
            "Color": "map_基础色",
            "Metal": "map_金属度",
            "Rough": "map_粗糙度",
            "Normal": "map_法线",
            "AO": "map_AO",
        }
        suffix_map = {
            "Color": "Albedo",
            "Metal": "Metallic",
            "Rough": "Roughness",
            "Normal": "Normal",
            "AO": "ao",
        }
        section_name = section_map.get(map_key, f"map_{map_key}")
        if section_name not in config:
            log(f"⚠️ 警告: config 缺少 [{section_name}]，使用默认值")
            res = int(config["bake_global"].get("resolution", 2048))
            suf = suffix_map.get(map_key, map_key)
        else:
            sec = config[section_name]
            res = int(sec.get("resolution", config["bake_global"].get("resolution", 2048)))
            suf = sec.get("suffix", suffix_map.get(map_key, map_key))
        tasks.append(
            {
                "k": map_key,
                "attr": task_def["attr"],
                "type": task_def["type"],
                "is_c": task_def["is_c"],
                "suf": suf,
                "resolution": res,
            }
        )

    high_orig_matrix = None
    try:
        import_steps = 0 if (high_obj is not None and low_obj is not None) else 2
        export_steps = sum([export_glb, export_fbx, export_obj])
        total_steps = import_steps + len(tasks) + 1 + 1 + export_steps
        log(f"📊 总共 {total_steps} 个步骤")
        current_step = 0

        if high_obj is None:
            current_step += 1
            set_sub_prog(0)
            set_main_prog((current_step / total_steps) * 100)
            log("📥 正在导入高模...")
            high_obj = load_mesh(high_p)
            if not high_obj:
                raise Exception("无法导入高模文件")
        else:
            log(f"📥 使用场景高模: {high_obj.name}")

        # 先清理可能残留的临时 Emission（上次烘焙中断等）
        cleanup_bake_temp_emissions(high_obj)

        log(f"📊 高模材质数量: {len(high_obj.data.materials)}")

        if low_obj is None:
            current_step += 1
            set_sub_prog(0)
            set_main_prog((current_step / total_steps) * 100)
            log("📥 正在导入低模...")
            low_obj = load_mesh(low_p)
            if not low_obj:
                raise Exception("无法导入低模文件")
        else:
            log(f"📥 使用场景低模: {low_obj.name}")

        if align:
            log("🔧 正在对齐高低模（应用导入变换并匹配包围盒）...")
            align_info = align_high_to_low(
                high_obj, low_obj, restore_transform=_restore_high_transform
            )
            high_orig_matrix = align_info.get("original_matrix")
        else:
            ok, dist, limit = objects_roughly_overlap(high_obj, low_obj, cage_extrusion)
            if not ok:
                raise RuntimeError(
                    f"高低模未重合：中心距离 {dist:.4f}m，当前笼外扩仅允许约 {limit:.4f}m。"
                    f"请开启「烘焙前对齐高低模」，或手动把高低模叠到同一位置后再烘焙。"
                )
            log(f"🔧 已跳过对齐，中心距离 {dist:.4f}m（阈值 {limit:.4f}m）")

        # Remesh 表面常浮在高模外，吸附后再烘可减少转角碎裂
        try:
            try:
                from . import mesh_prep as _mesh_prep
            except ImportError:
                import mesh_prep as _mesh_prep  # type: ignore

            _mesh_prep.shrinkwrap_low_to_high(low_obj, high_obj, offset=0.0, log=log)
        except Exception as e:
            log(f"⚠️ 低模吸附高模跳过: {e}")

        if _auto_cage:
            cage_extrusion, auto_v = estimate_cage_extrusion(high_obj, low_obj)
            bpy.context.scene.render.bake.cage_extrusion = cage_extrusion
            log(f"🔧 自动笼外扩: {cage_extrusion:.4f}m（按包围盒估算，避免打穿薄壁）")
        else:
            bpy.context.scene.render.bake.cage_extrusion = float(cage_extrusion)
            log(f"🔧 笼外扩: {cage_extrusion:.4f}m（手动）")

        low_name = low_p_filename
        baked_imgs = {}

        for i, m in enumerate(tasks):
            current_step += 1
            set_sub_prog(0)
            set_main_prog((current_step / total_steps) * 100)
            log(f"🎨 开始烘焙 ({i+1}/{len(tasks)}): {m['k']}")

            set_sub_prog(20)
            res = m["resolution"]
            img = bpy.data.images.new(f"B_{m['k']}", res, res, float_buffer=not m["is_c"])
            set_image_colorspace(img, "sRGB" if m["is_c"] else "Non-Color")

            set_sub_prog(40)
            tm = bpy.data.materials.new("Bake_Temp")
            tm.use_nodes = True
            low_obj.data.materials.clear()
            low_obj.data.materials.append(tm)

            nodes = tm.node_tree.nodes
            links = tm.node_tree.links
            nodes.clear()

            node = nodes.new("ShaderNodeTexImage")
            node.image = img
            node.location = (0, 0)

            output = nodes.new("ShaderNodeOutputMaterial")
            output.location = (200, 0)

            links.new(node.outputs[0], output.inputs[0])
            tm.node_tree.nodes.active = node

            set_sub_prog(60)
            saved_states = None
            try:
                if m["type"] == "EMIT" and m["attr"]:
                    saved_states = setup_high_poly_source(high_obj, m["attr"])
                    log(f"   📊 处理了 {len(saved_states) if saved_states else 0} 个材质")

                set_sub_prog(80)
                bpy.ops.object.select_all(action="DESELECT")
                high_obj.select_set(True)
                low_obj.select_set(True)
                bpy.context.view_layer.objects.active = low_obj

                log(f"   正在烘焙 {m['k']}... (margin={bake_margin}, EXTEND)")
                normal_space = "TANGENT" if m["type"] == "NORMAL" else None
                safe_object_bake(
                    m["type"],
                    cage_extrusion=cage_extrusion,
                    margin=bake_margin,
                    normal_space=normal_space,
                )
            finally:
                if saved_states:
                    restore_high_poly_source(high_obj, saved_states)
                cleanup_bake_temp_emissions(high_obj)

            set_sub_prog(90)
            save_image(img, temp_dir / f"{low_name}_{m['suf']}.png")
            baked_imgs[m["k"]] = img

            bpy.data.materials.remove(tm)
            set_sub_prog(100)
            log(f"✅ 完成 {m['k']} 烘焙")

        current_step += 1
        set_sub_prog(0)
        set_main_prog((current_step / total_steps) * 100)
        log("🎨 正在执行高质量 ORM 合成...")

        existing_maps = [baked_imgs[m] for m in ["AO", "Rough", "Metal"] if m in baked_imgs]
        if existing_maps:
            orm_res = max(img.size[0] for img in existing_maps)
        else:
            orm_res = int(config["bake_global"].get("resolution", 2048))

        for img_key in ["AO", "Rough", "Metal"]:
            if img_key in baked_imgs:
                baked_imgs[img_key].reload()

        orm_img = bpy.data.images.new("ORM_Final", orm_res, orm_res, float_buffer=True)
        set_image_colorspace(orm_img, "Non-Color")

        px_count = orm_res * orm_res
        new_px = [0.0] * (px_count * 4)
        default_ao, default_rough, default_metal = 1.0, 0.5, 0.0

        def get_pixel_data(img, default_val):
            if img is None:
                return [default_val] * (px_count * 4)
            n = px_count * 4
            px = [0.0] * n
            try:
                img.pixels.foreach_get(px)
            except Exception:
                px = list(img.pixels)
            if len(px) < n:
                px.extend([default_val] * (n - len(px)))
            return px

        ao_px = get_pixel_data(baked_imgs.get("AO"), default_ao)
        ro_px = get_pixel_data(baked_imgs.get("Rough"), default_rough)
        me_px = get_pixel_data(baked_imgs.get("Metal"), default_metal)

        for i in range(0, px_count * 4, 4):
            new_px[i] = ao_px[i]
            new_px[i + 1] = ro_px[i]
            new_px[i + 2] = me_px[i]
            new_px[i + 3] = 1.0

        try:
            orm_img.pixels.foreach_set(new_px)
        except Exception:
            orm_img.pixels = new_px
        orm_img.update()

        set_sub_prog(90)
        save_image(orm_img, temp_dir / f"{low_name}_aoRM.png")
        set_sub_prog(100)

        current_step += 1
        set_sub_prog(0)
        set_main_prog((current_step / total_steps) * 100)
        log("🔗 正在组装PBR材质...")

        set_sub_prog(30)
        f_mat = bpy.data.materials.new("Baked_PBR")
        f_mat.use_nodes = True

        nodes = f_mat.node_tree.nodes
        links = f_mat.node_tree.links
        nodes.clear()

        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (300, 300)

        output = nodes.new("ShaderNodeOutputMaterial")
        output.location = (500, 300)

        links.new(bsdf.outputs[0], output.inputs[0])

        if "Color" in baked_imgs:
            tex_color = nodes.new("ShaderNodeTexImage")
            tex_color.image = baked_imgs["Color"]
            tex_color.location = (-200, 400)
            set_image_colorspace(tex_color.image, "sRGB")
            links.new(tex_color.outputs[0], bsdf.inputs["Base Color"])
            log("   🔗 已连接颜色贴图")

        if "Normal" in baked_imgs:
            tex_normal = nodes.new("ShaderNodeTexImage")
            tex_normal.image = baked_imgs["Normal"]
            tex_normal.location = (-200, 200)
            set_image_colorspace(tex_normal.image, "Non-Color")

            normal_map = nodes.new("ShaderNodeNormalMap")
            normal_map.location = (50, 200)

            links.new(tex_normal.outputs[0], normal_map.inputs[1])
            links.new(normal_map.outputs[0], bsdf.inputs["Normal"])
            log("   🔗 已连接法线贴图")

        tex_orm = nodes.new("ShaderNodeTexImage")
        tex_orm.image = orm_img
        tex_orm.location = (-200, 0)
        set_image_colorspace(tex_orm.image, "Non-Color")

        separate = new_separate_color_node(nodes)
        separate.location = (50, 0)

        gname = "Gltf Settings"
        grp = bpy.data.node_groups.get(gname) or bpy.data.node_groups.new(gname, "ShaderNodeTree")
        ensure_node_group_float_input(grp, "Occlusion")

        gnode = nodes.new("ShaderNodeGroup")
        gnode.node_tree = grp
        gnode.location = (250, -100)

        links.new(tex_orm.outputs[0], separate.inputs[0])
        links.new(separate.outputs[0], gnode.inputs["Occlusion"])
        links.new(separate.outputs[1], bsdf.inputs["Roughness"])
        links.new(separate.outputs[2], bsdf.inputs["Metallic"])
        log("   🔗 已连接ORM贴图")

        low_obj.data.materials.clear()
        low_obj.data.materials.append(f_mat)
        set_sub_prog(100)
        log("✅ 材质已应用到低模")

        if _pack_images:
            for img in list(baked_imgs.values()) + [orm_img]:
                if img is None:
                    continue
                try:
                    img.pack()
                    log(f"📦 已打包贴图: {img.name}")
                except Exception as e:
                    log(f"⚠️ 打包贴图失败 {img.name}: {e}")

        exported_files = []
        if do_export and out_base is not None:
            log("📦 开始导出模型文件...")
            if export_glb:
                current_step += 1
                set_sub_prog(0)
                set_main_prog((current_step / total_steps) * 100)
                glb_path = Path(f"{out_base}.glb")
                export_model(low_obj, glb_path, "GLB")
                exported_files.append(glb_path)
                set_sub_prog(100)

            if export_fbx:
                current_step += 1
                set_sub_prog(0)
                set_main_prog((current_step / total_steps) * 100)
                fbx_path = Path(f"{out_base}.fbx")
                export_model(low_obj, fbx_path, "FBX")
                exported_files.append(fbx_path)
                set_sub_prog(100)

            if export_obj:
                current_step += 1
                set_sub_prog(0)
                set_main_prog((current_step / total_steps) * 100)
                obj_path = Path(f"{out_base}.obj")
                export_model(low_obj, obj_path, "OBJ")
                exported_files.append(obj_path)
                set_sub_prog(100)

        set_sub_prog(100)
        set_main_prog(100)
        time.sleep(0.5)
        log("✨ 任务圆满完成！")

        if not _save_temp:
            if temp_dir.exists():
                try:
                    shutil.rmtree(temp_dir)
                    log(f"🗑️ 已删除临时贴图文件夹: {temp_dir}")
                except Exception as e:
                    log(f"⚠️ 删除临时文件夹失败: {e}")
        else:
            try:
                all_files = list(temp_dir.glob("*.*"))
                composite_files = []
                separate_files = []
                for file_path in all_files:
                    file_name = file_path.name
                    if "_aoRM." in file_name:
                        composite_files.append(file_path)
                    elif any(marker in file_name for marker in ["_ao.", "_Metallic.", "_Roughness."]):
                        separate_files.append(file_path)
                files_to_delete = []
                if not _save_composite:
                    files_to_delete.extend(composite_files)
                if not _save_separate:
                    files_to_delete.extend(separate_files)
                for file_path in files_to_delete:
                    if file_path.exists():
                        try:
                            file_path.unlink()
                            log(f"🗑️ 已删除贴图: {file_path.name}")
                        except Exception as e:
                            log(f"⚠️ 删除贴图失败: {file_path.name} - {e}")
                log(f"📁 临时贴图保存在: {temp_dir}")
            except Exception as e:
                log(f"⚠️ 处理临时贴图失败: {e}")

        if exported_files:
            log("📦 导出的模型文件:")
            for file_path in exported_files:
                log(f"   - {file_path.name}")

        print("TASK_COMPLETE:SUCCESS", flush=True)
        return {"ok": True, "exported": [str(p) for p in exported_files], "temp_dir": str(temp_dir), "material": f_mat.name}
    except Exception as e:
        log(f"💥 错误: {str(e)}")
        log(f"详细堆栈:\\n{traceback.format_exc()}")
        raise
    finally:
        try:
            if high_obj is not None:
                cleanup_bake_temp_emissions(high_obj)
            if high_orig_matrix is not None and high_obj is not None:
                restore_object_matrix(high_obj, high_orig_matrix)
            restore_color_management(cm_backup)
        except Exception as cleanup_err:
            log(f"⚠️ 收尾清理失败: {cleanup_err}")
        _log_callback = None
        _progress_callback = None


def _cli_main():
    script_dir = Path(__file__).resolve().parent
    config_path = script_dir / "config.ini"
    config = configparser.ConfigParser()
    if config_path.exists():
        config.read(config_path, encoding="utf-8")
    else:
        config = default_config()

    if "bake_global" not in config:
        log("💥 错误: config.ini 缺少 [bake_global] 段")
        sys.exit(1)

    if "--" not in sys.argv:
        log("💥 错误: 缺少 -- 参数分隔符")
        sys.exit(1)

    args = sys.argv[sys.argv.index("--") + 1 :]
    if len(args) < 3:
        log("💥 错误: 需要 high low out_base 三个参数")
        sys.exit(1)

    high_p, low_p, out_base = Path(args[0]), Path(args[1]), Path(args[2])
    save_temp = len(args) > 3 and args[3] == "1"
    save_comp = len(args) > 4 and args[4] == "1"
    save_sep = len(args) > 5 and args[5] == "1"
    format_string = args[6] if len(args) > 6 else "0,0,0"
    parts = format_string.split(",")
    export_glb = len(parts) > 0 and parts[0] == "1"
    export_fbx = len(parts) > 1 and parts[1] == "1"
    export_obj = len(parts) > 2 and parts[2] == "1"

    try:
        run_bake(
            high_p,
            low_p,
            out_base,
            config,
            save_temp_image=save_temp,
            save_composite_image=save_comp,
            save_separate_image=save_sep,
            export_glb=export_glb,
            export_fbx=export_fbx,
            export_obj=export_obj,
            clear_scene=True,
            pack_images=True,
        )
    except Exception:
        sys.exit(1)


if __name__ == "__main__":
    _cli_main()
