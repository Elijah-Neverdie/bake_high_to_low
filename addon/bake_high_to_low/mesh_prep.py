# -*- coding: utf-8 -*-
# 作者：晦冥
"""低模预处理：应用修改器、UV 检测 / 自动展开、重叠率计算。"""
from __future__ import annotations

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import intersect_line_line_2d


def apply_all_modifiers(obj, log=None):
    """按顺序应用低模上所有修改器。返回 (applied_names, destroyed_uv: bool)。"""
    if obj is None or obj.type != "MESH":
        return [], False
    if not obj.modifiers:
        if log:
            log("🔧 低模无修改器，跳过应用")
        return [], False

    names = [m.name for m in obj.modifiers]
    # Remesh / 重建类修改器会毁掉 UV
    destroy_uv_types = {
        "REMESH",
        "SOLIDIFY",
        "SKIN",
        "SCREW",
        "WELD",
        "BOOLEAN",
    }
    will_destroy_uv = any(m.type in destroy_uv_types for m in obj.modifiers)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    applied = []
    while obj.modifiers:
        mod = obj.modifiers[0]
        mod_name = mod.name
        try:
            bpy.ops.object.modifier_apply(modifier=mod_name)
            applied.append(mod_name)
        except Exception as e:
            if log:
                log(f"⚠️ 无法应用修改器 {mod_name}: {e}，改用 Convert→Mesh")
            try:
                bpy.ops.object.convert(target="MESH")
                applied.extend([m for m in names if m not in applied])
                will_destroy_uv = True
            except Exception as e2:
                if log:
                    log(f"❌ 应用修改器失败: {e2}")
            break

    if log:
        if applied:
            log(f"🔧 已应用低模修改器: {', '.join(applied)}")
        else:
            log("🔧 低模修改器未能应用")

    # 只清退化几何，不拆 n-gon：Decimate 平面溶解的大面应保留，
    # 否则与视口「修改器后」面数不一致（数千→数万）。
    try:
        clean_mesh_topology(obj, triangulate_ngons=False, refine_poke=False, log=log)
    except Exception as e:
        if log:
            log(f"⚠️ 网格清理失败: {e}")

    bpy.context.view_layer.update()
    return applied, will_destroy_uv


def clean_mesh_topology(obj, *, triangulate_ngons=False, refine_poke=False, log=None):
    """删除重叠点/退化面并统一法线，供烘焙前使用。

    默认不三角化：用户低模常含大量 n-gon，强行拆面会从几千暴涨到数万，
    而法线烘焙本身不要求三角网格。
    """
    if obj is None or obj.type != "MESH":
        return
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    try:
        bpy.ops.mesh.remove_doubles(threshold=1e-5)
    except Exception:
        pass
    try:
        bpy.ops.mesh.dissolve_degenerate(threshold=1e-6)
    except Exception:
        pass
    try:
        bpy.ops.mesh.delete_loose()
    except Exception:
        pass
    try:
        bpy.ops.mesh.normals_make_consistent(inside=False)
    except Exception:
        pass
    bpy.ops.object.mode_set(mode="OBJECT")
    if log:
        log(
            f"🧹 已清理网格拓扑: {obj.name}"
            f"（{len(obj.data.vertices)} 顶点 / {len(obj.data.polygons)} 面）"
        )

    if triangulate_ngons or refine_poke:
        try:
            triangulate_oversized_faces(
                obj, refine_poke=bool(refine_poke), log=log
            )
        except Exception as e:
            if log:
                log(f"⚠️ 过大面三角化失败: {e}")


