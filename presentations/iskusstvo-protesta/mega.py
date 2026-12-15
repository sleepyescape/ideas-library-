import bpy, math
sc = bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
sc.render.engine = 'CYCLES'; sc.cycles.device='CPU'; sc.cycles.samples=20; sc.cycles.use_denoising=True
sc.render.resolution_x, sc.render.resolution_y = 960, 720
sc.render.film_transparent = True
sc.frame_start, sc.frame_end = 1, 60
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGBA'
sc.render.filepath = '/tmp/claude-0/s/663144655065/scratchpad/mega/f'
sc.view_settings.view_transform = 'Standard'

def mat(name, col, emit=0.0, rough=0.35, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if emit:
        b.inputs['Emission Color'].default_value = (*col, 1)
        b.inputs['Emission Strength'].default_value = emit
    return m

red = mat('red', (0.85, 0.05, 0.03))
black = mat('black', (0.02, 0.02, 0.02), rough=0.5)
cream = mat('cream', (0.95, 0.88, 0.75), emit=2.5)
steel = mat('steel', (0.7, 0.7, 0.7), rough=0.25, metal=1)

root = bpy.data.objects.new('root', None); sc.collection.objects.link(root)
def add(o, m):
    o.data.materials.append(m); o.parent = root
    for p in o.data.polygons: p.use_smooth = True
    return o
# horn (cone, open)
bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=1.25, radius2=0.38, depth=2.2, end_fill_type='NOTHING', location=(0, 0, 0))
h = add(bpy.context.object, red); h.rotation_euler = (0, math.radians(-90), 0)
mod = h.modifiers.new('s', 'SOLIDIFY'); mod.thickness = 0.06
bpy.ops.mesh.primitive_torus_add(major_radius=1.25, minor_radius=0.07, location=(1.1, 0, 0), rotation=(0, math.radians(90), 0))
add(bpy.context.object, black)
bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.4, depth=0.9, location=(-1.5, 0, 0), rotation=(0, math.radians(90), 0))
add(bpy.context.object, black)
bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.16, depth=1.0, location=(-1.3, 0, -0.7))
add(bpy.context.object, steel).rotation_euler = (0, math.radians(15), 0)
# sound rings
for i in range(3):
    bpy.ops.mesh.primitive_torus_add(major_radius=1.0, minor_radius=0.035, location=(1.6, 0, 0), rotation=(0, math.radians(90), 0))
    r = bpy.context.object; r.data.materials.append(cream)
    for f, (x, s) in ((1 + i * 20, (1.4, 0.9)), (61 + i * 20, (4.2, 2.4))):
        r.location.x = x; r.scale = (s, s, s); r.keyframe_insert('location'); r.keyframe_insert('scale')
    for fc in r.animation_data.action.fcurves if hasattr(r.animation_data.action, 'fcurves') else []:
        fc.modifiers.new('CYCLES')
        for k in fc.keyframe_points: k.interpolation = 'LINEAR'

root.rotation_euler = (math.radians(8), 0, math.radians(-28))
root.keyframe_insert('rotation_euler', frame=1)
root.rotation_euler = (math.radians(8), 0, math.radians(-18))
root.keyframe_insert('rotation_euler', frame=30)
root.rotation_euler = (math.radians(8), 0, math.radians(-28))
root.keyframe_insert('rotation_euler', frame=60)

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam)
cam.location = (2.2, -8.5, 1.4); cam.rotation_euler = (math.radians(84), 0, math.radians(12)); cam.data.lens = 50
sc.camera = cam
for loc, e, c in (((4, -4, 5), 900, (1, .95, .9)), ((-5, -2, 2), 400, (1, .3, .2)), ((0, 5, 3), 600, (1, 1, 1))):
    l = bpy.data.objects.new('l', bpy.data.lights.new('l', 'AREA')); sc.collection.objects.link(l)
    l.location = loc; l.data.energy = e; l.data.color = c; l.data.size = 4
    d = l.constraints.new('TRACK_TO'); d.target = root
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs[1].default_value = 0.4
bpy.ops.render.render(animation=True)
