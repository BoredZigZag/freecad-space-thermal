# SPDX-License-Identifier: LGPL-2.1-or-later
"""Value-only review operations shared by the workbench and unattended clients."""
from copy import deepcopy
import math
import re
import uuid
from hashlib import sha256

from fcst_contracts import loads, loads_model, normalize, read, verify_artifact, MAX_BYTES
from fcst_app.persistence import MAX_REVIEW_BYTES, Package, encode, reject, semantic_hash


def uid(number):
    return str(uuid.UUID(int=(0x40008000000000000000 | number)))


def new_model():
    """An editable geometry-free network; no implicit engineering assumptions."""
    return read('model', dict(contract_version='1.0.0', minimum_reader='1.0.0',
        project_id=str(uuid.uuid4()), revision=0, entities=[], source_maps=[],
        mappings=[], attachments=[], assumptions=[], limitations=[]))


def example_model():
    model = new_model()
    model['project_id'] = uid(1)
    model['entities'] = [dict(id=uid(2), kind='submodel'),
        dict(id=uid(4), kind='node', submodel_id=uid(2), classification='capacitive',
             temperature=dict(value=310, unit='K'), capacity=dict(value=2, unit='J/K')),
        dict(id=uid(5), kind='node', submodel_id=uid(2), classification='capacitive',
             temperature=dict(value=290, unit='K'), capacity=dict(value=3, unit='J/K')),
        dict(id=uid(7), kind='conductor', from_node_id=uid(4), to_node_id=uid(5),
             conductance=dict(value=4, unit='W/K'))]
    return read('model', model)


def change(store, entity, *, expected_revision, key=None):
    model = store.snapshot()
    return store.apply('local-workbench', {'changes.apply'}, model['project_id'], expected_revision,
                       key or str(uuid.uuid4()), {'upsert': [entity], 'delete': []})


def settings(value):
    required = {'mode', 'start', 'end', 'samples', 'absolute_temperature_tolerance', 'relative_temperature_tolerance'}
    if not isinstance(value, dict) or set(value) != required:
        reject('solver_settings')
    if value['mode'] not in ('steady','transient'):
        reject('solver_settings')
    if any(type(v) not in (int, float) or not math.isfinite(v) for k,v in value.items() if k!='mode'):
        reject('solver_settings')
    if (not 0 <= value['start'] < value['end'] or not 2 <= value['samples'] <= 1001
            or int(value['samples']) != value['samples']
            or value['absolute_temperature_tolerance'] <= 0
            or value['relative_temperature_tolerance'] < 0):
        reject('solver_settings')
    return deepcopy(value)


DEFAULT_SETTINGS = dict(mode='transient',start=0, end=2, samples=21, absolute_temperature_tolerance=1e-5,
                        relative_temperature_tolerance=1e-6)


def configuration(value, model):
    """Closed, inert view metadata; malformed packages never leave a half-open host."""
    required={'sequence','options','case_id','bindings'}
    if not isinstance(value,dict) or not required<=value.keys() or set(value)-required-{'spatial_id','undo_revisions'}:
        reject('review_configuration')
    sequence=value['sequence']
    if type(sequence) not in (int,float) or not math.isfinite(sequence) or sequence<0 or sequence!=int(sequence):
        reject('review_configuration')
    settings(value['options'])
    entities={e['id']:e for e in read('model',model)['entities']}
    if value['case_id'] is not None and (not isinstance(value['case_id'],str)
            or entities.get(value['case_id'],{}).get('kind')!='case'):
        reject('review_configuration')
    bindings=value['bindings']
    if not isinstance(bindings,list) or len(bindings)>len(entities):reject('review_configuration')
    seen=set()
    for binding in bindings:
        if not isinstance(binding,dict) or set(binding)!={'entity_id','target_id','subelement','source_revision'}:
            reject('review_configuration')
        if (not all(isinstance(v,str) for v in binding.values()) or binding['entity_id'] not in entities
                or binding['entity_id'] in seen or entities.get(binding['target_id'],{}).get('kind') not in ('geometry','face')
                or not re.fullmatch(r'Face[1-9][0-9]{0,6}',binding['subelement'])
                or not re.fullmatch(r'[a-f0-9]{64}',binding['source_revision'])):
            reject('review_configuration')
        seen.add(binding['entity_id'])
    if value.get('spatial_id') is not None:
        try:uuid.UUID(value['spatial_id'])
        except (ValueError,TypeError,AttributeError):reject('review_configuration')
    undo=value.get('undo_revisions',[])
    if (not isinstance(undo,list) or any(type(r) not in (int,float) or not math.isfinite(r) or r<1 or r!=int(r) for r in undo)
            or len(set(undo))!=len(undo) or undo!=sorted(undo)):
        reject('review_configuration')
    return deepcopy(value)


