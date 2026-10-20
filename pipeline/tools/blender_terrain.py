"""在 Blender（背景模式）中處理臺灣地形：烘焙光影貼圖，或算出主視覺。

由 build_terrain.py / render_keyvisual 呼叫，不直接執行：
  Blender -b --factory-startup -P pipeline/tools/blender_terrain.py -- bake  <z.npy> <out.png> <size_w>
  Blender -b --factory-startup -P pipeline/tools/blender_terrain.py -- render <z.npy> <venues.json> <out.png> <w> <h> [samples]

z.npy：高度網格（公尺，列優先、由北到南，海為 0），與網頁的地形網格同一範圍。
世界尺寸、垂直誇張與網頁（site/src/lib/story/chapters/terrain.ts）一致：南北長 40、高度 ×4。
"""

from __future__ import annotations

import json
import math
import sys

import bpy
import numpy as np

LENGTH = 40.0
EXAG = 4.0
HEIGHT_METERS = 377040.0  # terrain.json heightMeters
WIDTH_METERS = 200700.0


def args():
    a = sys.argv
    return a[a.index("--") + 1:]


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    try:
        sc.render.engine = "CYCLES"
    except TypeError as e:
        raise SystemExit(f"無法使用 Cycles：{e}")
    # 盡量用 GPU（Apple Silicon 為 Metal）
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for t in ("METAL", "OPTIX", "CUDA", "HIP"):
        try:
            prefs.compute_device_type = t
            prefs.get_devices()
            if any(d.type == t for d in prefs.devices):
                for d in prefs.devices:
                    d.use = True
                sc.cycles.device = "GPU"
                print("GPU:", t)
                break
        except TypeError:
            continue
    return sc


