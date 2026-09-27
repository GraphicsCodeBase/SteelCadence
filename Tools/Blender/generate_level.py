"""
Level kit - parametric Japanese-style architecture for SteelCadence.

Run inside Blender: Scripting tab -> Open -> this file -> Run Script.

Where generate_arena.py builds one fixed arena, this builds whatever you
describe in LAYOUT near the bottom. Each entry names a piece and its numbers;
the kit functions above turn that into geometry with collision.

Describe the level in words, translate it into LAYOUT entries, run. To change
the level, change the list - not the geometry code.

Units are CENTIMETRES throughout (1 uu = 1 cm in Unreal). See the
arena-blockout skill for the full conventions.
"""

import bpy
import math

# ---------------------------------------------------------------------------
# Style - the proportions that make the kit read as one building tradition.
# Change these and every piece changes together.
# ---------------------------------------------------------------------------

STOREY_HEIGHT     = 320.0    # floor to floor
WALL_THICKNESS    = 25.0
ROOF_PITCH        = 0.55     # roof height as a fraction of half-width
EAVE_OVERHANG     = 140.0    # how far the roof projects past the wall
EAVE_THICKNESS    = 30.0
PLINTH_HEIGHT     = 45.0     # raised stone base - buildings never sit on soil
TIER_INSET        = 0.62     # each roof tier is this fraction of the one below

# Roof detailing. These are what separate a Japanese roof from a plain pyramid.
RIDGE_SIZE        = 55.0     # thickness of the ridge beam along the apex
HIP_SIZE          = 38.0     # thickness of the four hip ridges
SWEEP_LENGTH      = 260.0    # how far the corner eaves project past the roof
SWEEP_ANGLE       = 26.0     # degrees they tilt upward - the signature detail
FINIAL_SIZE       = 85.0     # blocks capping each end of the ridge

SEGMENTS          = 32
EXPORT_DIR        = ""       # set to a path to export FBX
COLLECTION_NAME   = "Level"


# ---------------------------------------------------------------------------
# Plumbing
# ---------------------------------------------------------------------------

def setup_scene():
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 0.01
    scene.unit_settings.length_unit = 'CENTIMETERS'

    existing = bpy.data.collections.get(COLLECTION_NAME)
    if existing:
        for obj in list(existing.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(existing)

    collection = bpy.data.collections.new(COLLECTION_NAME)
    scene.collection.children.link(collection)
    return collection


def set_viewport_clipping():
    """A cm-scale scene needs a far clip plane well past the default ~1000."""
    for area in bpy.context.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        for space in area.spaces:
            if space.type == 'VIEW_3D':
                space.clip_start = 10.0
                space.clip_end = 100000.0


def move_to(collection, obj):
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    collection.objects.link(obj)


def add_box(collection, name, size, location, rot_z=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (size[0], size[1], size[2])
    obj.rotation_euler = (0, 0, math.radians(rot_z))
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    move_to(collection, obj)
    return obj


def add_cylinder(collection, name, radius, depth, location, verts=SEGMENTS):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=verts, radius=radius, depth=depth, location=location)
    obj = bpy.context.active_object
    obj.name = name
    move_to(collection, obj)
    return obj


def add_pyramid(collection, name, base_w, base_d, height, location, rot_z=0.0):
    """A hipped roof tier: a four-sided cone squashed to the footprint.

    A cone with 4 vertices is a square pyramid. Rotating it 45 degrees puts a
    face toward each wall rather than a corner; scaling afterwards lets one
    primitive serve rectangular buildings too.
    """
    bpy.ops.mesh.primitive_cone_add(
        vertices=4, radius1=0.5, radius2=0.0, depth=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_euler = (0, 0, math.radians(45 + rot_z))
    obj.scale = (base_w * math.sqrt(2), base_d * math.sqrt(2), height)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    move_to(collection, obj)
    return obj


def add_hip_roof(collection, name, width, depth, height, location, rot_z=0.0):
    """A true hipped roof: four sloped faces meeting at a ridge, not a point.

    Built from vertices rather than a primitive, because a pyramid is the wrong
    shape. A hipped roof over a rectangle has a horizontal ridge whose length is
    the difference between the two footprint dimensions; only a square footprint
    collapses that ridge to a point. The ridge line is most of what reads as
    architecture rather than a tent.

    Returns (object, ridge_length, ridge_axis) so the caller can place the ridge
    beam and finials without recomputing the geometry.
    """
    hw, hd = width / 2.0, depth / 2.0

    # The ridge runs along whichever axis is longer.
    if width >= depth:
        ridge_len = width - depth
        axis = 'X'
        r0 = (-ridge_len / 2.0, 0.0, height)
        r1 = (ridge_len / 2.0, 0.0, height)
    else:
        ridge_len = depth - width
        axis = 'Y'
        r0 = (0.0, -ridge_len / 2.0, height)
        r1 = (0.0, ridge_len / 2.0, height)

    verts = [
        (-hw, -hd, 0.0),   # 0
        (hw, -hd, 0.0),    # 1
        (hw, hd, 0.0),     # 2
        (-hw, hd, 0.0),    # 3
        r0,                # 4
        r1,                # 5
    ]

    if axis == 'X':
        faces = [
            (0, 1, 5, 4),  # south slope
            (2, 3, 4, 5),  # north slope
            (1, 2, 5),     # east hip
            (3, 0, 4),     # west hip
        ]
    else:
        faces = [
            (0, 1, 5, 4),  # note: r0/r1 lie on Y here, so the quads span
            (2, 3, 4, 5),  # east and west instead
            (1, 2, 5),
            (3, 0, 4),
        ]

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = (0.0, 0.0, math.radians(rot_z))
    bpy.context.scene.collection.objects.link(obj)
    move_to(collection, obj)

    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    obj.select_set(False)

    return obj, ridge_len, axis


def add_corner_sweep(collection, name, x, y, z, hw, hd, rot_z=0.0):
    """The upswept eave corners - the single most recognisable Japanese detail.

    One elongated box at each corner, aimed outward along the diagonal and
    tilted upward. Euler order is XYZ, so the Y tilt is applied before the Z
    aim, which is the order needed to sweep along the diagonal rather than
    across it.
    """
    for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        diag = math.degrees(math.atan2(sy * hd, sx * hw))
        cx = x + math.cos(math.radians(rot_z + diag)) * math.hypot(hw, hd) * 0.92
        cy = y + math.sin(math.radians(rot_z + diag)) * math.hypot(hw, hd) * 0.92

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, z))
        obj = bpy.context.active_object
        obj.name = "%s_%02d" % (name, i)
        obj.scale = (SWEEP_LENGTH, HIP_SIZE * 1.6, HIP_SIZE)
        obj.rotation_euler = (0.0,
                              math.radians(-SWEEP_ANGLE),
                              math.radians(rot_z + diag))
        bpy.ops.object.transform_apply(
            location=False, rotation=True, scale=True)
        move_to(collection, obj)