def request(model, options, case_id=None, thermal_input=None, *, read_mesh=None, mission=None):
    model = read('model', model)
    options = settings(options)
    mode=options.pop('mode')
    envelope = dict(contract_version='1.0.0', model=model, material_laws=[], node_storage=[])
    from fcst_app import assembly
    mixed=any(map(assembly.marker,model['entities']))
    if mixed and thermal_input is None and assembly.mesh_ref(model):
        if read_mesh is None:reject('assembly_mesh')
        thermal_input=assembly.thermal_input(model,read_mesh)
    if thermal_input is not None:
        from fcst_app.discretization import read_input
        envelope=read_input(thermal_input)
        if semantic_hash(envelope['model'])!=semantic_hash(model):reject('stale_spatial_input')
        envelope['model']=model
    if case_id:
        case = next((e for e in model['entities'] if e['id'] == case_id and e['kind'] == 'case'), None)
        if case is None:
            reject('unknown_case')
        envelope['case_id'] = case_id
        case = normalize(case)
        options.update(start=case['start']['value'], end=case['end']['value'])
        mode=case['mode']
    radiation = any(e['kind'] == 'radiation' for e in model['entities'])
    environment_power={}
    if mission is not None and not radiation:
        reject('mission_case')
    if radiation:
        if not case_id or mode != 'transient' or thermal_input is not None or read_mesh is None:
            reject('radiation_case_unsupported')
    elif case_id:
        from fcst_app.subdivision import is_grid
        if not mixed and any(e['kind'] in {'geometry','face','mesh','facet','element'} and not is_grid(e) for e in model['entities']):
            reject('environment_callback_required')
        environment_power={case['environment_id']:[0.0 for e in model['entities'] if e['kind']=='node']}
    if mode=='steady':
        return '--thermal-steady',dict(thermal_input=envelope,environment_power_W=environment_power) if case_id else envelope
    count = int(options.pop('samples'))
    start, end = options['start'], options['end']
    options['output_times'] = [start+(end-start)*i/(count-1) for i in range(count)]
    options['include_steps'] = False
    if radiation:
        from fcst_app.radiation_case import transient_request
        return '--environment-transient', transient_request(model, envelope, options, read_mesh, mission)
    return '--thermal-transient', dict(thermal_input=envelope, transient=options,**(
        dict(environment_power_W=environment_power) if case_id else {}))