def terrain_mesh(z: np.ndarray, name="Taiwan", exag=EXAG):
    """高度網格 → 網格物件（XY 平面，北方 +Y，Z 向上），附 UV（u 西→東，v 南→北）。"""
    h, w = z.shape
    L = LENGTH
    W = L * WIDTH_METERS / HEIGHT_METERS
    ys = L / HEIGHT_METERS * exag
    jj, ii = np.mgrid[0:h, 0:w]
    xs = (ii / (w - 1) - 0.5) * W
    yy = -(jj / (h - 1) - 0.5) * L
    verts = np.stack([xs, yy, z * ys], -1).reshape(-1, 3).astype(np.float32)
    k = (jj[:-1, :-1] * w + ii[:-1, :-1]).ravel()
    quads = np.stack([k, k + w, k + w + 1, k + 1], -1).astype(np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(quads.size)
    me.loops.foreach_set("vertex_index", quads.ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    me.polygons.foreach_set("loop_total", np.full(len(quads), 4, dtype=np.int32))
    me.update(calc_edges=True)
    uv = me.uv_layers.new(name="UVMap")
    lv = quads.ravel()
    u = (lv % w) / (w - 1)
    v = 1 - (lv // w) / (h - 1)
    uv.data.foreach_set("uv", np.stack([u, v], -1).astype(np.float32).ravel())
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob, W, ys


def sun(az_deg: float, alt_deg: float, strength: float, angle_deg=1.5, color=(1, 1, 1)):
    """az：從北方順時針（315 = 西北）。"""
    ld = bpy.data.lights.new("Sun", "SUN")
    ld.energy = strength
    ld.angle = math.radians(angle_deg)
    ld.color = color
    ob = bpy.data.objects.new("Sun", ld)
    bpy.context.scene.collection.objects.link(ob)
    az, alt = math.radians(az_deg), math.radians(alt_deg)
    d = (math.sin(az) * math.cos(alt), math.cos(az) * math.cos(alt), math.sin(alt))  # 指向太陽
    # 燈光朝 -Z 照射：把 -Z 轉到 -d
    from mathutils import Vector
    ob.rotation_euler = Vector(d).to_track_quat("Z", "Y").to_euler()
    return ob


def world(color, strength):
    wd = bpy.data.worlds.new("World")
    wd.use_nodes = True
    bg = next(n for n in wd.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (*color, 1)
    bg.inputs[1].default_value = strength
    bpy.context.scene.world = wd


def flat_material(name, rgb, emission=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = 1.0
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = strength
    return m


def bake(zpath, out, size_w):
    sc = reset()
    z = np.load(zpath)
    ob, W, _ = terrain_mesh(z)
    h, w = z.shape
    size_w = int(size_w)
    size_h = round(size_w * h / w)
    # 地表：白色漫射，只烘焙光照（不含顏色）
    mat = flat_material("Ground", (0.8, 0.8, 0.8))
    img = bpy.data.images.new("Bake", size_w, size_h, float_buffer=True)
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = img
    mat.node_tree.nodes.active = tex
    ob.data.materials.append(mat)
    # 光源：西北方低角度太陽（和傳統山影同方向）＋淡藍天空提供環境光遮蔽
    sun(315, 36, 3.2, angle_deg=2.0)
    world((0.55, 0.65, 0.8), 1.15)
    sc.cycles.samples = 96
    sc.render.bake.use_pass_direct = True
    sc.render.bake.use_pass_indirect = True
    sc.render.bake.use_pass_color = False
    sc.render.bake.margin = 4
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.bake(type="DIFFUSE")
    # 輸出 16 位元灰階（線性光照值，後處理在 build_terrain.py）
    px = np.array(img.pixels[:], dtype=np.float32).reshape(size_h, size_w, 4)[::-1, :, 0]
    np.save(out, px)
    print("baked", px.shape, float(px.min()), float(px.max()))


def render(zpath, venues_path, out, rw, rh, samples="256"):
    """主視覺：夜色中的臺灣地形，各屆舉辦地點立起暖色光柱。"""
    sc = reset()
    z = np.load(zpath)
    ob, W, ys = terrain_mesh(z, exag=2.6)  # 主視覺鏡頭較近，誇張倍率比網頁低才不會像針山
    h, w = z.shape
    L = LENGTH
    # 地表顏色：依高度由深綠到灰綠
    mat = bpy.data.materials.new("Ground")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.95
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.inputs["From Min"].default_value = 0.0
    rng.inputs["From Max"].default_value = 3500 * ys
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].color = (0.03, 0.085, 0.062, 1)
    cr.elements[1].position = 0.75
    cr.elements[1].color = (0.16, 0.26, 0.2, 1)
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], rng.inputs["Value"])
    nt.links.new(rng.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    ob.data.materials.append(mat)
    # 只留陸地：刪掉四角都在海平面的面
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(v.co.z <= 0 for v in f.verts)], context="FACES")
    bm.to_mesh(ob.data)
    bm.free()

    # 光柱：各屆一根，高度依該屆篇數；同地點多屆沿小圓圈錯開
    venues = json.loads(open(venues_path, encoding="utf-8").read())
    bysite: dict[str, list] = {}
    for v in venues:
        bysite.setdefault(f"{v['u']:.3f},{v['v']:.3f}", []).append(v)
    glow = flat_material("Glow", (0.9, 0.35, 0.12), emission=(1.0, 0.22, 0.03), strength=2.6)
    tip = flat_material("Tip", (1.0, 0.7, 0.28), emission=(1.0, 0.62, 0.15), strength=6)
    for grp in bysite.values():
        grp.sort(key=lambda v: v["year"])
        for i, v in enumerate(grp):
            u, vv = v["u"], v["v"]
            x0 = min(w - 1, max(0, u * (w - 1)))
            y0 = min(h - 1, max(0, vv * (h - 1)))
            gz = float(z[int(round(y0)), int(round(x0))]) * ys
            r = 0.45 if len(grp) > 1 else 0
            ang = i / len(grp) * math.tau
            x = (u - 0.5) * W + math.cos(ang) * r
            y = -(vv - 0.5) * L + math.sin(ang) * r
            hgt = 0.2 + v.get("n", 100) * 0.0045
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, gz + hgt / 2))
            c = bpy.context.active_object
            c.scale = (0.14, 0.14, hgt)
            c.data.materials.append(glow)
            c.visible_shadow = False
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, gz + hgt + 0.05))
            t = bpy.context.active_object
            t.scale = (0.15, 0.15, 0.1)
            t.data.materials.append(tip)
            t.visible_shadow = False

    # 月光（冷）＋夜空
    sun(235, 28, 2.8, angle_deg=1.0, color=(0.72, 0.88, 1.0))
    world((0.012, 0.035, 0.032), 0.6)

    # 鏡頭：從東南方高空俯看，島嶼斜躺在畫面右側，左側留給文字
    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 31
    cam_d.shift_x = -0.17
    cam = bpy.data.objects.new("Cam", cam_d)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.location = (16, -36, 34)
    from mathutils import Vector
    target = Vector((0.5, -2.6, 0))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    # 景深與霧氣：遠方淡出
    cam_d.dof.use_dof = True
    cam_d.dof.focus_distance = (target - cam.location).length
    cam_d.dof.aperture_fstop = 2.8

    sc.render.resolution_x = int(rw)
    sc.render.resolution_y = int(rh)
    sc.render.resolution_percentage = 100
    sc.cycles.samples = int(samples)
    sc.cycles.use_denoising = True
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("rendered", out)


if __name__ == "__main__":
    a = args()
    if a[0] == "bake":
        bake(*a[1:])
    elif a[0] == "render":
        render(*a[1:])