def make_roof_tier(collection, name, x, y, width, depth, height, z, rot_z=0.0):
    """A hipped roof plus its ridge beam, finials and upswept corners."""
    add_hip_roof(collection, "SM_%s" % name,
                 width, depth, height, (x, y, z), rot_z)

    ridge_len = abs(width - depth)
    along_x = width >= depth

    # Ridge beam. Even on a square footprint (ridge_len 0) a short cap block
    # at the apex reads better than a bare point.
    beam_len = max(ridge_len, RIDGE_SIZE * 2)
    add_box(collection, "SM_%s_Ridge" % name,
            size=(beam_len, RIDGE_SIZE, RIDGE_SIZE) if along_x
            else (RIDGE_SIZE, beam_len, RIDGE_SIZE),
            location=(x, y, z + height), rot_z=rot_z)

    # Finials capping each ridge end.
    half = beam_len / 2.0
    for side in (-1, 1):
        ox = math.cos(math.radians(rot_z)) * (half * side) if along_x else \
            -math.sin(math.radians(rot_z)) * (half * side)
        oy = math.sin(math.radians(rot_z)) * (half * side) if along_x else \
            math.cos(math.radians(rot_z)) * (half * side)
        add_box(collection, "SM_%s_Finial_%s" % (name, "A" if side < 0 else "B"),
                size=(FINIAL_SIZE, FINIAL_SIZE, FINIAL_SIZE * 1.3),
                location=(x + ox, y + oy, z + height + FINIAL_SIZE * 0.5),
                rot_z=rot_z)

    add_corner_sweep(collection, "SM_%s_Sweep" % name,
                     x, y, z + HIP_SIZE * 0.4,
                     width / 2.0, depth / 2.0, rot_z)


# ---------------------------------------------------------------------------
# Kit pieces
# ---------------------------------------------------------------------------