def validate_result(value, model):
    """Reject stale, partial, substituted and non-native results before display."""
    # Round trip bounds depth, size, duplicate keys, finite numbers and inert text.
    value = loads_model(encode(value))
    model = read('model', model)
    if not isinstance(value,dict): reject('invalid_result')
    if value.get('model_hash') != semantic_hash(model):
        reject('stale_result')
    backend = value.get('backend', {})
    if (value.get('status') != 'passed' or not isinstance(backend,dict) or backend.get('execution_mode') != 'fcst_native'
            or backend.get('external_reference') is not False):
        reject('invalid_result')
    if 'samples' not in value:
        # Native steady results contain per-node data rather than transient arrays.
        nodes = value.get('nodes', [])
        if not isinstance(nodes,list) or any(not isinstance(n,dict) or not {'node_id','temperature_K','boundary_power_W'}<=n.keys() for n in nodes):
            reject('result_identity')
        node_ids = [n['node_id'] for n in nodes]
        samples = [dict(time_s=0, temperature_K=[n['temperature_K'] for n in nodes],
                        boundary_power_W=[n['boundary_power_W'] for n in nodes],
                        valid=True, duty_cycles={}, run_energy={})]
        balance={name:value.get(name) for name in ('energy_defect_W','internal_exchange_defect_W')}
        if any(type(v) not in (int,float) for v in balance.values()):reject('result_samples')
        samples[0]['steady_balance_W']=balance
    else:
        if value.get('valid') is not True:
            reject('invalid_result')
        node_ids, samples = value.get('node_ids', []), value['samples']
    expected = {e['id'] for e in model['entities'] if e['kind'] == 'node'}
    if (not isinstance(node_ids,list) or any(not isinstance(i,str) for i in node_ids)
            or set(node_ids) != expected or len(node_ids) != len(expected) or not expected or not isinstance(samples,list) or not samples):
        reject('result_identity')
    previous = -1
    for sample in samples:
        if not isinstance(sample,dict): reject('result_samples')
        t = sample.get('time_s')
        temperatures = sample.get('temperature_K', [])
        if (type(t) not in (int, float) or t <= previous or sample.get('valid') is not True
                or not isinstance(temperatures,list) or len(temperatures) != len(node_ids)
                or any(type(v) not in (int,float) or v < 0 for v in temperatures)):
            reject('result_samples')
        for name in ('boundary_power_W', 'conductive_in_W', 'radiation_in_W', 'load_in_W',
                     'environment_in_W', 'storage_power_W'):
            if name in sample and (not isinstance(sample[name], list) or len(sample[name]) != len(node_ids)
                                   or any(type(v) not in (int,float) for v in sample[name])):
                reject('result_samples')
        if 'residual_W' in sample:
            equation_ids=value.get('equation_node_ids',[])
            expected_equations={e['id'] for e in model['entities'] if e['kind']=='node' and e['classification']!='prescribed'}
            residual=sample['residual_W']
            if (not isinstance(equation_ids,list) or any(not isinstance(i,str) for i in equation_ids)
                    or set(equation_ids)!=expected_equations or len(equation_ids)!=len(expected_equations)
                    or not isinstance(residual,list) or len(residual)!=len(equation_ids)
                    or any(type(v) not in (int,float) for v in residual)):
                reject('result_samples')
        if not isinstance(sample.get('duty_cycles',{}),dict) or any(type(duty) not in (int,float) or not 0 <= duty <= 1 for duty in sample.get('duty_cycles', {}).values()):
            reject('result_samples')
        if 'conductor_power_W' in sample:
            powers=sample['conductor_power_W']
            if not isinstance(powers,list) or any(type(v) not in (int,float) for v in powers):reject('result_samples')
        energy=sample.get('run_energy',{})
        if not isinstance(energy,dict) or any(
                any(type(n) not in (int,float) for n in v) if isinstance(v,list) else type(v) not in (int,float)
                for v in energy.values()):reject('result_samples')
        previous = t
    return dict(node_ids=node_ids, samples=samples, native=value)


def attach_result(store, result, submitted_model, input_value, worker_hash):
    """Atomic immutable result plus revision-bound derivation in the portable store."""
    validate_result(result, submitted_model)
    result_id = str(uuid.uuid4())
    raw = encode(dict(schema_version=1, model=submitted_model, result=result,
                      input=input_value, worker_sha256=worker_hash))
    request_artifact=None;dependencies=[]
    if len(raw)>MAX_BYTES:
        # Preserve the existing split representation for large requests.
        request=encode(input_value);loads_model(request)
        request_artifact=next((a for a in store._artifacts() if a[1]=='evidence' and a[3]==request),None)
        if request_artifact is None:
            request_id=str(uuid.uuid4())
            request_artifact=(request_id,'evidence','review-inputs/'+request_id+'.json',request,[])
        dependencies=[request_artifact[0]]
        ref=dict(path=request_artifact[2],sha256=sha256(request).hexdigest(),byte_length=len(request))
        raw=encode(dict(schema_version=2,model=submitted_model,result=result,input_artifact=ref,worker_sha256=worker_hash))
    loads(raw, max_bytes=MAX_REVIEW_BYTES)
    path = 'review/'+result_id+'.json'
    with store.transaction():
        state = store.state()
        if state['model'] != submitted_model:
            reject('stale_result')
        state['derived'].append(dict(id=result_id, kind='solve',
            dependencies=[e['id'] for e in submitted_model['entities']],
            revision=submitted_model['revision'], semantic_hash=semantic_hash(submitted_model), stale=False))
        artifact = (result_id, 'evidence', path, raw, dependencies)
        existing=store._artifacts();new=[artifact]
        if request_artifact is not None and not any(a[0]==request_artifact[0] for a in existing):new.insert(0,request_artifact)
        package = Package.create(state['model'], [*existing,*new], state=state,
                                 **store._package_metadata())
        for a in new:
            store.db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?)',(a[0],a[1],a[2],encode(a[4]),a[3]))
        store.db.execute('UPDATE package_manifest SET data=? WHERE id=1', (encode(package.manifest),))
        store._write(state)
    return result_id


