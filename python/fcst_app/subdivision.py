# SPDX-License-Identifier: MIT OR Apache-2.0
"""Versioned finite-difference objects. Local lengths and physical properties are SI."""
from hashlib import sha256
from itertools import product
import math
import uuid

from fcst_contracts import loads, read
from .persistence import encode, reject

from .subdivision_grid import AZIMUTH, OPTIONS, cells, domain, local_point, number, ratio, validate_options, volume
from .subdivision_maps import interfaces as resolve_interfaces, map_incident

PREFIX = 'subdivisions/'
RANK = {'rod': 1, 'plate': 2, 'brick': 3, 'body': 0, 'shell': 0, **{k: 3 if k == 'cylinder' else 2 for k in AZIMUTH}}
IDENTITY = [[1,0,0], [0,1,0], [0,0,1]]
MAX_NODES = 256


def recipe(kind, lengths_m, counts, *, object_id=None, mode='manual', placement='centered',
           density=2700, specific_heat=900, conductivity=200, temperature_K=300,
           power_W=0, ends_K=None, origin_m=None, rotation=None, source_hash='',
           spacing=None, sweep_deg=360, numbering=None, incident=None, interfaces=None):
    """Rod lengths include section area (m²). Plate lengths include thickness.
    A CAD lump uses [volume] for a body or [area, thickness] for a shell.
    """
    r = dict(version=1, object_id=object_id or str(uuid.uuid4()), kind=kind,
                mode=mode, placement=placement, counts=list(counts), lengths_m=list(lengths_m),
                density=density, specific_heat=specific_heat, conductivity=conductivity,
                temperature_K=temperature_K, power_W=power_W, ends_K=ends_K,
                origin_m=[0,0,0] if origin_m is None else origin_m,
                rotation=[row[:] for row in IDENTITY] if rotation is None else rotation, source_hash=source_hash)

    if kind in AZIMUTH or sweep_deg != 360 or any(x is not None for x in (spacing,numbering,incident,interfaces)):
        r.update(version=2, spacing=[None]*len(r['counts']) if spacing is None else spacing,
                 sweep_deg=sweep_deg, numbering=numbering, incident=[] if incident is None else incident,
                 interfaces=[] if interfaces is None else interfaces)
    return r


def cartesian_cells(coordinates, widths, scale):
    """Yield x-fastest cells and positive-axis neighbors once, including A/d."""
    sizes = tuple(map(len, coordinates))
    strides = [math.prod(sizes[:axis]) for axis in range(len(sizes))]
    for index, reverse in enumerate(product(*(range(n) for n in reversed(sizes)))):
        ijk = reverse[::-1]
        local = [w[i] for w,i in zip(widths, ijk)]
        neighbors = []
        for axis, i in enumerate(ijk):
            if i + 1 < sizes[axis]:
                x = coordinates[axis]
                area = scale * math.prod(local[:axis] + local[axis+1:])
                neighbors.append((index + strides[axis], axis, area / (x[i+1] - x[i])))
        yield index, ijk, local, math.prod(local) * scale, neighbors


