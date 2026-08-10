# -*- coding: utf-8 -*-
# 作者：晦冥
import bpy, sys, os, traceback, configparser, time, shutil
from pathlib import Path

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
    scene.render.engine = 'CYCLES'
    try:
        scene.cycles.device = 'GPU'
    except Exception:
        scene.cycles.device = 'CPU'

    global_sec = config['bake_global']
    use_adaptive = global_sec.getboolean('use_adaptive_sampling', fallback=True)
    adaptive_thresh = float(global_sec.get('adaptive_threshold', 0.01))
    cage_extrusion = float(global_sec.get('cage_extrusion', 0.005))
    # Remesh/SmartUV 后 ADJACENT_FACES margin 可能空指针崩溃，默认 EXTEND + 8
    margin = int(global_sec.get('margin', 8))

    scene.cycles.use_adaptive_sampling = use_adaptive
    scene.cycles.adaptive_threshold = adaptive_thresh
    scene.render.bake.margin = margin
    try:
        scene.render.bake.margin_type = 'EXTEND'
    except Exception:
        pass

    cm_backup = {
        'view_transform': scene.view_settings.view_transform,
        'look': scene.view_settings.look,
    }
    scene.view_settings.view_transform = 'Raw'
    scene.view_settings.look = 'None'

    return cage_extrusion, cm_backup, margin


def safe_object_bake(bake_type, *, cage_extrusion, margin, normal_space=None):
    """执行 bpy.ops.object.bake，优先 EXTEND margin，避免 ADJACENT_FACES 崩溃。"""
    scene = bpy.context.scene
    try:
        scene.render.bake.margin_type = 'EXTEND'
    except Exception:
        pass
    scene.render.bake.margin = int(margin)

    bake_params = {
        'use_selected_to_active': True,
        'cage_extrusion': float(cage_extrusion),
        'margin': int(margin),
    }
    try:
        bake_params['margin_type'] = 'EXTEND'
    except Exception:
        pass
    if normal_space:
        bake_params['normal_space'] = normal_space

    try:
        bpy.ops.object.bake(type=bake_type, **bake_params)
        return
    except TypeError:
        bake_params.pop('margin_type', None)
        try:
            bpy.ops.object.bake(type=bake_type, **bake_params)
            return
        except Exception:
            pass
    except Exception as e:
        log(f'⚠️ 烘焙失败(margin={margin}): {e}，尝试 margin=0…')

    bake_params['margin'] = 0
    scene.render.bake.margin = 0
    bake_params.pop('margin_type', None)
    bpy.ops.object.bake(type=bake_type, **bake_params)


def restore_color_management(cm_backup):
    if not cm_backup:
        return
    scene = bpy.context.scene
    try:
        vt = cm_backup.get('view_transform', 'Standard')
        look = cm_backup.get('look', 'None')
        try:
            scene.view_settings.view_transform = vt
        except Exception:
            for cand in ('AgX', 'Filmic', 'Standard', 'Raw'):
                try:
                    scene.view_settings.view_transform = cand
                    break
                except Exception:
                    continue
        try:
            scene.view_settings.look = look
        except Exception:
            scene.view_settings.look = 'None'
        log(f"🔧 已还原色管: {scene.view_settings.view_transform} / {scene.view_settings.look}")
    except Exception as e:
        log(f'⚠️ 还原色管失败: {e}')

def setup_high_poly_source(obj, attr_name):
    if not obj.data.materials:
        return []
    
    saved_states = []
    for mat in obj.data.materials:
        if not mat.use_nodes:
            continue
        
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        
        bsdf_nodes = [n for n in nodes if n.type == 'BSDF_PRINCIPLED']
        if not bsdf_nodes:
            continue
        
        bsdf = bsdf_nodes[0]
        output_nodes = [n for n in nodes if n.type == 'OUTPUT_MATERIAL']
        if not output_nodes:
            continue
        
        output = output_nodes[0]
        orig_from = None
        if output.inputs[0].is_linked:
            orig_from = output.inputs[0].links[0].from_socket
        
        emit = nodes.new('ShaderNodeEmission')
        emit.location = (0, 0)
        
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
        
        links.new(emit.outputs[0], output.inputs[0])
        saved_states.append({'mat': mat, 'emit_node': emit, 'orig_from': orig_from, 'bsdf': bsdf})
    
    return saved_states if saved_states else None