def query_result(store, result_id, *, historical=False):
    # Use one validated state for both the journal entry and the current
    # model. A selection must never combine two different project revisions.
    state = store.state()
    derived = next((d for d in state['derived'] if d['id']==result_id),None)
    if derived is None:reject('unknown_derived')
    if derived['stale'] and not historical:reject('stale_result')
    artifact = next((a for a in store._artifacts() if a[0] == result_id and a[2] == 'review/'+result_id+'.json'), None)
    if artifact is None:
        reject('result_unavailable')
    value = loads(artifact[3], max_bytes=MAX_REVIEW_BYTES)
    if value.get('schema_version')==2:
        ref=value.get('input_artifact',{})
        request=next((a for a in store._artifacts() if a[2]==ref.get('path')),None)
        if request is None:reject('result_identity')
        verify_artifact(ref,request[3]);submitted=loads_model(request[3])
        if not isinstance(submitted,dict):reject('result_identity')
        submitted=submitted.get('thermal_input',submitted)
        if not isinstance(submitted,dict) or submitted.get('model')!=value['model']:reject('result_identity')
        if artifact[4]!=[request[0]]:reject('result_identity')
    elif value.get('schema_version')==1:
        submitted=value.get('input')
        if not isinstance(submitted,dict):reject('result_identity')
        submitted=submitted.get('thermal_input',submitted)
        if not isinstance(submitted,dict):reject('result_identity')
    else:reject('result_identity')
    if (derived['semantic_hash'] != semantic_hash(value['model'])
            or derived['revision'] != value['model']['revision']):
        reject('result_identity')
    result = validate_result(value['result'], value['model'])
    result['case_id'] = submitted.get('case_id')
    result['historical'] = derived['stale'] or value['model'] != state['model']
    if result['historical'] and not historical:
        reject('stale_result')
    return result


def colour(value, lower, upper):
    """Perceptually ordered cool/teal/gold scale, fixed across all sample times."""
    f = .5 if upper == lower else max(0, min(1, (value-lower)/(upper-lower)))
    stops = ((.14,.22,.50), (.10,.65,.64), (.98,.80,.22))
    i = min(1, int(f*2)); u = f*2-i
    return tuple(stops[i][k]*(1-u)+stops[i+1][k]*u for k in range(3))


def display(result, sample_index, selected=None, unit='K'):
    if unit not in ('K', 'degC') or not 0 <= sample_index < len(result['samples']):
        reject('result_selection')
    ids, samples = result['node_ids'], result['samples']
    if selected is not None and selected not in ids:
        reject('result_identity')
    index = ids.index(selected) if selected else 0
    all_values = [v for s in samples for v in s['temperature_K']]
    lo, hi = min(all_values), max(all_values)
    sample = samples[sample_index]
    offset = 273.15 if unit == 'degC' else 0
    powers={k: sample[k] for k in ('conductor_power_W', 'boundary_power_W', 'conductive_in_W',
        'radiation_in_W', 'load_in_W', 'environment_in_W', 'storage_power_W', 'residual_W') if k in sample}
    powers.update({k:[v] for k,v in sample.get('steady_balance_W',{}).items()})
    return dict(time_s=sample['time_s'], unit=unit, lower=lo-offset, upper=hi-offset,
        temperatures=[v-offset for v in sample['temperature_K']],
        colours=[colour(v, lo, hi) for v in sample['temperature_K']],
        history=[(s['time_s'], s['temperature_K'][index]-offset) for s in samples],
        powers=powers,
        energy=sample.get('run_energy', {}), duty=sample.get('duty_cycles', {}))
