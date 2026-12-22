"""Local cross section centroids. Reject open and branching contours."""
from mathutils import Vector


def knee_pole_position(hip,knee,ankle,forward,height):
    """Keep the bend plane when useful, but always put the pole in front."""
    axis=ankle-hip
    if axis.length<1e-8:
        raise ValueError('Cadera y tobillo no pueden coincidir')
    axis.normalize()
    front=forward-axis*forward.dot(axis)
    if front.length<1e-6:
        front=forward+axis.orthogonal()*.25
    front.normalize()
    bend=knee-(hip+axis*(knee-hip).dot(axis))
    if bend.dot(front)<0:
        bend.negate()
    if bend.length<height*.005 or bend.normalized().dot(front)<.5:
        bend=front
    return knee+bend.normalized()*height*.3


def fitted_extremities(vertices, wrist, elbow, ankle, forward, height):
    """Local neighbourhood estimates for a relaxed A/T pose, not digit recognition."""
    direction = (wrist-elbow).normalized()
    cloud = []
    for vertex in vertices:
        delta = vertex-wrist
        t = delta.dot(direction)
        if height*.008 < t < height*.15 and (delta-direction*t).length < height*.055:
            cloud.append((t, vertex))
    hand = wrist+direction*height*.055
    tip = wrist+direction*height*.105
    hand_fit = False
    if len(cloud) >= 12:
        cloud.sort(key=lambda pair: pair[0])
        extent = cloud[int((len(cloud)-1)*.97)][0]
        if height*.055 < extent < height*.145:
            def sample(fraction):
                subset = sorted(cloud, key=lambda pair: abs(pair[0]-extent*fraction))[:max(5,len(cloud)//12)]
                return sum((p for _,p in subset), Vector())/len(subset)
            hand, tip = sample(.48), sample(.94)
            hand_fit = True
    # Keep the toe search on this foot, below the ankle and in front of it.
    foot_cloud = []
    for vertex in vertices:
        delta = vertex-ankle
        t = delta.dot(forward)
        if (abs(delta.x) < height*.05 and -height*.10 < delta.z < -height*.015
                and height*.015 < t < height*.18):
            foot_cloud.append((t,vertex))
    ball = ankle+forward*height*.075-Vector((0,0,height*.04))
    toe = ankle+forward*height*.12-Vector((0,0,height*.04))
    foot_fit = False
    if len(foot_cloud) >= 12:
        foot_cloud.sort(key=lambda pair: pair[0])
        extent = foot_cloud[int((len(foot_cloud)-1)*.97)][0]
        if extent > height*.045:
            def foot_sample(fraction):
                subset = sorted(foot_cloud,key=lambda pair:abs(pair[0]-extent*fraction))[:max(5,len(foot_cloud)//10)]
                return sum((p for _,p in subset),Vector())/len(subset)
            ball, toe = foot_sample(.65), foot_sample(.95)
            foot_fit = True
    return hand, tip, ball, toe, hand_fit, foot_fit


def section_center(vertices, faces, point, axis):
    if axis.length < 1e-8:
        return None
    normal = axis.normalized()
    u = normal.orthogonal().normalized()
    v = normal.cross(u).normalized()
    scale = max((x-point).length for x in vertices) if vertices else 1
    eps = max(scale * 1e-6, 1e-9)
    nodes, links, lookup = [], {}, {}

    def node(p):
        key = tuple(round(c / eps) for c in p)
        if key not in lookup:
            lookup[key] = len(nodes)
            nodes.append(p)
        return lookup[key]

    for face in faces:
        hits = []
        for i, index in enumerate(face):
            a, b = vertices[index], vertices[face[(i+1) % len(face)]]
            da, db = (a-point).dot(normal), (b-point).dot(normal)
            if abs(da) < eps:
                hits.append(a)
            if da * db < 0:
                hits.append(a.lerp(b, da/(da-db)))
        ids = list(dict.fromkeys(node(h) for h in hits))
        if len(ids) == 2:
            a, b = ids
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)
    candidates, visited = [], set()
    for start in links:
        if start in visited:
            continue
        component, todo = set(), [start]
        while todo:
            i = todo.pop()
            if i in component:
                continue
            component.add(i)
            todo.extend(links[i]-component)
        visited |= component
        if len(component) < 3 or any(len(links[i]) != 2 for i in component):
            continue
        order, prev, cur = [], None, start
        while cur not in order:
            order.append(cur)
            nxt = next(i for i in links[cur] if i != prev)
            prev, cur = cur, nxt
        coords = [((nodes[i]-point).dot(u), (nodes[i]-point).dot(v)) for i in order]
        area = cx = cy = 0.
        for i, (x, y) in enumerate(coords):
            xx, yy = coords[(i+1) % len(coords)]
            cross = x*yy-xx*y
            area += cross
            cx += (x+xx)*cross
            cy += (y+yy)*cross
        if abs(area) < eps*eps:
            continue
        center = point + u*(cx/(3*area)) + v*(cy/(3*area))
        # Choose the nearest contour, avoiding a neighbouring limb when possible.
        candidates.append(((center-point).length_squared, center))
    return min(candidates, key=lambda pair: pair[0])[1] if candidates else None
