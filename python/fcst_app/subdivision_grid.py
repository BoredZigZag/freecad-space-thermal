# SPDX-License-Identifier: MIT OR Apache-2.0
"""Orthogonal control volumes. Angular coordinates are radians, lengths metres."""
from itertools import product
import math
import re

from .persistence import reject

# Index of the azimuthal axis in a recipe's counts.
AZIMUTH = {'cylinder_shell': 0, 'cone': 0, 'cylinder': 1, 'disk': 1, 'sphere': 1}
OPTIONS = {'spacing', 'sweep_deg', 'numbering', 'incident', 'interfaces'}


def number(x):
    return type(x) in (int, float) and abs(x) <= 1e12


def domain(r):
    """Parameter intervals in count order. The cone starts at the apex."""
    k = r['kind']
    dims = r['lengths_m']
    if k not in AZIMUTH:
        return [(0, x) for x in dims[:len(r['counts'])]]
    angle = (0, math.radians(r['sweep_deg']))
    a, b = dims[:2]
    if k in ('cone', 'cylinder_shell'):
        return [angle, (0, b)]
    if k == 'sphere':
        return [(-math.pi/2, math.pi/2), angle]
    return [(a, b), angle] + ([(0, dims[2])] if k == 'cylinder' else [])


def validate_options(r):
    k, counts = r['kind'], r['counts']
    a, b = r['lengths_m'][:2]
    sweep = r['sweep_deg']
    if (not number(sweep) or not 1e-9 <= sweep <= 360 or k not in AZIMUTH and sweep != 360
            or k in ('disk','cylinder','cone') and a >= b):
        reject('subdivision_dimensions')
    if r['placement'] == 'edge':
        if k == 'sphere':
            reject('subdivision_pole_use_centered')
        if k == 'cone':
            reject('subdivision_apex_use_centered')
        if k in ('disk','cylinder') and a == 0:
            reject('subdivision_axis_use_centered')
    spacing = r['spacing']
    if not isinstance(spacing, list) or len(spacing) != len(counts):
        reject('subdivision_spacing')
    for i, (cuts, n) in enumerate(zip(spacing, counts)):
        closed = i == AZIMUTH.get(k) and sweep == 360
        if cuts is not None and (not isinstance(cuts, list)
                or len(cuts) != n + int(closed or r['placement'] == 'centered')
                or not all(number(x) for x in cuts) or cuts[0] != 0 or cuts[-1] != 1
                or any(y-x < 1e-12 for x,y in zip(cuts,cuts[1:]))):
            reject('subdivision_spacing')
    numbering = r['numbering']
    if numbering is not None:
        if (not isinstance(numbering, dict) or set(numbering) != {'submodel','start','order'}
                or not isinstance(numbering['submodel'], str)
                or not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,39}', numbering['submodel'])
                or not number(numbering['start']) or int(numbering['start']) != numbering['start']
                or not 1 <= numbering['start'] <= 2147483648-math.prod(counts)
                or not isinstance(numbering['order'], list)
                or not all(number(v) for v in numbering['order'])
                or sorted(numbering['order']) != list(range(len(counts)))):
            reject('subdivision_numbering')
    for name in ('interfaces', 'incident'):
        if not isinstance(r[name], list) or len(r[name]) > 16 or not all(isinstance(x,dict) for x in r[name]):
            reject('subdivision_' + name)


def axes(r):
    for i, ((lo, hi), count, cuts) in enumerate(zip(domain(r), r['counts'], r['spacing'])):
        closed = i == AZIMUTH.get(r['kind']) and r['sweep_deg'] == 360
        edge = r['placement'] == 'edge'
        intervals = int(count) - int(edge and not closed)
        breaks = [lo+(hi-lo)*u for u in (cuts or [j/intervals for j in range(intervals+1)])]
        breaks[-1] = hi
        mid = [(a+b)/2 for a,b in zip(breaks, breaks[1:])]
        if edge and closed:
            # Unroll the first dual cell across zero. Its last half lies at 2π.
            x, boundaries = breaks[:-1], [mid[-1]-hi] + mid
        elif edge:
            x, boundaries = breaks, [lo] + mid + [hi]
        else:
            x, boundaries = mid, breaks
        if any(a >= b for row in (x,boundaries) for a,b in zip(row,row[1:])):
            reject('subdivision_spacing')
        yield x, boundaries, closed


