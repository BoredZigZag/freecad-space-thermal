# SPDX-License-Identifier: LGPL-2.1-or-later
"""Selected CAD to native thermal project, using the pinned asynchronous mesher."""
from pathlib import Path
import tempfile
import uuid

from fcst_app.persistence import reject
from fcst_contracts import loads


def open_selected(part=None, *, previous=None):
    import FreeCADGui as Gui
    from PySide6 import QtWidgets
    from .cad_mesher import CadMesher
    from .controller import Session
    from .widgets import diagnostic
    from .tasks import Editor, active_dock, editing, present, form_column, scroll_page
    from .workbench import show
    from fcst_app.cad_mesh import prepare
    if previous is None and editing():
        return
    selected=Gui.Selection.getSelection() if part is None else [part]
    if len(selected)!=1 or not hasattr(selected[0],'Shape'):reject('select_one_cad_object')
    part=selected[0];dimension=3 if part.Shape.Solids else 2
    dialog=Editor()
    dialog.setWindowTitle('Mesh CAD thermal model  ·  '+part.Label)
    dialog.setObjectName('FCSTCadMesher');lifecycle={'closed':False}
    outer=QtWidgets.QVBoxLayout(dialog)
    inputs=QtWidgets.QWidget()
    columns=QtWidgets.QHBoxLayout(inputs)
    layout=form_column()
    columns.addLayout(layout,1)
    fields={}
    for name,label,default in [('size','Maximum mesh size (m)',.25),('density','Density (kg/m3)',2700),
            ('specific_heat','Specific heat (J/kg/K)',900),('conductivity','Conductivity (W/m/K)',200),
            ('temperature','Initial temperature (K)',300),('thickness','Shell thickness (m)',.01)]:
        widget=QtWidgets.QDoubleSpinBox();widget.setDecimals(6);widget.setRange(.000001,1e9);widget.setValue(default)
        fields[name]=widget;layout.addRow(label,widget)
        widget.setObjectName('FCSTCad_'+name)
    fields['thickness'].setEnabled(dimension==2)
    conditions=QtWidgets.QPlainTextEdit();conditions.setPlainText('[]')
    conditions.setObjectName('FCSTCadConditions')
    conditions.setPlaceholderText('[{"face_ref":"Face1","kind":"temperature","value":{"value":300,"unit":"K"}}]')
    right=QtWidgets.QVBoxLayout()
    columns.addLayout(right,1)
    conditions.setAccessibleName('Face conditions and contacts (JSON)')
    right.addWidget(QtWidgets.QLabel(conditions.accessibleName()))
    right.addWidget(conditions,1)
    outer.addWidget(scroll_page(inputs),1)
    status=QtWidgets.QLabel('Unassigned exterior faces are adiabatic.')
    buttons=QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok|QtWidgets.QDialogButtonBox.Cancel)
    buttons.button(QtWidgets.QDialogButtonBox.Ok).setText('Mesh')
    dialog.footer(outer,status,buttons)
    dialog.job=None
    def discard_mesh(job):
        # A cancelled or rejected attempt owns only its Gmsh scratch object.
        # The source may already have closed by the time QProcess finishes.
        try:
            mesh=job.mesh
            doc=mesh.Document
            if doc and doc.getObject(mesh.Name)==mesh and not mesh.InList:
                doc.removeObject(mesh.Name)
        except (ReferenceError,RuntimeError):
            pass
    def reset(error):
        if dialog.job:
            discard_mesh(dialog.job)
        dialog.progress.emit('')
        status.setText(diagnostic(error))
        dialog.job=None
        inputs.setEnabled(True)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(True)
    def start():
        try:
            if dialog.job:reject('cad_mesher_state')
            boundaries=loads(conditions.toPlainText().encode())
            if not isinstance(boundaries,list):reject('cad_boundary_card')
            directory=Path(tempfile.mkdtemp(prefix='fcst-cad-'))
            job=CadMesher(part,str(uuid.uuid4()),directory,dimension=dimension,maximum_size_m=fields['size'].value())
            dialog.job=job
            card={k:dict(value=fields[k].value(),unit=unit) for k,unit in [('density','kg/m3'),('specific_heat','J/(kg*K)'),
                ('conductivity','W/(m*K)'),('temperature','K'),('thickness','m')]}
            def finished(job):
                if lifecycle['closed']:
                    discard_mesh(job)
                    return
                try:
                    if job.state!='succeeded':reject(job.error or 'cad_mesher_process')
                    dock=active_dock()
                    if not dock or dock.editor is not dialog or not dock.isVisible():
                        reject('cad_source_inactive')
                    faces={f['ref']:f['id'] for f in job.source['geometry']['faces']};mapped=[]
                    for entry in boundaries:
                        if not isinstance(entry, dict):reject('cad_boundary_selection')
                        keys = ('from_face', 'to_face') if entry.get('kind') == 'contact' else ('face',)
                        row = dict(entry)
                        for key in keys:
                            ref = row.pop(key + '_ref', None)
                            if not isinstance(ref, str) or ref not in faces or key + '_id' in row:
                                reject('cad_boundary_selection')
                            row[key + '_id'] = faces[ref]
                        mapped.append(row)
                    _,receipt=prepare(job.source,job.brep,{r:card for r in {c['region'] for c in job.source['cells']}},mapped)
                    session=Session.from_cad(Path(tempfile.mkdtemp(prefix='fcst-host-')),receipt,job.brep)
                    show(session);dialog.accept()
                except (ValueError, OSError, RuntimeError, ReferenceError) as error:
                    reset(error)
            status.setText('Meshing…')
            dialog.progress.emit(status.text())
            inputs.setEnabled(False)
            buttons.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(False)
            job.start(finished)
        except (ValueError,OSError,RuntimeError,ReferenceError) as error:
            reset(error)
    buttons.accepted.connect(start);buttons.rejected.connect(dialog.reject)
    def closed(_):
        lifecycle['closed']=True
        if dialog.job:dialog.job.cancel()
    dialog.finished.connect(closed)
    if previous is not None:
        previous.accept()
    return present(dialog,'MeshCAD')
