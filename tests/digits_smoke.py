"""Synthetic connected open hand surface, plus fused-finger failure case."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from mathutils import Vector, Matrix
from easyrig.autodigits import detect_digits
from easyrig.autodigits import regularize_hand


def hand_surface(fused=False):
    cells=set()
    def box(x0,x1,y0,y1,z0,z1):
        cells.update((x,y,z) for x in range(x0,x1) for y in range(y0,y1) for z in range(z0,z1))
    box(-10,11,-3,4,-3,20)
    if not fused:
        for x,length in [(-8,34),(-3,40),(3,43),(8,38)]:
            box(x-1,x+2,-2,3,18,length)
        box(10,21,-2,3,9,13)
    else:
        box(-10,11,-3,4,18,40)
    vertices,lookup,edges=[],{},set()
    faces=[]
    def index(p):
        if p not in lookup:
            lookup[p]=len(vertices)
            vertices.append(Vector(p)*.004)
        return lookup[p]
    for x,y,z in sorted(cells):
        for axis in range(3):
            for sign in (-1,1):
                neighbour=[x,y,z]
                neighbour[axis]+=sign
                if tuple(neighbour) in cells:
                    continue
                fixed=[x,y,z]
                fixed[axis]+=int(sign==1)
                a,b=[i for i in range(3) if i!=axis]
                face=[]
                for da,db in [(0,0),(1,0),(1,1),(0,1)]:
                    p=fixed.copy()
                    p[a]+=da
                    p[b]+=db
                    face.append(index(tuple(p)))
                faces.append(face)
                for i in range(4):
                    edges.add(tuple(sorted((face[i],face[(i+1)%4]))))
    return vertices,sorted(edges),faces


vertices,edges,faces=hand_surface()
diagnostics=[]
try:
    chains=detect_digits(vertices,edges,Vector((0,0,0)),Vector((0,0,-.3)),1.8,diagnostics)
except ValueError:
    print(diagnostics)
    raise
assert len(chains)==5
assert len(chains['thumb'])==3
assert all(len(chain)==4 for name,chain in chains.items() if name!='thumb')
assert chains['thumb'][-1].x>.065, chains
assert chains['middle'][0].z < .08, chains['middle']
assert (chains['middle'][1]-chains['middle'][0]).length > (chains['middle'][-1]-chains['middle'][-2]).length
# A deliberately crossed estimate must be reordered into distinct projected lanes.
crossed={name:[p.copy() for p in chain] for name,chain in chains.items()}
crossed['index'][0],crossed['ring'][0]=crossed['ring'][0],crossed['index'][0]
fixed=regularize_hand(crossed,Vector((0,0,0)),1.8)
direction=(sum((fixed[name][-1] for name in ('index','middle','ring','pinky')),Vector())/4).normalized()
lateral=(fixed['index'][-1]-fixed['pinky'][-1])
lateral=(lateral-direction*lateral.dot(direction)).normalized()
for joint in range(4):
    values=[fixed[name][joint].dot(lateral) for name in ('index','middle','ring','pinky')]
    assert all(a>b for a,b in zip(values,values[1:]))
# The anatomical prior must not flatten flexion out of the palm plane.
curved={name:[p.copy() for p in chain] for name,chain in chains.items()}
for name,chain in curved.items():
    for joint,point in enumerate(chain):
        point.y += (0,.018,.032,0)[joint] if len(chain)==4 else (0,.025,0)[joint]
corrected=regularize_hand(curved,Vector((0,0,0)),1.8)
axis=(sum((curved[name][-1] for name in ('index','middle','ring','pinky')),Vector())/4).normalized()
across=curved['index'][-1]-curved['pinky'][-1]
across=(across-axis*across.dot(axis)).normalized()
normal=axis.cross(across).normalized()
for name in curved:
    for before,after in zip(curved[name],corrected[name]):
        assert abs((before-after).dot(normal))<1e-6
        assert abs((before-after).dot(axis))<1e-6
# End-to-end detection on a bent surface must retain a visibly curved chain.
bent_vertices=[Vector((p.x,p.y+.04*(max(0,p.z-.065)/.11)**2,p.z)) for p in vertices]
bent=detect_digits(bent_vertices,edges,Vector((0,0,0)),Vector((0,0,-.3)),1.8)
chain=bent['middle']
chord=(chain[-1]-chain[0]).normalized()
deviation=max(((p-chain[0])-chord*(p-chain[0]).dot(chord)).length for p in chain[1:-1])
assert deviation>.002, deviation
# Rotation and translation must preserve detected chains.
rotation=Matrix.Rotation(.6,4,'Y')
offset=Vector((2,-3,1))
transformed=[rotation@v+offset for v in vertices]
other=detect_digits(transformed,edges,offset,rotation@Vector((0,0,-.3))+offset,1.8)
for name in chains:
    for a,b in zip(chains[name],other[name]):
        assert (rotation@a+offset-b).length<.003,(name,(rotation@a+offset-b).length,list(a),list(b))
vertices,edges,_=hand_surface(True)
try:
    detect_digits(vertices,edges,Vector((0,0,0)),Vector((0,0,-.3)),1.8)
    raise AssertionError('Fused fingers must not be reported as five digits')
except ValueError:
    pass
# Operator integration: editable joints, rig generation and atomic failure.
import bpy
import easyrig as er
er.register()
vertices,edges,faces=hand_surface()
vertices += [Vector((0,0,-.9)),Vector((0,0,.9))]
mesh=bpy.data.meshes.new('Synthetic hand')
mesh.from_pydata(vertices,edges,faces)
mesh.update()
obj=bpy.data.objects.new('Synthetic hand',mesh)
bpy.context.scene.collection.objects.link(obj)
s=bpy.context.scene.easyrig
s.target=obj
s.center=s.ik=False
basic={'pelvis':(0,0,-.1),'head':(0,0,.6),'shoulder.L':(.02,0,.4),
       'elbow.L':(0,0,-.3),'wrist.L':(0,0,0),'knee.L':(.02,0,-.5),'ankle.L':(.02,0,-.8)}
for key,p in basic.items():
    er.set_marker(bpy.context,key,Vector(p))
assert bpy.ops.easyrig.detect_digits()=={'FINISHED'}
assert s.fingers and s.finger_joints
assert all(key in er.markers(s) for key,_ in er.keys(s))
rig,_=er.build_rig(bpy.context)
assert len(rig.data.bones)==60
assert (rig.data.bones['index.01.L'].tail_local-er.markers(s)['index_joint1.L'].location).length<1e-5
before={key:obj.location.copy() for key,obj in er.markers(s).items()}
assert not any(obj.get('er_key') for obj in bpy.data.objects)
assert not s.editing
fused_v,fused_e,fused_f=hand_surface(True)
fused_v += [Vector((0,0,-.9)),Vector((0,0,.9))]
mesh2=bpy.data.meshes.new('Fused hand')
mesh2.from_pydata(fused_v,fused_e,fused_f)
mesh2.update()
obj.data=mesh2
bpy.context.view_layer.update()
assert bpy.ops.easyrig.detect_digits()=={'CANCELLED'}
assert all((obj.location-before[key]).length<1e-8 for key,obj in er.markers(s).items())
er.unregister()
print('EASYRIG_DIGITS_OK')
