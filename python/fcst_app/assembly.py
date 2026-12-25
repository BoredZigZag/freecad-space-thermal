# SPDX-License-Identifier: MIT OR Apache-2.0
"""Revision-bound manual regions and network to FEM interfaces (SI)."""
from hashlib import sha256
import math
import uuid

from fcst_contracts import loads, read
from . import subdivision as fd
from .discretization import decode_assignment, read_input
from .persistence import encode, reject, semantic_hash

PREFIX = 'assemblies/'
CAPTURES = 'region-captures/'


def digest(value):
    return sha256(encode(value)).hexdigest()


def fields(value, keys):
    if not isinstance(value,dict) or set(value)!=set(keys.split()):
        reject('assembly_fields')


def marker(e):
    return e['kind']=='geometry' and e['artifact']['path'].startswith(PREFIX)


def mesh_ref(model):
    meshes=[e['artifact'] for e in model['entities'] if e['kind']=='mesh']
    if len(meshes)>1 or any(e['kind']=='radiation' or e['kind']=='mesh' and e['role']!='conduction'
                            for e in model['entities']):
        reject('assembly_profile')
    return meshes[0] if meshes else None


def thermal_input(model, read_file):
    """Resolve the immutable v3 assignment against the current network revision."""
    ref=mesh_ref(model)
    if not ref:
        return dict(contract_version='1.0.0',model=model,material_laws=[],node_storage=[])
    raw=read_file(ref['path'])
    if sha256(raw).hexdigest()!=ref['sha256']:
        reject('assembly_mesh')
    return read_input(dict(contract_version='2.0.0',model=model,**decode_assignment(raw)))


def current(model, files):
    markers=[e for e in model['entities'] if marker(e)]
    if len(markers)>1:
        reject('assembly_identity')
    if markers:
        return loads(files[markers[0]['artifact']['path']])
    grids=[loads(files[e['artifact']['path']]) for e in model['entities'] if fd.is_grid(e)]
    return dict(version=1,mesh_sha256=(mesh_ref(model) or {}).get('sha256'),
                grids=grids,partitions=[],links=[])


def validate(doc):
    fields(doc,'version mesh_sha256 grids partitions links')
    if (not fd.number(doc['version']) or doc['version']!=1
            or any(not isinstance(doc[k],list) or len(doc[k])>limit
                   for k,limit in [('grids',64),('partitions',16),('links',256)])
            or not doc['grids'] or len(encode(doc))>131072):
        reject('assembly_budget')
    for r in doc['grids']:
        fd.validate(r)
    if len({r['object_id'] for r in doc['grids']})!=len(doc['grids']):
        reject('assembly_identity')
    if sum(math.prod(r['counts']) for r in doc['grids'])>1024:
        reject('assembly_budget')


def capture_data(key, files):
    if not isinstance(key,str) or len(key)!=64 or set(key)-set('0123456789abcdef'):
        reject('region_capture')
    raw=files.get(CAPTURES+key+'.json')
    if not raw or sha256(raw).hexdigest()!=key:
        reject('region_capture')
    data=loads(raw)
    fields(data,'kind source_hash total parts')
    parts=data['parts']
    if (data['kind'] not in ('body','shell') or not isinstance(parts,list) or not 1<=len(parts)<=64
            or not fd.number(data['total']) or data['total']<=0):
        reject('region_capture')
    for p in parts:
        fields(p,'signature measure center_m brep primitive')
        if (not isinstance(p['signature'],str) or not fd.number(p['measure']) or p['measure']<=0
                or not isinstance(p['center_m'],list) or len(p['center_m'])!=3
                or not all(fd.number(x) for x in p['center_m']) or not isinstance(p['brep'],str)):
            reject('region_measure')
    if (len(set(p['signature'] for p in parts))!=len(parts)
            or not math.isclose(math.fsum(p['measure'] for p in parts),data['total'],rel_tol=1e-8)):
        reject('region_coverage')
    return data


def region_geometry(key, data, members, manual=False):
    if not isinstance(members,list) or not members or not all(isinstance(s,str) for s in members):
        reject('region_members')
    parts={p['signature']:p for p in data['parts']}
    if len(set(members))!=len(members) or not set(members)<=parts.keys():
        reject('region_reassignment_required')
    rows=[parts[s] for s in sorted(members)]
    source=digest([key,sorted(members)])
    if manual:
        if len(rows)!=1 or not rows[0]['primitive']:
            reject('region_primitive')
        return dict(rows[0]['primitive'],source_hash=source)
    measure=math.fsum(p['measure'] for p in rows)
    center=[math.fsum(p['measure']*p['center_m'][i] for p in rows)/measure for i in range(3)]
    return dict(kind=data['kind'],origin_m=center,rotation=fd.IDENTITY,
                lengths_m=[measure],source_hash=source)