def validate(r):
    base = set(recipe('rod', [], [], object_id='-'))
    if not isinstance(r, dict) or set(r) != (base | OPTIONS if r.get('version') == 2 else base):
        reject('subdivision_recipe')
    kind, mode, placement = r['kind'], r['mode'], r['placement']
    if (not number(r['version']) or r['version'] not in (1,2) or not isinstance(kind, str)
            or kind not in RANK or mode not in ('manual','lumped') or placement not in ('centered','edge')):
        reject('subdivision_recipe')
    try:
        value = uuid.UUID(r['object_id'])
        if str(value) != r['object_id'] or value.version not in range(1,6):
            reject('subdivision_identity')
    except (ValueError, TypeError, AttributeError):
        reject('subdivision_identity')
    source = r['source_hash']
    if not isinstance(source,str) or source and (len(source)!=64 or set(source)-set('0123456789abcdef')):
        reject('subdivision_source')
    rank = RANK[kind]
    lengths, counts = r['lengths_m'], r['counts']
    if (kind in AZIMUTH and r['version'] == 1) or (not rank and r['version'] == 2):
        reject('subdivision_recipe')
    if (not isinstance(lengths,list) or len(lengths) != {'rod':2,'body':1,'shell':2,'sphere':2}.get(kind,3)
            or not all(number(x) and (x >= 1e-12 or i == 0 and kind in ('cylinder','disk') and x == 0)
                       for i,x in enumerate(lengths))
            or not all(number(r[k]) and r[k]>0 for k in ('density','specific_heat','conductivity','temperature_K'))
            or not number(r['power_W'])):
        reject('subdivision_property')
    if (not isinstance(counts,list) or len(counts)!=rank
            or any(not number(n) or int(n)!=n or n < (2 if placement=='edge' else 1) for n in counts)
            or math.prod(counts)>MAX_NODES):
        reject('subdivision_counts')
    if r['version']==2:
        validate_options(r)
    if len(encode(r)) > (16384 if r['version']==2 else 4096):
        reject('subdivision_recipe')
    if (mode=='lumped' and (math.prod(counts)!=1 or placement!='centered')
            or not rank and mode!='lumped'):
        reject('subdivision_mode')
    ends = r['ends_K']
    if ends is not None and (kind in ('cone','sphere','cylinder_shell')
            or kind in ('disk','cylinder') and lengths[0]==0 or mode!='manual' or not isinstance(ends,list) or len(ends)!=2
            or not all(number(t) and t>0 for t in ends)
            or placement=='edge' and (counts[0]<3 or r['power_W'])):
        reject('subdivision_boundary')
    rot = r['rotation']
    if (not isinstance(rot,list) or len(rot)!=3 or any(not isinstance(row,list) or len(row)!=3
            or not all(number(x) for x in row) for row in [r['origin_m'], *rot])):
        reject('subdivision_frame')
    # Right-handed orthonormal basis. No implicit scale or reflection.
    for i,row in enumerate(rot):
        if abs(math.hypot(*row)-1)>1e-9:
            reject('subdivision_frame')
        a,b=rot[(i+1)%3],rot[(i+2)%3]
        if any(abs(row[j]-(a[j-2]*b[j-1]-a[j-1]*b[j-2]))>1e-9 for j in range(3)):
            reject('subdivision_frame')


def world(r, local):
    return [a+sum(c*x for c,x in zip(row,local)) for a,row in zip(r['origin_m'],r['rotation'])]


def uniform_cells(lengths, counts, edge, scale):
    # Keep v1 floating-point operations for saved networks.
    coordinates, widths, cuts = [], [], []
    for length,n in zip(lengths,counts):
        step = length/(n-1 if edge else n)
        x = [(i if edge else i+.5)*step for i in range(n)]
        boundaries = [0]+[(a+b)/2 for a,b in zip(x,x[1:])]+[length]
        coordinates.append(x)
        widths.append([b-a for a,b in zip(boundaries,boundaries[1:])])
        cuts.append(boundaries)
    for _,ijk,_,_,neighbors in cartesian_cells(coordinates,widths,scale):
        yield (ijk, [x[j] for x,j in zip(coordinates,ijk)],
               [axis[j:j+2] for axis,j in zip(cuts,ijk)], [(j,g) for j,_,g in neighbors])


