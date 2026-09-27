"""
Ashen Court - parametric arena blockout for SteelCadence.

Run inside Blender: Scripting tab -> Open -> this file -> Run Script.

Everything the arena is made of is driven by the constants below. Change a
number, re-run, and the whole blockout rebuilds. That is the point of doing
this as a script rather than modelling by hand: the arena is sized to the
combat, and the combat numbers are still moving.

Units
-----
The scene is set to CENTIMETRES and every dimension below is in cm, because
Unreal's unit is 1 uu = 1 cm. Building at UE's scale means the FBX imports
1:1 with no scale correction, which removes the most common
Blender -> Unreal bug.

Collision
---------
Each render mesh gets simple collision hulls emitted alongside it, named
UCX_<MeshName>_00. Unreal picks these up automatically on import and uses
them instead of generating collision from the render geometry. Emitting them
here is cheaper and far more predictable than convex decomposition in UE.
"""

import bpy
import math

# ---------------------------------------------------------------------------
# Arena parameters - all centimetres. These mirror the concept sheet.
# ---------------------------------------------------------------------------

FLOOR_RADIUS      = 1200.0   # 24 m across
FLOOR_THICKNESS   = 40.0

WALL_HEIGHT       = 600.0    # 6 m - tall enough the locked camera stays inside
WALL_THICKNESS    = 80.0

PLATFORM_RADIUS   = 400.0    # 8 m across
PLATFORM_HEIGHT   = 200.0    # 2 m - one dash-height

PILLAR_COUNT      = 5
PILLAR_RADIUS     = 90.0
PILLAR_HEIGHT     = 500.0
PILLAR_RING       = 1050.0   # distance from centre - perimeter only

ENTRY_WIDTH       = 450.0
ENTRY_DEPTH       = 600.0
ENTRY_HEIGHT      = 300.0    # 3 m above the floor

SEGMENTS          = 64       # radial resolution; 64 is smooth and still cheap

EXPORT_DIR        = ""       # e.g. r"D:\unrealEngineProjects\SteelCadence\Art"
                             # leave "" to skip exporting

COLLECTION_NAME   = "AshenCourt"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def setup_scene():
    """Centimetre units, and a clean collection to build into."""
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 0.01
    scene.unit_settings.length_unit = 'CENTIMETERS'

    # Remove a previous run so re-running is idempotent.
    existing = bpy.data.collections.get(COLLECTION_NAME)
    if existing:
        for obj in list(existing.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(existing)

    collection = bpy.data.collections.new(COLLECTION_NAME)
    scene.collection.children.link(collection)
    return collection


def set_viewport_clipping():
    """Widen the viewport clip range for a centimetre-scale scene.

    Blender's default view clips at roughly 0.1 - 1000 units. This arena spans
    about +/- 1280 units, so with the defaults the far geometry crosses the
    clip plane and disappears as you orbit. Pushing the far plane out fixes
    that; raising the near plane off 0.1 also avoids depth-buffer z-fighting,
    which is what makes large scenes flicker.
    """
    for area in bpy.context.screen.areas:
        if area.type != 'VIEW_3D':
            continue
        for space in area.spaces:
            if space.type == 'VIEW_3D':
                space.clip_start = 10.0
                space.clip_end = 100000.0


def move_to(collection, obj):
    """Unlink from wherever Blender put it, link into ours."""
    for col in list(obj.users_collection):
        col.objects.unlink(obj)
    collection.objects.link(obj)


def add_cylinder(collection, name, radius, depth, location, verts=SEGMENTS):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=verts, radius=radius, depth=depth, location=location)
    obj = bpy.context.active_object
    obj.name = name
    move_to(collection, obj)
    return obj


def add_box(collection, name, size, location):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (size[0], size[1], size[2])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    move_to(collection, obj)
    return obj


def boolean_difference(target, cutter):
    """Subtract cutter from target, then delete the cutter."""
    mod = target.modifiers.new(name="cut", type='BOOLEAN')
    mod.object = cutter
    mod.operation = 'DIFFERENCE'

    bpy.context.view_layer.objects.active = target
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build_floor(collection):
    floor = add_cylinder(
        collection, "SM_Arena_Floor",
        radius=FLOOR_RADIUS,
        depth=FLOOR_THICKNESS,
        location=(0, 0, -FLOOR_THICKNESS / 2))

    # Collision: a coarse cylinder, not a box. A box the width of the disc
    # leaves its corners poking out past the visible floor, which reads in
    # game as standing on invisible ground beyond the edge. 12 sides is
    # cheap and follows the silhouette closely enough.
    add_cylinder(
        collection, "UCX_SM_Arena_Floor_00",
        radius=FLOOR_RADIUS,
        depth=FLOOR_THICKNESS,
        location=(0, 0, -FLOOR_THICKNESS / 2),
        verts=12)
    return floor