def check_partitions(doc, files, recipes):
    assigned=set()
    sources=set()
    for partition in doc['partitions']:
        fields(partition,'capture groups')
        key=partition['capture']
        data=capture_data(key,files)
        if not isinstance(partition['groups'],list) or data['source_hash'] in sources:
            reject('region_overlap')
        sources.add(data['source_hash'])
        used=set()
        for group in partition['groups']:
            fields(group,'object_id members')
            oid=group['object_id']
            if not isinstance(oid,str) or oid not in recipes or oid in assigned:
                reject('region_assignment')
            assigned.add(oid)
            r=recipes[oid]
            geometry=region_geometry(key,data,group['members'],r['mode']=='manual')
            if (any(r[k]!=v for k,v in geometry.items() if k!='lengths_m')
                    or r['lengths_m'][:len(geometry['lengths_m'])]!=geometry['lengths_m']):
                reject('region_reassignment_required')
            if used.intersection(group['members']):
                reject('region_overlap')
            used.update(group['members'])
        if used!={p['signature'] for p in data['parts']}:
            reject('region_gap')
    return assigned


def port(spec, objects, points):
    """Return node, fraction and series resistance of the entire selected end."""
    if isinstance(spec,dict) and 'points' in spec:
        fields(spec,'points')
        entries=spec['points']
        if not isinstance(entries,list) or not 1<=len(entries)<=256:
            reject('assembly_weights')
        result=[]
        for e in entries:
            fields(e,'point_id weight')
            if (not isinstance(e['point_id'],str) or e['point_id'] not in points
                    or not fd.number(e['weight']) or e['weight']<=0):
                reject('assembly_point')
            result.append((points[e['point_id']],e['weight']))
        if (len(set(n for n,_ in result))!=len(result)
                or not math.isclose(math.fsum(w for _,w in result),1,rel_tol=1e-12)):
            reject('assembly_weights')
        return result,0
    fields(spec,'object_id port')
    oid=spec['object_id']
    if not isinstance(oid,str) or oid not in objects:
        reject('assembly_object')
    r,view=objects[oid]
    if spec['port']=='lump' and view['physical_nodes']==1:
        return [(view['points'][0]['id'],1)],0
    if (spec['port'] not in ('min','max') or r['kind'] not in ('rod','plate','brick')
            or r['ends_K'] is not None):
        reject('assembly_port')
    side=int(spec['port']=='max')
    x=side*r['lengths_m'][0]
    area=math.prod(r['lengths_m'][1:])
    scale=math.prod(r['lengths_m'][len(r['counts']):])
    result=[]
    for p in view['points']:
        if p['bounds_m'][0][side]==x:
            distance=abs(x-p['local_m'][0])
            result.append((p['id'],scale*math.prod(b-a for a,b in p['bounds_m'][1:])/area))
    if not result or not math.isclose(math.fsum(w for _,w in result),1,rel_tol=1e-12):
        reject('assembly_port')
    return result,distance/(r['conductivity']*area)