def generate(r):
    """Deterministic topology and preview. Auxiliary reservoirs never enter counts."""
    validate(r)
    kind, oid = r['kind'], r['object_id']
    raw = encode(r)
    digest = sha256(raw).hexdigest()
    path = PREFIX + digest + '.json'
    lengths = r['lengths_m']
    counts = list(map(int,r['counts']))
    rank = len(counts)
    edge = r['placement']=='edge'
    # Changing a grid must not silently retarget an externally assigned node.
    identity = [kind,counts,edge,lengths,r['source_hash']]
    if kind in AZIMUTH or any(r.get('spacing', [])):
        identity.extend([r['spacing'], r['sweep_deg']])
    grid = sha256(encode(identity)).hexdigest()
    def uid(name):
        return str(uuid.uuid5(uuid.UUID(oid), name))
    def q(value,unit):
        return dict(value=value,unit=unit)
    group,frame = uid('submodel'),uid('frame')
    numbering = r.get('numbering')
    if numbering:
        group = str(uuid.uuid5(uuid.NAMESPACE_URL, 'fcst:submodel/'+numbering['submodel'].casefold()))
    entities = [
        dict(kind='frame',id=frame,origin=[q(x,'m') for x in r['origin_m']],rotation=r['rotation']),
        dict(kind='geometry',id=oid,frame_id=frame,label=kind.title()+' subdivision',revision=1,
             artifact=dict(path=path,sha256=digest,byte_length=len(raw))),
        dict(kind='submodel',id=group,label=kind.title()+' '+oid[-6:])]
    if numbering:
        entities[-1]['label'] = numbering['submodel']
    points, links = [], []
    modern = r['version']==2
    total = volume(r,domain(r)) if modern else math.prod(lengths)
    scale = math.prod(lengths[rank:])
    ends = r['ends_K']
    def node(key, position, bounds, capacity, fixed=None):
        nid = uid(grid+'/'+key)
        points.append(dict(id=nid,position_m=world(r,position),bounds_m=bounds,local_m=position))
        entities.append(dict(id=nid,kind='node',submodel_id=group,label=kind.title()+' '+oid[-6:]+' · '+key,
            classification='prescribed' if fixed is not None else 'capacitive',
            temperature=q(fixed if fixed is not None else r['temperature_K'],'K'),
            capacity=q(capacity if fixed is None else 0,'J/K')))
    def link(i,j,ratio):
        links.append([i,j])
        entities.append(dict(kind='conductor',id=uid(grid+f'/link/{i}/{j}'),
            from_node_id=uid(grid+'/'+str(i+1)),to_node_id=uid(grid+'/'+str(j+1)),
            conductance=q(r['conductivity']*ratio,'W/K')))
    size = math.prod(counts)
    grid_cells = cells(r) if modern else uniform_cells(lengths,counts,edge,scale)
    for i,(ijk,x,bounds,neighbors) in enumerate(grid_cells):
        pos = local_point(r,x)
        local = [b-a for a,b in bounds]
        v = volume(r,bounds) if modern else math.prod(local)*scale
        fixed = None
        if ends and edge and ijk[0] in (0,counts[0]-1):
            fixed = ends[int(ijk[0]!=0)]
        node(str(i+1),pos,bounds,r['density']*r['specific_heat']*v,fixed)
        if numbering:
            display, stride = int(numbering['start']), 1
            for axis in map(int,numbering['order']):
                display += stride*ijk[axis]
                stride *= counts[axis]
            entities[-1]['label'] = f"{numbering['submodel']}.{display}"
            points[i]['number'] = display
        if r['power_W']:
            entities.append(dict(id=uid(grid+f'/power/{i}'),kind='load',node_id=points[i]['id'],
                                 power=q(r['power_W']*(v/total),'W')))
        for j,g in neighbors:
            link(i,j,g)
        if ends and not edge:
            for side in (0,1):
                if ijk[0]==side*(counts[0]-1):
                    g = (ratio(r,bounds,x,0,bounds[0][side]) if modern
                         else scale*math.prod(local[1:])/(local[0]/2))
                    link(i,size+side,g)
    if ends and not edge:
        for side in (0,1):
            pos = [domain(r)[0][side]]+[(a+b)/2 for a,b in domain(r)[1:]]
            node(str(size+side+1),local_point(r,pos),[],0,ends[side])
            entities[-1]['label'] = 'X minimum reservoir' if side==0 else 'X maximum reservoir'
            if kind in AZIMUTH:
                entities[-1]['label'] = ('Inner' if not side else 'Outer')+' reservoir'
    preview=dict(object_id=oid,sha256=digest,physical_nodes=size,reservoirs=len(points)-size,
                 volume_m3=total,capacity_J_K=math.fsum(e['capacity']['value'] for e in entities if e['kind']=='node'),
                 power_W=r['power_W'],points=points,links=links)
    if modern:
        map_incident(r,preview,entities,uid)
    return entities,preview