def triangulate_oversized_faces(
    obj, *, area_ratio=8.0, ngon_ratio=5.0, refine_poke=False, log=None
):
    """
    将 n-gon 三角化；可选对超大三角做 poke（仅 Remesh 后需要时开启）。

    默认 refine_poke=False：保留用户低模面数，避免 6k→6万 的暴涨。
    """
    if obj is None or obj.type != "MESH" or obj.data is None:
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
            # 限制最多翻倍，防止面数爆炸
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
                # 只处理一部分，避免一次翻太多
                budget = max(1, max_faces - len(bm.faces))
                targets = targets[:budget]
                n = len(targets)
                bmesh.ops.poke(bm, faces=targets)
                bm.to_mesh(mesh)
                mesh.update()
                total += n
    finally:
        bm.free()

    if log and total:
        kind = "n-gon三角化+受限poke" if refine_poke else "n-gon三角化"
        log(
            f"✂ 已{kind}: {total} 处"
            f"（面数 {faces_before} → {len(mesh.polygons)}）"
        )
    return total


def shrinkwrap_low_to_high(low_obj, high_obj, *, offset=0.0, log=None):
    """
    将低模顶点吸附到高模表面（需二者世界空间已大致重合）。

    Remesh 常把表面鼓出 1~2mm，转角处笼射线易采错；吸附后改善法线烘焙。
    """
    if low_obj is None or high_obj is None:
        return False
    if low_obj.type != "MESH" or high_obj.type != "MESH":
        return False

    # 避免 select_all 依赖 View3D 上下文
    for o in bpy.context.view_layer.objects:
        try:
            o.select_set(False)
        except Exception:
            pass
    low_obj.select_set(True)
    bpy.context.view_layer.objects.active = low_obj
    if low_obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    old = low_obj.modifiers.get("BakeHTL_Shrinkwrap")
    if old:
        low_obj.modifiers.remove(old)

    mod = low_obj.modifiers.new("BakeHTL_Shrinkwrap", "SHRINKWRAP")
    mod.target = high_obj
    mod.wrap_method = "NEAREST_SURFACEPOINT"
    try:
        mod.wrap_mode = "ON_SURFACE"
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
            bpy.ops.object.convert(target="MESH")
        except Exception as e2:
            if log:
                log(f"⚠️ Shrinkwrap 应用失败: {e} / {e2}")
            leftover = low_obj.modifiers.get("BakeHTL_Shrinkwrap")
            if leftover:
                low_obj.modifiers.remove(leftover)
            return False

    bpy.context.view_layer.update()
    if log:
        log(f"📌 已将低模吸附到高模表面: {low_obj.name} → {high_obj.name}")
    return True


def ensure_uv_layer(obj):
    """确保存在 UV 层；若无则新建。返回 (uv_layer, created: bool)。"""
    mesh = obj.data
    if mesh.uv_layers:
        return mesh.uv_layers.active or mesh.uv_layers[0], False
    mesh.uv_layers.new(name="UVMap")
    return mesh.uv_layers.active, True


def has_valid_uv(obj, area_eps=1e-12):
    """是否存在有效 UV（至少有一个面 UV 面积 > 0）。"""
    if obj is None or obj.type != "MESH":
        return False
    mesh = obj.data
    if not mesh.uv_layers:
        return False

    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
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


def _tri_area_2d(a, b, c):
    return abs((b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y)) * 0.5


def _point_in_tri(p, a, b, c, eps=1e-10):
    area = _tri_area_2d(a, b, c)
    if area <= eps:
        return False
    a1 = _tri_area_2d(p, b, c)
    a2 = _tri_area_2d(a, p, c)
    a3 = _tri_area_2d(a, b, p)
    return abs(area - (a1 + a2 + a3)) <= eps * 8.0


def _segments_intersect(a1, a2, b1, b2, eps=1e-9):
    """两线段是否相交（不含仅端点相接的弱接触，视为重叠边界可忽略）。"""
    hit = intersect_line_line_2d(a1, a2, b1, b2)
    if hit is None:
        return False
    # 端点重合不算重叠
    for p in (a1, a2):
        for q in (b1, b2):
            if (p - q).length <= eps:
                return False
    return True


