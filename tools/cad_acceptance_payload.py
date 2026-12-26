# SPDX-License-Identifier: LGPL-2.1-or-later
"""Independently authored synthetic CAD acceptance, inside the installed host."""
def check(folder,wait,passed,worker):
    import json
    import subprocess
    import uuid
    import FreeCAD as App
    import Part
    from fcst_app.cad_mesh import package,prepare,validate_receipt,reconcile
    from fcst_app.discretization import seal
    from fcst_host.cad_mesher import CadMesher,geometry,regenerate
    from fcst_host.controller import Session
    from fcst_host.widgets import NativeJob
    from fcst_host import review
    doc=App.newDocument('SyntheticCadAcceptance')
    solid=doc.addObject('PartDesign::Feature','SyntheticSolid');solid.Shape=Part.makeBox(1000,500,250)
    identifier=str(uuid.uuid4());jobs=[]
    card=dict(density=dict(value=2,unit='kg/m3'),specific_heat=dict(value=3,unit='J/(kg*K)'),
        conductivity=dict(value=1,unit='W/(m*K)'),temperature=dict(value=350,unit='K'),thickness=dict(value=10,unit='mm'))
    def wait_mesh(job):
        job.start()
        wait(lambda:job.state not in ('prepared','running'),seconds=125)
        assert job.state=='succeeded',(job.state,job.error)
        assert job.process.exitCode()==0
        return job

    def mesh(part,dimension,size,previous=None):
        directory=folder/('cad-'+uuid.uuid4().hex);directory.mkdir()
        job=(CadMesher(part,identifier,directory,dimension=dimension,maximum_size_m=size) if previous is None
             else regenerate(part,previous,directory,maximum_size_m=size))
        return wait_mesh(job)

    previous=None
    for size in (.5,.25,.125):
        job=mesh(solid,3,size,previous);jobs.append(job)
        faces=job.source['geometry']['faces']
        # Explicit host FaceN selection; no coordinate-based identity matching.
        left=next(f for f in faces if abs(solid.Shape.getElement(f['ref']).CenterOfMass.x)<1e-8)
        right=next(f for f in faces if abs(solid.Shape.getElement(f['ref']).CenterOfMass.x-1000)<1e-8)
        boundary=[dict(face_id=left['id'],kind='temperature',value=dict(value=300,unit='K')),
            dict(face_id=right['id'],kind='total_power',value=dict(value=10,unit='W'))]
        value,receipt=prepare(job.source,job.brep,{'Solid1':card},boundary)
        if previous is not None:
            assert job.synchronization==dict(status='synchronized',geometry_changed=False,mesh_changed=True)
            assert job.prepared_project.model==value['model']
        previous=package(receipt,job.brep) if previous is None else job.prepared_project
        assert abs(receipt['assignments'][0]['integrated_power_W']-10)<1e-12
        output=subprocess.run([worker,'--thermal-steady'],input=json.dumps(seal(value)).encode(),capture_output=True,timeout=30)
        assert output.returncode==0
        result=json.loads(output.stdout);assert result['status']=='passed' and abs(result['energy_defect_W'])<1e-8
        temperatures={n['node_id']:n['temperature_K'] for n in result['nodes']}
        for p in value['spatial']['points']:
            assert abs(temperatures[p['node_id']]-(300+80*p['position'][0]))<1e-7
        # Constant-gradient patch is an independent Fourier solution on every
        # genuinely generated unstructured refinement, including its boundaries.
        evaluation=subprocess.run([worker,'--spatial-evaluate'],input=json.dumps(dict(thermal_input=seal(value),
            temperature_K=[temperatures[n] for n in sorted(temperatures)])).encode(),capture_output=True,timeout=30)
        assert evaluation.returncode==0
        fields=json.loads(evaluation.stdout)
        for cell in fields['cells']:
            assert max(abs(a-b) for a,b in zip(cell['heat_flux_W_per_m2'],[-80,0,0]))<1e-6
        assert validate_receipt(receipt,job.brep)==seal(value)
    assert [len(j.source['nodes']) for j in jobs]==sorted({len(j.source['nodes']) for j in jobs})
    assert jobs[0].source['geometry']==jobs[-1].source['geometry']
    coarse,coarse_receipt=prepare(jobs[0].source,jobs[0].brep,{'Solid1':card})
    fine,fine_receipt=prepare(jobs[-1].source,jobs[-1].brep,{'Solid1':card})
    assert coarse_receipt['mesh_revision']!=fine_receipt['mesh_revision']
    assert not {p['node_id'] for p in coarse['spatial']['points']}&{p['node_id'] for p in fine['spatial']['points']}
    # Actual changed host topology: split, merge, reorder, delete. Each requires
    # an explicit new acceptance; a face signature/row is never silently rebound.
    original=solid.Shape
    changed=[Part.makeCompound([Part.makePlane(500,500),Part.makePlane(500,500,App.Vector(500,0,0))]),
        Part.makeBox(1000,500,500),Part.makeCompound(list(reversed(original.Faces))),Part.makeCompound(original.Faces[:-1])]
    for shape in changed:
        descriptor=geometry(shape,identifier,0,shape.exportBrepToString().encode())
        try:reconcile(fine_receipt,descriptor)
        except ValueError:pass
        else:raise AssertionError('cad_topology_reassigned')
    passed('FEM-REUSE-003')
    shell=doc.addObject('PartDesign::Feature','SyntheticShell');shell.Shape=Part.makePlane(1000,500)
    shell_job=mesh(shell,2,.25)
    shell_value,_=prepare(shell_job.source,shell_job.brep,{'Face1':card})
    assert all(c['topology']=='tri3' and c['thickness_m']==.01 for c in shell_value['spatial']['cells'])
    assert abs(sum(e['capacity']['value'] for e in shell_value['model']['entities'] if e['kind']=='node')-.03)<1e-10
    curved=doc.addObject('PartDesign::Feature','SyntheticCylinder');curved.Shape=Part.makeCylinder(250,1000)
    cylinder=mesh(curved,3,.25);prepare(cylinder.source,cylinder.brep,{'Solid1':card})
    multiple=doc.addObject('PartDesign::Feature','SyntheticRegions')
    multiple.Shape=Part.makeCompound([Part.makeBox(250,250,250),Part.makeBox(250,250,250,App.Vector(500,0,0))])
    regions=mesh(multiple,3,.25)
    second={**card,'conductivity':dict(value=2,unit='W/(m*K)')}
    multi,_=prepare(regions.source,regions.brep,{'Solid1':card,'Solid2':second})
    assert len({e['material_id'] for e in multi['model']['entities'] if e['kind']=='element'})==2
    passed('WP16-CAD-PROFILES')
    interface = {round(multiple.Shape.getElement(f['ref']).CenterOfMass.x): f
                 for f in regions.source['geometry']['faces']
                 if abs(multiple.Shape.getElement(f['ref']).normalAt(0, 0).x) > .99}
    contact = dict(kind='contact', area_m2=.0625, coefficient_SI=8, gap_m=0,
                   minimum_temperature_K=250, maximum_temperature_K=450,
                   maximum_power_W=20, calibration_id=str(uuid.uuid4()))
    paired = {**contact, 'from_face_id': interface[250]['id'], 'to_face_id': interface[500]['id']}
    conditions = [dict(face_id=interface[x]['id'], kind='temperature', value=dict(value=t, unit='K'))
                  for x, t in ((0, 380), (750, 300))]
    assembly, contact_receipt = prepare(regions.source, regions.brep,
                                        {'Solid1': card, 'Solid2': second}, [*conditions, paired])
    output = subprocess.run([worker, '--thermal-steady'], input=json.dumps(assembly).encode(),
                            capture_output=True, timeout=30)
    assert output.returncode == 0 and not output.stderr
    result = json.loads(output.stdout)
    assert result['status'] == 'passed' and abs(result['energy_defect_W']) < 1e-8
    temperatures = {node['node_id']: node for node in result['nodes']}
    # The two 0.25 m bars and contact have resistances 4, 2 and 2 K/W.
    # An 80 K difference drives 10 W, with a 20 K drop across the contact.
    for point in assembly['spatial']['points']:
        x = point['position'][0]
        result_node = temperatures[point['node_id']]
        expected = 380 - 160*x if x < .4 else 320 - 80*(x - .5)
        assert abs(result_node['temperature_K'] - expected) < 1e-7
    reaction = [node['boundary_power_W'] for node in result['nodes']]
    assert abs(sum(p for p in reaction if p > 0) - 10) < 1e-8
    assert abs(sum(p for p in reaction if p < 0) + 10) < 1e-8
    assert validate_receipt(contact_receipt, regions.brep) == assembly
    passed('WP16-CAD-CONTACT')
    # Installed-workbench solve, exterior-face contour, original geometry and
    # immutable receipt survive portable save/reopen without running the mesher.
    session=Session.from_cad(folder/'cad-session',receipt,job.brep)
    session.options={**review.DEFAULT_SETTINGS,'mode':'steady'}
    native=NativeJob(session,worker);session.job=native;native.start()
    wait(lambda:native.state not in ('queued','running'))
    assert native.state=='succeeded' and session.discretization_view.mesh.FemMesh.FaceCount==len(job.source['facets'])
    session.save(folder/'cad.FCStd',folder/'cad.fcst');session.close();App.closeDocument(session.doc.Name)
    session=Session.open(folder/'cad.fcst',folder/'cad-reopened')
    assert session.thermal_input==value and session.result is not None
    assert session.objects[identifier].Shape.isValid()
    session.close();App.closeDocument(session.doc.Name)
    passed('WP16-CAD-PERSISTENCE')
    import FreeCADGui as Gui
    from PySide6 import QtCore,QtWidgets,QtTest
    from fcst_host.cad_dialog import open_selected
    from fcst_host.tasks import active_editor
    from fcst_host import workbench
    App.setActiveDocument(doc.Name);Gui.Selection.clearSelection();Gui.Selection.addSelection(solid)
    dialog=open_selected();dialog.findChild(QtWidgets.QDoubleSpinBox,'FCSTCad_size').setValue(.5)
    assert active_editor() is dialog and dialog.isWindow()
    assert dialog.findChild(QtWidgets.QDoubleSpinBox,'FCSTCad_size').height()>=30
    assert not dialog.findChildren(QtWidgets.QPlainTextEdit)
    dialog.pages.setCurrentIndex(1)
    dialog.conditions.add_button.click()
    card_row=dialog.conditions.rows[0]
    dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()
    assert dialog.job is None and active_editor() is dialog and dialog.isVisible()
    before_mesh={obj.Name for obj in doc.Objects}
    for kind,key,unit in [('Temperature','temperature','K'),('Total power','total_power','W'),
                          ('Surface flux','surface_flux','W/m2')]:
        card_row.kind.setCurrentText(kind)
        card_row.fields[key].setText('300')
        assert card_row.value()==dict(kind=key,face_ref='Face1',value=dict(value=300,unit=unit))
    card_row.kind.setCurrentText('Convection')
    card_row.fields['ambient'].setText('290')
    card_row.fields['coefficient'].setText('8')
    assert card_row.value()['ambient_temperature']==dict(value=290,unit='K')
    next(b for b in dialog.conditions.findChildren(QtWidgets.QPushButton) if b.text()=='Remove').click()
    assert dialog.conditions.value()==[]
    dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok).click()
    job=dialog.job
    assert job.state=='running' and dialog.isVisible()
    dialog.close()
    wait(lambda:job.notified)
    assert job.state=='cancelled' and active_editor() is None and App.ActiveDocument==doc
    assert {obj.Name for obj in doc.Objects}==before_mesh
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(solid)
    dialog=open_selected()
    dialog.findChild(QtWidgets.QDoubleSpinBox,'FCSTCad_size').setValue(.5)
    row=dialog.conditions.add()
    row.kind.setCurrentText('Contact between faces')
    row.face.setCurrentIndex(row.face.findData(left['ref']))
    row.other.setCurrentIndex(row.other.findData(right['ref']))
    for field in ('area_m2','minimum_temperature_K','maximum_temperature_K','maximum_power_W','calibration_id'):
        row.fields[field].setText(str(contact[field]))
    row.fields['coefficient'].setText(str(contact['coefficient_SI']))
    assert row.value()=={**contact,'from_face_ref':left['ref'],'to_face_ref':right['ref']}
    outcome=[];dialog.finished.connect(outcome.append)
    ticks=[];timer=QtCore.QTimer();timer.timeout.connect(lambda:ticks.append(True));timer.start(1)
    button=dialog.findChild(QtWidgets.QDialogButtonBox).button(QtWidgets.QDialogButtonBox.Ok)
    wait(lambda:button.visibleRegion().contains(button.rect().center()))
    assert button.isVisible() and button.isEnabled()
    QtTest.QTest.mouseClick(button,QtCore.Qt.LeftButton)
    wait(lambda:bool(outcome) or dialog.job is None);timer.stop()
    assert outcome==[QtWidgets.QDialog.Accepted] and ticks
    created=workbench.current();assert len(created.thermal_input['spatial']['contacts']) == 1
    created.close();App.closeDocument(created.doc.Name);App.closeDocument(doc.Name)
    passed('WP16-CAD-COMMAND')
    check_subdivision(folder,wait,worker)
    passed('SUB-1c')
    check_curves(folder)
    passed('SUB-2-host')
    check_regions(folder)
    passed('SUB-3a')
    check_mixed(folder,wait,worker)
    passed('SUB-3-host')