def is_grid(e):
    return e.get('kind')=='geometry' and str((e.get('artifact') or {}).get('path','')).startswith(PREFIX)


def assemble(recipes):
    entities, objects, labels = {}, {}, set()
    for oid,r in recipes.items():
        generated,view = generate(r)
        if oid != view['object_id']:
            reject('subdivision_identity')
        objects[oid] = r,view
        for e in generated:
            if e['id'] in entities:
                if e['kind']=='submodel' and e==entities[e['id']]:
                    continue
                if e['kind']=='submodel':
                    reject('subdivision_number_collision')
                reject('subdivision_identity')
            if r.get('numbering') and e['kind']=='node' and '.' in e['label']:
                label = e['label'].casefold()
                if label in labels:
                    reject('subdivision_number_collision')
                labels.add(label)
            entities[e['id']] = e
    resolve_interfaces(objects,entities)
    return entities,objects


def owned(entities, files):
    """Rebuild all owners together, including cross-object links, on open and edit."""
    recipes = {}
    for e in entities.values():
        if is_grid(e):
            raw = files[e['artifact']['path']]
            if len(raw)>16384:
                reject('subdivision_recipe')
            recipes[e['id']] = loads(raw)
    generated,objects = assemble(recipes)
    if any(entities.get(k)!=x for k,x in generated.items()):
        reject('subdivision_assignment')
    return generated,objects


def prepare(model, files, r):
    """Recompute transfers on either owner's edit, committing only the delta."""
    validate(r)
    current = {e['id']:e for e in model['entities']}
    oid = r['object_id']
    from .assembly import marker
    if any(marker(e) or e['kind'] in ('mesh','element','radiation') for e in current.values()):
        reject('subdivision_mixed_profile')
    previous,objects = owned(current,files)
    if oid in current:
        if oid not in objects:
            reject('subdivision_identity')
        old = objects[oid][0]
        if old['source_hash'] or r['source_hash']:
            fixed = max(1,RANK[old['kind']])
            if (any(r[k]!=old[k] for k in ('source_hash','kind','rotation','origin_m'))
                    or r['lengths_m'][:fixed]!=old['lengths_m'][:fixed]):
                reject('subdivision_source')
    recipes = {k:v[0] for k,v in objects.items()}
    recipes[oid] = r
    generated,objects = assemble(recipes)
    view = objects[oid][1]
    reserved = {e['label'].casefold() for k,e in current.items() if k not in previous
                and e['kind']=='node' and e.get('label')}
    if any(e['kind']=='node' and '.' in e['label'] and e['label'].casefold() in reserved
           for e in generated.values()):
        reject('subdivision_number_collision')
    if (generated.keys()-previous.keys()) & current.keys():
        reject('subdivision_identity')
    removed = previous.keys()-generated.keys()
    from .store import references
    if any(references(e) & removed for k,e in current.items() if k not in previous):
        reject('subdivision_reassignment_required')
    changes = dict(upsert=[e for k,e in generated.items() if k==oid or previous.get(k)!=e], delete=sorted(removed))
    after = dict(model,entities=[e for k,e in current.items() if k not in previous]+list(generated.values()))
    read('model',after)
    view['project_nodes'] = sum(e['kind']=='node' for e in after['entities'])
    return changes,view


def preview(store, r, expected_revision):
    with store.transaction():
        state = store.state()
        model = state['model']
        store._revision(state,model['project_id'],expected_revision)
        files = {path:data for _,_,path,data,_ in store._artifacts()}
        return prepare(model,files,r)[1]


def apply(store, r, expected_revision, key, *, actor='local-workbench'):
    return store.apply(actor, {'subdivision.apply'}, store.snapshot()['project_id'],
                       expected_revision,key,r,operation='subdivision.apply')
