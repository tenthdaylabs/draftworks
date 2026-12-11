"""Scene, materials, mesh helpers, camera, lighting, render and export. Runs inside Blender 5.2."""
import math
import os
import bpy
import bmesh
from mathutils import Matrix, Vector

MATS = {  # name: (hex colour, roughness, metallic, transmission)
    "plaster": ("#E6E9E4", 0.85, 0, 0), "accent": ("#4F6D7A", 0.8, 0, 0), "concrete": ("#B9B9B4", 0.8, 0, 0),
    "concrete_dark": ("#8D8F8E", 0.85, 0, 0), "glass": ("#BFD9E6", 0.05, 0, 1), "wood": ("#4E5A63", 0.55, 0, 0),
    "frame": ("#F3F3EF", 0.4, 0, 0), "steel": ("#4C6A85", 0.4, 0.9, 0), "cable": ("#E8E8E8", 0.35, 0.9, 0),
    "asphalt": ("#3A3C40", 0.9, 0, 0), "paint": ("#F2F2EC", 0.6, 0, 0), "grass": ("#5E8A5A", 1.0, 0, 0),
    "floor": ("#C3C8C4", 0.5, 0, 0), "roof_tile": ("#55606B", 0.7, 0, 0), "water": ("#3F6E8C", 0.08, 0, 0),
    "paving": ("#A3A7A6", 0.9, 0, 0),
}


def progress(pct, msg):
    print("PROGRESS %d %s" % (pct, msg), flush=True)


def hex_rgba(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c] + [1.0]


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    return sc


def mat(name, color=None):
    key = name if color is None else "%s_%s" % (name, color.lstrip("#"))
    m = bpy.data.materials.get(key)
    if m:
        return m
    hexc, rough, metal, trans = MATS[name]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = hex_rgba(color or hexc)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if trans:
        b.inputs["Transmission Weight"].default_value = trans
        b.inputs["IOR"].default_value = 1.45
    m.diffuse_color = hex_rgba(color or hexc)
    return m