def check_subdivision(folder,wait,worker):
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    from PySide6 import QtWidgets
    from fcst_host import workbench
    from fcst_host.controller import Session
    from fcst_host.subdivision import from_shape,open_dialog
    from fcst_host.tasks import active_editor
    from fcst_host.widgets import NativeJob
    assert from_shape(Part.makePlane(400,300))['kind']=='plate'
    assert from_shape(Part.makeCylinder(20,60))['mode']=='lumped'
    assert from_shape(Part.makeLine(App.Vector(),App.Vector(0,0,100)))['kind']=='rod'
    doc=App.newDocument('SubdivisionSource')
    body=doc.addObject('PartDesign::Feature','Block')
    body.Shape=Part.makeBox(400,300,200)
    body.Placement=App.Placement(App.Vector(100,200,300),App.Rotation(App.Vector(0,0,1),90))
    doc.recompute()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(body)
    trial=open_dialog()
    trial.mode.setCurrentText('Automatic FEM')
    trial.ok.click()
    mesh=active_editor()
    assert mesh.objectName()=='FCSTCadMesher' and mesh.isWindow()
    mesh.reject()
    assert active_editor() is None and App.ActiveDocument==doc
    dialog=open_dialog()
    assert active_editor() is dialog and dialog.isWindow()
    assert dialog.axes[0][1].height()>=30 and dialog.axes[0][2].height()>=30
    assert dialog.kind.currentText()=='brick' and dialog.mode.currentText()=='Manual'
    for row,count in zip(dialog.axes,[4,3,2]):
        row[2].setValue(count)
    assert dialog.preview.view['physical_nodes']==24 and len(dialog.preview.view['links'])==46
    other=App.newDocument('OtherSource')
    assert dialog.isHidden() and active_editor() is None
    App.setActiveDocument(doc.Name)
    assert active_editor() is dialog and dialog.isVisible()
    assert dialog.preview.isVisible() and dialog.preview.view['physical_nodes']==24
    App.closeDocument(other.Name)
    dialog.ends.setChecked(True)
    assert dialog.preview.view['reservoirs']==2
    QtWidgets.QApplication.processEvents()
    dialog.ok.click()
    session=dialog.session
    assert session is not None,dialog.status.text()
    key=dialog.base['object_id']
    assert session.subdivisions[key]['counts']==[4,3,2]
    node=dialog.preview.view['points'][0]['id']
    assert (session.objects[node].Shape.CenterOfMass-App.Vector(50,250,350)).Length<1e-6
    session.options['mode']='steady'
    job=NativeJob(session,worker)
    session.job=job
    job.start()
    wait(lambda:job.state not in ('queued','running'))
    assert job.state=='succeeded' and session.result is not None
    session.show_sample(0,node)
    index=session.result['node_ids'].index(node)
    assert abs(session.result['samples'][0]['temperature_K'][index]-312.5)<1e-6
    session.save(folder/'manual.FCStd',folder/'manual.fcst')
    session.close()
    App.closeDocument(session.doc.Name)
    session=Session.open(folder/'manual.fcst',folder/'manual-reopen')
    panel=workbench.show(session)
    panel.select_entity(node)
    assert session.result is not None
    dialog=open_dialog()
    assert dialog.editing and dialog.preview.view['physical_nodes']==24
    dialog.axes[0][2].setValue(5)
    assert dialog.preview.view['physical_nodes']==30
    dialog.reject()
    assert session.store.snapshot()['revision']==1 and session.result is not None
    dialog=open_dialog()
    dialog.axes[0][2].setValue(5)
    dialog.ok.click()
    assert session.result is None and session.subdivisions[key]['counts']==[5,3,2]
    session.undo()
    assert session.subdivisions[key]['counts']==[4,3,2]
    session.close()
    App.closeDocument(session.doc.Name)
    App.closeDocument(doc.Name)


