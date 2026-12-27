# SPDX-License-Identifier: MIT OR Apache-2.0
"""Bounded local spatial primitive preparation and native execution."""
import json
import os
from pathlib import Path
import subprocess
from fcst_contracts import MAX_MODEL_BYTES, loads, loads_model
from fcst_app.discretization import plate, brick, fd_rod, read_input
from fcst_app.persistence import document, encode, read_bounded, reject, PersistenceError


def parsers(commands):
    for action in ('preview','apply'):
        mixed=commands.add_parser('assembly-'+action)
        mixed.add_argument('recipe',type=Path)
        base=mixed.add_mutually_exclusive_group()
        base.add_argument('--project',type=Path)
        base.add_argument('--fem',type=Path,help='Prepared version 2 input for a new project')
        mixed.add_argument('--expected-revision',type=int,required=True)
        if action=='apply':mixed.add_argument('--output',type=Path,required=True)
    for action in ('preview', 'apply'):
        grid = commands.add_parser('subdivision-' + action)
        grid.add_argument('recipe', type=Path)
        grid.add_argument('--project', type=Path, help='Existing network .fcst to edit')
        grid.add_argument('--expected-revision', type=int, required=True)
        if action == 'apply':
            grid.add_argument('--output', type=Path, required=True)
    primitive=commands.add_parser('spatial-primitive')
    primitive.add_argument('kind',choices=('plate','brick','fd-rod'))
    primitive.add_argument('--nx',type=int,default=2);primitive.add_argument('--ny',type=int,default=2);primitive.add_argument('--nz',type=int,default=2)
    primitive.add_argument('--topology',choices=('tri3','quad4','tet4','hex8'))
    primitive.add_argument('--output',type=Path,required=True)
    solve=commands.add_parser('spatial-solve')
    solve.add_argument('input',type=Path);solve.add_argument('--worker',type=Path,required=True)
    solve.add_argument('--mode',choices=('steady','transient'),default='steady')
    solve.add_argument('--end',type=float,default=1);solve.add_argument('--samples',type=int,default=11)
    solve.add_argument('--output',type=Path,required=True)


def _execute(args):
    if args.command.startswith('assembly-'):
        import uuid
        from fcst_app import assembly
        from fcst_app.discretization import assignment_payload
        from fcst_app.persistence import Package
        from fcst_app.store import ProjectStore
        from fcst_host.review import new_model
        doc=loads(read_bounded(args.recipe,131072))
        if args.fem:
            with args.fem.open("rb") as stream:
                value=read_input(loads_model(stream))
            ref=assembly.mesh_ref(value['model'])
            package=Package.create(value['model'],[(str(uuid.uuid4()),'conduction_input',
                                  ref['path'],assignment_payload(value),[])])
        else:
            package=Package.open(args.project) if args.project else Package.create(new_model())
        with ProjectStore.create(':memory:',package=package) as store:
            view=assembly.preview(store,doc,args.expected_revision)
            if args.command=='assembly-preview':return view
            result=assembly.apply(store,doc,args.expected_revision,view['sha256']+'-'+str(args.expected_revision))
            raw=store.export_package().zip_bytes()
            try:
                with args.output.open('xb') as stream:stream.write(raw)
            except FileExistsError:reject('output_exists')
            return result|view
    if args.command.startswith('subdivision-'):
        from fcst_app import subdivision
        from fcst_app.store import ProjectStore
        from fcst_app.persistence import Package
        from fcst_host.review import new_model
        r = loads(read_bounded(args.recipe, 16384))
        package = Package.open(args.project) if args.project else Package.create(new_model())
        with ProjectStore.create(':memory:', package=package) as store:
            view = subdivision.preview(store, r, args.expected_revision)
            if args.command == 'subdivision-preview':
                return view
            result = subdivision.apply(store, r, args.expected_revision, view['sha256']+'-'+str(args.expected_revision),
                                       actor='local-cli')
            raw = store.export_package().zip_bytes()
            try:
                with args.output.open('xb') as stream:
                    stream.write(raw)
            except FileExistsError:
                reject('output_exists')
            return result | dict(object_id=view['object_id'],physical_nodes=view['physical_nodes'])
    if args.output.exists():reject('output_exists')
    if args.command=='spatial-primitive':
        if args.kind=='plate':value=plate(args.nx,args.ny,topology=args.topology or 'tri3')
        elif args.kind=='brick':value=brick(args.nx,args.ny,args.nz,topology=args.topology or 'tet4')
        else:
            if args.topology:reject('unsupported_element')
            value=fd_rod(args.nx)
        raw=document(value)
        if len(raw)>MAX_MODEL_BYTES:reject('spatial_input_limit')
        with args.output.open('xb') as stream:stream.write(raw)
        return dict(status='prepared',contract_version=value['contract_version'])
    if args.input.suffix.lower()=='.fcst':
        from fcst_app.persistence import Package
        from fcst_app.subdivision import is_grid
        from fcst_app import assembly
        package=Package.open(args.input)
        if not any(map(is_grid,package.model['entities'])):reject('subdivision_recipe')
        value=assembly.thermal_input(package.model,package.files.__getitem__)
    else:
        if args.input.stat().st_size>MAX_MODEL_BYTES:reject('spatial_input_limit')
        with args.input.open("rb") as stream:
            value=loads_model(stream)
    if value.get('contract_version')=='2.0.0':value=read_input(value)
    from fcst_host.review import request,DEFAULT_SETTINGS
    options={**DEFAULT_SETTINGS,'mode':args.mode,'end':args.end,'samples':args.samples}
    if value.get('contract_version')=='2.0.0':flag,request_value=request(value['model'],options,thermal_input=value)
    else:
        flag,request_value=request(value['model'],options)
        if args.mode=='steady':request_value=value
        else:request_value['thermal_input']=value
    worker=args.worker.resolve();env={k:v for k,v in os.environ.items() if k.upper() not in {'PYTHONPATH','PYTHONHOME','FREECAD_LIB','SINDAPATH','ESATAN'}}
    env['PATH']=str(worker.parent)
    from .solve import execute_document
    raw = document(request_value)
    if len(raw)>MAX_MODEL_BYTES:reject('spatial_input_limit')
    try:result=execute_document(worker,flag,raw,env,MAX_MODEL_BYTES)
    except subprocess.TimeoutExpired:reject('spatial_execution_timeout')
    if len(result.stdout)>MAX_MODEL_BYTES or result.stderr:reject('spatial_execution_protocol')
    output=loads_model(result.stdout)
    if result.returncode!=(0 if output.get('status')=='passed' else 1):reject('spatial_execution_protocol')
    with args.output.open('xb') as stream:stream.write(document(output))
    return dict(status=output['status'],execution_mode='fcst_native')


def execute(args):
    try:return _execute(args)
    except PersistenceError:raise
    except (ValueError,TypeError,KeyError,IndexError):reject('spatial_input_invalid')