def box(bm, lo, hi, mi=0):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = [bm.verts.new(p) for p in ((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                                   (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))]
    for idx in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([v[i] for i in idx]).material_index = mi


def prism(bm, poly, z0, z1, mi=0):
    """Extrude a simple polygon (list of xy, counter-clockwise) from z0 to z1."""
    n = len(poly)
    lo = [bm.verts.new((p[0], p[1], z0)) for p in poly]
    hi = [bm.verts.new((p[0], p[1], z1)) for p in poly]
    bm.faces.new(list(reversed(lo))).material_index = mi
    bm.faces.new(hi).material_index = mi
    for i in range(n):
        bm.faces.new((lo[i], lo[(i + 1) % n], hi[(i + 1) % n], hi[i])).material_index = mi


def beam(bm, a, b, w, h=None, mi=0):
    """Rectangular bar between two points (used for truss members, cables, rails)."""
    a, b = Vector(a), Vector(b)
    d = b - a
    L = d.length
    if L < 1e-6:
        return
    h = h or w
    rot = d.to_track_quat("X", "Z").to_matrix().to_4x4()
    M = Matrix.Translation(a) @ rot
    start = len(bm.verts)
    box(bm, (0, -w / 2, -h / 2), (L, w / 2, h / 2), mi)
    bm.verts.ensure_lookup_table()
    for v in bm.verts[start:]:
        v.co = M @ v.co


def grid_solid(bm, us, vs, solid, t, mi=0, start_mi=None):
    """Wall with holes as explicit topology. us, vs are sorted cut positions, solid[i][j] says
    whether cell (us[i]..us[i+1], vs[j]..vs[j+1]) is filled. Local frame: x along, z up, y thickness.
    start_mi, when given, is the material index of the end face at us[0] (a corner that shows on the face of the wall before)."""
    nu, nv = len(us) - 1, len(vs) - 1
    cache = {}

    def V(i, j, side):
        k = (i, j, side)
        if k not in cache:
            cache[k] = bm.verts.new((us[i], side * t / 2, vs[j]))
        return cache[k]

    def filled(i, j):
        return 0 <= i < nu and 0 <= j < nv and solid[i][j]

    for i in range(nu):
        for j in range(nv):
            if not solid[i][j]:
                continue
            bm.faces.new((V(i, j, -1), V(i + 1, j, -1), V(i + 1, j + 1, -1), V(i, j + 1, -1))).material_index = mi
            bm.faces.new((V(i + 1, j, 1), V(i, j, 1), V(i, j + 1, 1), V(i + 1, j + 1, 1))).material_index = mi
            if not filled(i - 1, j):
                bm.faces.new((V(i, j, 1), V(i, j, -1), V(i, j + 1, -1), V(i, j + 1, 1))).material_index = \
                    start_mi if (i == 0 and start_mi is not None) else mi
            if not filled(i + 1, j):
                bm.faces.new((V(i + 1, j, -1), V(i + 1, j, 1), V(i + 1, j + 1, 1), V(i + 1, j + 1, -1))).material_index = mi
            if not filled(i, j - 1):
                bm.faces.new((V(i, j, 1), V(i + 1, j, 1), V(i + 1, j, -1), V(i, j, -1))).material_index = mi
            if not filled(i, j + 1):
                bm.faces.new((V(i, j + 1, -1), V(i + 1, j + 1, -1), V(i + 1, j + 1, 1), V(i, j + 1, 1))).material_index = mi


def grid_slab(bm, xs, ys, filled, z0, z1, mi=0):
    """Slab made of grid cells with explicit faces (no booleans): top and bottom per filled cell,
    side faces only where the neighbour cell is empty. Gives one closed mesh for L, T or U shapes and stair holes."""
    nx, ny = len(xs) - 1, len(ys) - 1
    cache = {}

    def V(i, j, k):
        key = (i, j, k)
        if key not in cache:
            cache[key] = bm.verts.new((xs[i], ys[j], z1 if k else z0))
        return cache[key]

    def f(i, j):
        return 0 <= i < nx and 0 <= j < ny and filled[i][j]

    for i in range(nx):
        for j in range(ny):
            if not filled[i][j]:
                continue
            bm.faces.new((V(i, j, 0), V(i, j + 1, 0), V(i + 1, j + 1, 0), V(i + 1, j, 0))).material_index = mi
            bm.faces.new((V(i, j, 1), V(i + 1, j, 1), V(i + 1, j + 1, 1), V(i, j + 1, 1))).material_index = mi
            if not f(i - 1, j):
                bm.faces.new((V(i, j, 0), V(i, j, 1), V(i, j + 1, 1), V(i, j + 1, 0))).material_index = mi
            if not f(i + 1, j):
                bm.faces.new((V(i + 1, j, 0), V(i + 1, j + 1, 0), V(i + 1, j + 1, 1), V(i + 1, j, 1))).material_index = mi
            if not f(i, j - 1):
                bm.faces.new((V(i, j, 0), V(i + 1, j, 0), V(i + 1, j, 1), V(i, j, 1))).material_index = mi
            if not f(i, j + 1):
                bm.faces.new((V(i, j + 1, 0), V(i, j + 1, 1), V(i + 1, j + 1, 1), V(i + 1, j + 1, 0))).material_index = mi


def mesh_volume(ob):
    """Volume of a mesh object in world space, in cubic metres. Exact for closed meshes."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.transform(ob.matrix_world)
    v = abs(bm.calc_volume(signed=True))
    bm.free()
    return v


def finish(bm, name, mats, kind, matrix=None, **props):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    if matrix is not None:
        ob.matrix_world = matrix
    bpy.context.scene.collection.objects.link(ob)
    ob["kind"] = kind
    for k, v in props.items():
        ob[k] = v
    return ob


def scene_bounds(skip=("ground", "context")):
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or ob.get("kind") in skip:
            continue
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi


def ground(radius, z=0.0, material="grass"):
    bm = bmesh.new()
    box(bm, (-radius, -radius, z - 0.5), (radius, radius, z))
    return finish(bm, "ground", [mat(material)], "ground")


# Daylight that keeps the picked colours. A sunlit wall gets about 1.0 of light in all (the sun about three quarters,
# the sky the rest), so with the Standard view transform it renders close to its own colour; walls turned away from
# the sun get the sky light only and read as shaded. The sky texture is strongly blue, so it is taken mostly grey,
# or every wall would turn cool. The sun is a touch warm against the green bounce from the grass. The camera does not
# see the sky texture: under the Standard view it would show a dark band below the horizon.
# Measured on six wall colours, see CHANGELOG.
SUN_ENERGY = 2.7
SUN_COLOUR = (1.0, 0.92, 0.93)
SKY_SATURATION = 0.2
SKY_LIGHT = 0.085        # strength of the sky as light on the building
BACKDROP = "#E9EEF2"     # what the camera sees where there is no ground: a pale haze, plain, with no dark band at the horizon


def setup_light(sc, sun_az=-35.0, sun_el=38.0):
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes.get("Background")
    out = nt.nodes.get("World Output")
    sky = nt.nodes.new("ShaderNodeTexSky")
    for t in ("MULTIPLE_SCATTERING", "NISHITA", "HOSEK_WILKIE"):
        try:
            sky.sky_type = t
            break
        except TypeError:
            continue
    try:
        sky.sun_elevation = math.radians(sun_el)
        sky.sun_rotation = math.radians(sun_az)
        sky.sun_disc = False
    except AttributeError:
        pass
    grey = nt.nodes.new("ShaderNodeHueSaturation")
    grey.inputs["Saturation"].default_value = SKY_SATURATION
    nt.links.new(sky.outputs[0], grey.inputs["Color"])
    bg.inputs[0].default_value = hex_rgba(BACKDROP)
    bg.inputs[1].default_value = 1.0
    lit = nt.nodes.new("ShaderNodeBackground")
    lit.inputs[1].default_value = SKY_LIGHT
    nt.links.new(grey.outputs[0], lit.inputs[0])
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(lit.outputs[0], mix.inputs[1])          # every other ray: the sky as light on the building
    nt.links.new(bg.outputs[0], mix.inputs[2])           # camera rays: the backdrop
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    sd = bpy.data.lights.new("sun", "SUN")
    sd.energy = SUN_ENERGY
    sd.color = SUN_COLOUR
    sd.angle = math.radians(1.5)
    so = bpy.data.objects.new("sun", sd)
    sc.collection.objects.link(so)
    az, el = math.radians(sun_az), math.radians(sun_el)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))  # towards the sun
    so.rotation_euler = d.to_track_quat("Z", "Y").to_euler()


def setup_render(sc, quality, cfg):
    q = {"draft": (960, 540, 24), "standard": (1600, 900, 64), "final": (1920, 1080, 160)}.get(quality, (960, 540, 24))
    sc.render.resolution_x, sc.render.resolution_y = q[0], q[1]
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.engine = "CYCLES"
    sc.cycles.samples = q[2]
    sc.cycles.use_adaptive_sampling = True
    try:
        sc.cycles.use_denoising = True
    except Exception:
        pass
    # Standard: a colour lit by about 1.0 of light comes out as itself. (A tone-mapping view such as Filmic or AgX
    # bends hue and saturation, so a picked wall colour would not come back as picked.)
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0
    sc.view_settings.gamma = 1.0
    device = "CPU"
    note = ""
    sc.cycles.device = "CPU"
    if not cfg.get("gpu", True):
        note = "GPU is turned off in config.json, so this build rendered on the CPU."
    else:
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for t in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
                try:
                    prefs.compute_device_type = t
                except TypeError:
                    continue
                prefs.get_devices()
                devs = [d for d in prefs.devices if d.type == t]
                if devs:
                    for d in prefs.devices:
                        d.use = d.type == t
                    sc.cycles.device = "GPU"
                    device = t
                    break
            if device == "CPU":
                note = "No GPU was found for Cycles, so this build rendered on the CPU."
        except Exception as e:
            note = "GPU set-up failed (%s), so this build rendered on the CPU." % e
            sc.cycles.device = "CPU"
            device = "CPU"
    if note:
        print("NOTE " + note, flush=True)
    return {"engine": "CYCLES", "device": device, "samples": q[2], "size": [q[0], q[1]], "note": note}


def camera(sc):
    cam = sc.camera
    if cam is None:
        cd = bpy.data.cameras.new("cam")
        cam = bpy.data.objects.new("cam", cd)
        sc.collection.objects.link(cam)
        sc.camera = cam
    return cam


def frame_view(sc, direction, lo, hi, ortho=False, lens=35.0, margin=1.05, target_shift=(0, 0, 0)):
    """Point the camera at the bounding box from `direction` (vector from target to camera)."""
    cam = camera(sc)
    c = (lo + hi) / 2 + Vector(target_shift)
    d = Vector(direction).normalized()
    corners = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    rot = (-d).to_track_quat("-Z", "Y")
    cam.rotation_euler = rot.to_euler()
    inv = rot.to_matrix().inverted()
    aspect = sc.render.resolution_x / sc.render.resolution_y
    pts = [inv @ (p - c) for p in corners]
    half_w = max(abs(p.x) for p in pts)
    half_h = max(abs(p.y) for p in pts)
    depth = max(abs(p.z) for p in pts)
    cam.data.clip_end = 20000
    if ortho:
        cam.data.type = "ORTHO"
        cam.data.ortho_scale = 2 * max(half_w, half_h * aspect) * margin
        cam.location = c + d * (depth + 50)
    else:
        cam.data.type = "PERSP"
        cam.data.lens = lens
        th = math.atan(18.0 / lens)                       # half horizontal fov, 36 mm sensor
        tv = math.atan(math.tan(th) / aspect)
        dist = max(half_w / math.tan(th), half_h / math.tan(tv)) * margin + depth * 0.55
        cam.location = c + d * dist
    return cam


def render_still(sc, path, info=None):
    """Render one still. If a GPU render fails, switch to the CPU, say so in info["note"], and try once more."""
    sc.render.filepath = path
    try:
        bpy.ops.render.render(write_still=True)
    except Exception as e:
        if sc.cycles.device != "GPU":
            raise
        sc.cycles.device = "CPU"
        msg = "The GPU render failed (%s), so the build switched to the CPU." % str(e).splitlines()[0][:160]
        print("NOTE " + msg, flush=True)
        if info is not None:
            info["device"] = "CPU"
            info["note"] = msg
        bpy.ops.render.render(write_still=True)
    return os.path.exists(path)


def export_glb(path, skip=("ground",)):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in bpy.context.scene.objects:
        ob.select_set(ob.type == "MESH" and ob.get("kind") not in skip)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_extras=True)
    return os.path.exists(path)
