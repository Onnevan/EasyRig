"""Review mode accepts arbitrary and mirrored markers, with no guided sequence."""
import sys
from pathlib import Path
from types import SimpleNamespace, MethodType
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bpy
from mathutils import Vector
import easyrig as er

er.register()
s=bpy.context.scene.easyrig
s.target=next(o for o in bpy.context.scene.objects if o.type=='MESH')
s.fingers=True
positions={'pelvis':Vector((0,0,1)), 'thumb_base.L':Vector((.6,0,.7)),
           'wrist.L':Vector((.4,0,.9))}
for key,p in positions.items(): er.set_marker(bpy.context,key,p)
header=[]
region=SimpleNamespace(type='WINDOW',x=0,y=0,width=1000,height=1000)
area=SimpleNamespace(type='VIEW_3D',header_text_set=lambda text:header.append(text),
                     tag_redraw=lambda:None,regions=[region],spaces=SimpleNamespace(active=SimpleNamespace(region_3d=None)))
context=SimpleNamespace(scene=bpy.context.scene,mode='OBJECT',area=area,view_layer=bpy.context.view_layer,
                        evaluated_depsgraph_get=bpy.context.evaluated_depsgraph_get,
                        window=SimpleNamespace(cursor_modal_set=lambda value:None,cursor_modal_restore=lambda:None),
                        window_manager=SimpleNamespace(modal_handler_add=lambda op:None))
op=SimpleNamespace(review=True,sequence=False,key='',report=lambda *args:None)
for name in ('local_references','valid_existing','update_header','pick_marker','cancel_drag','finish'):
    setattr(op,name,MethodType(getattr(er.ER_OT_place,name),op))
op.click_point=lambda context,event,region:positions[op.pending[0]]+Vector((0,.01,0))
assert er.ER_OT_place.invoke(op,context,None)=={'RUNNING_MODAL'}
assert op.pending==[] and not s.active_key and 'Selecciona' in header[-1]
original=er.view3d_utils.location_3d_to_region_2d
original_project=er.view3d_utils.region_2d_to_location_3d
er.view3d_utils.region_2d_to_location_3d=lambda region,rv,coord,anchor:Vector(anchor)
er.view3d_utils.location_3d_to_region_2d=lambda region,rv,point:Vector((500+point.x*100,point.z*100))
try:
    # Select a thumb first, using its translucent mirrored circle.
    for kind in ('PRESS','RELEASE'):
        event=SimpleNamespace(type='LEFTMOUSE',value=kind,mouse_x=440,mouse_y=70,alt=False)
        er.ER_OT_place.modal(op,context,event)
        if kind=='PRESS': assert op.pending==['thumb_base.L']
    assert op.pending==[] and not s.active_key
    assert (Vector(er.markers(s)['pelvis'].location)-positions['pelvis']).length<1e-8
    assert abs(er.markers(s)['thumb_base.L'].location.y-.01)<1e-6
    # Next choose a wrist, without advancing through any body references.
    for kind in ('PRESS','RELEASE'):
        event=SimpleNamespace(type='LEFTMOUSE',value=kind,mouse_x=540,mouse_y=90,alt=False)
        er.ER_OT_place.modal(op,context,event)
    assert op.pending==[] and abs(er.markers(s)['wrist.L'].location.y-.01)<1e-6
    assert er.markers(s)['wrist.L'].manual
    # Free correction accepts a position outside the mesh with no snap, clamp or abs(X).
    expected=Vector((-.5,.75,2.4))
    er.view3d_utils.region_2d_to_location_3d=lambda *args:expected.copy()
    op.pending=['wrist.L']
    op.drag_anchor=Vector((.4,0,.9))
    op.drag_offset=Vector((0,0,0))
    op.drag_mirrored=False
    point=er.ER_OT_place.click_point(op,context,SimpleNamespace(mouse_x=900,mouse_y=900),region)
    assert (point-expected).length<1e-7
    op.drag_mirrored=True
    point=er.ER_OT_place.click_point(op,context,SimpleNamespace(mouse_x=900,mouse_y=900),region)
    assert (point-Vector((.5,.75,2.4))).length<1e-7
    # A running drag cannot leak its old marker into the next character.
    second=bpy.data.objects.new('Another character',s.target.data.copy())
    bpy.context.scene.collection.objects.link(second)
    op.dragging=True
    s.target=second
    event=SimpleNamespace(type='MOUSEMOVE',value='NOTHING',mouse_x=500,mouse_y=90,alt=False)
    assert er.ER_OT_place.modal(op,context,event)=={'FINISHED'}
    assert len(s.points)==0 and not s.editing and not op.dragging
finally:
    er.view3d_utils.location_3d_to_region_2d=original
    er.view3d_utils.region_2d_to_location_3d=original_project
er.unregister()
print('EASYRIG_EDITING_OK')
