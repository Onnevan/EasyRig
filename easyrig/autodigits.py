"""Conservative separation of five distal surface branches using geodesic distance."""
import heapq
import math
from mathutils import Vector


def regularize_hand(chains, wrist, height):
    """Use the palm plane for ordering only; retain each branch's 3D curvature."""
    names = ('index','middle','ring','pinky')
    center = sum((chains[name][-1] for name in names),Vector())/4
    along = (center-wrist).normalized()
    across = chains['index'][-1]-chains['pinky'][-1]
    across = (across-along*across.dot(along)).normalized()
    if across.length < .5:
        raise ValueError('No se puede estimar el plano de la palma; revisa la separación de dedos')
    ordered = sorted((chains[name] for name in names),key=lambda chain:(chain[-1]-wrist).dot(across),reverse=True)
    lanes = [(chain[-1]-wrist).dot(across) for chain in ordered]
    if any(a-b < height*.003 for a,b in zip(lanes,lanes[1:])):
        raise ValueError('Dedos superpuestos en el plano de la palma; revisa la pose de la mano')
    result = {}
    for index,(name,chain,lane) in enumerate(zip(names,ordered,lanes)):
        if sum((b-a).length for a,b in zip(chain,chain[1:])) < height*.015:
            raise ValueError('Longitud de dedo incoherente con la palma')
        # Bound only sideways drift into a neighbouring finger's corridor.
        # Longitudinal distance and palm-normal depth stay exactly as detected.
        upper = (lanes[index-1]+lane)*.5-height*.001 if index else math.inf
        lower = (lanes[index+1]+lane)*.5+height*.001 if index<3 else -math.inf
        points = []
        for raw in chain:
            u = (raw-wrist).dot(across)
            corrected = max(lower,min(upper,u))
            points.append(raw+across*(corrected-u))
        result[name] = points
    thumb = []
    for raw in chains['thumb']:
        delta = raw-wrist
        u = max(delta.dot(across),lanes[0]+height*.007)
        thumb.append(raw+across*(u-delta.dot(across)))
    result['thumb'] = thumb
    return result


def detect_digits(vertices, edges, wrist, elbow, height, diagnostics=None):
    axis = wrist-elbow
    if axis.length < height*.02:
        raise ValueError('Codo y muñeca demasiado próximos')
    axis.normalize()
    ids = set()
    for i, p in enumerate(vertices):
        delta = p-wrist
        t = delta.dot(axis)
        if -height*.012 < t < height*.17 and (delta-axis*t).length < height*.075:
            ids.add(i)
    graph = {i: [] for i in ids}
    for a,b in edges:
        if a in ids and b in ids:
            length = (vertices[a]-vertices[b]).length
            graph[a].append((b,length))
            graph[b].append((a,length))
    seeds = [i for i in ids if abs((vertices[i]-wrist).dot(axis)) < height*.008]
    if len(seeds) < 3:
        raise ValueError('No se encuentra una sección conectada en la muñeca')
    distances = {i:0. for i in seeds}
    queue = [(0.,i) for i in seeds]
    heapq.heapify(queue)
    while queue:
        d,i = heapq.heappop(queue)
        if d != distances[i]:
            continue
        for j,length in graph[i]:
            new = d+length
            if new < distances.get(j,math.inf):
                distances[j] = new
                heapq.heappush(queue,(new,j))
    if not distances or max(distances.values()) < height*.05:
        raise ValueError('La mano no tiene suficiente extensión conectada a la muñeca')
    maximum = max(distances.values())
    records = []
    for step in range(28):
        level = maximum*(.22+step*.02)
        remaining = {i for i,d in distances.items() if d >= level}
        branches = []
        while remaining:
            start = min(remaining)
            remaining.remove(start)
            component, todo = [start],[start]
            while todo:
                i = todo.pop()
                for j,_ in graph[i]:
                    if j in remaining:
                        remaining.remove(j)
                        component.append(j)
                        todo.append(j)
            extent = max(distances[i] for i in component)-level
            if len(component) >= 8 and extent > height*.009:
                branches.append(component)
        if diagnostics is not None:
            diagnostics.append((round(level,4),len(branches),[round(max(distances[i] for i in c)-level,4) for c in branches]))
        for component in branches:
            peak = max(component,key=lambda i:(distances[i],-i))
            records.append((peak,level,component))
    # Thumb branches earlier than the other four: retain persistent leaves across
    # thresholds rather than requiring all five to appear in the same cut.
    counts = {}
    for peak,_,_ in records:
        counts[peak] = counts.get(peak,0)+1
    peaks = {peak for peak,count in counts.items() if count >= 3}
    leaves = []
    for peak in sorted(peaks):
        eligible = [(level,c) for p,level,c in records if p==peak and len(set(c)&peaks)==1]
        if eligible:
            level,component = min(eligible,key=lambda item:item[0])
            if distances[peak]-level > height*.012:
                leaves.append((level,component))
    if len(leaves) != 5:
        raise ValueError('No se distinguen cinco dedos separados. Abre la mano o revisa los puntos manualmente')
    chains = []
    for level,component in leaves:
        top = max(distances[i] for i in component)
        def at(fraction):
            goal = level+(top-level)*fraction
            ordered = sorted(component,key=lambda i:(abs(distances[i]-goal),i))
            count = min(len(ordered),max(6,len(component)//14))
            width = max(height*.002,abs(distances[ordered[count-1]]-goal))+height*1e-5
            near = [i for i in component if abs(distances[i]-goal)<=width]
            return sum((vertices[i] for i in near),Vector())/len(near)
        points = [at(f) for f in (.08,.38,.69,.97)]
        chains.append(points)
    tips = [chain[-1] for chain in chains]
    lateral = [(p-wrist)-axis*(p-wrist).dot(axis) for p in tips]
    thumb = max(range(5),key=lambda i:lateral[i].length/max((tips[i]-wrist).dot(axis),height*.015))
    thumb_axis = lateral[thumb].normalized()
    others = sorted((i for i in range(5) if i!=thumb),key=lambda i:tips[i].dot(thumb_axis),reverse=True)
    ordered = [thumb]+others
    result = {}
    for name,i in zip(('thumb','index','middle','ring','pinky'),ordered):
        chain = chains[i]
        length = sum((b-a).length for a,b in zip(chain,chain[1:]))
        direction = (chain[1]-chain[0]).normalized()
        extension = min(length*.6,(chain[0]-wrist).length*.4)
        base = chain[0]-direction*extension
        path = [base]+chain
        lengths = [(b-a).length for a,b in zip(path,path[1:])]
        total = sum(lengths)
        def along(fraction):
            remaining = total*fraction
            for a,b,d in zip(path,path[1:],lengths):
                if remaining <= d:
                    return a.lerp(b,remaining/max(d,1e-8))
                remaining -= d
            return path[-1].copy()
        chain = [along(f) for f in ((0,.55,1) if name=='thumb' else (0,.46,.76,1))]
        if any((b-a).length < height*.002 for a,b in zip(chain,chain[1:])):
            raise ValueError('Una cadena detectada es demasiado corta; revisa la separación de los dedos')
        result[name] = chain
    return regularize_hand(result,wrist,height)
