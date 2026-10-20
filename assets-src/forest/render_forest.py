"""首頁開場的夜林樹影圖層（3 層，透明背景），用 Blender 無介面模式算繪。

用法（在 repo 根目錄）：
  /Applications/Blender.app/Contents/MacOS/Blender -b -P assets-src/forest/render_forest.py -- site/public/story

輸出 forest-far.png、forest-mid.png、forest-near.png，再轉成 WebP（品質 80）放到 site/public/story/。
樹形以固定亂數種子程序生成：針葉樹＝疊放的圓錐，闊葉樹＝幾顆壓扁的球；
每層只用單一平塗顏色（Workbench 引擎、平面光），遠層較亮較淡，近層最暗，營造霧中層次。
"""

import math
import random
import sys
from pathlib import Path

import bpy

out = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else Path("site/public/story")
out.mkdir(parents=True, exist_ok=True)

W, H = 2400, 640           # 每層輸出尺寸（寬幅，CSS 以 cover 鋪滿並視差移動）
WORLD_W = 24.0             # 正交鏡頭的可視寬度（公尺）
WORLD_H = WORLD_W * H / W

LAYERS = [
    # 名稱、顏色（sRGB）、樹的數量、高度範圍、基線、種子
    ("far", (0.114, 0.329, 0.275), 70, (1.4, 2.8), 0.0, 11),
    ("mid", (0.078, 0.224, 0.184), 46, (2.0, 3.8), 0.0, 23),
    ("near", (0.031, 0.102, 0.082), 26, (2.8, 5.2), 0.0, 37),
]


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def srgb_to_linear(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def material(color):
    m = bpy.data.materials.new("tree")
    m.diffuse_color = (*srgb_to_linear(color), 1.0)
    return m


def conifer(x, h, mat, rnd):
    tiers = rnd.randint(3, 5)
    base_r = h * rnd.uniform(0.22, 0.3)
    for t in range(tiers):
        f = t / tiers
        r = base_r * (1 - f * 0.75)
        z = h * (0.18 + f * 0.62)
        bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=r, depth=h * 0.42, location=(x, 0, z))
        bpy.context.object.data.materials.append(mat)
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=h * 0.025, depth=h * 0.3, location=(x, 0, h * 0.15))
    bpy.context.object.data.materials.append(mat)


def broadleaf(x, h, mat, rnd):
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=h * 0.03, depth=h * 0.55, location=(x, 0, h * 0.27))
    bpy.context.object.data.materials.append(mat)
    for _ in range(rnd.randint(3, 5)):
        r = h * rnd.uniform(0.18, 0.28)
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=10, ring_count=6, radius=r,
            location=(x + rnd.uniform(-h * 0.2, h * 0.2), 0, h * rnd.uniform(0.6, 0.85)))
        o = bpy.context.object
        o.scale.y = 0.3
        o.data.materials.append(mat)


def ground(color):
    # 起伏的地面（剖面）
    verts, faces = [], []
    n = 80
    for i in range(n + 1):
        x = -WORLD_W / 2 - 1 + (WORLD_W + 2) * i / n
        y = 0.15 * math.sin(i * 0.37) + 0.1 * math.sin(i * 1.3)
        verts += [(x, 0, y), (x, 0, -WORLD_H)]
    for i in range(n):
        a = i * 2
        faces.append((a, a + 2, a + 3, a + 1))
    me = bpy.data.meshes.new("ground")
    me.from_pydata(verts, [], faces)
    o = bpy.data.objects.new("ground", me)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(material(color))


def render_layer(name, color, count, hr, base, seed):
    clear()
    rnd = random.Random(seed)
    mat = material(color)
    for k in range(count):
        x = -WORLD_W / 2 + WORLD_W * (k + rnd.uniform(0, 0.9)) / count
        h = rnd.uniform(*hr)
        (conifer if rnd.random() < 0.65 else broadleaf)(x, h, mat, rnd)
    ground(color)

    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = WORLD_W
    cam = bpy.data.objects.new("cam", cam_data)
    cam.location = (0, -20, WORLD_H / 2 - 0.5)  # 地面貼近畫面底部，樹冠不被裁切
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam

    try:
        scene.render.engine = "BLENDER_WORKBENCH"
    except TypeError as e:  # 依版本列出可用引擎
        print(e)
        raise
    shading = scene.display.shading
    shading.light = "FLAT"
    shading.color_type = "MATERIAL"
    scene.view_settings.view_transform = "Standard"
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y = W, H
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(out / f"forest-{name}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", scene.render.filepath)


for layer in LAYERS:
    render_layer(*layer)