def make_building(collection, name, x, y, width, depth,
                  storeys=1, tiers=1, rot_z=0.0):
    """A plinth, a box of walls, and a tiered hipped roof.

    tiers > 1 stacks progressively smaller roofs, which is what reads as a
    pagoda or a castle keep rather than a shed.
    """
    body_h = STOREY_HEIGHT * storeys

    add_box(collection, "SM_%s_Plinth" % name,
            size=(width + EAVE_OVERHANG, depth + EAVE_OVERHANG, PLINTH_HEIGHT),
            location=(x, y, PLINTH_HEIGHT / 2), rot_z=rot_z)

    add_box(collection, "SM_%s_Body" % name,
            size=(width, depth, body_h),
            location=(x, y, PLINTH_HEIGHT + body_h / 2), rot_z=rot_z)

    z = PLINTH_HEIGHT + body_h
    w, d = width, depth

    for t in range(tiers):
        eave_w = w + EAVE_OVERHANG * 2
        eave_d = d + EAVE_OVERHANG * 2

        add_box(collection, "SM_%s_Eave_%02d" % (name, t),
                size=(eave_w, eave_d, EAVE_THICKNESS),
                location=(x, y, z + EAVE_THICKNESS / 2), rot_z=rot_z)

        roof_h = min(eave_w, eave_d) * 0.5 * ROOF_PITCH
        make_roof_tier(collection, "%s_Roof_%02d" % (name, t),
                       x, y, eave_w, eave_d, roof_h,
                       z + EAVE_THICKNESS, rot_z)

        # the next tier sits on a short drum rising out of the roof below
        if t < tiers - 1:
            z += EAVE_THICKNESS + roof_h * 0.55
            w *= TIER_INSET
            d *= TIER_INSET
            add_box(collection, "SM_%s_Drum_%02d" % (name, t),
                    size=(w, d, STOREY_HEIGHT * 0.7),
                    location=(x, y, z + STOREY_HEIGHT * 0.35), rot_z=rot_z)
            z += STOREY_HEIGHT * 0.7

    # Collision: one box for the solid mass. Players do not enter these in a
    # blockout, so per-tier hulls would be wasted work.
    add_box(collection, "UCX_SM_%s_Body_00" % name,
            size=(width, depth, PLINTH_HEIGHT + body_h),
            location=(x, y, (PLINTH_HEIGHT + body_h) / 2), rot_z=rot_z)


def make_wall_run(collection, name, points, height=400.0,
                  thickness=WALL_THICKNESS * 4):
    """A boundary wall through a list of (x, y) points.

    Each span becomes one box rotated along the run, with a matching hull.
    Segmenting per span is what keeps every hull convex.
    """
    for i in range(len(points) - 1):
        x0, y0 = points[i]
        x1, y1 = points[i + 1]
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        angle = math.degrees(math.atan2(dy, dx))
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0

        add_box(collection, "SM_%s_%02d" % (name, i),
                size=(length, thickness, height),
                location=(cx, cy, height / 2), rot_z=angle)

        add_box(collection, "UCX_SM_%s_%02d_00" % (name, i),
                size=(length, thickness, height),
                location=(cx, cy, height / 2), rot_z=angle)


def make_gate(collection, name, x, y, width=400.0, height=500.0, rot_z=0.0):
    """Two posts, a lintel and a small roof - reads as a gatehouse or torii."""
    post = WALL_THICKNESS * 3
    half = width / 2.0
    rad = math.radians(rot_z)

    for side, sx in (("L", -half), ("R", half)):
        ox = math.cos(rad) * sx
        oy = math.sin(rad) * sx
        add_box(collection, "SM_%s_Post_%s" % (name, side),
                size=(post, post, height),
                location=(x + ox, y + oy, height / 2), rot_z=rot_z)
        add_box(collection, "UCX_SM_%s_Post_%s_00" % (name, side),
                size=(post, post, height),
                location=(x + ox, y + oy, height / 2), rot_z=rot_z)

    add_box(collection, "SM_%s_Lintel" % name,
            size=(width + post * 2, post, post),
            location=(x, y, height - post / 2), rot_z=rot_z)

    make_roof_tier(collection, "%s_Roof" % name,
                   x, y, width + EAVE_OVERHANG * 2, post * 5,
                   post * 2.0, height + post * 0.5, rot_z)


def make_stairs(collection, name, x, y, width=300.0,
                steps=8, rise=25.0, run=40.0, rot_z=0.0):
    """A straight flight. Each step is a box, so collision is exact and free."""
    rad = math.radians(rot_z)
    for i in range(steps):
        h = rise * (i + 1)
        along = run * i - (run * steps) / 2.0
        ox = -math.sin(rad) * along
        oy = math.cos(rad) * along
        add_box(collection, "SM_%s_Step_%02d" % (name, i),
                size=(width, run, h),
                location=(x + ox, y + oy, h / 2), rot_z=rot_z)


def make_lantern(collection, name, x, y, height=260.0):
    """Stone lantern - small, repeated, the cheapest way to add scale cues."""
    add_cylinder(collection, "SM_%s_Base" % name,
                 radius=40.0, depth=height * 0.55,
                 location=(x, y, height * 0.275), verts=8)
    add_box(collection, "SM_%s_Head" % name,
            size=(110.0, 110.0, height * 0.22),
            location=(x, y, height * 0.66))
    add_pyramid(collection, "SM_%s_Cap" % name,
                base_w=150.0, base_d=150.0, height=height * 0.24,
                location=(x, y, height * 0.89))
    add_cylinder(collection, "UCX_SM_%s_Base_00" % name,
                 radius=75.0, depth=height,
                 location=(x, y, height / 2), verts=8)


