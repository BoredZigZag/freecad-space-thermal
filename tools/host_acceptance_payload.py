# SPDX-License-Identifier: LGPL-2.1-or-later
"""Run by a generated local macro, inside the pinned GUI with an active Qt loop."""
import json
import os
from pathlib import Path
import sys
import traceback

from PySide6 import QtCore, QtGui, QtWidgets, QtTest
import FreeCAD as App
import FreeCADGui as Gui
import Part

folder=Path(os.environ['FCST_HOST_OUTPUT'])


def rgb_planes(image):
    """Compare every pixel in one RGBA8888 buffer, including high-DPI grabs."""
    import numpy as np
    rgba = image.convertToFormat(QtGui.QImage.Format_RGBA8888)
    pixels = np.frombuffer(rgba.constBits(), dtype=np.uint8).reshape(rgba.height(), rgba.width(), 4)
    # Own the returned bytes after the temporary QImage is destroyed.
    return pixels[:, :, :3].copy().transpose(2, 0, 1)


if 'FCST_HOST_RELEASE_RUNTIME' in os.environ:
    sys.dont_write_bytecode=True
    sys.path.insert(0,os.environ['FCST_HOST_RELEASE_RUNTIME'])
sys.path.insert(0,os.environ['FCST_HOST_ADDON'])