def restore_high_poly_source(obj, saved_states):
    if not saved_states:
        return
    
    for state in saved_states:
        mat = state['mat']
        emit_node = state['emit_node']
        orig_from = state['orig_from']
        
        if emit_node:
            node_names = [n.name for n in mat.node_tree.nodes]
            if emit_node.name in node_names:
                mat.node_tree.nodes.remove(emit_node)
        
        output_nodes = [n for n in mat.node_tree.nodes if n.type == 'OUTPUT_MATERIAL']
        if output_nodes and orig_from:
            output = output_nodes[0]
            if output.inputs[0].is_linked:
                for link in output.inputs[0].links:
                    mat.node_tree.links.remove(link)
            mat.node_tree.links.new(orig_from, output.inputs[0])

def load_mesh(p):
    ext = p.suffix.lower()
    if ext == '.fbx':
        bpy.ops.import_scene.fbx(filepath=str(p))
    elif ext in ('.glb', '.gltf'):
        bpy.ops.import_scene.gltf(filepath=str(p))
    elif ext == '.obj':
        bpy.ops.wm.obj_import(filepath=str(p))
    
    mesh_objects = [o for o in bpy.context.selected_objects if o.type == 'MESH']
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
    bpy.ops.object.select_all(action='DESELECT')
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

    约取 max 边长的 0.5%，夹在 [0.001, 0.02]，且不超过 min 边的 15%。
    自动笼模式直接使用返回值，勿再与偏大手动默认值取 max。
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