def check_curves(folder):
    import FreeCAD as App
    import math
    from fcst_app import subdivision as fd
    from fcst_host.controller import Session
    from fcst_host.subdivision import open_dialog, shapes
    from PySide6 import QtWidgets

    from fcst_host import workbench
    workbench.show(Session.create(folder/'curve-project'))
    dialog=open_dialog(new=True)
    dialog.kind.setCurrentText('disk')
    for row,length,count in zip(dialog.axes,[.1,.4,.01],[2,4,1]):
        row[1].setValue(length)
        row[2].setValue(count)
    dialog.tabs.setCurrentIndex(2)
    cuts=dialog.options.cuts[0]
    cuts.custom.click()
    cuts.table.item(0,1).setText('0')
    assert not dialog.ok.isEnabled()
    cuts.table.item(0,1).setText('0.25')
    dialog.options.enabled.click()
    dialog.options.name.setText('Disk')
    dialog.options.start.setValue(41)
    dialog.options.order.setCurrentIndex(1)
    assert dialog.request()['numbering']==dict(submodel='Disk',start=41,order=[1,0])
    dialog.resize(660,510)
    dialog.findChild(QtWidgets.QSplitter).setSizes([280,330])
    QtWidgets.QApplication.processEvents()
    assert dialog.tabs.picker.isVisible() and dialog.tabs.bar.isHidden()
    dialog.tabs.picker.setCurrentIndex(3)
    assert dialog.tabs.stack.currentIndex()==3
    patch=dialog.incident.add()
    patch.amount.setText('8')
    assert dialog.request()['incident']==[dict(source='surface',face='surface',bounds=[[0,1],[0,1]],power_W=8)]
    next(b for b in dialog.incident.findChildren(QtWidgets.QPushButton) if b.text()=='Remove').click()
    dialog.tabs.setCurrentIndex(2)
    dialog.resize(1080,620)
    dialog.findChild(QtWidgets.QSplitter).setSizes([650,370])
    QtWidgets.QApplication.processEvents()
    assert dialog.tabs.bar.isVisible() and dialog.tabs.bar.sizeHint().width()<=dialog.tabs.width()
    QtWidgets.QApplication.processEvents()
    view=dialog.preview.view
    assert '0.075, 0.225' in dialog.widths.toPlainText() and 'rad' in dialog.widths.toPlainText()
    assert view and view['points'][1]['number']==45 and len(view['links'])==12,dialog.status.text()
    dialog.ok.click()
    session=dialog.session
    assert session and view['object_id'] in session.subdivisions,dialog.status.text()
    assert abs(session.objects[view['object_id']].Shape.Area-150000*math.pi)<1e-6
    session.save(folder/'curves.FCStd',folder/'curves.fcst')
    session.close()
    App.closeDocument(session.doc.Name)
    session=Session.open(folder/'curves.fcst',folder/'curves-reopen')
    assert session.objects[view['points'][1]['id']].FCSTData.find('Disk.45')>=0
    session.close()
    App.closeDocument(session.doc.Name)
    for kind,dims,counts in [('sphere',[1,.01],[2,4]),('cone',[1,2,.01],[4,2]),
                             ('cylinder_shell',[1,2,.01],[4,2]),('cylinder',[0,1,2],[2,4,1])]:
        r=fd.recipe(kind,dims,counts)
        view=fd.generate(r)[1]
        regions=list(shapes(r,view))
        assert len(regions)==8 and all(shape.isValid() for _,shape,_ in regions)