def main():
    from copy import deepcopy
    import threading
    import time
    import math
    from fcst_contracts import loads, read, normalize
    from fcst_app.persistence import Package, PersistenceError, semantic_hash
    from fcst_app.store import ProjectStore
    from fcst_app import fem_adapter
    from fcst_host import review, workbench
    from fcst_host.controller import Session
    from fcst_host.widgets import EntityEditor, NativeJob, SettingsEditor
    from fcst_host.spatial import SpatialView
    cases=[]
    def mark(phase):
        (folder/'stage.json').write_text(json.dumps(dict(phase=phase)))
    def passed(case):
        cases.append(dict(id=case,status='passed'))
        (folder/'progress.json').write_text(json.dumps(cases))
    def wait(predicate,seconds=30):
        deadline=time.monotonic()+seconds
        while not predicate():
            QtWidgets.QApplication.processEvents(); QtTest.QTest.qWait(10)
            assert time.monotonic()<deadline,'host_deadline'
    def rejects(call,code):
        try: call()
        except PersistenceError as e: assert e.code==code
        else: raise AssertionError('missing_rejection')
    assert list(App.Version()[:3])==['1','1','4'] and sys.version_info[:2]==(3,11)
    workbench.register(); Gui.activateWorkbench('FCSTWorkbench')
    session=Session.create(folder/'model',review.example_model())
    panel=workbench.show(session); panel.worker=os.environ['FCST_HOST_WORKER']
    Gui.getMainWindow().resize(1280,900); Gui.getMainWindow().show()
    assert session.root.TypeId=='Fem::FemAnalysis'
    assert len(session.objects)==4
    passed('FEM-REUSE-001')
    original=session.store.snapshot(); node=deepcopy(original['entities'][1]); node['temperature']=dict(value=36.85,unit='degC')
    with ProjectStore.create(folder/'standalone.db',original) as standalone:
        actual=session.edit(node)
        expected=review.change(standalone,node,expected_revision=0)
        assert actual==expected
    session.undo(); assert semantic_hash(session.store.snapshot())==semantic_hash(original)
    for temperature in (315,320):
        entity=deepcopy(session.store.snapshot()['entities'][1]);entity['temperature']=dict(value=temperature,unit='K')
        session.edit(entity)
    session.save(folder/'undo-history.FCStd',folder/'undo-history.fcst')
    undo_session=Session.open(folder/'undo-history.fcst',folder/'undo-history-reopened')
    for temperature in (315,310):
        undo_session.undo()
        assert next(e for e in undo_session.store.snapshot()['entities'] if e['id']==review.uid(4))['temperature']['value']==temperature
    rejects(undo_session.undo,'unknown_revision')
    undo_session.close();App.closeDocument(undo_session.doc.Name);App.setActiveDocument(session.doc.Name)
    session.undo();session.undo()
    assert semantic_hash(session.store.snapshot())==semantic_hash(original)
    passed('HOST-UNDO-HISTORY')
    session.save(folder/'saved.FCStd',folder/'saved.fcst')
    assert session.store.state()['host']['dirty'] is False
    assert Package.open(folder/'saved.fcst').model==session.store.snapshot()
    passed('FEM-REUSE-002')
    # Every required editor kind is instantiated from its exact frozen schema.
    templates=json.loads((Path(os.environ['FCST_HOST_ADDON'])/'fcst_host/templates.json').read_bytes())
    for kind in ('node','face','facet','material','optics','conductor','load','environment','case'):
        editor=EntityEditor(session,templates[kind],panel)
        assert editor.value()==templates[kind]
        assert not editor.findChildren(QtWidgets.QPlainTextEdit)
        editor.close()
    panel.select_entity(original['entities'][1]['id'])
    from fcst_host.tasks import active_editor
    Gui.runCommand('FCST_Edit')
    editor=active_editor()
    assert isinstance(editor,EntityEditor) and editor.isVisible() and editor.isWindow() and not editor.isModal()
    before_invalid=session.store.snapshot()['revision']
    editor.fields['temperature'][1].setText('-1'); editor.fields['temperature'][2].setCurrentText('K')
    editor.commit(); assert editor.error.text() and session.store.snapshot()['revision']==before_invalid
    assert editor.fields['temperature'][1].height()>=30
    assert editor.width()>=540 and editor.height()>=400
    Gui.activateWorkbench('PartWorkbench')
    assert editor.isHidden()
    Gui.activateWorkbench('FCSTWorkbench')
    Gui.runCommand('FCST_Settings')
    assert active_editor() is editor and editor.isVisible()
    assert editor.fields['temperature'][1].text()=='-1' and editor.error.text()
    editor.fields['temperature'][1].setText('36.85'); editor.fields['temperature'][2].setCurrentText('degC')
    editor.commit(); assert editor.result()==QtWidgets.QDialog.Accepted
    node=next(e for e in session.store.snapshot()['entities'] if e['id']==review.uid(4))
    assert abs(normalize(node)['temperature']['value']-310)<1e-12
    assert active_editor() is None
    Gui.runCommand('FCST_Edit')
    trial=active_editor()
    trial.fields['temperature'][1].setText('12')
    revision=session.store.snapshot()['revision']
    QtTest.QTest.keyClick(trial,QtCore.Qt.Key_Escape)
    assert active_editor() is None and session.store.snapshot()['revision']==revision
    Gui.runCommand('FCST_Settings')
    options=active_editor()
    assert isinstance(options,SettingsEditor) and options.isWindow()
    options.fields['samples'].setText('21'); options.commit()
    assert options.result()==QtWidgets.QDialog.Accepted
    passed('HOST-EDITORS')
    load=dict(id=review.uid(9),kind='load',node_id=review.uid(4),power=dict(value=2000,unit='mW'))
    session.edit(load)
    assert next(e for e in session.store.snapshot()['entities'] if e['id']==review.uid(9))['power']==dict(value=2,unit='W')
    session.undo()
    passed('FEM-REUSE-004')
    panel.refresh(); panel.select_entity(review.uid(5))
    assert panel.selected==review.uid(5) and Gui.Selection.getSelection()[0].FCSTEntityId==review.uid(5)
    Gui.Selection.clearSelection(); Gui.Selection.addSelection(session.objects[review.uid(4)])
    assert panel.selected==review.uid(4)
    passed('HOST-SELECTION')
    from fcst_host.ribbon import AREAS
    ribbon=workbench.RIBBON
    window=Gui.getMainWindow()
    assert window.dockWidgetArea(panel)==QtCore.Qt.LeftDockWidgetArea
    assert panel.widget() is panel.tree and panel.tree.columnCount()==1
    assert not any(w.objectName().startswith('FCST') and window.dockWidgetArea(w)==QtCore.Qt.BottomDockWidgetArea
                   for w in window.findChildren(QtWidgets.QDockWidget))
    assert not any(w.isVisible() for w in panel.windows.values())
    assert panel.assignments.rowCount()==0
    assert ribbon.isVisible() and ribbon.tabs.count()==5
    assert set(ribbon.actions_by_id)==set(ribbon.commands)
    for name,action in ribbon.actions_by_id.items():
        assert action.text() and not action.icon().pixmap(20,20).isNull(),name
        assert Path(ribbon.commands[name].GetResources()['Pixmap']).is_file()
    camera=Gui.activeDocument().activeView().getCamera()
    prior=session.store.snapshot()['revision'],session.case_id,panel.selected
    for index,(title,_,primary,extra) in enumerate(AREAS):
        ribbon.tabs.setCurrentIndex(index)
        page=ribbon.pages.currentWidget()
        assert ribbon.tabs.tabText(index).replace('&&','&')==title and index==ribbon.pages.currentIndex()
        for command in primary:
            button=page.findChild(QtWidgets.QToolButton,'FCSTPrimary_'+command)
            assert button.accessibleName() and button.defaultAction()==ribbon.actions_by_id[command]
        menu=page.findChild(QtWidgets.QToolButton,'FCSTMoreMenu').menu()
        assert menu.actions()==[ribbon.actions_by_id[name] for name in extra]
    assert prior==(session.store.snapshot()['revision'],session.case_id,panel.selected)
    assert camera==Gui.activeDocument().activeView().getCamera()
    ribbon.actions_by_id['Assignments'].trigger()
    mappings=panel.windows['Assignments']
    assert mappings.isVisible() and mappings.isWindow() and panel.assignments.rowCount()==len(original['entities'])
    mappings.close()
    ribbon.actions_by_id['Cases'].trigger()
    manager=panel.windows['Cases']
    assert manager.isWindow() and not manager.isModal() and not mappings.isVisible()
    assert panel.case_table.isVisible()
    QtTest.QTest.mouseClick(panel.run,QtCore.Qt.LeftButton)
    wait(lambda:session.job is not None and session.job.state not in ('queued','running'))
    assert session.job.state=='succeeded',session.job.state
    result=session.result; assert len(result['samples'])==21
    assert abs(result['samples'][-1]['temperature_K'][0]-(298+12*math.exp(-20/3)))<.01
    assert abs(result['samples'][-1]['run_energy']['defect_J'])<1e-7
    assert panel.progress.value()==1 and 'CURRENT' in panel.status.text()
    panel.time.setValue(10); panel.unit.setCurrentText('degC')
    assert panel.history.points==review.display(result,10,review.uid(4),'degC')['history']
    assert panel.budget.pending
    ribbon.actions_by_id['Budget'].trigger()
    results=panel.windows['Results']
    assert panel.budget.isVisible() and results.isWindow() and manager.isVisible()
    flow=panel.budget
    flow.quantity.setCurrentText('Conductive in')
    powers=result['samples'][10]['conductive_in_W']
    assert len(flow.model.rows)==len(result['node_ids'])
    for identifier,label,values in flow.model.rows:
        assert identifier not in label and values[0]==powers[result['node_ids'].index(identifier)]
    flow.search.setText(flow.model.rows[0][1])
    assert len(flow.model.rows)==1
    flow.search.clear()
    flow.quantity.setCurrentText('Conductor power')
    assert '→' in flow.model.rows[0][1] and flow.model.rows[0][0]==review.uid(7)
    flow.quantity.setCurrentText('Residual')
    for identifier,_,values in flow.model.rows:
        assert values[0]==result['samples'][10]['residual_W'][result['native']['equation_node_ids'].index(identifier)]
    results.close()
    assert results.isHidden() and manager.isVisible()
    ribbon.actions_by_id['Budget'].trigger()
    assert panel.budget.isVisible()
    assert panel.time.value()==10 and panel.unit.currentText()=='degC'
    assert panel.sample_label.text()==format(result['samples'][10]['time_s'],'.6g')+' s'
    assert session.store.snapshot()['revision']==prior[0] and panel.selected==prior[2]
    ribbon.actions_by_id['History'].trigger()
    assert panel.history.isVisible()
    manager.close()
    Gui.activateWorkbench('PartWorkbench')
    assert ribbon.isHidden() and panel.isHidden() and results.isHidden()
    Gui.activateWorkbench('FCSTWorkbench')
    assert ribbon.isVisible() and panel.isVisible() and results.isVisible()
    assert not manager.isVisible() and not mappings.isVisible() and panel.time.value()==10
    passed('HOST-SOLVE')
    session.save(folder/'solved.FCStd',folder/'solved.fcst')
    reopened=Session.open(folder/'solved.fcst',folder/'reopened')
    assert reopened.result is not None and reopened.result['samples']==result['samples']
    reopened.close(); App.closeDocument(reopened.doc.Name)
    App.setActiveDocument(session.doc.Name)
    job=NativeJob(session,panel.worker); session.job=job
    job.changed.connect(panel.job_changed); panel.job_changed(job.state); job.start()
    panel.open_task('Cases')
    manager.close()
    assert job.state in ('queued','running')
    ribbon.actions_by_id['Cases'].trigger()
    assert panel.cancel.isVisible() and panel.cancel.isEnabled() and panel.progress.isVisible()
    cancellation_started=time.perf_counter()
    QtTest.QTest.mouseClick(panel.cancel,QtCore.Qt.LeftButton)
    cancellation_acknowledgement=time.perf_counter()-cancellation_started
    assert job.state=='cancelled'
    wait(lambda:job.process.state()==QtCore.QProcess.NotRunning)
    assert job.state=='cancelled'
    manager.close()
    assert panel.history.isVisible()
    passed('HOST-CANCEL')
    race=NativeJob(session,panel.worker);session.job=race;race.start()
    changed=deepcopy(session.store.snapshot()['entities'][1]);changed['capacity']=dict(value=4,unit='J/K')
    session.edit(changed)
    wait(lambda:race.state not in ('queued','running'))
    assert race.state=='rejected' and session.result is None
    session.undo()
    passed('HOST-ASYNC-RACE')
    def interrupted(point):
        if point=='host_replace': raise RuntimeError('synthetic_interruption')
    try: session.save(folder/'interrupted.FCStd',folder/'interrupted.fcst',fault=interrupted)
    except RuntimeError: pass
    else: raise AssertionError('missing_save_fault')
    assert session.store.state()['host']['dirty']
    session.save(folder/'recovered.FCStd',folder/'recovered.fcst')
    assert not session.store.state()['host']['dirty']
    passed('HOST-SAVE-RECOVERY')
    box=session.doc.addObject('PartDesign::Feature','OwnedBox'); box.Shape=Part.makeBox(10,20,30)
    session.bind(review.uid(4),box,'Face1'); assert not session.check_bindings()
    bound=session.objects[review.uid(4)].FCSTAttachment[0]
    bound.Shape=Part.makeBox(11,20,30)
    assert review.uid(4) in session.check_bindings()
    assert session.objects[review.uid(4)].FCSTAttachmentState=='invalid / reassign'
    rejects(lambda:session.load_result(session.result_id),'attachment_reassignment_required')
    original_bound=bound.Shape.copy()
    for changed_shape in (Part.makeBox(12,20,30),original_bound.cut(Part.makeBox(5,20,30)),
                          original_bound.fuse(Part.makeBox(10,20,30,App.Vector(10,0,0))),
                          Part.makeCompound(list(reversed(original_bound.Faces))),Part.Shape()):
        bound.Shape=changed_shape
        assert review.uid(4) in session.check_bindings()
    session.doc.removeObject(box.Name)
    passed('HOST-TOPOLOGY')
    failures=[]
    def wrong_thread():
        try: session.project()
        except PersistenceError as e: failures.append(e.code)
    thread=threading.Thread(target=wrong_thread); thread.start(); thread.join()
    assert failures==['host_thread']
    passed('HOST-THREAD')
    # Build a reference model through workbench commands and editor controls only.
    Gui.runCommand('FCST_New')
    built=workbench.current(); built.panel.worker=panel.worker
    assert panel.isHidden() and results.isHidden() and built.panel.tree.isVisible()
    assert workbench.RIBBON is ribbon
    passed('HOST-COMPACT-RIBBON')
    def add(kind,changes=None):
        Gui.runCommand('FCST_Add_'+kind)
        dialogs=[w for w in window.findChildren(EntityEditor) if w.isVisible()]
        assert len(dialogs)==1
        dialog=dialogs[0]
        assert dialog is active_editor() and dialog.isWindow()
        if changes: changes(dialog)
        identifier=dialog.entity['id']; dialog.commit()
        assert dialog.result()==QtWidgets.QDialog.Accepted,dialog.error.text()
        QtWidgets.QApplication.processEvents()
        return identifier
    submodel_id=add('submodel')
    def reservoir(d):
        d.fields['classification'][1].setCurrentText('prescribed')
        d.fields['capacity'][1].setText('0')
    reservoir_id=add('node',reservoir)
    free_id=add('node')
    add('conductor')
    def heating(d):
        d.fields['node_id'][1].setCurrentText(free_id)
        d.fields['power'][1].setText('2');d.fields['power'][2].setCurrentText('W')
    add('load',heating)
    controls=SettingsEditor(built,built.panel);controls.fields['mode'].setCurrentText('steady');controls.commit()
    assert controls.result()==QtWidgets.QDialog.Accepted
    built.panel.open_task('Cases')
    QtTest.QTest.mouseClick(built.panel.run,QtCore.Qt.LeftButton)
    wait(lambda:built.job is not None and built.job.state not in ('queued','running'))
    assert built.job.state=='succeeded',built.job.state
    values=dict(zip(built.result['node_ids'],built.result['samples'][0]['temperature_K']))
    assert values[reservoir_id]==300 and abs(values[free_id]-301)<1e-7
    # Capture actual selected CAD; reopening reconstructs its signed face from BREP.
    owned=built.doc.addObject('PartDesign::Feature','SyntheticPanel');owned.Shape=Part.makeBox(1000,1000,20)
    Gui.Selection.clearSelection();Gui.Selection.addSelection(owned,'Face1')
    Gui.runCommand('FCST_Surface')
    faces=[e for e in built.store.snapshot()['entities'] if e['kind']=='face'];assert len(faces)==1,built.panel.status.text()
    assert built.objects[faces[0]['id']].FCSTAttachmentState=='assigned'
    geometry=next(e for e in built.store.snapshot()['entities'] if e['id']==faces[0]['geometry_id'])
    frame=next(e for e in built.store.snapshot()['entities'] if e['id']==geometry['frame_id'])
    frame_editor=EntityEditor(built,frame,built.panel)
    origin=frame_editor.fields['origin'][1]
    for field,value,unit in zip(origin.parts,[2,0,0],['m','mm','m']):
        field.scalar.setText(str(value))
        field.unit.setCurrentText(unit)
    for row,values in zip(frame_editor.fields['rotation'][1].cells,[[0,-1,0],[1,0,0],[0,0,1]]):
        for cell,number in zip(row,values):
            cell.setText(str(number))
    frame_editor.commit();assert frame_editor.result()==QtWidgets.QDialog.Accepted
    body=built.objects[geometry['id']]
    assert abs(body.Shape.BoundBox.XMin-1000)<1e-7
    assert abs(built.objects[faces[0]['id']].Shape.CenterOfMass.x-1500)<1e-7
    built.bind(free_id,body,'Face1');built.panel.refresh()
    Gui.Selection.clearSelection();Gui.Selection.addSelection(body,'Face1')
    assert built.panel.selected==free_id
    assert built.doc.getObject('FCSTMapping_'+free_id.replace('-','')).Shape.Length>1000
    built.panel.open_task('Cases')
    QtTest.QTest.mouseClick(built.panel.run,QtCore.Qt.LeftButton)
    wait(lambda:built.job.state not in ('queued','running'))
    assert built.job.state=='succeeded'
    assert 'Energy defect' in built.panel.budget.summary.text() and ' W' in built.panel.budget.summary.text()
    colors=review.display(built.result,0)['colours'];expected=colors[built.result['node_ids'].index(free_id)]
    assert max(abs(a-b) for a,b in zip(body.ViewObject.DiffuseColor[0],expected))<1e-6
    passed('HOST-FRAME')
    built.save(folder/'built.FCStd',folder/'built.fcst')
    copied=Session.open(folder/'built.fcst',folder/'built-reopened')
    assert copied.options['mode']=='steady' and copied.store.snapshot()==built.store.snapshot()
    assert copied.objects[faces[0]['id']].FCSTAttachmentState=='assigned'
    assert abs(copied.objects[geometry['id']].Shape.BoundBox.XMin-1000)<1e-7
    copied.close();App.closeDocument(copied.doc.Name)
    built.close();App.closeDocument(built.doc.Name);App.setActiveDocument(session.doc.Name)
    passed('HOST-CREATE')
    with ProjectStore.create(folder/'invalid-review.db',review.example_model()) as broken:
        broken.add_artifact(review.uid(100),'evidence','review-settings/invalid.json',
            b'{"sequence":"invalid","options":{},"case_id":null,"bindings":[]}',expected_revision=0)
        broken.save(folder/'invalid-review.fcst')
    before_documents=set(App.listDocuments())
    rejects(lambda:Session.open(folder/'invalid-review.fcst',folder/'invalid-reopen'),'review_configuration')
    assert set(App.listDocuments())==before_documents
    passed('HOST-PACKAGE-RECOVERY')
    # Pinned FEM field path verifies raw vector values and actual contour scalars.
    model=loads((Path(os.environ['FCST_HOST_ROOT'])/'tests/fixtures/contracts/network.json').read_bytes())
    value=loads((Path(os.environ['FCST_HOST_ROOT'])/'tests/fixtures/spatial/solid-surface-rotated.json').read_bytes())
    doc=App.newDocument('FCSTFields')
    mark('fem_create')
    mesh,field=fem_adapter.create(doc,value)
    assert fem_adapter.query(field,value,semantic_hash(model))['heat_flux']==[[-3,2,8]]*4
    # Both setters work; inspect the exact getter limitation without relying on it.
    mark('fem_colour_setter')
    mesh.ViewObject.setNodeColorByScalars(field.NodeNumbers,field.Temperature)
    try: unused=mesh.ViewObject.NodeColor
    except AttributeError as error: assert str(error)=='Not yet implemented'
    else: raise AssertionError('pinned_contour_disposition_changed')
    mark('fem_save_reopen')
    doc.saveAs(str(folder/'fields.FCStd')); App.closeDocument(doc.Name)
    doc=App.openDocument(str(folder/'fields.FCStd'))
    assert fem_adapter.query(doc.FCSTResult,value,semantic_hash(model))['temperature']==[[300],[301],[302],[303]]
    rejects(lambda:fem_adapter.query(doc.FCSTResult,value,'0'*64),'stale_result')
    App.closeDocument(doc.Name)
    field_session=Session.create(folder/'field-session',model)
    mark('field_native_solve')
    field_job=NativeJob(field_session,panel.worker);field_session.job=field_job;field_job.start()
    wait(lambda:field_job.state not in ('queued','running'))
    assert field_job.state=='succeeded' and field_session.result is not None
    network_result_id=field_session.result_id
    mark('spatial_import')
    field_view=field_session.import_field(value)
    assert field_session.result is None and field_session.result_id is None
    field_panel=workbench.show(field_session);field_panel.unit.setCurrentText('degC')
    field_panel.time.setValue(1);field_panel.field_vertex.setCurrentIndex(2)
    assert field_panel.history.points==[(0,302-273.15),(1,302-273.15)]
    assert 'CURRENT' in field_panel.status.text() and 'degC' in field_panel.legend.text()
    mark('spatial_temperature')
    field_view.show('temperature',1);assert field_view.displayed_scalars==[300,301,302,303]
    actual_colours=[list(c) for c in field_view.mesh.ViewObject.NodeColorArray]
    assert len(actual_colours)==4
    for i,rgb in enumerate(actual_colours,1):
        assert max(abs(a-b) for a,b in zip(rgb,field_view.displayed_colours[i]))<1e-6
    mark('spatial_vectors')
    field_view.show('heat_flux',1);assert field_view.result.HeatFlux[0]==App.Vector(-3,2,8)
    mark('spatial_normals');field_view.show('normals')
    mark('spatial_axes');field_view.show('material_axes')
    field_view.show('temperature');Gui.Selection.clearSelection();Gui.activeDocument().activeView().viewAxonometric();Gui.activeDocument().activeView().fitAll();Gui.updateGui()
    mark('spatial_capture')
    Gui.activeDocument().activeView().saveImage(str(folder/'contour.png'),900,650,'Current')
    contour=QtGui.QImage(str(folder/'contour.png'))
    red,green,blue_channel=rgb_planes(contour)
    blue=((blue_channel > red*1.2) & (blue_channel > 70)).sum()
    teal=((green > red*1.2) & (green > 70)).sum()
    assert blue>100 and teal>100,'native_contour_not_coloured'
    field_session.save(folder/'spatial.FCStd',folder/'spatial.fcst')
    mark('multi_document')
    other=App.newDocument('OtherReviewDocument');marker=other.addObject('PartDesign::Feature','UnrelatedMarker');marker.Shape=Part.makeBox(1,2,3)
    other_scene=Gui.getDocument(other.Name).activeView().getSceneGraph()
    field_view.show('normals')
    assert other_scene.findChild(field_view.overlay)==-1 and field_view.scene.findChild(field_view.overlay)>=0
    owner_name=field_session.doc.Name;App.closeDocument(owner_name)
    assert field_session.closed and abs(marker.Shape.Volume-6)<1e-12
    App.closeDocument(other.Name)
    passed('HOST-MULTI-DOCUMENT')
    mark('dataset_restore')
    spatial_reopened=Session.open(folder/'spatial.fcst',folder/'spatial-reopened')
    assert spatial_reopened.spatial_view is not None and spatial_reopened.spatial_view.value==value and spatial_reopened.result is None
    spatial_reopened.load_result(network_result_id)
    assert spatial_reopened.spatial_view is None and spatial_reopened.result is not None
    spatial_reopened.save(folder/'network-selected.FCStd',folder/'network-selected.fcst')
    spatial_reopened.close();App.closeDocument(spatial_reopened.doc.Name)
    network_reopened=Session.open(folder/'network-selected.fcst',folder/'network-selected')
    assert network_reopened.spatial_view is None and network_reopened.result is not None
    network_reopened.close();App.closeDocument(network_reopened.doc.Name)
    passed('FEM-REUSE-005')
    # Exercise real native spatial input, reused FEM mesh APIs, contour and portable reopen.
    from fcst_app.discretization import plate
    value=plate(2,1,topology='quad4',temperature=350)
    positions={p['node_id']:p['position'] for p in value['spatial']['points']}
    for n in value['model']['entities']:
        if n['kind']=='node' and positions[n['id']][0] in (0,1):
            n.update(classification='prescribed',capacity=dict(value=0,unit='J/K'),
                     temperature=dict(value=300+100*positions[n['id']][0],unit='K'))
    spatial_session=Session.create(folder/'native-spatial',thermal_input=value)
    spatial_session.options={**review.DEFAULT_SETTINGS,'mode':'steady'}
    spatial_job=NativeJob(spatial_session,os.environ['FCST_HOST_WORKER']);spatial_session.job=spatial_job;spatial_job.start()
    wait(lambda:spatial_job.state not in ('queued','running'))
    assert spatial_job.state=='succeeded' and spatial_session.discretization_view is not None
    view=spatial_session.discretization_view
    assert view.mesh.FemMesh.FaceCount==2 and view.mesh.FemMesh.NodeCount==6
    for p,t in zip(value['spatial']['points'],view.result.Temperature):assert abs(t-(300+100*p['position'][0]))<1e-8
    node_map={i:p['id'] for i,p in enumerate(value['spatial']['points'],1)}
    element_map={i:c['element_id'] for i,c in enumerate(value['spatial']['cells'],1)}
    extracted=fem_adapter.conduction_input(value,view.mesh.FemMesh,node_map,element_map)
    assert extracted==value
    bad=dict(node_map);bad[1],bad[2]=bad[2],bad[1]
    rejects(lambda:fem_adapter.conduction_input(value,view.mesh.FemMesh,bad,element_map),'host_mesh_connectivity')
    passed('WP16-HOST-MESH')
    spatial_session.save(folder/'native-spatial.FCStd',folder/'native-spatial.fcst')
    spatial_session.close();App.closeDocument(spatial_session.doc.Name)
    spatial_session=Session.open(folder/'native-spatial.fcst',folder/'native-spatial-reopen')
    assert spatial_session.thermal_input==value and spatial_session.discretization_view is not None
    spatial_session.clear_display();assert not spatial_session.discretization_view.mesh.ViewObject.Visibility
    spatial_session.close();App.closeDocument(spatial_session.doc.Name)
    passed('WP16-HOST-SOLVE')
    mark('cad_mesher')
    namespace={}
    exec(compile((Path(os.environ['FCST_HOST_ROOT'])/'tools/cad_acceptance_payload.py').read_text(encoding='utf-8'),
                 'cad_acceptance_payload.py','exec'),namespace)
    namespace['check'](folder,wait,passed,os.environ['FCST_HOST_WORKER'])
    passed('HOST-TASK-WINDOWS')
    session.close();App.closeDocument(session.doc.Name)
    mark('final_render')
    session=Session.open(folder/'solved.fcst',folder/'render-reopened')
    panel=workbench.show(session);panel.select_entity(review.uid(4));panel.time.setValue(10)
    QtWidgets.QApplication.processEvents(); QtTest.QTest.qWait(100)
    panel.open_task('History')
    image=panel.history.grab().toImage()
    assert image.width()>=300 and image.height()>=100
    red,green,blue_channel=rgb_planes(image)
    coloured=((green > 130) & (blue_channel > 100) & (red < 120)).sum()
    assert coloured>=40
    panel.grab().save(str(folder/'review.png'))
    Gui.activeDocument().activeView().saveImage(str(folder/'network.png'),900,650,'Current')
    passed('HOST-RENDER')
    session.close(); App.closeDocument(session.doc.Name)
    if os.environ['FCST_TEST_SPARSE'] == '1':
        from fcst_app import sparse
        import numpy as np
        nodes = np.zeros((22000, 6))
        nodes[:, 4], nodes[:, 5] = 1, 300
        nodes[1, 4] = 0
        package = sparse.create(nodes, [[0, 1, 2]])
        path = folder/'sparse.fcst'
        path.write_bytes(package.zip_bytes())
        session = Session.open(path, folder/'sparse-open')
        assert len(session.network.raw) > 1048576 and len(session.objects) == 4
        panel = workbench.show(session)
        panel.worker = os.environ['FCST_HOST_WORKER']
        panel.select_entity(str(session.network.namespace))
        editor = panel.edit_selected()
        editor.index.setValue(1)
        editor.value.setText('5')
        editor.commit()
        assert session.network.rows[1, 3] == 5 and session.network.revision == 1
        panel.solve()
        wait(lambda:session.job.state not in ('queued','running'))
        assert session.job.state == 'succeeded'
        assert np.allclose(session.network.temperatures[:2], [305, 307.5], rtol=0, atol=1e-8)
        session.save(folder/'sparse.FCStd',folder/'sparse-solved.fcst')
        session.close()
        App.closeDocument(session.doc.Name)
        session = Session.open(folder/'sparse-solved.fcst',folder/'sparse-reopened')
        assert abs(session.network.page('nodes',1,1)['columns']['temperature_K'][0]-307.5) < 1e-8
        session.edit_network(1, 'conductance_W_K', 0, 4)
        assert session.network.temperatures is None
        session.undo()
        assert session.network.edges['g'][0] == 2
        session.close()
        App.closeDocument(session.doc.Name)
        passed('HOST-SPARSE-STEADY')
    mark('p0_integration')
    sys.path.append(str(Path(os.environ['FCST_HOST_ROOT'])/'tools'))
    from p0_host_payload import check as check_p0
    p0=check_p0(folder,wait,rejects,os.environ['FCST_HOST_WORKER'])
    passed('WP15-HOST-RADIATION')
    (folder/'host.json').write_text(json.dumps(dict(host_version=['1','1','4'],python_abi='cp311',
        cases=cases,p0=p0,spatial_solver_qualified=False,cancellation_acknowledgement_seconds=cancellation_acknowledgement,
        scope='Host workflows, FEM field display and P0 radiation integration'),indent=2)+'\n')


def run():
    from ctypes import WinDLL, wintypes

    (folder/'started.json').write_text('{"phase":"tests_started"}\n')
    status=0
    try:
        main()
    except BaseException:
        (folder/'payload-error.log').write_text(traceback.format_exc())
        status=1
    # The macro owns this disposable Windows process. FreeCAD and the array
    # DLLs can stall in process detach after the final receipt has been closed.
    kernel=WinDLL('kernel32', use_last_error=True)
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    kernel.TerminateProcess.argtypes=(wintypes.HANDLE,wintypes.UINT)
    kernel.TerminateProcess(kernel.GetCurrentProcess(),status)
    os._exit(1)


QtCore.QTimer.singleShot(500,run)