def build_wall(collection):
    outer = add_cylinder(
        collection, "SM_Arena_Wall",
        radius=FLOOR_RADIUS + WALL_THICKNESS,
        depth=WALL_HEIGHT,
        location=(0, 0, WALL_HEIGHT / 2))

    inner = add_cylinder(
        collection, "_wall_cut",
        radius=FLOOR_RADIUS,
        depth=WALL_HEIGHT * 1.2,
        location=(0, 0, WALL_HEIGHT / 2))

    boolean_difference(outer, inner)

    # The north break - the one sightline out, and where the key light enters.
    gap = add_box(
        collection, "_gap_cut",
        size=(WALL_THICKNESS * 4, FLOOR_RADIUS * 0.75, WALL_HEIGHT * 1.2),
        location=(0, FLOOR_RADIUS + WALL_THICKNESS / 2, WALL_HEIGHT / 2))
    boolean_difference(outer, gap)

    # Collision: one box per wall segment rather than a hull of the whole ring.
    # A single hull around a ring would fill the middle and block the arena.
    seg_count = 12
    for i in range(seg_count):
        angle = (i / seg_count) * math.tau
        mid_r = FLOOR_RADIUS + WALL_THICKNESS / 2
        x = math.cos(angle) * mid_r
        y = math.sin(angle) * mid_r
        seg = add_box(
            collection, "UCX_SM_Arena_Wall_%02d" % i,
            size=(WALL_THICKNESS,
                  (math.tau * mid_r) / seg_count * 1.1,
                  WALL_HEIGHT),
            location=(x, y, WALL_HEIGHT / 2))
        seg.rotation_euler = (0, 0, angle)
        bpy.context.view_layer.objects.active = seg
        bpy.ops.object.transform_apply(
            location=False, rotation=True, scale=False)

    return outer


def build_platform(collection):
    platform = add_cylinder(
        collection, "SM_Boss_Platform",
        radius=PLATFORM_RADIUS,
        depth=PLATFORM_HEIGHT,
        location=(0, 0, PLATFORM_HEIGHT / 2))

    add_cylinder(
        collection, "UCX_SM_Boss_Platform_00",
        radius=PLATFORM_RADIUS,
        depth=PLATFORM_HEIGHT,
        location=(0, 0, PLATFORM_HEIGHT / 2),
        verts=12)  # a coarse hull is plenty for collision
    return platform


def build_pillars(collection):
    for i in range(PILLAR_COUNT):
        angle = (i / PILLAR_COUNT) * math.tau + math.pi / 2
        x = math.cos(angle) * PILLAR_RING
        y = math.sin(angle) * PILLAR_RING

        add_cylinder(
            collection, "SM_Pillar_%02d" % i,
            radius=PILLAR_RADIUS,
            depth=PILLAR_HEIGHT,
            location=(x, y, PILLAR_HEIGHT / 2))

        add_cylinder(
            collection, "UCX_SM_Pillar_%02d_00" % i,
            radius=PILLAR_RADIUS,
            depth=PILLAR_HEIGHT,
            location=(x, y, PILLAR_HEIGHT / 2),
            verts=8)


def build_entry(collection):
    """Raised south corridor - forces a look at the boss before committing."""
    y = -(FLOOR_RADIUS + ENTRY_DEPTH / 2)

    add_box(
        collection, "SM_Entry_Platform",
        size=(ENTRY_WIDTH, ENTRY_DEPTH, FLOOR_THICKNESS),
        location=(0, y, ENTRY_HEIGHT))

    add_box(
        collection, "UCX_SM_Entry_Platform_00",
        size=(ENTRY_WIDTH, ENTRY_DEPTH, FLOOR_THICKNESS),
        location=(0, y, ENTRY_HEIGHT))


def export(collection):
    if not EXPORT_DIR:
        print("EXPORT_DIR is empty - skipping export.")
        return

    import os
    bpy.ops.object.select_all(action='DESELECT')
    for obj in collection.objects:
        obj.select_set(True)

    path = os.path.join(EXPORT_DIR, "SM_AshenCourt.fbx")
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

    build_floor(collection)
    build_wall(collection)
    build_platform(collection)
    build_pillars(collection)
    build_entry(collection)

    export(collection)

    print("Ashen Court built: %d objects." % len(collection.objects))


if __name__ == "__main__":
    main()