def check_regions(folder):
    import FreeCAD as App
    import Part
    from fcst_app import assembly
    from fcst_host import workbench
    from fcst_host.controller import Session
    import FreeCADGui as Gui
    from fcst_host.tasks import active_editor
    from fcst_host.regions import open_regions, capture, reconcile, regions
    from fcst_app.persistence import PersistenceError
    def fails(fn,code):
        try:fn()
        except PersistenceError as error:assert code in str(error),error
        else:raise AssertionError(code)
    origin=App.Vector()
    pieces=[Part.makeBox(100,100,100,p) for p in (origin,App.Vector(100,0,0),App.Vector(0,100,0))]
    body=pieces[0].fuse(pieces[1]).fuse(pieces[2]).removeSplitter()
    fails(lambda:capture(body,pieces[:2]),'gap')
    fails(lambda:capture(body,[pieces[0],pieces[0],pieces[1]]),'overlap')
    fails(lambda:capture(body,[body.Faces[0]]),'solid_required')
    fails(lambda:capture(body,pieces[:2]+[Part.makeBox(100,100,100,App.Vector(100,100,0))]),'outside')
    faces=Part.makeCompound([Part.makePlane(100,100),Part.makePlane(100,100,App.Vector(100,0,0))])
    shell=capture(faces)
    assert reconcile(shell,Part.makeCompound(list(reversed(faces.Faces))))==[1,0]
    split=Part.makeCompound([Part.makePlane(50,100),Part.makePlane(50,100,App.Vector(50,0,0)),faces.Faces[1]])
    fails(lambda:reconcile(shell,split),'reassignment')
    _,grids=regions(shell,[('one',[]),('one',[])])
    assert len(grids)==1 and abs(grids[0]['lengths_m'][0]-.02)<1e-12
    _,grids=regions(capture(body,pieces),[('a',[2,2,2]),('b',[]),('c',[])])
    assert grids[0]['kind']=='brick'
    session=Session.create(folder/'regions')
    workbench.show(session)
    selection=[]
    with session.projection():
        for shape in [body]+pieces:
            obj=session.doc.addObject('PartDesign::Feature','Piece')
            obj.Shape=shape
            selection.append(obj)
        session.doc.recompute()
    Gui.Selection.clearSelection()
    for obj in selection:
        Gui.Selection.addSelection(obj)
    dialog=open_regions()
    assert active_editor() is dialog and dialog.isWindow()
    dialog.measure(False)
    assert dialog.table.rowCount()==3,dialog.status.text()
    dialog.group()
    assert 'conductance_required' in dialog.status.text(),dialog.status.text()
    assert dialog.grids.rowCount()==3 and dialog.links.rowCount()==0
    from PySide6 import QtCore, QtWidgets
    from fcst_host.subdivision import SubdivisionDialog
    revision=session.store.snapshot()['revision']
    dialog.grids.selectRow(0)
    def modify_grid():
        child=dialog.findChild(SubdivisionDialog)
        child.values['temperature_K'].setValue(305)
        child.ok.click()
        if child.isVisible():
            child.reject()
    QtCore.QTimer.singleShot(50,modify_grid)
    dialog.edit_grid()
    assert dialog.doc['grids'][0]['temperature_K']==305
    assert session.store.snapshot()['revision']==revision
    for index in (1,2):
        dialog.right.setCurrentIndex(index)
        dialog.link()
    assert dialog.commit_button.isEnabled(),dialog.status.text()
    assert dialog.links.rowCount()==2
    dialog.links.setCurrentCell(1,0)
    dialog.change_link(True)
    assert not dialog.commit_button.isEnabled() and dialog.links.rowCount()==1
    dialog.right.setCurrentIndex(2)
    dialog.link()
    assert dialog.commit_button.isEnabled() and dialog.links.rowCount()==2
    dialog.commit()
    assert session.assembly,dialog.status.text()
    nodes=[e for e in session.store.snapshot()['entities'] if e['kind']=='node']
    assert len(nodes)==3 and abs(sum(e['capacity']['value'] for e in nodes)-7290)<1e-7
    assert abs(sum(session.objects[e['id']].Shape.Volume for e in nodes)-3e6)<1e-6
    session.save(folder/'regions.FCStd',folder/'regions.fcst')
    session.close()
    App.closeDocument(session.doc.Name)
    session=Session.open(folder/'regions.fcst',folder/'regions-reopen')
    assert session.assembly and all(session.objects[e['id']].Shape.isValid() for e in nodes)
    session.close()
    App.closeDocument(session.doc.Name)