def local_point(r, params):
    k, d = r['kind'], r['lengths_m']
    if k not in AZIMUTH:
        return params
    u,v = params[:2]
    if k == 'sphere':
        radius, theta, z = d[0]*math.cos(u), v, d[0]*math.sin(u)
    elif k == 'cone':
        radius, theta, z = d[0]*v/d[1], u, v*math.sqrt(1-(d[0]/d[1])**2)
    elif k == 'cylinder_shell':
        radius, theta, z = d[0], u, v
    else:
        radius, theta, z = u, v, params[2] if k == 'cylinder' else 0
    return [radius*math.cos(theta), radius*math.sin(theta), z]


def surface_area(r, bounds):
    """Area of a shell patch, disk sector, plate or cylinder end."""
    (a,b),(c,d) = bounds[:2]
    k, dims = r['kind'], r['lengths_m']
    if k == 'sphere':
        return dims[0]**2 * 2*math.cos((a+b)/2)*math.sin((b-a)/2)*(d-c)
    if k == 'cone':
        return (b-a)*(d-c)*(c+d)/2*dims[0]/dims[1]
    if k == 'cylinder_shell':
        return dims[0]*(b-a)*(d-c)
    if k in ('disk','cylinder'):
        return (b-a)*(a+b)/2*(d-c)
    return (b-a)*(d-c)


def volume(r, bounds):
    k, dims = r['kind'], r['lengths_m']
    if k not in AZIMUTH:
        return math.prod(b-a for a,b in bounds)*math.prod(dims[len(bounds):])
    thickness = bounds[2][1]-bounds[2][0] if k == 'cylinder' else dims[-1]
    return surface_area(r,bounds)*thickness


def ratio(r, bounds, x, axis, dest):
    """Conductance divided by k. Exact radial integral, midpoint transverse metric."""
    k, dims = r['kind'], r['lengths_m']
    delta = abs(dest-x[axis])
    w = [b-a for a,b in bounds]
    if k not in AZIMUTH:
        return math.prod(w[:axis]+w[axis+1:])*math.prod(dims[len(w):])/delta
    t = w[2] if k == 'cylinder' else dims[-1]
    if k in ('disk','cylinder'):
        if axis == 0:
            return t*w[1]/math.log1p(delta/min(dest,x[0]))
        if axis == 1:
            return t*w[0]/(x[0]*delta)
        return surface_area(r,bounds)/delta
    if k == 'sphere':
        if axis == 0:
            return t*w[1]*math.cos(bounds[0][1])/delta
        return t*w[0]/(math.cos(x[0])*delta)
    radius = dims[0]
    if k == 'cone':
        slope = radius/dims[1]
        if axis == 1:
            return t*w[0]*slope/math.log1p(delta/min(dest,x[1]))
        radius = slope*x[1]
    return t*w[1]/(radius*delta) if axis == 0 else t*w[0]*radius/delta


def cells(r):
    grid = list(axes(r))
    counts = list(map(int,r['counts']))
    strides = [math.prod(counts[:i]) for i in range(len(counts))]
    for index, rev in enumerate(product(*(range(n) for n in reversed(counts)))):
        ijk = rev[::-1]
        x = [axis[0][j] for axis,j in zip(grid,ijk)]
        bounds = [axis[1][j:j+2] for axis,j in zip(grid,ijk)]
        links = []
        for i, ((coords, _, closed), j) in enumerate(zip(grid,ijk)):
            if j+1 < len(coords):
                neighbor, dest = index+strides[i], coords[j+1]
            elif closed and j:
                # For two cells both distinct faces conduct in parallel.
                neighbor, dest = index-j*strides[i], coords[0]+math.tau
            else:
                continue
            links.append((neighbor,ratio(r,bounds,x,i,dest)))
        yield ijk, x, bounds, links
