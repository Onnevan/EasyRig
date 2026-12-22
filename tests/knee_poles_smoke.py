"""Front-facing poles and stable initial IK pose, including backward knee noise."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bpy
from mathutils import Vector
import easyrig as er

er.register()
s=bpy.context.scene.easyrig
s.target=next(obj for obj in bpy.context.scene.objects if obj.type=='MESH')
s.target.rotation_euler.z=.7
s.target.scale=(1.3,1.3,1.3)
s.reference_mode='DETAILED'
s.center=False
bpy.context.view_layer.update()
base={'pelvis':(0,0,1),'chest':(0,0,1.5),'neck':(0,0,1.6),'head':(0,0,1.7),'crown':(0,0,1.9),
      'shoulder.L':(.2,0,1.5),'elbow.L':(.45,-.03,1.3),'wrist.L':(.65,0,1.1),'hand.L':(.75,0,1.05),
      'hip.L':(.12,0,1),'knee.L':(.12,0,.55),'ankle.L':(.12,0,.1),'toe.L':(.12,-.2,.06)}
for setting in ('-Y','Y'):
    s.forward=setting
    forward=Vector((0,-1 if setting=='-Y' else 1,0))
    for offset in (-.06,0,.06):
        points=dict(base)
        points['knee.L']=(.12,offset,.55)
        for key,p in points.items(): er.set_marker(bpy.context,key,s.target.matrix_world@Vector(p))
        rig,_=er.build_rig(bpy.context)
        bpy.context.view_layer.update()
        world_front=(s.target.matrix_world.to_3x3()@forward).normalized()
        for side in ('L','R'):
            shin=rig.data.bones['shin.'+side]
            pole=rig.data.bones['knee_pole.'+side]
            delta=rig.matrix_world.to_3x3()@(pole.head_local-shin.head_local)
            assert delta.dot(world_front)>.1,(setting,offset,side,list(delta))
            assert (rig.pose.bones['shin.'+side].head-shin.head_local).length<.005,(setting,offset,side)
            control=rig.pose.bones['foot_IK.'+side]
            control.location.x=.02
            bpy.context.view_layer.update()
            assert (rig.pose.bones['shin.'+side].tail-control.head).length<.005
            control.location.x=0
assert len([obj for obj in bpy.data.objects if obj.type=='ARMATURE'])==1
er.unregister()
print('EASYRIG_KNEE_POLES_OK')
