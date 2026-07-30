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
    cage_extrusion = float(global_sec.get('cage_extrusion', 0.1))
    margin = 16
    
    scene.cycles.use_adaptive_sampling = use_adaptive
    scene.cycles.adaptive_threshold = adaptive_thresh
    scene.render.bake.margin = margin
    scene.view_settings.view_transform = 'Raw'
    scene.view_settings.look = 'None'
    
    return cage_extrusion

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
cage_extrusion = 0.1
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
):
    """执行高低模烘焙。可供 Blender CLI 脚本与插件共用。"""
    global _log_callback, _progress_callback
    _log_callback = log_callback
    _progress_callback = progress_callback

    # localize flags used by cleanup logic below
    _save_temp = bool(save_temp_image)
    _save_composite = bool(save_composite_image)
    _save_separate = bool(save_separate_image)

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

    if clear_scene:
        try:
            bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True)
        except Exception:
            bpy.ops.wm.read_factory_settings(use_empty=True)

    cage_extrusion = setup_render_engine(config)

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

            margin = 16
            log(f"   正在烘焙 {m['k']}...")

            bake_params = {
                "use_selected_to_active": True,
                "cage_extrusion": cage_extrusion,
                "margin": margin,
            }
            if m["type"] == "NORMAL":
                bake_params["normal_space"] = "TANGENT"

            bpy.ops.object.bake(type=m["type"], **bake_params)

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
        _log_callback = None
        _progress_callback = None


def _cli_main():
    script_dir = Path(__file__).resolve().parent
    candidates = [
        script_dir.parent / "config" / "config.ini",
        script_dir / "config.ini",
        Path.cwd() / "config" / "config.ini",
        Path.cwd() / "config.ini",
    ]
    config_path = next((p for p in candidates if p.exists()), candidates[0])
    config = configparser.ConfigParser()
    if config_path.exists():
        config.read(config_path, encoding="utf-8")
    else:
        config = default_config()
        log(f"⚠️ 未找到 config.ini，使用内置默认配置（期望路径: {candidates[0]}）")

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
    format_string = args[6] if len(args) > 6 else "1,0,0"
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
        )
    except Exception:
        sys.exit(1)


if __name__ == "__main__":
    _cli_main()
