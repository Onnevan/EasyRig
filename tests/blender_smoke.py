"""Run with blender --background --factory-startup --python tests/blender_smoke.py."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bpy
from mathutils import Vector
import easyrig as er
from easyrig.geometry import section_center, fitted_extremities
from easyrig.placement import frontal_point, mesh_bounds, plane_click, validate_landmark
from mathutils.bvhtree import BVHTree
from mathutils import Matrix

er.register()
bpy.ops.mesh.primitive_cube_add()
target = bpy.context.object
legacy = bpy.data.collections.new('Legacy EasyRig guides')
bpy.context.scene.collection.children.link(legacy)
legacy_point = bpy.data.objects.new('Legacy point',None)
legacy_point['er_key'] = 'migration_test'
legacy_point.location = (1,2,3)
legacy.objects.link(legacy_point)
bpy.context.view_layer.update()
bpy.context.scene.easyrig.guides = legacy
er.migrate_markers(bpy.context.scene.easyrig)
assert 'Legacy point' not in bpy.data.objects
assert (Vector(er.markers(bpy.context.scene.easyrig)['migration_test'].location)-Vector((1,2,3))).length<1e-6
for vertex in target.data.vertices:
    vertex.co.x *= .9
    vertex.co.y *= .15
    vertex.co.z = (vertex.co.z+1)*.95
s = bpy.context.scene.easyrig
s.target = target
s.reference_mode = 'DETAILED'
positions = {'pelvis': (0,0,1), 'chest': (0,0,1.5), 'neck': (0,0,1.6),
             'head': (0,0,1.7), 'crown': (0,0,1.9),
             'shoulder.L': (.2,0,1.5), 'elbow.L': (.45,-.03,1.3),
             'wrist.L': (.65,0,1.1), 'hand.L': (.75,0,1.05),
             'hip.L': (.12,0,1), 'knee.L': (.12,-.06,.55),
             'ankle.L': (.12,0,.1), 'toe.L': (.12,-.2,.06)}
for key, value in positions.items():
    er.set_marker(bpy.context, key, Vector(value))
s.center = False
rig, warnings = er.build_rig(bpy.context)
assert len(rig.data.bones) == 30
for side in ('L', 'R'):
    ik = rig.pose.bones['shin.'+side].constraints[0]
    assert ik.chain_count == 2 and not ik.use_stretch
    bpy.context.view_layer.update()
    rest_knee = rig.data.bones['shin.'+side].head_local
    actual_knee = rig.pose.bones['shin.'+side].head
    assert (actual_knee-rest_knee).length < .005, (side, actual_knee, rest_knee)
    control = rig.pose.bones['foot_IK.'+side]
    control.location.x += .03
    bpy.context.view_layer.update()
    endpoint = rig.pose.bones['shin.'+side].tail
    goal = control.head
    assert (endpoint-goal).length < .005, (endpoint, goal)
    control.location.x = 0
s.fingers = True
for i, (finger, _) in enumerate(er.FINGERS):
    er.set_marker(bpy.context, finger+'_base.L', Vector((.72, .025*i, 1.05)))
    er.set_marker(bpy.context, finger+'_tip.L', Vector((.87, .025*i, 1.0)))
s.ik = False
s.rig = None
rig2, _ = er.build_rig(bpy.context)
assert len(rig2.data.bones) == 60
assert rig2.data.bones['index.01.R'].head_local.x < 0
assert rig2.data.bones['index.01.L'].parent.name == 'metacarpal_index.L'
assert rig2.data.bones['metacarpal_index.L'].parent.name == 'hand.L'
assert rig.data.bones['fingers.01.L'].parent.name == 'hand.L'
assert rig.data.bones['toes.L'].parent.name == 'foot.L'
# Geometry fitting covers the hand past the knuckles and the forefoot to the tips.
cloud = [Vector((x,y,z)) for x in (-.02,0,.02) for y in (-.02,0,.02)
         for z in [1-i*.01 for i in range(1,21)]]
cloud += [Vector((x,-i*.01,z)) for x in (-.025,0,.025)
          for i in range(2,20) for z in (.025,.04)]
palm, fingertips, ball, toetip, hand_fit, foot_fit = fitted_extremities(
    cloud,Vector((0,0,1)),Vector((0,0,1.3)),Vector((0,0,.12)),Vector((0,-1,0)),2)
assert hand_fit and foot_fit
assert .87 < palm.z < .93 and .80 < fingertips.z < .84
assert toetip.y < ball.y < -.07
assert ball.z < .06 and toetip.z < .06
# Cylinder translated and nonuniformly scaled: centroid in world space.
bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=.2, depth=2, location=(3,2,1))
cylinder = bpy.context.object
cylinder.scale = (2,1,1)
bpy.context.view_layer.update()
verts, edges, faces = er.mesh_geometry(bpy.context, cylinder)
center = section_center(verts, faces, Vector((3.1,2.05,1)), Vector((0,0,1)))
assert center is not None and (center-Vector((3,2,1))).length < 1e-4, center
assert section_center(verts, faces, Vector((3,2,5)), Vector((0,0,1))) is None
# Run the geometry-assisted path and preserve a transformed character frame.
s.center = True
target.location = (2,3,0)
target.rotation_euler.z = .4
target.scale = (1.2,.8,1.1)
bpy.context.view_layer.update()
for key, value in positions.items():
    er.set_marker(bpy.context, key, target.matrix_world @ Vector(value))
for i, (finger, _) in enumerate(er.FINGERS):
    for end, value in [('base', (.72,.025*i,1.05)), ('tip', (.87,.025*i,1.0))]:
        er.set_marker(bpy.context, finger+'_'+end+'.L', target.matrix_world @ Vector(value))
s.rig = None
rig3, _ = er.build_rig(bpy.context)
assert len(rig3.data.bones) == 60
for name in ('thumb.01','index.02','middle.03'):
    left = rig3.data.bones[name+'.L'].head_local
    right = rig3.data.bones[name+'.R'].head_local
    assert (Vector((-left.x,left.y,left.z))-right).length < 1e-5
assert (rig3.data.bones['metacarpal_index.L'].tail_local-rig3.data.bones['index.01.L'].head_local).length<1e-5
assert (rig3.matrix_world.translation-target.matrix_world.translation).length < 1e-6
# Invalid landmarks must not leave a partial armature.
er.markers(s)['crown'].location = er.markers(s)['head'].location
count = len(bpy.data.armatures)
try:
    er.build_rig(bpy.context)
    raise AssertionError('Expected validation failure')
except ValueError:
    pass
assert len(bpy.data.armatures) == count
# Joint workflow: seven references with symmetry, twelve without.
s.reference_mode = 'BASIC'
s.center = False
s.fingers = False
s.ik = True
basic = {'pelvis': (0,0,1), 'head': (0,0,1.65), 'shoulder.L': (.22,0,1.48),
         'elbow.L': (.45,-.03,1.3), 'wrist.L': (.65,0,1.1),
         'knee.L': (.12,-.06,.55), 'ankle.L': (.12,0,.1)}
for key, value in basic.items():
    er.set_marker(bpy.context, key, target.matrix_world @ Vector(value))
assert len(er.keys(s)) == 7
basic_rig, _ = er.build_rig(bpy.context)
assert len(basic_rig.data.bones) == 30
for bone in basic_rig.data.bones:
    assert bone.length > 1e-6
for side in ('L','R'):
    sign = 1 if side == 'L' else -1
    assert (basic_rig.data.bones['hand.'+side].head_local-Vector((sign*.65,0,1.1))).length < 1e-5
    assert (basic_rig.data.bones['foot.'+side].head_local-Vector((sign*.12,0,.1))).length < 1e-5
    assert abs(basic_rig.data.bones['clavicle.'+side].tail_local.z-1.48) < 1e-5
before = er.reference_positions(s)
er.set_marker(bpy.context,'shoulder.L',target.matrix_world @ Vector((.22,0,1.54)))
bpy.context.view_layer.update()
after = er.reference_positions(s)
assert abs(after['chest'].z-before['chest'].z-.06) < 1e-5
assert after['chest'].z > 1.54 and after['chest'].z < after['neck'].z < after['head'].z
er.set_marker(bpy.context,'shoulder.L',target.matrix_world @ Vector(basic['shoulder.L']))
s.symmetry = False
assert len(er.keys(s)) == 12
for key, value in basic.items():
    if key.endswith('.L'):
        er.set_marker(bpy.context, key[:-1]+'R', target.matrix_world @ Vector((-value[0],value[1],value[2])))
asymmetric, _ = er.build_rig(bpy.context)
assert len(asymmetric.data.bones) == 30

# Frontal clicks: X/Z from the screen ray, Y from the selected mesh, not the cursor.
vertices, _, faces = er.mesh_geometry(bpy.context, target)
inv = target.matrix_world.inverted()
local_vertices = [inv @ v for v in vertices]
tree = BVHTree.FromPolygons(local_vertices, faces)
bounds = mesh_bounds(local_vertices)
refs = {'pelvis': Vector((0,0,1)), 'knee.L': Vector((.12,0,.55))}
point = frontal_point(tree, bounds, .12, .05, 'foot_center.L', refs)
assert abs(point.x-.12) < 1e-5 and abs(point.z-.05) < 1e-5 and abs(point.y) < 1e-5
matrix = Matrix.Translation(Vector((0,-.9728,0)))
projected = plane_click(Vector((.12,-4,.05)), Vector((0,1,0)), matrix, 0)
assert (projected-Vector((.12,0,.05))).length < 1e-5
assert (matrix @ point).y < -.9
for key, point in [('foot_center.L', Vector((.12,0,1.3))),
                   ('pelvis', Vector((0,0,0))),
                   ('foot_center.L', Vector((.12,-2,.05)))]:
    try:
        validate_landmark(key, point, bounds, refs)
        raise AssertionError('Invalid placement accepted: '+key)
    except ValueError:
        pass
try:
    frontal_point(tree, bounds, 4, .05, 'foot_center.L', refs)
    raise AssertionError('Missed mesh must not fall back to cursor')
except ValueError:
    pass
# Disconnected geometry behind the body must not pull the marker backwards.
extra_vertices = [v+Vector((0,-2,0)) for v in local_vertices]
both = local_vertices+extra_vertices
extra_faces = [tuple(i+len(local_vertices) for i in f) for f in faces]
tree2 = BVHTree.FromPolygons(both, faces+extra_faces)
point = frontal_point(tree2, mesh_bounds(both), .12, .05, 'foot_center.L', refs)
assert abs(point.y) < 1e-5
try:
    frontal_point(BVHTree.FromPolygons(extra_vertices, faces), mesh_bounds(both),
                  .12,.05,'foot_center.L',refs)
    raise AssertionError('Distant depth accepted')
except ValueError:
    pass
# Repeated correction updates preserve the object, data, custom bones and constraints.
managed=s.rig
original_data=managed.data
object_count=len(bpy.data.objects)
data_count=len(bpy.data.armatures)
bpy.context.view_layer.objects.active=managed
bpy.ops.object.mode_set(mode='EDIT')
custom=managed.data.edit_bones.new('User_extra')
custom.head=(0,0,0)
custom.tail=(0,0,.1)
bpy.ops.object.mode_set(mode='OBJECT')
user_constraint=managed.pose.bones['hand.L'].constraints.new('LIMIT_ROTATION')
user_constraint.name='User limit'
er.set_marker(bpy.context,'wrist.L',target.matrix_world@Vector((.66,0,1.1)))
s.editing=True
for _ in range(3):
    er.refresh_existing_rig(bpy.context)
    assert s.rig==managed and managed.data==original_data
    assert len(bpy.data.objects)==object_count and len(bpy.data.armatures)==data_count
    assert 'User_extra' in managed.data.bones
    assert 'User limit' in managed.pose.bones['hand.L'].constraints
    assert len(managed.pose.bones['shin.L'].constraints)==1
    assert s.editing
local_head=managed.matrix_world.inverted()@(target.matrix_world@Vector((.66,0,1.1)))
assert (managed.data.bones['hand.L'].head_local-local_head).length<1e-5
s.ik=False
er.build_rig(bpy.context)
assert 'foot_IK.L' not in managed.data.bones
assert 'User_extra' in managed.data.bones
s.ik=True
er.build_rig(bpy.context)
assert len(managed.pose.bones['shin.L'].constraints)==1
er.set_marker(bpy.context,'wrist.L',target.matrix_world@Vector((1.1,.4,1.1)),manual=True)
er.build_rig(bpy.context)
local_head=managed.matrix_world.inverted()@(target.matrix_world@Vector((1.1,.4,1.1)))
assert (managed.data.bones['hand.L'].head_local-local_head).length<1e-5
er.unregister()
print('EASYRIG_SMOKE_OK', bpy.app.version_string)