def _tris_overlap(t1, t2, eps=1e-9):
    """两个 UV 三角形是否面积重叠（共享边的相邻面不算）。"""
    a, b, c = t1
    d, e, f = t2
    verts1 = (a, b, c)
    verts2 = (d, e, f)

    # 完全相同顶点集 → 同一面重复，算重叠
    def key(v):
        return (round(v.x, 6), round(v.y, 6))

    if {key(v) for v in verts1} == {key(v) for v in verts2}:
        return True

    # 共享两个顶点（公共边）→ 相邻面，不算重叠
    shared = {key(v) for v in verts1} & {key(v) for v in verts2}
    if len(shared) >= 2:
        return False

    # 顶点落在对方内部
    for p in verts1:
        if _point_in_tri(p, d, e, f, eps=eps):
            # 排除落在边上的情况：若在边上且是共享顶点已处理；内部点才算
            if key(p) not in {key(d), key(e), key(f)}:
                return True
    for p in verts2:
        if _point_in_tri(p, a, b, c, eps=eps):
            if key(p) not in {key(a), key(b), key(c)}:
                return True

    # 边相交
    edges1 = ((a, b), (b, c), (c, a))
    edges2 = ((d, e), (e, f), (f, d))
    for u1, u2 in edges1:
        for v1, v2 in edges2:
            if _segments_intersect(u1, u2, v1, v2, eps=eps):
                return True
    return False


def measure_uv_overlap(obj, grid_size=256):
    """
    估算 UV 重叠率（0~1）。

    定义：在 UV 栅格上，被覆盖次数 ≥2 的像素 / 被覆盖至少 1 次的像素。
    无有效 UV 时返回 0.0。
    """
    if obj is None or obj.type != "MESH" or not obj.data.uv_layers:
        return {
            "overlap_rate": 0.0,
            "covered": 0,
            " overlapped": 0,
            "method": "grid",
            "grid_size": grid_size,
        }

    mesh = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        uv_layer = bm.loops.layers.uv.active
        if uv_layer is None:
            return {
                "overlap_rate": 0.0,
                "covered": 0,
                "overlapped": 0,
                "method": "grid",
                "grid_size": grid_size,
            }

        # coverage count grid
        grid = [0] * (grid_size * grid_size)

        def stamp_tri(p0, p1, p2):
            xs = [p0.x, p1.x, p2.x]
            ys = [p0.y, p1.y, p2.y]
            min_x = max(0, int(min(xs) * grid_size))
            max_x = min(grid_size - 1, int(max(xs) * grid_size))
            min_y = max(0, int(min(ys) * grid_size))
            max_y = min(grid_size - 1, int(max(ys) * grid_size))
            if max_x < min_x or max_y < min_y:
                return
            a = Vector((p0.x * grid_size, p0.y * grid_size))
            b = Vector((p1.x * grid_size, p1.y * grid_size))
            c = Vector((p2.x * grid_size, p2.y * grid_size))
            if _tri_area_2d(a, b, c) < 1e-8:
                return
            for y in range(min_y, max_y + 1):
                for x in range(min_x, max_x + 1):
                    p = Vector((x + 0.5, y + 0.5))
                    if _point_in_tri(p, a, b, c, eps=1e-6):
                        grid[y * grid_size + x] += 1

        for face in bm.faces:
            uvs = [loop[uv_layer].uv.copy() for loop in face.loops]
            if len(uvs) < 3:
                continue
            # fan triangulate
            for i in range(1, len(uvs) - 1):
                stamp_tri(uvs[0], uvs[i], uvs[i + 1])

        covered = 0
        overlapped = 0
        for v in grid:
            if v >= 1:
                covered += 1
            if v >= 2:
                overlapped += 1

        rate = (overlapped / covered) if covered > 0 else 0.0
        return {
            "overlap_rate": float(rate),
            "covered": covered,
            "overlapped": overlapped,
            "method": "grid",
            "grid_size": grid_size,
        }
    finally:
        bm.free()


