# SPDX-License-Identifier: MIT OR Apache-2.0
"""Conservative surface transfers and explicit subdivision ownership."""
import math
import uuid

from .persistence import reject
from .subdivision_grid import domain, number, surface_area


def overlap(left, right):
    return [(max(a,c),min(b,d)) for (a,b),(c,d) in zip(left,right)]


def surface(r, view, face):
    """Return face domain, area integral and owning control regions."""
    k = r['kind']
    limits = domain(r)
    points = view['points'][:view['physical_nodes']]
    if face == 'surface' and len(limits) == 2:
        return limits, lambda b: surface_area(r,b), [(p,p['bounds_m']) for p in points]
    if k not in ('brick','cylinder') or face not in ('top','bottom','outer','inner'):
        reject('subdivision_face')
    radial = face in ('outer','inner')
    if radial and k != 'cylinder':
        reject('subdivision_face')
    index = 0 if radial else 2
    side = int(face in ('top','outer'))
    edge = limits[index][side]
    if radial and not edge:
        reject('subdivision_face')
    def area(b):
        return edge*math.prod(y-x for x,y in b) if radial else surface_area(r,b)
    def strip(b):
        return b[:index]+b[index+1:]
    return strip(limits), area, [(p,strip(p['bounds_m'])) for p in points if p['bounds_m'][index][side] == edge]


def map_incident(r, view, entities, uid):
    """Split independent incident patches, never duplicate total power across cells."""
    mapped = view['incident_map'] = []
    fixed = {e['id'] for e in entities if e.get('classification') == 'prescribed'}
    for index, patch in enumerate(r['incident']):
        quantity = 'power_W' if 'power_W' in patch else 'flux_W_m2'
        if (set(patch) != {'source','face','bounds',quantity}
                or patch['source'] not in ('surface','radiation','environment')
                or not number(patch[quantity]) or not isinstance(patch['bounds'],list)
                or len(patch['bounds']) != 2):
            reject('subdivision_incident')
        limits, area, regions = surface(r,view,patch['face'])
        target = []
        for pair,(a,b) in zip(patch['bounds'],limits):
            if (not isinstance(pair,list) or len(pair)!=2 or not all(number(v) for v in pair)
                    or not 0 <= pair[0] < pair[1] <= 1):
                reject('subdivision_incident')
            target.append([a+(b-a)*v for v in pair])
        total = area(target)
        if total <= 0:
            reject('subdivision_incident')
        power = patch[quantity]*(1 if quantity=='power_W' else total)
        weights = []
        for p, bounds in regions:
            pieces = [bounds]
            # A periodic edge dual cell can cover both ends of the patch.
            for j, (lo,hi) in enumerate(limits):
                if bounds[j][0] < lo:
                    pieces.append(bounds[:j]+[[bounds[j][0]+hi-lo,hi]]+bounds[j+1:])
            part = math.fsum(area(b) for b in (overlap(piece,target) for piece in pieces)
                             if all(a<c for a,c in b))
            if not part:
                continue
            if p['id'] in fixed:
                reject('subdivision_boundary')
            weight = part/total
            weights.append(weight)
            mapped.append(dict(source=patch['source'],patch=index,node_id=p['id'],
                               area_m2=part,weight=weight,power_W=weight*power))
            entities.append(dict(kind='load',id=uid(f"incident/{index}/{p['id']}"),node_id=p['id'],
                                 power=dict(value=weight*power,unit='W')))
        if not math.isclose(math.fsum(weights),1,rel_tol=1e-10):
            reject('subdivision_incident')
    view['power_W'] += math.fsum(row['power_W'] for row in mapped)


def end(r, view, side):
    """Face origin, footprint signature and (intervals, node, d/k equivalent)."""
    k, lengths = r['kind'], r['lengths_m']
    radial = k in ('disk','cylinder')
    if not radial and k not in ('rod','plate','brick'):
        reject('subdivision_interface_geometry')
    offset = domain(r)[0][side]
    if radial:
        if not offset:
            reject('subdivision_interface_axis')
        origin = r['origin_m']
        signature = (k,offset,r['sweep_deg'],lengths[2])
    else:
        origin = [o+row[0]*offset for o,row in zip(r['origin_m'],r['rotation'])]
        signature = (k,*lengths[1:])
    faces = []
    for p in view['points'][:view['physical_nodes']]:
        if p['bounds_m'][0][side] != offset:
            continue
        if radial:
            # Express the annular half resistance per unit interface area.
            node_radius = math.hypot(*p['local_m'][:2])
            distance = 0 if r['placement']=='edge' else offset*abs(math.log(node_radius/offset))
        else:
            distance = abs(p['local_m'][0]-offset)
        bounds = p['bounds_m'][1:]
        faces.append((bounds,p,distance/r['conductivity']))
    return origin,signature,faces