def build(model, files, doc):
    validate(doc)
    ref=mesh_ref(model)
    if doc['mesh_sha256']!=(ref or {}).get('sha256'):
        reject('assembly_stale_mesh')
    spatial=thermal_input(model,files.__getitem__).get('spatial',{})
    points={p['id']:p['node_id'] for p in spatial.get('points',[])}
    recipes={r['object_id']:r for r in doc['grids']}
    assigned=check_partitions(doc,files,recipes)
    entities,objects=fd.assemble(recipes)
    if set(points.values()) & entities.keys():
        reject('assembly_storage_overlap')
    namespace=uuid.UUID(model['project_id'])
    def uid(name):
        return str(uuid.uuid5(namespace,'assembly/'+name))
    def insert(e):
        if e['id'] in entities:
            reject('assembly_identity')
        entities[e['id']]=e
    raw=encode(doc)
    key=digest(doc)
    path=PREFIX+key+'.json'
    insert(dict(kind='frame',id=uid('frame'),origin=[dict(value=0,unit='m')]*3,rotation=fd.IDENTITY))
    insert(dict(kind='geometry',id=uid('root'),label='Thermal assembly',frame_id=uid('frame'),revision=1,
                artifact=dict(path=path,sha256=key,byte_length=len(raw))))
    artifacts={path:raw}
    for r,view in objects.values():
        artifacts[fd.PREFIX+view['sha256']+'.json']=encode(r)
    pairs=set()
    for link in doc['links']:
        fields(link,'a b conductance_W_K')
        g=link['conductance_W_K']
        if not fd.number(g) or g<=0:
            reject('assembly_conductance')
        left,ra=port(link['a'],objects,points)
        right,rb=port(link['b'],objects,points)
        if len(pairs)+len(left)*len(right)>2048:
            reject('assembly_link_budget')
        for a,wa in left:
            for b,wb in right:
                pair=tuple(sorted((a,b)))
                if pair in pairs or a==b:
                    reject('assembly_duplicate_link')
                pairs.add(pair)
                insert(dict(kind='conductor',id=uid('/'.join(pair)),from_node_id=a,to_node_id=b,
                            conductance=dict(value=wa*wb/(ra+1/g+rb),unit='W/K')))
    # Each authored region must be connected to the assembly by an explicit
    # thermal path. Never infer conductances from CAD proximity.
    adjacency={}
    for e in entities.values():
        if e['kind']=='conductor':
            a,b=e['from_node_id'],e['to_node_id']
            adjacency.setdefault(a,set()).add(b)
            adjacency.setdefault(b,set()).add(a)
    nodes={e['id'] for e in entities.values() if e['kind']=='node'}
    pending=list(points.values()) or [min(nodes)]
    visited=set()
    while pending:
        n=pending.pop()
        if n not in visited:
            visited.add(n)
            pending.extend(adjacency.get(n,()))
    if not nodes<=visited:
        reject('assembly_conductance_required')
    fem_nodes=set(points.values())
    capacity=math.fsum(e['capacity']['value'] for e in model['entities'] if e['id'] in fem_nodes)
    view=dict(sha256=key,physical_nodes=sum(e['kind']=='node' for e in entities.values())
              -sum(v['reservoirs'] for _,v in objects.values()),fem_nodes=len(points),regions=len(assigned),
              interface_links=len(pairs),capacity_J_K=capacity+math.fsum(e['capacity']['value'] for e in entities.values()
              if e['kind']=='node'),power_W=math.fsum(e['power']['value'] for e in entities.values() if e['kind']=='load'))
    return entities,artifacts,view


def verify(model, files):
    if not any(map(marker,model['entities'])):
        return
    expected,_,_=build(model,files,current(model,files))
    actual={e['id']:e for e in model['entities']}
    if (any(actual.get(k)!=v for k,v in expected.items())
            or any(fd.is_grid(e) and e['id'] not in expected for e in actual.values())):
        reject('assembly_assignment')


def prepare(model, files, doc):
    before={e['id']:e for e in model['entities']}
    if any(map(marker,before.values())):
        old=build(model,files,current(model,files))[0]
    else:
        old=fd.owned(before,files)[0]
    generated,artifacts,view=build(model,files,doc)
    if (generated.keys()-old.keys()) & before.keys():
        reject('assembly_identity')
    removed=old.keys()-generated.keys()
    from .store import references
    if any(references(e) & removed for k,e in before.items() if k not in old):
        reject('assembly_reassignment_required')
    after=dict(model,entities=[e for k,e in before.items() if k not in old]+list(generated.values()))
    read('model',after)
    changes=dict(upsert=list(generated.values()),delete=sorted(removed))
    return changes,artifacts,view


def preview(store, doc, revision, captures=None):
    with store.transaction():
        state=store.state()
        model=state['model']
        store._revision(state,model['project_id'],revision)
        files={a[2]:a[3] for a in store._artifacts()}
        return prepare(model,files | (captures or {}),doc)[2]


def apply(store, doc, revision, key, *, actor='local-workbench', captures=None):
    return store.apply(actor,{'assembly.apply'},store.snapshot()['project_id'],revision,key,doc,
                       operation='assembly.apply',captures=captures)


def replay(package, spec, directory, worker, *, previous=None, transient=None):
    """Run a pinned campaign on a verified portable assembly, offline."""
    from pathlib import Path
    from .campaign import run_campaign, schedule, build_request, case_power
    worker=Path(worker)
    value=thermal_input(package.model,package.files.__getitem__)
    if not any(map(marker,package.model['entities'])):
        reject('assembly_missing')
    if previous is not None and (previous['project_id']!=package.model['project_id']
            or previous['revision']!=package.model['revision']
            or previous['source_model_hash']!=semantic_hash(package.model)
            or previous['worker_sha256']!=sha256(worker.read_bytes()).hexdigest()
            or previous['specification']!=spec):
        reject('assembly_stale_campaign')
    if previous is not None:
        jobs,_=schedule(value,spec)
        if (previous.get('version')!=2 or previous.get('mode')!=('transient' if transient else 'steady')
                or len(previous.get('runs',[]))!=len(jobs)):
            reject('assembly_stale_campaign')
        for (name,values,case),run in zip(jobs,previous['runs']):
            _,request=build_request(value,spec['parameters'],values,case,transient,case_power(value,case,transient))
            if run.get('name')!=name or run.get('request_sha256')!=digest(request):
                reject('assembly_stale_campaign')
    return run_campaign(value,spec,directory,worker,transient=transient)