def make_ground(collection, name, width, depth):
    add_box(collection, "SM_%s" % name,
            size=(width, depth, 40.0), location=(0, 0, -20.0))
    add_box(collection, "UCX_SM_%s_00" % name,
            size=(width, depth, 40.0), location=(0, 0, -20.0))


# ---------------------------------------------------------------------------
# LAYOUT - this is the level. Describe it here; the kit above builds it.
#
# Current description:
#   "A walled courtyard. A large two-tiered keep at the north end, raised on a
#    plinth. Two smaller halls flanking east and west. A gate in the south wall
#    where the player enters, with steps up to it. Stone lanterns lining the
#    approach."
# ---------------------------------------------------------------------------

LAYOUT = [
    {"kind": "ground", "name": "Courtyard_Ground", "width": 4200, "depth": 5000},

    {"kind": "building", "name": "Keep",
     "x": 0, "y": 1350, "width": 1400, "depth": 900,
     "storeys": 2, "tiers": 2, "rot_z": 0},

    {"kind": "building", "name": "Hall_W",
     "x": -1400, "y": 0, "width": 700, "depth": 1300,
     "storeys": 1, "tiers": 1, "rot_z": 0},

    {"kind": "building", "name": "Hall_E",
     "x": 1400, "y": 0, "width": 700, "depth": 1300,
     "storeys": 1, "tiers": 1, "rot_z": 0},

    {"kind": "wall", "name": "Perimeter", "height": 450,
     "points": [(-450, -2150), (-1950, -2150), (-1950, 1950),
                (1950, 1950), (1950, -2150), (450, -2150)]},

    {"kind": "gate", "name": "South_Gate",
     "x": 0, "y": -2150, "width": 700, "height": 620, "rot_z": 0},

    {"kind": "stairs", "name": "Gate_Steps",
     "x": 0, "y": -2500, "width": 700,
     "steps": 6, "rise": 30, "run": 55, "rot_z": 0},

    {"kind": "lantern", "name": "Lantern_W1", "x": -400, "y": -1500},
    {"kind": "lantern", "name": "Lantern_E1", "x": 400, "y": -1500},
    {"kind": "lantern", "name": "Lantern_W2", "x": -400, "y": -700},
    {"kind": "lantern", "name": "Lantern_E2", "x": 400, "y": -700},
]


BUILDERS = {
    "ground":   lambda c, e: make_ground(c, e["name"], e["width"], e["depth"]),
    "building": lambda c, e: make_building(
        c, e["name"], e["x"], e["y"], e["width"], e["depth"],
        e.get("storeys", 1), e.get("tiers", 1), e.get("rot_z", 0.0)),
    "wall":     lambda c, e: make_wall_run(
        c, e["name"], e["points"], e.get("height", 400.0)),
    "gate":     lambda c, e: make_gate(
        c, e["name"], e["x"], e["y"],
        e.get("width", 400.0), e.get("height", 500.0), e.get("rot_z", 0.0)),
    "stairs":   lambda c, e: make_stairs(
        c, e["name"], e["x"], e["y"], e.get("width", 300.0),
        e.get("steps", 8), e.get("rise", 25.0), e.get("run", 40.0),
        e.get("rot_z", 0.0)),
    "lantern":  lambda c, e: make_lantern(
        c, e["name"], e["x"], e["y"], e.get("height", 260.0)),
}


def export(collection):
    if not EXPORT_DIR:
        print("EXPORT_DIR is empty - skipping export.")
        return

    import os
    bpy.ops.object.select_all(action='DESELECT')
    for obj in collection.objects:
        obj.select_set(True)

    path = os.path.join(EXPORT_DIR, "SM_Level.fbx")
    bpy.ops.export_scene.fbx(
        filepath=path,
        use_selection=True,
        apply_scale_options='FBX_SCALE_UNITS',
        object_types={'MESH'},
        mesh_smooth_type='FACE',
        use_triangles=True,
        bake_space_transform=True,
    )
    print("Exported to %s" % path)


def main():
    collection = setup_scene()
    set_viewport_clipping()

    for entry in LAYOUT:
        builder = BUILDERS.get(entry["kind"])
        if builder is None:
            print("Unknown kind: %s" % entry["kind"])
            continue
        builder(collection, entry)

    export(collection)
    print("Level built: %d objects." % len(collection.objects))


if __name__ == "__main__":
    main()
