bl_info = {"name": "EasyRig", "author": "EasyRig", "version": (0, 8, 5),
           "blender": (4, 5, 0), "location": "View3D > Sidebar > EasyRig",
           "description": "Esqueleto humano desde referencias", "category": "Rigging"}

import math
import bpy
from bpy.props import BoolProperty, EnumProperty, PointerProperty, StringProperty, CollectionProperty, FloatVectorProperty
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree
from bpy_extras import view3d_utils
from .geometry import section_center, fitted_extremities, knee_pole_position
from .placement import mesh_bounds, frontal_point, plane_click, validate_landmark
from .autodigits import detect_digits
from . import overlay

CENTRAL = [('pelvis', 'Pelvis'), ('chest', 'Pecho'), ('neck', 'Base del cuello'),
           ('head', 'Base de la cabeza'), ('crown', 'Coronilla')]
LIMBS = [('shoulder', 'Hombro'), ('elbow', 'Codo / fosa cubital'),
         ('wrist', 'Muñeca'), ('hand', 'Fin de la palma'), ('hip', 'Cadera'),
         ('knee', 'Rodilla'), ('ankle', 'Tobillo'), ('toe', 'Punta del pie')]
FINGERS = [('thumb', 'Pulgar'), ('index', 'Índice'), ('middle', 'Medio'),
           ('ring', 'Anular'), ('pinky', 'Meñique')]


def keys(settings):
    basic = settings.reference_mode == 'BASIC'
    result = [('pelvis', 'Pelvis'), ('head', 'Base de la cabeza · unión con cuello')] if basic else list(CENTRAL)
    for side in ('L', 'R'):
        if side == 'R' and settings.symmetry:
            continue
        limbs = [('shoulder', 'Articulación del hombro'), ('elbow', 'Codo / fosa cubital'),
                 ('wrist', 'Articulación de la muñeca'), ('knee', 'Rodilla'),
                 ('ankle', 'Tobillo · unión pierna/pie')] if basic else LIMBS
        result += [(f'{key}.{side}', f'{label} {side}') for key, label in limbs]
        if settings.fingers:
            for key, label in FINGERS:
                result += [(f'{key}_{end}.{side}', f'{label}: {title} {side}')
                           for end, title in [('base', 'base'), ('tip', 'punta')]]
                if settings.finger_joints:
                    result += [(f'{key}_joint{i}.{side}', f'{label}: articulación {i} {side}')
                               for i in range(1,2 if key=='thumb' else 3)]
    return result


def markers(settings):
    return {point.key: point for point in settings.points}


def migrate_markers(settings):
    """Move legacy EasyRig empties into scene data, removing only tagged guides."""
    if not settings.guides:
        return
    collection = settings.guides
    existing = markers(settings)
    for obj in list(collection.objects):
        key = obj.get('er_key')
        if not key:
            continue
        if key not in existing and not obj.get('er_legacy'):
            point = settings.points.add()
            point.key,point.location = key,obj.matrix_world.translation.copy()
        bpy.data.objects.remove(obj,do_unlink=True)
    settings.guides = None
    if not collection.objects and not collection.children:
        bpy.data.collections.remove(collection)


