"""Character switching must isolate markers, manual edits and generated rig pointers."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bpy
from mathutils import Vector
import easyrig as er

er.register()
s=bpy.context.scene.easyrig
first=next(obj for obj in bpy.context.scene.objects if obj.type=='MESH')
second=bpy.data.objects.new('Second character',first.data.copy())
bpy.context.scene.collection.objects.link(second)
rig=bpy.data.objects.new('First rig',bpy.data.armatures.new('First rig'))
bpy.context.scene.collection.objects.link(rig)
s.target=first
er.set_marker(bpy.context,'pelvis',Vector((1,2,3)),manual=True)
s.rig=rig
s.fingers=s.finger_joints=True
s.editing=True
s.active_key='pelvis'
s.target=None
assert not s.editing and not s.active_key and not s.points and s.rig is None
assert len(s.characters)==1
s.target=second
assert not s.points and s.rig is None and not s.fingers
er.set_marker(bpy.context,'wrist.L',Vector((4,5,6)),manual=True)
s.editing=True
s.target=first
assert not s.editing and s.rig==rig and s.fingers and s.finger_joints
assert list(er.markers(s))==['pelvis'] and er.markers(s)['pelvis'].manual
assert (er.markers(s)['pelvis'].location-Vector((1,2,3))).length<1e-8
s.target=first
assert len(s.points)==1
s.target=second
assert list(er.markers(s))==['wrist.L'] and s.rig is None
s.target=None
assert not s.points and not s.editing
s.target=second
assert list(er.markers(s))==['wrist.L']
# Recover a pre-upgrade global set from its rig tag, even if the user picked another target.
s.switching_character=True
s.characters.clear()
s.points_owner=None
s.target=second
s.rig=rig
rig['easyrig_target']=first.name
s.points.clear()
er.set_marker(bpy.context,'pelvis',Vector((7,8,9)),manual=True)
s.editing=True
s.switching_character=False
er.initialize_character_state(s)
assert not s.points and not s.editing and s.rig is None
s.target=first
assert (er.markers(s)['pelvis'].location-Vector((7,8,9))).length<1e-8
assert s.rig==rig
er.unregister()
print('EASYRIG_CHARACTERS_OK')