def contact_area(r, side, bounds, adjacent):
    """Unroll periodic angular dual cells on either side of the seam."""
    radial = r['kind'] in ('disk','cylinder')
    scale = math.prod(r['lengths_m'][len(r['counts']):])
    if radial:
        scale *= r['lengths_m'][side]
    shifts = (-math.tau,0,math.tau) if radial and r['sweep_deg']==360 else (0,)
    area = 0
    for shift in shifts:
        region = overlap(bounds,adjacent)
        if shift:
            a,b = adjacent[0]
            region[0] = max(a+shift,bounds[0][0]),min(b+shift,bounds[0][1])
        if all(lo<hi for lo,hi in region):
            area += scale*math.prod(hi-lo for lo,hi in region)
    return area


def interfaces(objects, entities):
    """Resolve declared pairs once, even when the edited object is the peer."""
    parents = {}
    occupied = set()
    contacts = []
    def root(key):
        while key in parents:
            key = parents[key]
        return key
    for oid, (r,view) in sorted(objects.items()):
        for item in r.get('interfaces',[]):
            share = item.get('mode') == 'share'
            if (set(item) != ({'mode','peer','side'} if share else {'mode','peer','side','h_W_m2K'})
                    or item['mode'] not in ('share','contact') or item['side'] not in ('min','max')
                    or not isinstance(item['peer'],str) or item['peer'] not in objects or item['peer'] == oid
                    or not share and (not number(item['h_W_m2K']) or item['h_W_m2K'] <= 0)):
                reject('subdivision_interface')
            side = int(item['side']=='max')
            peer, other = objects[item['peer']]
            faces = {(oid,side),(item['peer'],1-side)}
            if occupied & faces:
                reject('subdivision_interface_duplicate')
            occupied.update(faces)
            a, signature, left = end(r,view,side)
            b, other_signature, right = end(peer,other,1-side)
            if (signature != other_signature
                    or r['rotation'] != peer['rotation'] or math.dist(a,b)>1e-10*min(r['lengths_m'][0],peer['lengths_m'][0])
                    or r['ends_K'] or peer['ends_K']):
                reject('subdivision_interface_geometry')
            if share and (r['placement'] != 'edge' or peer['placement'] != 'edge'
                          or r['temperature_K'] != peer['temperature_K']):
                reject('subdivision_share')
            for bounds,p,ra in left:
                for adjacent,q,rb in right:
                    area = contact_area(r,side,bounds,adjacent)
                    if area <= 0:
                        continue
                    if share:
                        if bounds != adjacent or math.dist(p['position_m'],q['position_m'])>1e-10*min(
                                r['lengths_m'][1],peer['lengths_m'][1]):
                            reject('subdivision_share')
                        first,last = sorted((root(p['id']),root(q['id'])))
                        if first != last:
                            parents[last] = first
                    else:
                        g = area/(ra+rb+1/item['h_W_m2K'])
                        key = str(uuid.uuid5(uuid.UUID(oid),f"contact/{p['id']}/{q['id']}"))
                        contacts.append(dict(kind='conductor',id=key,from_node_id=p['id'],
                                             to_node_id=q['id'],conductance=dict(value=g,unit='W/K')))
                        if len(contacts)>2048:
                            reject('subdivision_contact_budget')
    for e in contacts:
        entities[e['id']] = e
    for key in sorted(parents):
        target = entities[root(key)]
        target['capacity']['value'] += entities.pop(key)['capacity']['value']
    for e in entities.values():
        for field in ('from_node_id','to_node_id','node_id'):
            if field in e:
                e[field] = root(e[field])
    for _,view in objects.values():
        for p in view['points']:
            p['id'] = root(p['id'])
        for row in view.get('incident_map',[]):
            row['node_id'] = root(row['node_id'])


def map_history(view, patch, rows, quantity):
    """Project a native scalar history through one preview patch's normalized weights.

    Each row describes the incident watts for the whole authored footprint.
    Keep the worker's event times and left-step interpolation intact.
    """
    if quantity not in ('solar_W','albedo_W','body_ir_W'):
        reject('subdivision_history')
    weights = [m for m in view['incident_map'] if m['patch']==patch and m['source']=='environment']
    if not weights or not math.isclose(math.fsum(m['weight'] for m in weights),1,rel_tol=1e-10):
        reject('subdivision_history')
    previous = -math.inf
    for row in rows:
        if (not isinstance(row,dict) or not number(row.get('time_s')) or row['time_s']<=previous
                or not number(row.get(quantity))):
            reject('subdivision_history')
        previous = row['time_s']
        yield previous, {m['node_id']:row[quantity]*m['weight'] for m in weights}