def mesh_geometry(context, target):
    evaluated = target.evaluated_get(context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        verts = [target.matrix_world @ v.co for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
        edges = [tuple(e.vertices) for e in mesh.edges]
    finally:
        evaluated.to_mesh_clear()
    return verts, edges, faces


def set_marker(context, key, position, manual=False):
    s = context.scene.easyrig
    obj = markers(s).get(key)
    if not obj:
        obj = s.points.add()
        obj.key = key
    obj.location = position
    obj.manual = manual


class ER_Marker(bpy.types.PropertyGroup):
    key: StringProperty()
    location: FloatVectorProperty(size=3,subtype='TRANSLATION')
    manual: BoolProperty(default=False)

    @property
    def matrix_world(self):
        from mathutils import Matrix
        return Matrix.Translation(self.location)


CHARACTER_OPTIONS = ('reference_mode','symmetry','fingers','finger_joints','show_finger_refs',
                     'ik','center','depth','placement','forward')


class ER_CharacterState(bpy.types.PropertyGroup):
    target: PointerProperty(type=bpy.types.Object)
    rig: PointerProperty(type=bpy.types.Object)
    points: CollectionProperty(type=ER_Marker)
    reference_mode: StringProperty(default='BASIC')
    symmetry: BoolProperty(default=True)
    fingers: BoolProperty(default=False)
    finger_joints: BoolProperty(default=False)
    show_finger_refs: BoolProperty(default=False)
    ik: BoolProperty(default=True)
    center: BoolProperty(default=True)
    depth: BoolProperty(default=True)
    placement: StringProperty(default='FRONT')
    forward: StringProperty(default='-Y')


def copy_points(source, destination):
    values = [(point.key,point.location.copy(),point.manual) for point in source]
    destination.clear()
    for key,location,manual in values:
        point = destination.add()
        point.key,point.location,point.manual = key,location,manual


def target_changed(settings, context):
    if settings.switching_character:
        return
    target,previous = settings.target,settings.points_owner
    if target is not None and target == previous:
        return
    settings.switching_character = True
    try:
        if previous is not None:
            state = next((state for state in settings.characters if state.target==previous),None)
            if state is None:
                state = settings.characters.add()
                state.target = previous
            state.rig = settings.rig
            copy_points(settings.points,state.points)
            for name in CHARACTER_OPTIONS:
                setattr(state,name,getattr(settings,name))
        settings.points.clear()
        settings.rig = None
        settings.editing = False
        settings.active_key = ''
        settings.status = ''
        settings.points_owner = target
        state = next((state for state in settings.characters if state.target==target),None) if target else None
        defaults = ER_CharacterState.bl_rna.properties
        for name in CHARACTER_OPTIONS:
            setattr(settings,name,getattr(state,name) if state else defaults[name].default)
        if state:
            settings.rig = state.rig
            copy_points(state.points,settings.points)
    finally:
        settings.switching_character = False
    if context and context.screen:
        for area in context.screen.areas:
            area.tag_redraw()


def initialize_character_state(settings):
    # Older versions stored one global set. Recover its owner from the generated rig.
    if settings.points_owner is None and settings.points:
        owner = None
        if settings.rig:
            owner = bpy.data.objects.get(settings.rig.get('easyrig_target',''))
        settings.points_owner = owner or settings.target
    if settings.points_owner != settings.target or not settings.target:
        target_changed(settings,bpy.context)


class ER_Settings(bpy.types.PropertyGroup):
    target: PointerProperty(name='Malla humana', type=bpy.types.Object,
                            poll=lambda self, obj: obj.type == 'MESH', update=target_changed)
    points_owner: PointerProperty(type=bpy.types.Object)
    characters: CollectionProperty(type=ER_CharacterState)
    switching_character: BoolProperty(default=False,options={'SKIP_SAVE','HIDDEN'})
    rig: PointerProperty(name='Armadura de EasyRig',type=bpy.types.Object,
                        poll=lambda self,obj:obj.type=='ARMATURE')
    live_update: BoolProperty(name='Actualizar al corregir',default=True)
    status: StringProperty(options={'SKIP_SAVE'})
    guides: PointerProperty(type=bpy.types.Collection)
    points: CollectionProperty(type=ER_Marker)
    editing: BoolProperty(name='Mostrar marcadores temporales',default=False,options={'SKIP_SAVE'})
    active_key: StringProperty(options={'SKIP_SAVE'})
    reference_mode: EnumProperty(name='Referencias', items=[
        ('BASIC', 'Articulaciones · 7 con simetría', 'Hombro, codo, muñeca, rodilla y tobillo; torso desde los hombros'),
        ('DETAILED', 'Detalladas', 'Control manual de todos los puntos')], default='BASIC')
    symmetry: BoolProperty(name='Simetría L → R (X local)', default=True)
    fingers: BoolProperty(name='Cinco dedos individuales', default=False,
                          description='Añade metacarpianos y falanges por dedo; sin esta opción se crea una cadena común de dedos')
    finger_joints: BoolProperty(name='Usar articulaciones de dedos editables', default=False)
    show_finger_refs: BoolProperty(name='Revisar / colocar puntos de dedos', default=False)
    ik: BoolProperty(name='IK en piernas', default=True)
    center: BoolProperty(name='Centrar secciones tubulares', default=True)
    depth: BoolProperty(name='Clic al centro del espesor', default=True)
    placement: EnumProperty(name='Colocación', items=[
        ('FRONT', 'Frontal · profundidad automática', 'Marca la silueta en pose A/T; el centro se calcula dentro de la malla'),
        ('SURFACE', 'Vista libre', 'Colocación sobre la superficie desde la vista actual')], default='FRONT')
    advanced: BoolProperty(name='Opciones avanzadas', default=False)
    forward: EnumProperty(name='Frente local', items=[('-Y', '−Y', ''), ('Y', '+Y', '')], default='-Y')


class ER_OT_place(bpy.types.Operator):
    bl_idname = 'easyrig.place'
    bl_label = 'Colocar referencia'
    bl_options = {'REGISTER', 'UNDO'}
    key: StringProperty()
    sequence: BoolProperty(default=False)
    review: BoolProperty(default=False)

    def invoke(self, context, event):
        s = context.scene.easyrig
        if not s.target or context.mode != 'OBJECT':
            self.report({'ERROR'}, 'Selecciona la malla en el panel y usa Modo Objeto')
            return {'CANCELLED'}
        if context.area.type != 'VIEW_3D':
            return {'CANCELLED'}
        context.view_layer.update()
        self.source_target = s.target
        self.matrix = s.target.matrix_world.copy()
        verts, _, faces = mesh_geometry(context, s.target)
        inv = self.matrix.inverted()
        self.local_verts = [inv @ v for v in verts]
        self.bounds = mesh_bounds(self.local_verts)
        self.local_tree = BVHTree.FromPolygons(self.local_verts, faces)
        self.tree = BVHTree.FromPolygons(verts, faces)
        self.pending = [k for k, _ in keys(s) if not self.valid_existing(s, k)] if self.sequence else [self.key]
        if self.review:
            self.pending = []
        if not self.pending and not self.review:
            self.report({'INFO'}, 'Todas las referencias están colocadas')
            return {'CANCELLED'}
        self.span = max(s.target.dimensions) * 4
        self.area = context.area
        self.window = context.window
        self.dragging = False
        self.drag_valid = False
        self.drag_original = None
        s.editing = True
        if s.placement == 'FRONT' and not self.review:
            rv3d = self.area.spaces.active.region_3d
            rotation = self.matrix.to_quaternion()
            if s.forward == 'Y':
                rotation = rotation @ Quaternion((0,0,1), math.pi)
            rv3d.view_rotation = rotation @ Quaternion((1,0,0), math.pi/2)
            rv3d.view_perspective = 'ORTHO'
            low, high = self.bounds
            rv3d.view_location = self.matrix @ ((low+high)*.5)
            rv3d.view_distance = max(max(s.target.dimensions)*1.6, .01)
        self.window.cursor_modal_set('CROSSHAIR')
        self.update_header()
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def local_references(self, s):
        inv = self.matrix.inverted()
        return {k: inv @ o.matrix_world.translation for k,o in markers(s).items()}

    def valid_existing(self, s, key):
        refs = self.local_references(s)
        if key not in refs:
            return False
        try:
            validate_landmark(key, refs[key], self.bounds, refs)
        except ValueError:
            return False
        return True

    def finish(self):
        bpy.context.scene.easyrig.active_key = ''
        self.area.header_text_set(None)
        self.window.cursor_modal_restore()
        self.area.tag_redraw()
        return {'FINISHED'}

    def cancel_drag(self, context):
        if self.dragging:
            if self.drag_original is not None:
                set_marker(context, self.pending[0], self.drag_original,manual=self.drag_original_manual)
            else:
                obj = markers(context.scene.easyrig).get(self.pending[0])
                if obj:
                    s = context.scene.easyrig
                    for i,point in enumerate(s.points):
                        if point.key == self.pending[0]:
                            s.points.remove(i)
                            break
        self.dragging = False

    def execute(self, context):
        self.report({'ERROR'}, 'Pulsa una referencia del panel y después haz clic sobre el personaje')
        return {'CANCELLED'}

    def update_header(self):
        if self.review and not self.pending:
            bpy.context.scene.easyrig.active_key = ''
            self.area.header_text_set('EasyRig · Selecciona y arrastra cualquier círculo · rueda/MMB navega · Esc termina')
            self.area.tag_redraw()
            return
        bpy.context.scene.easyrig.active_key = self.pending[0]
        label = dict(keys(bpy.context.scene.easyrig)).get(self.pending[0], self.pending[0])
        self.area.header_text_set('EasyRig · ' + label + ' | clic o arrastra sobre el personaje · Esc termina')

    def pick_marker(self, context, event, region):
        s = context.scene.easyrig
        coord = Vector((event.mouse_x-region.x,event.mouse_y-region.y))
        allowed = {key for key,_ in keys(s)}
        candidates = []
        for key,point in markers(s).items():
            if key not in allowed:
                continue
            positions = [Vector(point.location)]
            if s.symmetry and key.endswith('.L'):
                local = self.matrix.inverted()@positions[0]
                local.x *= -1
                positions.append(self.matrix@local)
            for mirror,position in enumerate(positions):
                screen = view3d_utils.location_3d_to_region_2d(region,self.area.spaces.active.region_3d,position)
                if screen is not None and (screen-coord).length < 16:
                    candidates.append(((screen-coord).length,key,bool(mirror),position))
        if not candidates:
            return None
        _,key,self.picked_mirror,self.picked_world = min(candidates,key=lambda item:item[:3])
        return key

    def click_point(self, context, event, region):
        s = context.scene.easyrig
        coord = (event.mouse_x-region.x, event.mouse_y-region.y)
        rv3d = self.area.spaces.active.region_3d
        if self.review:
            point = view3d_utils.region_2d_to_location_3d(region,rv3d,coord,self.drag_anchor)+self.drag_offset
            if self.drag_mirrored:
                local = self.matrix.inverted()@point
                local.x *= -1
                point = self.matrix@local
            return point
        origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, coord, clamp=self.span)
        direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
        refs = self.local_references(s)
        key = self.pending[0]
        if s.placement == 'FRONT':
            # Ignore an old invalid pelvis at the cursor when estimating depth.
            if 'pelvis' in refs and not self.valid_existing(s, 'pelvis'):
                del refs['pelvis']
            low, high = self.bounds
            depth = refs['pelvis'].y if 'pelvis' in refs else (low.y+high.y)*.5
            if self.review and key in refs:
                depth = refs[key].y
                if key.split('_')[0] in {f for f,_ in FINGERS}:
                    refs = dict(refs,pelvis=refs[key])
            projected = plane_click(origin, direction, self.matrix, depth)
            local = frontal_point(self.local_tree, self.bounds, projected.x, projected.z, key, refs)
        else:
            hit, normal, _, _ = self.tree.ray_cast(origin, direction)
            if hit is None:
                raise ValueError('Haz clic sobre la malla seleccionada')
            point = hit.copy()
            if s.depth and normal.dot(direction) < 0:
                back, back_normal, _, _ = self.tree.ray_cast(hit+direction*self.span*1e-6, direction, self.span)
                if back is not None and back_normal.dot(direction) > 0 and (back-hit).length < self.span*.08:
                    point = (hit+back)*.5
            local = self.matrix.inverted() @ point
            validate_landmark(key, local, self.bounds, refs)
        if s.symmetry and key in {'pelvis', 'head_center', 'chest', 'neck', 'head', 'crown'}:
            local.x = 0
        if s.symmetry and key.endswith('.L'):
            local.x = abs(local.x)
        return self.matrix @ local

    def modal(self, context, event):
        if context.scene.easyrig.target != self.source_target:
            self.dragging = False
            return self.finish()
        if event.type in {'ESC', 'RIGHTMOUSE'}:
            self.cancel_drag(context)
            return self.finish()
        if event.type in {'LEFTMOUSE', 'MOUSEMOVE'}:
            region = next((r for r in self.area.regions if r.type == 'WINDOW'), None)
            if not region or not (region.x <= event.mouse_x < region.x + region.width and
                                  region.y <= event.mouse_y < region.y + region.height):
                if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                    self.cancel_drag(context)
                return {'RUNNING_MODAL'}
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS' and not event.alt:
                if self.review:
                    picked = self.pick_marker(context,event,region)
                    if not picked:
                        return {'RUNNING_MODAL'}
                    self.pending = [picked]
                self.dragging = True
                self.drag_valid = False
                previous = markers(context.scene.easyrig).get(self.pending[0])
                self.drag_original = previous.location.copy() if previous else None
                self.drag_original_manual = previous.manual if previous else False
                if self.review:
                    self.drag_anchor = self.picked_world.copy()
                    self.drag_mirrored = self.picked_mirror
                    coord = (event.mouse_x-region.x,event.mouse_y-region.y)
                    projected = view3d_utils.region_2d_to_location_3d(region,self.area.spaces.active.region_3d,coord,self.drag_anchor)
                    self.drag_offset = self.drag_anchor-projected
            if not self.dragging:
                if self.review and event.type == 'MOUSEMOVE':
                    context.scene.easyrig.active_key = self.pick_marker(context,event,region) or ''
                    self.area.tag_redraw()
                return {'RUNNING_MODAL'}
            try:
                point = self.click_point(context, event, region)
                set_marker(context, self.pending[0], point,manual=self.review)
                context.view_layer.update()
                self.drag_valid = True
                self.update_header()
            except ValueError as error:
                self.drag_valid = False
                self.area.header_text_set('EasyRig · ' + str(error))
                if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                    self.report({'WARNING'}, str(error))
            self.area.tag_redraw()
            if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
                if self.drag_valid:
                    self.dragging = False
                    refresh_existing_rig(context)
                    if self.review:
                        self.pending = []
                        self.update_header()
                        return {'RUNNING_MODAL'}
                    self.pending.pop(0)
                    if not self.pending:
                        return self.finish()
                    self.update_header()
                else:
                    self.cancel_drag(context)
                    if self.review:
                        self.pending = []
                        self.update_header()
            return {'RUNNING_MODAL'}
        if event.type == 'MIDDLEMOUSE' and not self.review and context.scene.easyrig.placement == 'FRONT' and not event.shift:
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


def reference_positions(s):
    inv = s.target.matrix_world.inverted()
    required = {key for key, _ in keys(s)}
    manual = {key for key,point in markers(s).items() if point.manual}
    p = {k: inv @ o.matrix_world.translation for k, o in markers(s).items() if k in required}
    missing = [label for key, label in keys(s) if key not in p]
    if missing:
        raise ValueError('Faltan referencias: ' + ', '.join(missing))
    if s.reference_mode == 'BASIC':
        bounds = mesh_bounds([Vector(v) for v in s.target.bound_box])
        for key in required:
            if key in manual:
                continue
            try:
                validate_landmark(key, p[key], bounds, p)
            except ValueError as error:
                raise ValueError(dict(keys(s))[key] + ': ' + str(error)) from error
        estimate_positions(p, s, manual)
    if s.symmetry:
        for key in list(p):
            if key.endswith('.L'):
                q = p[key].copy()
                q.x = -q.x
                p[key[:-1] + 'R'] = q
        for key, _ in CENTRAL:
            if key not in manual:
                p[key].x = 0
    return p


def estimate_positions(p, s, manual=()):
    """A/T-pose scaffold anchored at marked joints, with shoulder-driven upper chest."""
    pelvis, head = p['pelvis'], p['head']
    low, high = mesh_bounds([Vector(v) for v in s.target.bound_box])
    height = high.z-low.z
    if height <= 1e-5 or head.z <= pelvis.z:
        raise ValueError('La cabeza debe estar por encima de la pelvis (Z local)')
    if s.symmetry:
        if 'pelvis' not in manual:
            pelvis.x = 0
        if 'head' not in manual:
            head.x = 0
    up = Vector((0, 0, 1))
    forward = Vector((0, -1 if s.forward == '-Y' else 1, 0))
    shoulder = p['shoulder.L']
    if s.symmetry:
        shoulder_mid = Vector((0, shoulder.y, shoulder.z))
    else:
        shoulder_mid = (shoulder+p['shoulder.R'])*.5
    chest = shoulder_mid + up*height*.012
    if not pelvis.z+height*.12 < chest.z < head.z-height*.025:
        raise ValueError('Revisa los hombros: deben estar entre la pelvis y la base de la cabeza')
    p['chest'] = chest
    p['neck'] = chest.lerp(head, .55)
    p['crown'] = head + up*height*.11
    for side in ('L',) if s.symmetry else ('L', 'R'):
        suffix = '.' + side
        sign = 1 if side == 'L' else -1
        elbow, wrist = p['elbow'+suffix], p['wrist'+suffix]
        ankle = p['ankle'+suffix]
        p['hip'+suffix] = pelvis + Vector((sign * height*.065, 0, 0))
        direction = wrist-elbow
        if direction.length < height*.02:
            raise ValueError('Separa las referencias de codo y muñeca')
        p['hand'+suffix] = wrist + direction.normalized()*height*.05
        p['toe'+suffix] = ankle + forward*height*.10 - up*height*.025


def build_rig(context):
    context.view_layer.update()
    s = context.scene.easyrig
    p = reference_positions(s)
    manual = {key for key,point in markers(s).items() if point.manual}
    if s.symmetry:
        manual |= {key[:-1]+'R' for key in manual if key.endswith('.L')}
    warnings = []
    fit_warnings = []
    if s.center or s.reference_mode == 'BASIC':
        world_verts, edges, faces = mesh_geometry(context, s.target)
        inv = s.target.matrix_world.inverted()
        verts = [inv @ v for v in world_verts]
    if s.reference_mode == 'BASIC':
        low, high = mesh_bounds(verts)
        forward = Vector((0,-1 if s.forward == '-Y' else 1,0))
        for side in ('L',) if s.symmetry else ('L','R'):
            suffix = '.'+side
            palm, tip, ball, toe, hand_fit, foot_fit = fitted_extremities(
                verts,p['wrist'+suffix],p['elbow'+suffix],p['ankle'+suffix],forward,high.z-low.z)
            p['hand'+suffix],p['fingers_end'+suffix] = palm,tip
            if s.fingers:
                p['hand'+suffix] = p['wrist'+suffix].lerp(palm,.5)
            p['ball'+suffix],p['toe'+suffix] = ball,toe
            if not hand_fit:
                fit_warnings.append('mano '+side)
            if not foot_fit:
                fit_warnings.append('pie '+side)
        if s.symmetry:
            for key in ('hand','fingers_end','ball','toe'):
                q = p[key+'.L']
                p[key+'.R'] = Vector((-q.x,q.y,q.z))
    if s.center:
        def centered(point, axis, label):
            value = section_center(verts, faces, point, axis)
            height = max(v.z for v in verts)-min(v.z for v in verts)
            max_shift = min(height*.04, axis.length*.25)
            if value is None or (value-point).length > max_shift:
                warnings.append(label)
                return point
            return value
        for side in ('L', 'R'):
            for a, b, c in [('shoulder', 'elbow', 'wrist'), ('hip', 'knee', 'ankle')]:
                k = b + '.' + side
                if k not in manual:
                    p[k] = centered(p[k], p[c+'.'+side] - p[a+'.'+side], k)
        if s.symmetry:
            for k in list(p):
                if k.endswith('.L'):
                    p[k[:-1]+'R'] = Vector((-p[k].x, p[k].y, p[k].z))
    specs = []
    def add(name, head, tail, parent=None, deform=True):
        if (tail-head).length < 1e-6:
            raise ValueError('Referencias coincidentes para ' + name)
        specs.append((name, head.copy(), tail.copy(), parent, deform))
    pelvis, chest = p['pelvis'], p['chest']
    mid = pelvis.lerp(chest, .5)
    add('pelvis', pelvis, pelvis.lerp(chest, .2))
    add('spine', pelvis, mid, 'pelvis')
    add('chest', mid, chest, 'spine')
    add('neck', chest, p['neck'], 'chest')
    add('head_base', p['neck'], p['head'], 'neck')
    add('head', p['head'], p['crown'], 'head_base')
    height = (p['crown'] - pelvis).length * 2
    forward = Vector((0, -1 if s.forward == '-Y' else 1, 0))
    poles = {}
    finger_chains = {}
    for side in ('L', 'R'):
        def q(key): return p[key+'.'+side]
        def limb(name, a, b, parent): add(name+'.'+side, q(a), q(b), parent)
        add('clavicle.'+side, chest, q('shoulder'), 'chest')
        limb('upper_arm', 'shoulder', 'elbow', 'clavicle.'+side)
        limb('forearm', 'elbow', 'wrist', 'upper_arm.'+side)
        limb('hand', 'wrist', 'hand', 'forearm.'+side)
        if not s.fingers:
            end = p.get('fingers_end.'+side, q('hand')+(q('hand')-q('wrist'))*.85)
            middle = q('hand').lerp(end,.55)
            add('fingers.01.'+side,q('hand'),middle,'hand.'+side)
            add('fingers.02.'+side,middle,end,'fingers.01.'+side)
        limb('thigh', 'hip', 'knee', 'pelvis')
        limb('shin', 'knee', 'ankle', 'thigh.'+side)
        ball = p.get('ball.'+side, q('ankle').lerp(q('toe'),.65))
        add('foot.'+side,q('ankle'),ball,'shin.'+side)
        add('toes.'+side,ball,q('toe'),'foot.'+side)
        if s.fingers:
            for finger, _ in FINGERS:
                a, b = q(finger+'_base'), q(finger+'_tip')
                root = q('wrist').lerp(a,.6) if finger == 'thumb' else q('hand')
                segments = 2 if finger == 'thumb' else 3
                points = ([a]+[q(f'{finger}_joint{i}') for i in range(1,segments)]+[b]
                          if s.finger_joints else [a.lerp(b, t/segments) for t in range(segments+1)])
                if s.center and not s.finger_joints and not (s.symmetry and side == 'R'):
                    points = [v if i==0 and finger+'_base.'+side in manual else centered(v,b-a,finger+'.'+side)
                              for i,v in enumerate(points[:-1])] + [b]
                if s.symmetry:
                    if side == 'L':
                        finger_chains[finger] = [v.copy() for v in points]
                    else:
                        points = [Vector((-v.x,v.y,v.z)) for v in finger_chains[finger]]
                add('metacarpal_'+finger+'.'+side, root, points[0], 'hand.'+side)
                for i in range(segments):
                    add(f'{finger}.{i+1:02}.{side}', points[i], points[i+1],
                        'metacarpal_'+finger+'.'+side if i == 0 else f'{finger}.{i:02}.{side}')
        if s.ik:
            a, k, b = q('hip'), q('knee'), q('ankle')
            pole = knee_pole_position(a,k,b,forward,height)
            poles[side] = pole
            add('foot_IK.'+side, b, b + forward * height*.1, deform=False)
            add('knee_pole.'+side, pole, pole+Vector((0, 0, height*.06)), deform=False)
    # Validate before creating any datablocks.
    obj = s.rig
    is_new = obj is None
    if obj and (obj.type != 'ARMATURE' or obj.name not in context.view_layer.objects):
        raise ValueError('La armadura asignada no está disponible en esta escena')
    if obj and obj.data.users > 1:
        raise ValueError('La armadura comparte datos con otro objeto; haz sus datos independientes antes de actualizar')
    if is_new:
        arm = bpy.data.armatures.new('EasyRig')
        obj = bpy.data.objects.new('EasyRig', arm)
        context.collection.objects.link(obj)
        obj.matrix_world = s.target.matrix_world.copy()
    else:
        arm = obj.data
    backup = arm.copy() if not is_new else None
    transform = obj.matrix_world.inverted() @ s.target.matrix_world
    specs = [(name,transform@head,transform@tail,parent,deform) for name,head,tail,parent,deform in specs]
    poles = {side:transform@point for side,point in poles.items()}
    wanted = {name for name,*_ in specs}
    owned = set(obj.get('easyrig_bones',[]))
    obj.show_in_front = True
    obj.hide_set(False)
    for selected in context.selected_objects:
        selected.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    try:
        # Replace only constraints managed by EasyRig, preserving user constraints.
        for pose in obj.pose.bones if obj.pose else []:
            for constraint in list(pose.constraints):
                if constraint.name.startswith('EasyRig · ') or (
                    constraint.type in {'IK','COPY_ROTATION'} and constraint.target==obj and
                    getattr(constraint,'subtarget','') in {'foot_IK.L','foot_IK.R'}):
                    pose.constraints.remove(constraint)
        bpy.ops.object.mode_set(mode='EDIT')
        for bone in arm.edit_bones:
            if bone.name in owned:
                bone.use_connect = False
        for name in owned-wanted:
            bone = arm.edit_bones.get(name)
            if bone:
                arm.edit_bones.remove(bone)
        for name, head, tail, parent, deform in specs:
            bone = arm.edit_bones.get(name) or arm.edit_bones.new(name)
            bone.use_connect = False
            bone.head, bone.tail = head, tail
            bone.use_deform = deform
            if parent:
                bone.parent = arm.edit_bones[parent]
                bone.use_connect = (bone.parent.tail - head).length < 1e-6
            else:
                bone.parent = None
        bpy.ops.object.mode_set(mode='POSE')
        if s.ik:
            for side in ('L', 'R'):
                constraint = obj.pose.bones['shin.'+side].constraints.new('IK')
                constraint.name = 'EasyRig · Leg IK'
                constraint.target, constraint.subtarget = obj, 'foot_IK.'+side
                constraint.pole_target, constraint.pole_subtarget = obj, 'knee_pole.'+side
                constraint.chain_count = 2
                constraint.use_stretch = False
                # Align the pole with the actual rest bone frame, including mirrored sides.
                bone = arm.bones['thigh.'+side]
                axis = (arm.bones['shin.'+side].tail_local - bone.head_local).normalized()
                pole_normal = axis.cross(poles[side]-bone.head_local)
                pole_axis = pole_normal.cross(bone.vector).normalized()
                x_axis = bone.matrix_local.to_3x3().col[0].normalized()
                constraint.pole_angle = -math.atan2(bone.vector.normalized().dot(x_axis.cross(pole_axis)), x_axis.dot(pole_axis))
                follow = obj.pose.bones['foot.'+side].constraints.new('COPY_ROTATION')
                follow.name = 'EasyRig · Foot rotation'
                follow.target, follow.subtarget = obj, 'foot_IK.'+side
                follow.target_space = follow.owner_space = 'LOCAL'
        bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        if obj.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if is_new:
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.armatures.remove(arm)
        else:
            obj.data = backup
            bpy.data.armatures.remove(arm)
        raise
    if backup:
        bpy.data.armatures.remove(backup)
    s.rig = obj
    obj['easyrig_bones'] = sorted(wanted)
    obj['easyrig_target'] = s.target.name
    obj['easyrig_fit_fallbacks'] = ', '.join(fit_warnings)
    s.editing = False
    s.active_key = ''
    return obj, warnings + fit_warnings


def refresh_existing_rig(context):
    s = context.scene.easyrig
    if not s.live_update or not s.rig:
        return
    editing,active = s.editing,s.active_key
    try:
        build_rig(context)
        s.status = 'Armadura actualizada'
    except (ValueError,RuntimeError) as error:
        s.status = str(error)
    finally:
        s.editing,s.active_key = editing,active


class ER_OT_detect_digits(bpy.types.Operator):
    bl_idname = 'easyrig.detect_digits'
    bl_label = 'Detectar dedos desde la muñeca'
    bl_description = 'Busca cinco ramas separadas en la malla; genera puntos editables de base, articulaciones y punta'
    bl_options = {'REGISTER','UNDO'}

    def execute(self, context):
        s = context.scene.easyrig
        if not s.target or context.mode != 'OBJECT':
            self.report({'ERROR'},'Usa Modo Objeto y selecciona la malla en EasyRig')
            return {'CANCELLED'}
        context.view_layer.update()
        inv = s.target.matrix_world.inverted()
        refs = {k:inv@o.matrix_world.translation for k,o in markers(s).items()}
        sides = ('L',) if s.symmetry else ('L','R')
        try:
            for side in sides:
                for key in ('wrist','elbow'):
                    if key+'.'+side not in refs:
                        raise ValueError('Coloca primero el codo y la muñeca '+side)
            world,edges,_ = mesh_geometry(context,s.target)
            vertices = [inv@v for v in world]
            low,high = mesh_bounds(vertices)
            detected = {side:detect_digits(vertices,edges,refs['wrist.'+side],refs['elbow.'+side],high.z-low.z)
                        for side in sides}
        except ValueError as error:
            self.report({'WARNING'},str(error)+' · Se conservan las referencias anteriores')
            return {'CANCELLED'}
        for side,chains in detected.items():
            for finger,points in chains.items():
                for name,point in [('base',points[0]),('tip',points[-1])]+[
                        ('joint'+str(i),point) for i,point in enumerate(points[1:-1],1)]:
                    set_marker(context,f'{finger}_{name}.{side}',s.target.matrix_world@point)
        s.fingers = s.finger_joints = True
        s.show_finger_refs = False
        s.editing = True
        refresh_existing_rig(context)
        context.view_layer.update()
        self.report({'INFO'},'Cinco cadenas estimadas por mano. Revisa el pulgar, los nombres y los nudillos antes de generar')
        return {'FINISHED'}


class ER_OT_build(bpy.types.Operator):
    bl_idname = 'easyrig.build'
    bl_label = 'Crear esqueleto'
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if context.mode != 'OBJECT' or not context.scene.easyrig.target:
            self.report({'ERROR'}, 'Selecciona una malla y usa Modo Objeto')
            return {'CANCELLED'}
        try:
            obj, warnings = build_rig(context)
        except (ValueError, RuntimeError) as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        self.report({'WARNING'} if warnings else {'INFO'},
                    f'{len(obj.data.bones)} huesos creados' +
                    (f' · {len(warnings)} ajustes estimados sin geometría fiable; revisa manos y pies' if warnings else ''))
        return {'FINISHED'}


class ER_PT_panel(bpy.types.Panel):
    bl_label = 'EasyRig · Humano'
    bl_idname = 'ER_PT_panel'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'EasyRig'

    def draw(self, context):
        layout, s = self.layout, context.scene.easyrig
        layout.prop(s, 'target', text='Personaje')
        if context.mode != 'OBJECT':
            layout.label(text='Modo Objeto para preparar el rig', icon='INFO')
        setup = layout.box()
        setup.label(text='1  ·  Colocar', icon='TRACKER')
        row = setup.row(align=True)
        row.prop(s,'symmetry',text='Simetría')
        row.prop(s,'ik',text='Piernas IK')
        col = setup.column(align=True)
        col.enabled = bool(s.target) and context.mode == 'OBJECT'
        col.operator_context = 'INVOKE_DEFAULT'
        op = col.operator('easyrig.place',text='Colocar articulaciones',icon='CURSOR')
        op.sequence = True
        op.review = False
        op.key = ''
        row = col.row(align=True)
        op = row.operator('easyrig.place',text='Editar círculos',icon='GREASEPENCIL')
        op.review = True
        op.sequence = False
        op.key = ''
        row.prop(s,'editing',text='',icon='HIDE_OFF' if s.editing else 'HIDE_ON',toggle=True)
        existing = markers(s)
        body = [(k,label) for k,label in keys(s) if k.split('_')[0] not in {f for f,_ in FINGERS}]
        col.label(text=f'{sum(k in existing for k,_ in body)} / {len(body)} articulaciones')
        if s.editing:
            for key,label in body:
                op = col.operator('easyrig.place',text=label,icon='CHECKMARK' if key in existing else 'RADIOBUT_OFF')
                op.key = key
                op.review = False
                op.sequence = False
        fingers = layout.box()
        fingers.label(text='2  ·  Dedos', icon='OUTLINER_DATA_ARMATURE')
        col = fingers.column(align=True)
        col.enabled = bool(s.target) and context.mode == 'OBJECT'
        col.operator('easyrig.detect_digits',text='Detectar los cinco dedos',icon='VIEWZOOM')
        col.prop(s,'fingers',text='Usar dedos individuales')
        if s.fingers:
            col.prop(s,'show_finger_refs',text='Corrección manual',icon='TRIA_DOWN' if s.show_finger_refs else 'TRIA_RIGHT',emboss=False)
            if s.show_finger_refs:
                col.prop(s,'finger_joints')
                col.operator_context = 'INVOKE_DEFAULT'
                for key,label in keys(s):
                    if key.split('_')[0] in {f for f,_ in FINGERS}:
                        op = col.operator('easyrig.place',text=label)
                        op.key = key
                        op.review = False
                        op.sequence = False
        build = layout.column()
        build.enabled = bool(s.target) and context.mode == 'OBJECT'
        build.scale_y = 1.4
        build.operator('easyrig.build',text='3  ·  Actualizar armadura' if s.rig else '3  ·  Crear esqueleto',icon='ARMATURE_DATA')
        if s.rig:
            layout.prop(s,'live_update')
        if s.status:
            layout.label(text=s.status,icon='INFO')
        layout.label(text='Los círculos desaparecen al generar')
        layout.prop(s,'advanced',icon='TRIA_DOWN' if s.advanced else 'TRIA_RIGHT',emboss=False)
        if s.advanced:
            box = layout.box()
            for prop in ('rig','reference_mode','placement','forward','center'):
                box.prop(s,prop)
            if s.placement == 'SURFACE':
                box.prop(s,'depth')


CLASSES = (ER_Marker, ER_CharacterState, ER_Settings, ER_OT_place, ER_OT_detect_digits, ER_OT_build, ER_PT_panel)


@bpy.app.handlers.persistent
def load_markers(_):
    for scene in bpy.data.scenes:
        migrate_markers(scene.easyrig)
        initialize_character_state(scene.easyrig)


def migrate_after_register():
    load_markers(None)
    return None


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.easyrig = PointerProperty(type=ER_Settings)
    overlay.register()
    bpy.app.handlers.load_post.append(load_markers)
    bpy.app.timers.register(migrate_after_register,first_interval=.1)


def unregister():
    overlay.unregister()
    if bpy.app.timers.is_registered(migrate_after_register):
        bpy.app.timers.unregister(migrate_after_register)
    if load_markers in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(load_markers)
    del bpy.types.Scene.easyrig
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