def auto_unwrap_non_overlapping(obj, island_margin=None, log=None):
    """
    使用与 Blender「智能 UV 投射」相同的默认参数生成 UV。

    注意：angle_limit 在 bpy API 中单位是弧度（66° ≈ 1.1519），
    不可传入 66.0，否则会严重拉伸 UV。
    """
    import math

    if obj is None or obj.type != "MESH":
        raise RuntimeError("自动展 UV 需要网格物体")

    ensure_uv_layer(obj)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    if obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")

    # 与 Blender 4.2 UV_OT_smart_project 默认值对齐
    angle_rad = math.radians(66.0)
    if island_margin is None:
        island_margin = 0.0

    kwargs = {
        "angle_limit": angle_rad,
        "island_margin": float(island_margin),
        "area_weight": 0.0,
        "correct_aspect": True,
        "scale_to_bounds": False,
    }
    # 4.2+ 额外枚举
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
            # 极简回退
            bpy.ops.uv.smart_project(
                angle_limit=angle_rad,
                island_margin=float(island_margin),
            )

    # 不再额外 Pack Islands，避免打乱智能投射结果（与手动操作一致）

    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()

    info = measure_uv_overlap(obj)
    if log:
        log(
            f"🧭 已用「智能 UV 投射」生成 UV（角限 66°），"
            f"重叠率约 {info['overlap_rate'] * 100:.2f}%"
        )
    return info


def prepare_low_mesh(obj, *, force_reunwrap=False, log=None, overlap_eps=0.001):
    """
    烘焙前低模预处理。

    overlap_eps: 重叠率超过该阈值（默认 0.1%）才弹确认，避免栅格采样噪声误报。

    返回 dict:
      modifiers_applied, had_uv, unwrapped, overlap_rate, overlap_info,
      needs_user_confirm (重叠率>阈值 且未 force_reunwrap)
    """
    if log:
        log(f"🔍 预处理低模: {obj.name}")

    modifiers_applied, destroyed_uv = apply_all_modifiers(obj, log=log)

    # 无修改器：只清退化几何，绝不拆 n-gon（保留用户低模面数）
    if not modifiers_applied:
        try:
            clean_mesh_topology(obj, triangulate_ngons=False, log=log)
        except Exception as e:
            if log:
                log(f"⚠️ 网格清理失败: {e}")
    # 有修改器时：apply_all_modifiers 内已做 Remesh 后受限拆面

    had_uv = has_valid_uv(obj) and not destroyed_uv
    if destroyed_uv and log:
        log("🧭 Remesh 等修改器已破坏 UV，将重新展开")

    unwrapped = False
    overlap_info = {
        "overlap_rate": 0.0,
        "covered": 0,
        "overlapped": 0,
        "method": "none",
        "grid_size": 0,
    }

    if force_reunwrap or not had_uv:
        if not had_uv and log and not destroyed_uv:
            log("🧭 低模无有效 UV，开始自动展开…")
        elif force_reunwrap and log:
            log("🧭 按用户选择重新展开 UV…")
        overlap_info = auto_unwrap_non_overlapping(obj, log=log)
        unwrapped = True
        had_uv = True
    else:
        overlap_info = measure_uv_overlap(obj)
        if log:
            log(
                f"🧭 检测到已有 UV，重叠率约 {overlap_info['overlap_rate'] * 100:.2f}%"
            )

    rate = float(overlap_info.get("overlap_rate", 0.0) or 0.0)
    # 刚自动展开过则不再弹窗（避免 Remesh 后 SmartUV 残留噪声反复打断）
    needs_user_confirm = (
        (not force_reunwrap) and (not unwrapped) and (rate > overlap_eps)
    )

    return {
        "modifiers_applied": modifiers_applied,
        "had_uv": had_uv,
        "unwrapped": unwrapped,
        "overlap_rate": rate,
        "overlap_info": overlap_info,
        "needs_user_confirm": needs_user_confirm,
    }