def check_mixed(folder,wait,worker):
    import os
    from pathlib import Path
    import FreeCAD as App
    from fcst_host import workbench
    from fcst_host.controller import Session
    from fcst_host.widgets import NativeJob
    from fcst_host.tasks import active_editor
    from fcst_host.regions import open_regions
    from fcst_app.subdivision import generate
    from fcst_app.persistence import PersistenceError
    namespace={}
    path=Path(os.environ['FCST_HOST_ROOT'])/'tests/assembly_fixture.py'
    exec(compile(path.read_text(encoding='utf-8'),'assembly_fixture.py','exec'),namespace)
    value,_,doc=namespace['fixture']()
    session=Session.create(folder/'mixed',thermal_input=value)
    workbench.show(session)
    dialog=open_regions()
    assert active_editor() is dialog and dialog.isWindow()
    from PySide6 import QtCore, QtWidgets
    from fcst_host.forms import Records
    from fcst_host.tasks import Editor
    dialog.doc=doc
    dialog.write()
    dialog.links.setCurrentCell(1,0)
    def accept_weights():
        window=dialog.findChild(Editor)
        rows=window.findChild(Records)
        rows.rows[0].weight.setText('0.25')
        buttons=window.findChild(QtWidgets.QDialogButtonBox)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).click()
        if window.isVisible():
            rows.rows[0].weight.setText('0.5')
            buttons.button(QtWidgets.QDialogButtonBox.Ok).click()
        if window.isVisible():
            window.reject()
    QtCore.QTimer.singleShot(50,accept_weights)
    dialog.weighted(dialog.right)
    assert dialog.right.currentText()=='Weighted port (2 points)'
    assert dialog.right.currentData()==doc['links'][1]['b']
    dialog.change_link(False)
    assert dialog.commit_button.isEnabled(),dialog.status.text()
    dialog.commit()
    assert session.assembly,dialog.status.text()
    session.options['mode']='steady'
    job=NativeJob(session,worker)
    session.job=job
    job.start()
    wait(lambda:job.state not in ('queued','running'))
    assert job.state=='succeeded' and session.result is not None
    ids=[p['id'] for r in doc['grids'] for p in generate(r)[1]['points']]
    ids.extend(p['node_id'] for p in value['spatial']['points'])
    for node,expected in zip(ids,[327,321,315,306,300,306,300]):
        session.panel.select_entity(node)
        assert session.panel.selected==node and abs(session.panel.history.points[0][1]-expected)<1e-7
    temperatures=list(session.discretization_view.result.Temperature)
    assert len(temperatures)==4 and all(abs(t-e)<1e-7 for t,e in zip(temperatures,[306,300,306,300]))
    session.save(folder/'mixed.FCStd',folder/'mixed.fcst')
    session.close()
    App.closeDocument(session.doc.Name)
    session=Session.open(folder/'mixed.fcst',folder/'mixed-reopen')
    assert session.result and abs(session.show_sample(0,ids[0])['history'][0][1]-327)<1e-7
    previous=session.result_id
    doc['grids'][1]['counts']=[4,1]
    session.assemble(doc,1)
    assert session.result is None and session.thermal_input['model']['revision']==2
    try:session.load_result(previous)
    except PersistenceError as error:assert 'stale' in str(error)
    else:raise AssertionError('stale_result')
    session.undo()
    assert session.assembly['grids'][1]['counts']==[2,1]
    session.close()
    App.closeDocument(session.doc.Name)
