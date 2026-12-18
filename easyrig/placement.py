"""Frontal placement and broad A/T-pose plausibility checks in mesh-local space."""
from mathutils import Vector


def mesh_bounds(vertices):
    if not vertices:
        raise ValueError('La malla no tiene vértices')
    return (Vector(tuple(min(v[i] for v in vertices) for i in range(3))),
            Vector(tuple(max(v[i] for v in vertices) for i in range(3))))


def validate_landmark(key, point, bounds, references):
    low, high = bounds
    height = high.z-low.z
    if height <= 1e-8:
        raise ValueError('La malla no tiene altura en Z local')
    if any(point[i] < low[i]-height*.025 or point[i] > high[i]+height*.025 for i in range(3)):
        raise ValueError('El marcador está fuera del personaje; vuelve a colocarlo')
    name = key.split('.')[0]
    ranges = {'pelvis': (.28,.72), 'head_center': (.65,1.02), 'head': (.68,1.02),
              'shoulder': (.54,.91), 'elbow': (.25,.94), 'wrist': (.08,.92),
              'hand_center': (.08,.98), 'knee': (.10,.57),
              'ankle': (.01,.25), 'foot_center': (-.025,.24)}
    if name in ranges:
        z = (point.z-low.z)/height
        a, b = ranges[name]
        if not a <= z <= b:
            raise ValueError('Altura incoherente para esta referencia; marca su posición en el cuerpo')
    pelvis = references.get('pelvis')
    if pelvis is not None and name in {'knee', 'foot_center', 'elbow', 'hand_center', 'head_center',
                                      'head', 'shoulder', 'wrist', 'ankle'}:
        if abs(point.y-pelvis.y) > height*.22:
            raise ValueError('Demasiado delante o detrás de la pelvis; revisa el punto y el frente local')
        if name in {'knee', 'foot_center', 'ankle'} and point.z >= pelvis.z-height*.04:
            raise ValueError('La rodilla y el pie deben estar por debajo de la pelvis en pose A/T')
        if name in {'head_center','head'} and point.z <= pelvis.z+height*.15:
            raise ValueError('La cabeza debe estar por encima de la pelvis')
        if name == 'shoulder' and point.z <= pelvis.z+height*.15:
            raise ValueError('El hombro debe estar en la unión del brazo con el torso, por encima de la pelvis')
    side = key[-1] if key.endswith(('.L', '.R')) else None
    if name in {'foot_center','ankle'} and side:
        knee = references.get('knee.'+side)
        if knee is not None and point.z >= knee.z-height*.025:
            raise ValueError('El pie debe estar por debajo de la rodilla')


def frontal_point(tree, bounds, x, z, key, references):
    """Use X/Z from the click; choose a nearby occupied Y interval, never the cursor."""
    low, high = bounds
    height = high.z-low.z
    epsilon = max(height*1e-6, 1e-8)
    origin = Vector((x, low.y-epsilon*4, z))
    direction = Vector((0,1,0))
    hits = []
    for _ in range(128):
        hit, _, _, _ = tree.ray_cast(origin, direction, high.y-origin.y+epsilon*8)
        if hit is None:
            break
        hits.append(hit.y)
        origin = hit+direction*epsilon*4
        if origin.y > high.y+epsilon:
            break
    if len(hits) < 2 or len(hits) % 2:
        raise ValueError('Haz clic dentro de la silueta; no se encontró un espesor cerrado')
    expected = references['pelvis'].y if 'pelvis' in references else (low.y+high.y)*.5
    intervals = [(hits[i], hits[i+1]) for i in range(0,len(hits),2)]
    intervals = [(a,b) for a,b in intervals if epsilon < b-a < height*.35
                 and abs((a+b)*.5-expected) < height*.22]
    if not intervals:
        raise ValueError('La profundidad no encaja con la pelvis; revisa el frente local o recoloca el punto')
    a, b = min(intervals, key=lambda ab: abs((ab[0]+ab[1])*.5-expected))
    point = Vector((x,(a+b)*.5,z))
    validate_landmark(key, point, bounds, references)
    return point


def plane_click(origin, direction, matrix, depth):
    """Project a viewport ray onto the character's local frontal plane."""
    inv = matrix.inverted()
    start = inv @ origin
    ray = inv.to_3x3() @ direction
    if abs(ray.y) < 1e-7:
        raise ValueError('Usa la vista frontal para colocar las referencias')
    return start+ray*((depth-start.y)/ray.y)
