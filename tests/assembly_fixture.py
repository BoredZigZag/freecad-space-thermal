# SPDX-License-Identifier: MIT OR Apache-2.0
"""Owned three-body series circuit. All lengths and areas are SI."""
from fcst_app import assembly
from fcst_app.discretization import plate, identity, assignment_payload
from fcst_app.persistence import Package
from fcst_app.subdivision import recipe


def fixture(count=2):
    fem=plate(1,1,topology='quad4',thickness=.1,conductivity=20,density=10,specific_heat=4,
              prescribed={1:300,3:300})
    ref=assembly.mesh_ref(fem['model'])
    battery=recipe('body',[.5],[],object_id=identity('battery'),mode='lumped',power_W=12,
                   density=2,specific_heat=5,origin_m=[-1.5,.5,0])
    panel=recipe('plate',[1,1,.1],[count,1],object_id=identity('panel'),conductivity=10,
                 density=20,specific_heat=3,origin_m=[-1,0,0])
    face=[dict(point_id=p['id'],weight=.5) for p in fem['spatial']['points'] if p['position'][0]==0]
    doc=dict(version=1,mesh_sha256=ref['sha256'],grids=[battery,panel],partitions=[],links=[
        dict(a=dict(object_id=battery['object_id'],port='lump'),
             b=dict(object_id=panel['object_id'],port='min'),conductance_W_K=4),
        dict(a=dict(object_id=panel['object_id'],port='max'),
             b=dict(points=face),conductance_W_K=2)])
    package=Package.create(fem['model'],[(identity('assignment'),'conduction_input',ref['path'],
                                         assignment_payload(fem),[])])
    return fem,package,doc