def triangulate_oversized_faces(obj, *, area_ratio=8.0, ngon_ratio=5.0, refine_poke=False):
    """拆 n-gon；可选受限 poke（仅 Remesh 后开启，避免用户低模面数暴涨）。"""
    import bmesh

    if obj is None or obj.type != 'MESH' or obj.data is None:
        return 0
    mesh = obj.data
    faces_before = len(mesh.polygons)
    total = 0
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.faces.ensure_lookup_table()
        if not bm.faces:
            return 0
        to_tri = [f for f in bm.faces if len(f.verts) >= 5]
        if to_tri:
            bmesh.ops.triangulate(bm, faces=to_tri)
            total += len(to_tri)
            bm.to_mesh(mesh)
            mesh.update()
        if refine_poke:
            max_faces = max(faces_before * 2, faces_before + 1000)
            for _ in range(3):
                if len(mesh.polygons) >= max_faces:
                    break
                bm.free()
                bm = bmesh.new()
                bm.from_mesh(mesh)
                bm.faces.ensure_lookup_table()
                areas = [f.calc_area() for f in bm.faces]
                if not areas:
                    break
                median = max(float(sorted(areas)[len(areas) // 2]), 1e-12)
                big_thresh = median * float(area_ratio)
                targets = [f for f in bm.faces if f.calc_area() > big_thresh]
                if not targets:
                    break
                budget = max(1, max_faces - len(bm.faces))
                targets = targets[:budget]
                n = len(targets)
                bmesh.ops.poke(bm, faces=targets)
                bm.to_mesh(mesh)
                mesh.update()
                total += n
    finally:
        bm.free()
    if total:
        kind = "n-gon三角化+受限poke" if refine_poke else "n-gon三角化"
        log(f'✂ 已{kind}: {total} 处（面数 {faces_before} → {len(mesh.polygons)}）')
    return total


def shrinkwrap_low_to_high(low_obj, high_obj, *, offset=0.0):
    """将低模顶点吸附到高模表面（需已大致重合）。"""
    if low_obj is None or high_obj is None:
        return False
    if low_obj.type != 'MESH' or high_obj.type != 'MESH':
        return False

    for o in bpy.context.view_layer.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    low_obj.select_set(True)
    bpy.context.view_layer.objects.active = low_obj
    if low_obj.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    old = low_obj.modifiers.get('BakeHTL_Shrinkwrap')
    if old:
        low_obj.modifiers.remove(old)

    mod = low_obj.modifiers.new('BakeHTL_Shrinkwrap', 'SHRINKWRAP')
    mod.target = high_obj
    mod.wrap_method = 'NEAREST_SURFACEPOINT'
    try:
        mod.wrap_mode = 'ON_SURFACE'
    except Exception:
        pass
    try:
        mod.offset = float(offset)
    except Exception:
        pass

    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as e:
        try:
            bpy.ops.object.convert(target='MESH')
        except Exception as e2:
            log(f'⚠️ Shrinkwrap 应用失败: {e} / {e2}')
            leftover = low_obj.modifiers.get('BakeHTL_Shrinkwrap')
            if leftover:
                low_obj.modifiers.remove(leftover)
            return False

    bpy.context.view_layer.update()
    log(f'📌 已将低模吸附到高模表面: {low_obj.name} → {high_obj.name}')
    return True


def align_high_to_low(high_obj, low_obj, scale_tol=0.02):
    """将高模对齐到低模：应用导入变换、统一缩放、对齐包围盒中心。
    Selected-to-Active 烘焙要求高低模在世界空间重合；FBX/OBJ 常带位移、90°旋转或单位缩放差异。
    """
    from mathutils import Vector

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
    return scale_factor


def default_config():
    cfg = configparser.ConfigParser()
    cfg.read_string("""
[bake_global]
resolution = 2048
cage_extrusion = 0.005
margin = 8
auto_cage = True
align_objects = True
remesh_level = 7
merge_angle = 30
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
    export_glb=True,
    export_fbx=False,
    export_obj=False,
    clear_scene=True,
    high_obj=None,
    low_obj=None,
    log_callback=None,
    progress_callback=None,
    align=True,
    auto_cage=True,
):
    """执行高低模烘焙。可供 Blender CLI 脚本与插件共用。"""
    global _log_callback, _progress_callback
    _log_callback = log_callback
    _progress_callback = progress_callback

    # localize flags used by cleanup logic below
    _save_temp = bool(save_temp_image)
    _save_composite = bool(save_composite_image)
    _save_separate = bool(save_separate_image)
    cm_backup = None

    if config is None:
        config = default_config()
    elif not isinstance(config, configparser.ConfigParser):
        # allow dict-like from addon
        cfg = configparser.ConfigParser()
        if hasattr(config, "sections"):
            config = config
        else:
            raise TypeError("config must be ConfigParser")

    if "bake_global" not in config:
        raise RuntimeError("config 缺少 [bake_global] 段")

    # config 可覆盖 align / auto_cage
    global_sec = config['bake_global']
    if 'align_objects' in global_sec:
        align = global_sec.getboolean('align_objects', fallback=align)
    if 'auto_cage' in global_sec:
        auto_cage = global_sec.getboolean('auto_cage', fallback=auto_cage)

    if clear_scene:
        try:
            bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
        except Exception:
            bpy.ops.wm.read_factory_settings(use_empty=True)

    cage_extrusion, cm_backup, bake_margin = setup_render_engine(config)

    if not (export_glb or export_fbx or export_obj):
        export_glb = True
        log("⚠️ 未选择任何输出格式，默认使用GLB格式")

    log(f"📤 导出格式设置 - GLB:{export_glb}, FBX:{export_fbx}, OBJ:{export_obj}")

    high_p = Path(high_path) if high_path else Path("high")
    low_p = Path(low_path) if low_path else Path("low")
    out_base = Path(out_base)
    out_dir = out_base.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    low_p_filename = low_p.stem if low_obj is None else (low_obj.name)
    temp_dir = out_dir / f"{low_p_filename}_texture"
    temp_dir.mkdir(parents=True, exist_ok=True)
    log(f"📁 临时贴图将保存到: {temp_dir}")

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

    try:
        total_steps = (0 if high_obj and low_obj else 2) + len(tasks) + 1 + 1 + sum([export_glb, export_fbx, export_obj])
        if high_obj is None or low_obj is None:
            total_steps = 2 + len(tasks) + 1 + 1 + sum([export_glb, export_fbx, export_obj])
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
            align_high_to_low(high_obj, low_obj)
        else:
            ok, dist, limit = objects_roughly_overlap(high_obj, low_obj, cage_extrusion)
            if not ok:
                raise RuntimeError(
                    f"高低模未重合：中心距离 {dist:.4f}m，当前笼外扩仅允许约 {limit:.4f}m。"
                    f"请开启「烘焙前对齐高低模」，或手动把高低模叠到同一位置后再烘焙。"
                )
            log(f"🔧 已跳过对齐，中心距离 {dist:.4f}m（阈值 {limit:.4f}m）")

        # 已有低模不做三角化/poke：烘焙不要求三角网格，拆 n-gon 会暴涨面数

        try:
            shrinkwrap_low_to_high(low_obj, high_obj, offset=0.0)
        except Exception as e:
            log(f"⚠️ 低模吸附高模跳过: {e}")

        if auto_cage:
            cage_extrusion, _auto_v = estimate_cage_extrusion(high_obj, low_obj)
            bpy.context.scene.render.bake.cage_extrusion = cage_extrusion
            log(f"🔧 自动笼外扩: {cage_extrusion:.4f}m（按包围盒估算，避免打穿薄壁）")
        else:
            bpy.context.scene.render.bake.cage_extrusion = float(cage_extrusion)
            log(f"🔧 笼外扩: {cage_extrusion:.4f}m（手动）")

        # 烘焙前必须有 UV（Remesh / 部分导入会丢 UV）
        if not has_valid_uv(low_obj):
            log("🧭 低模缺少有效 UV，开始自动展开…")
            ensure_smart_uv(low_obj, force=True)
        if not has_valid_uv(low_obj):
            raise RuntimeError(f'低模 "{low_obj.name}" 仍无有效 UV，无法烘焙')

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
            img.colorspace_settings.name = "sRGB" if m["is_c"] else "Non-Color"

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
            if m["type"] == "EMIT" and m["attr"]:
                saved_states = setup_high_poly_source(high_obj, m["attr"])
                log(f"   📊 处理了 {len(saved_states) if saved_states else 0} 个材质")

            set_sub_prog(80)
            bpy.ops.object.select_all(action="DESELECT")
            high_obj.select_set(True)
            low_obj.select_set(True)
            bpy.context.view_layer.objects.active = low_obj

            margin = bake_margin
            log(f"   正在烘焙 {m['k']}... (margin={margin}, EXTEND)")

            normal_space = "TANGENT" if m["type"] == "NORMAL" else None
            safe_object_bake(
                m["type"],
                cage_extrusion=cage_extrusion,
                margin=margin,
                normal_space=normal_space,
            )

            set_sub_prog(90)
            save_image(img, temp_dir / f"{low_name}_{m['suf']}.png")
            baked_imgs[m["k"]] = img

            if saved_states:
                restore_high_poly_source(high_obj, saved_states)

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
        orm_img.colorspace_settings.name = "Non-Color"

        px_count = orm_res * orm_res
        new_px = [0.0] * (px_count * 4)
        default_ao, default_rough, default_metal = 1.0, 0.5, 0.0

        def get_pixel_data(img, default_val):
            if img is None:
                return [default_val] * (px_count * 4)
            px = list(img.pixels)
            if len(px) < px_count * 4:
                px.extend([default_val] * (px_count * 4 - len(px)))
            return px

        ao_px = get_pixel_data(baked_imgs.get("AO"), default_ao)
        ro_px = get_pixel_data(baked_imgs.get("Rough"), default_rough)
        me_px = get_pixel_data(baked_imgs.get("Metal"), default_metal)

        for i in range(0, px_count * 4, 4):
            new_px[i] = ao_px[i]
            new_px[i + 1] = ro_px[i]
            new_px[i + 2] = me_px[i]
            new_px[i + 3] = 1.0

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
            tex_color.image.colorspace_settings.name = "sRGB"
            links.new(tex_color.outputs[0], bsdf.inputs["Base Color"])
            log("   🔗 已连接颜色贴图")

        if "Normal" in baked_imgs:
            tex_normal = nodes.new("ShaderNodeTexImage")
            tex_normal.image = baked_imgs["Normal"]
            tex_normal.location = (-200, 200)
            tex_normal.image.colorspace_settings.name = "Non-Color"

            normal_map = nodes.new("ShaderNodeNormalMap")
            normal_map.location = (50, 200)

            links.new(tex_normal.outputs[0], normal_map.inputs[1])
            links.new(normal_map.outputs[0], bsdf.inputs["Normal"])
            log("   🔗 已连接法线贴图")

        tex_orm = nodes.new("ShaderNodeTexImage")
        tex_orm.image = orm_img
        tex_orm.location = (-200, 0)
        tex_orm.image.colorspace_settings.name = "Non-Color"

        separate = nodes.new("ShaderNodeSeparateColor")
        separate.location = (50, 0)

        gname = "Gltf Settings"
        grp = bpy.data.node_groups.get(gname) or bpy.data.node_groups.new(gname, "ShaderNodeTree")
        if not grp.interface.items_tree.get("Occlusion"):
            grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")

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
        log("✅ 材质组装完成")

        log("📦 开始导出模型文件...")
        exported_files = []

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

        if exported_files:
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
        else:
            log("⚠️ 模型未成功导出，不处理临时贴图")

        if exported_files:
            log("📦 导出的模型文件:")
            for file_path in exported_files:
                log(f"   - {file_path.name}")

        print("TASK_COMPLETE:SUCCESS", flush=True)
        return {"ok": True, "exported": [str(p) for p in exported_files], "temp_dir": str(temp_dir)}

    except Exception as e:
        log(f"💥 错误: {str(e)}")
        log(f"详细堆栈:\\n{traceback.format_exc()}")
        raise
    finally:
        try:
            restore_color_management(cm_backup)
        except Exception:
            pass
        _log_callback = None
        _progress_callback = None


# ---------- 自动低模 / 烘培低模 ----------

AUTO_REMESH_NAME = "BakeHTL_Remesh"
AUTO_DECIMATE_NAME = "BakeHTL_Decimate"


def remove_existing_auto_modifiers(obj):
    if obj is None:
        return
    for name in (AUTO_REMESH_NAME, AUTO_DECIMATE_NAME):
        mod = obj.modifiers.get(name)
        if mod:
            obj.modifiers.remove(mod)


def add_auto_low_modifiers(obj, *, octree_depth=7, merge_angle_deg=30.0):
    """Remesh(SHARP) + Decimate(平面溶解)。"""
    import math

    if obj is None or obj.type != "MESH":
        raise RuntimeError("自动低模需要网格物体")

    for o in bpy.context.view_layer.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    remove_existing_auto_modifiers(obj)

    remesh = obj.modifiers.new(AUTO_REMESH_NAME, "REMESH")
    remesh.mode = "SHARP"
    remesh.octree_depth = int(octree_depth)
    try:
        remesh.scale = 0.9
    except Exception:
        pass
    try:
        remesh.use_remove_disconnected = True
    except Exception:
        pass
    try:
        remesh.threshold = 1.0
    except Exception:
        pass
    try:
        remesh.sharpness = 1.0
    except Exception:
        pass
    try:
        remesh.use_smooth_shade = False
    except Exception:
        pass

    decimate = obj.modifiers.new(AUTO_DECIMATE_NAME, "DECIMATE")
    decimate.decimate_type = "DISSOLVE"
    decimate.angle_limit = math.radians(float(merge_angle_deg))
    try:
        decimate.delimit = {"NORMAL", "SHARP", "SEAM", "MATERIAL"}
    except Exception:
        try:
            decimate.delimit = {"NORMAL"}
        except Exception:
            pass
    try:
        decimate.use_dissolve_boundaries = False
    except Exception:
        pass

    log(
        f"🧩 已为 {obj.name} 添加自动低模修改器："
        f"Remesh(SHARP) 细分级别={octree_depth}，"
        f"Decimate 合并角度={merge_angle_deg:.0f}°"
    )
    return remesh, decimate


def duplicate_as_low(high_obj):
    for o in bpy.context.view_layer.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    high_obj.select_set(True)
    bpy.context.view_layer.objects.active = high_obj
    bpy.ops.object.duplicate(linked=False)
    low = bpy.context.active_object
    low.name = f"{high_obj.name}_Low"
    remove_existing_auto_modifiers(low)
    log(f"📄 已复制高模为低模: {low.name}")
    return low


def apply_all_modifiers(obj):
    if obj is None or obj.type != "MESH" or not obj.modifiers:
        return []
    for o in bpy.context.view_layer.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    applied = []
    while obj.modifiers:
        name = obj.modifiers[0].name
        try:
            bpy.ops.object.modifier_apply(modifier=name)
            applied.append(name)
        except Exception as e:
            log(f"⚠️ 无法应用修改器 {name}: {e}，改用 Convert→Mesh")
            try:
                bpy.ops.object.convert(target="MESH")
            except Exception as e2:
                log(f"❌ 应用修改器失败: {e2}")
            break
    if applied:
        log(f"🔧 已应用修改器: {', '.join(applied)}")
        log(
            f"ℹ️ 应用后保留 Decimate 面数（含 n-gon）: {len(obj.data.polygons)} 面"
            f"——不做三角化/poke，否则面数会从数千暴涨到数万"
        )
    # Remesh 会毁掉 UV，必须重建
    try:
        ensure_smart_uv(obj)
    except Exception as e:
        log(f"⚠️ 自动展 UV 失败: {e}")
    return applied


def has_valid_uv(obj, area_eps=1e-12):
    if obj is None or obj.type != "MESH" or not obj.data.uv_layers:
        return False
    import bmesh

    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        uv_layer = bm.loops.layers.uv.active
        if uv_layer is None:
            return False
        for face in bm.faces:
            uvs = [loop[uv_layer].uv for loop in face.loops]
            if len(uvs) < 3:
                continue
            area = 0.0
            for i in range(len(uvs)):
                a = uvs[i]
                b = uvs[(i + 1) % len(uvs)]
                area += a.x * b.y - b.x * a.y
            if abs(area) * 0.5 > area_eps:
                return True
        return False
    finally:
        bm.free()


def ensure_smart_uv(obj, force=False):
    """确保低模有可用 UV；Remesh 后强制智能 UV 投射。"""
    import math

    if obj is None or obj.type != "MESH":
        return False
    if not force and has_valid_uv(obj):
        return False

    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    mesh.uv_layers.active = mesh.uv_layers[0]

    for o in bpy.context.view_layer.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    angle_rad = math.radians(66.0)
    kwargs = {
        "angle_limit": angle_rad,
        "island_margin": 0.0,
        "area_weight": 0.0,
        "correct_aspect": True,
        "scale_to_bounds": False,
    }
    try:
        kwargs["margin_method"] = "SCALED"
        kwargs["rotate_method"] = "AXIS_ALIGNED_Y"
        bpy.ops.uv.smart_project(**kwargs)
    except TypeError:
        kwargs.pop("margin_method", None)
        kwargs.pop("rotate_method", None)
        try:
            bpy.ops.uv.smart_project(**kwargs)
        except TypeError:
            bpy.ops.uv.smart_project(angle_limit=angle_rad, island_margin=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    log(f"🧭 已用「智能 UV 投射」为 {obj.name} 生成 UV（Remesh 后重建）")
    return True


def run_auto_low(
    high_path,
    out_low_path,
    config=None,
    *,
    remesh_level=7,
    merge_angle=30.0,
    export_glb=False,
    export_fbx=True,
    export_obj=False,
    log_callback=None,
    progress_callback=None,
):
    """从高模生成低模并导出（不烘焙）。"""
    global _log_callback, _progress_callback
    _log_callback = log_callback
    _progress_callback = progress_callback

    if config is None:
        config = default_config()

    try:
        bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
    except Exception:
        bpy.ops.wm.read_factory_settings(use_empty=True)

    set_main_prog(5)
    log("▶ 自动低模…")
    high_obj = load_mesh(Path(high_path))
    if not high_obj:
        raise RuntimeError("无法导入高模文件")

    set_main_prog(20)
    low_obj = duplicate_as_low(high_obj)
    add_auto_low_modifiers(low_obj, octree_depth=remesh_level, merge_angle_deg=merge_angle)
    set_main_prog(50)
    apply_all_modifiers(low_obj)
    set_main_prog(70)

    out_low_path = Path(out_low_path)
    out_low_path.parent.mkdir(parents=True, exist_ok=True)

    if not (export_glb or export_fbx or export_obj):
        # 按后缀推断
        ext = out_low_path.suffix.lower()
        if ext == ".glb":
            export_glb = True
        elif ext == ".obj":
            export_obj = True
        else:
            export_fbx = True
            if not out_low_path.suffix:
                out_low_path = out_low_path.with_suffix(".fbx")

    exported = []
    stem = out_low_path.with_suffix("")
    if export_fbx:
        p = Path(f"{stem}.fbx") if export_glb or export_obj else out_low_path.with_suffix(".fbx")
        if out_low_path.suffix.lower() == ".fbx":
            p = out_low_path
        export_model(low_obj, p, "FBX")
        exported.append(p)
    if export_glb:
        p = out_low_path if out_low_path.suffix.lower() == ".glb" else Path(f"{stem}.glb")
        export_model(low_obj, p, "GLB")
        exported.append(p)
    if export_obj:
        p = out_low_path if out_low_path.suffix.lower() == ".obj" else Path(f"{stem}.obj")
        export_model(low_obj, p, "OBJ")
        exported.append(p)

    set_main_prog(100)
    log("✨ 自动低模完成！")
    print("TASK_COMPLETE:SUCCESS", flush=True)
    _log_callback = None
    _progress_callback = None
    return {"ok": True, "exported": [str(p) for p in exported], "low_obj": low_obj.name}


def run_bake_low(
    high_path,
    low_path,
    out_base,
    config=None,
    *,
    remesh_level=7,
    merge_angle=30.0,
    save_temp_image=False,
    save_composite_image=False,
    save_separate_image=False,
    export_glb=True,
    export_fbx=False,
    export_obj=False,
    log_callback=None,
    progress_callback=None,
):
    """自动低模后再高低模烘焙。low_path 可为 '-' / 空表示从高模复制。"""
    global _log_callback, _progress_callback
    _log_callback = log_callback
    _progress_callback = progress_callback

    if config is None:
        config = default_config()

    try:
        bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
    except Exception:
        bpy.ops.wm.read_factory_settings(use_empty=True)

    log("▶ 烘培低模…")
    set_main_prog(5)
    high_obj = load_mesh(Path(high_path))
    if not high_obj:
        raise RuntimeError("无法导入高模文件")

    low_path_s = str(low_path) if low_path is not None else ""
    use_existing = (
        low_path_s
        and low_path_s not in ("-", ".", "")
        and Path(low_path_s).exists()
    )
    if use_existing:
        log(f"📥 使用已有低模: {low_path_s}（跳过自动 Remesh）")
        low_obj = load_mesh(Path(low_path_s))
        if not low_obj:
            raise RuntimeError("无法导入低模文件")
        set_main_prog(25)
    else:
        low_obj = duplicate_as_low(high_obj)
        set_main_prog(15)
        add_auto_low_modifiers(low_obj, octree_depth=remesh_level, merge_angle_deg=merge_angle)
        apply_all_modifiers(low_obj)
        set_main_prog(25)
        # 仅新生成的自动低模另存旁路文件
        try:
            out_base_p = Path(out_base)
            side_low = out_base_p.parent / f"{out_base_p.name}_auto_low.fbx"
            export_model(low_obj, side_low, "FBX")
            log(f"💾 已另存自动低模: {side_low.name}")
        except Exception as e:
            log(f"⚠️ 另存自动低模跳过: {e}")

    return run_bake(
        high_path,
        low_path if use_existing else high_path,
        out_base,
        config,
        save_temp_image=save_temp_image,
        save_composite_image=save_composite_image,
        save_separate_image=save_separate_image,
        export_glb=export_glb,
        export_fbx=export_fbx,
        export_obj=export_obj,
        clear_scene=False,
        high_obj=high_obj,
        low_obj=low_obj,
        log_callback=log_callback,
        progress_callback=progress_callback,
    )


def _resolve_config_path() -> Path:
    script_dir = Path(__file__).resolve().parent
    local = script_dir / "config.ini"
    if local.exists():
        return local
    repo = script_dir.parent / "config" / "config.ini"
    return repo if repo.exists() else local


def _cli_main():
    config_path = _resolve_config_path()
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
    if not args:
        log("💥 错误: 缺少参数")
        sys.exit(1)

    # 兼容：首参为模式，或直接 high/low/out（旧版 bake）
    mode = "bake"
    if args[0] in ("bake", "auto_low", "bake_low"):
        mode = args[0]
        args = args[1:]

    remesh_level = int(config["bake_global"].get("remesh_level", 7))
    merge_angle = float(config["bake_global"].get("merge_angle", 30))

    try:
        if mode == "auto_low":
            if len(args) < 2:
                log("💥 错误: auto_low 需要 high out_low")
                sys.exit(1)
            high_p, out_low = Path(args[0]), Path(args[1])
            format_string = args[2] if len(args) > 2 else "0,1,0"
            parts = format_string.split(",")
            run_auto_low(
                high_p,
                out_low,
                config,
                remesh_level=remesh_level,
                merge_angle=merge_angle,
                export_glb=len(parts) > 0 and parts[0] == "1",
                export_fbx=len(parts) > 1 and parts[1] == "1",
                export_obj=len(parts) > 2 and parts[2] == "1",
            )
        elif mode == "bake_low":
            if len(args) < 3:
                log("💥 错误: bake_low 需要 high low_or_- out_base")
                sys.exit(1)
            high_p, low_p, out_base = Path(args[0]), Path(args[1]), Path(args[2])
            save_temp = len(args) > 3 and args[3] == "1"
            save_comp = len(args) > 4 and args[4] == "1"
            save_sep = len(args) > 5 and args[5] == "1"
            format_string = args[6] if len(args) > 6 else "1,0,0"
            parts = format_string.split(",")
            run_bake_low(
                high_p,
                low_p,
                out_base,
                config,
                remesh_level=remesh_level,
                merge_angle=merge_angle,
                save_temp_image=save_temp,
                save_composite_image=save_comp,
                save_separate_image=save_sep,
                export_glb=len(parts) > 0 and parts[0] == "1",
                export_fbx=len(parts) > 1 and parts[1] == "1",
                export_obj=len(parts) > 2 and parts[2] == "1",
            )
        else:
            if len(args) < 3:
                log("💥 错误: 需要 high low out_base 三个参数")
                sys.exit(1)
            high_p, low_p, out_base = Path(args[0]), Path(args[1]), Path(args[2])
            save_temp = len(args) > 3 and args[3] == "1"
            save_comp = len(args) > 4 and args[4] == "1"
            save_sep = len(args) > 5 and args[5] == "1"
            format_string = args[6] if len(args) > 6 else "1,0,0"
            parts = format_string.split(",")
            run_bake(
                high_p,
                low_p,
                out_base,
                config,
                save_temp_image=save_temp,
                save_composite_image=save_comp,
                save_separate_image=save_sep,
                export_glb=len(parts) > 0 and parts[0] == "1",
                export_fbx=len(parts) > 1 and parts[1] == "1",
                export_obj=len(parts) > 2 and parts[2] == "1",
                clear_scene=True,
            )
    except Exception:
        sys.exit(1)


if __name__ == "__main__":
    _cli_main()
