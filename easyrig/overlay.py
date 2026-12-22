"""Temporary screen-space markers: no scene objects or draw data saved in .blend."""
import math
import bpy
import blf
import gpu
from mathutils import Vector
from bpy_extras.view3d_utils import location_3d_to_region_2d
from gpu_extras.batch import batch_for_shader

_handle = None
COLORS = {'thumb':(.99,.55,.24,1),'index':(.3,.78,1,1),'middle':(.35,.9,.65,1),
          'ring':(.8,.6,1,1),'pinky':(1,.4,.65,1)}


def disc(shader,xy,radius,color):
    vertices = [xy]+[(xy[0]+math.cos(i*math.tau/32)*radius,
                        xy[1]+math.sin(i*math.tau/32)*radius) for i in range(33)]
    batch = batch_for_shader(shader,'TRIS',{'pos':vertices},indices=[(0,i,i+1) for i in range(1,33)])
    shader.bind()
    shader.uniform_float('color',color)
    batch.draw(shader)


def draw():
    context = bpy.context
    if not hasattr(context.scene,'easyrig') or context.region.type!='WINDOW':
        return
    s = context.scene.easyrig
    if not s.editing or context.mode!='OBJECT' or not s.target or s.points_owner != s.target:
        return
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    try:
        for marker in s.points:
            key = marker.key
            if key.split('.')[0] in {'head_center','hand_center','foot_center'}:
                continue
            color = COLORS.get(key.split('_')[0],(.27,.78,1,1))
            active = key==s.active_key
            radius = 7 if key.split('_')[0] in COLORS else 10
            if active:
                color,radius = (1,.77,.24,1),radius+3
            position = Vector(marker.location)
            positions = [(position,False)]
            if s.symmetry and key.endswith('.L'):
                local = s.target.matrix_world.inverted()@position
                local.x *= -1
                positions.append((s.target.matrix_world@local,True))
            for world,mirror in positions:
                xy = location_3d_to_region_2d(context.region,context.region_data,world)
                if xy is None:
                    continue
                alpha = .45 if mirror else 1
                disc(shader,xy,radius+2,(.035,.045,.065,.9*alpha))
                disc(shader,xy,radius,(*color[:3],alpha))
                disc(shader,xy,max(2,radius-3),(.06,.09,.13,.8*alpha))
                disc(shader,(xy.x-radius*.25,xy.y+radius*.25),2,(1,1,1,.85*alpha))
        blf.size(0,15)
        blf.position(0,24,52,0)
        blf.color(0,.35,.85,1,1)
        blf.draw(0,'EASYRIG  /  COLOCACIÓN')
        blf.size(0,12)
        blf.position(0,24,30,0)
        blf.color(0,.95,.97,1,1)
        text = 'Arrastra un círculo · Esc para terminar' if not s.active_key else 'Punto activo: '+s.active_key
        blf.draw(0,text)
    finally:
        gpu.state.blend_set('NONE')


def register():
    global _handle
    if not bpy.app.background and _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(draw,(),'WINDOW','POST_PIXEL')


def unregister():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle,'WINDOW')
        _handle = None
