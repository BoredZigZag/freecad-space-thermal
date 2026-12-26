# SPDX-License-Identifier: LGPL-2.1-or-later
"""Native Qt editors and linked result review. No external plotting dependency."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import uuid

from PySide6 import QtCore, QtGui, QtWidgets
from fcst_contracts import BUNDLE, ContractError, loads
from fcst_app.persistence import PersistenceError, encode, reject
from . import review
from .icons import icon, decorate_buttons


def diagnostic(error):
    if isinstance(error, ContractError):
        d = error.diagnostic
        return 'Validation: '+d.code+' '+d.pointer
    if isinstance(error, PersistenceError):
        return 'Project: '+error.code
    return 'Operation failed; project remains available for recovery.'


class EntityEditor(QtWidgets.QDialog):
    """Schema-derived scalar/quantity/reference form plus inert structured fields."""
    def __init__(self, session, entity, parent=None):
        super().__init__(parent)
        self.setObjectName('FCSTEntityEditor')
        self.setWindowTitle('Edit '+entity['kind'].title())
        self.resize(590, 620)
        self.session, self.entity = session, deepcopy(entity)
        self.revision = session.store.snapshot()['revision']
        self.fields = {}
        layout = QtWidgets.QVBoxLayout(self)
        title = QtWidgets.QLabel('THERMAL MODEL  /  '+entity['kind'].upper())
        layout.addWidget(title)
        scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True)
        body = QtWidgets.QWidget(); form = QtWidgets.QFormLayout(body)
        schema = BUNDLE['schemas']['model']['$defs'][entity['kind']]
        for key, value in {**entity,'label':entity.get('label','')}.items():
            if key in ('id', 'kind'):
                label = QtWidgets.QLabel(str(value)); label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
                form.addRow(key.title(), label)
                continue
            field_schema = schema['properties'].get(key, {})
            if isinstance(value, dict) and set(value) == {'value', 'unit'}:
                widget = QtWidgets.QWidget(); row = QtWidgets.QHBoxLayout(widget); row.setContentsMargins(0,0,0,0)
                scalar = QtWidgets.QLineEdit(format(value['value'], '.15g'))
                scalar.setObjectName('FCSTField_'+key+'_value')
                unit = QtWidgets.QComboBox(); unit.setEditable(True)
                unit.addItems(sorted(BUNDLE['units'])); unit.setCurrentText(value['unit'])
                unit.setObjectName('FCSTField_'+key+'_unit')
                row.addWidget(scalar, 2); row.addWidget(unit, 1)
                self.fields[key] = ('quantity', scalar, unit)
            elif key.endswith('_id'):
                widget = QtWidgets.QComboBox(); widget.setEditable(True)
                for e in session.store.snapshot()['entities']:
                    widget.addItem(e['id'])
                widget.setCurrentText(str(value))
                self.fields[key] = ('reference', widget)
            elif 'enum' in field_schema:
                widget = QtWidgets.QComboBox(); widget.addItems(field_schema['enum']); widget.setCurrentText(value)
                self.fields[key] = ('reference', widget)
            elif isinstance(value, (dict, list)):
                widget = QtWidgets.QPlainTextEdit(json.dumps(value, indent=2)); widget.setMaximumHeight(150)
                self.fields[key] = ('json', widget)
            else:
                widget = QtWidgets.QLineEdit(str(value))
                self.fields[key] = ('number' if type(value) in (int,float) else 'text', widget)
            widget.setObjectName('FCSTField_'+key)
            form.addRow(key.replace('_',' ').title(), widget)
        scroll.setWidget(body); layout.addWidget(scroll)
        self.error = QtWidgets.QLabel(); self.error.setObjectName('FCSTEditorError'); self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.setObjectName('FCSTEditorButtons'); buttons.accepted.connect(self.commit); buttons.rejected.connect(self.reject)
        decorate_buttons(buttons)
        layout.addWidget(buttons)

    def value(self):
        entity = deepcopy(self.entity)
        for key, field in self.fields.items():
            kind, widget, *rest = field
            if kind == 'quantity':
                entity[key] = dict(value=float(widget.text()), unit=rest[0].currentText())
            elif kind == 'reference':
                entity[key] = widget.currentText()
            elif kind == 'json':
                entity[key] = loads(widget.toPlainText())
            elif kind == 'number':
                entity[key] = float(widget.text())
            else:
                if key=='label' and not widget.text():entity.pop(key,None)
                else:entity[key] = widget.text()
        return entity

    def commit(self):
        try:
            self.session.edit(self.value(), expected_revision=self.revision)
            self.accept()
            if self.session.on_change:
                self.session.on_change()
        except (ValueError, OSError) as e:
            self.error.setText(diagnostic(e))


class SettingsEditor(QtWidgets.QDialog):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Solver settings'); self.setObjectName('FCSTSolverSettings')
        self.session = session; self.fields = {}
        form = QtWidgets.QFormLayout(self)
        for key, value in session.options.items():
            if key=='mode':
                edit=QtWidgets.QComboBox();edit.addItems(['steady','transient']);edit.setCurrentText(value)
            else:edit = QtWidgets.QLineEdit(str(value))
            edit.setObjectName('FCSTSetting_'+key)
            self.fields[key] = edit
            form.addRow(key.replace('_',' ').title(), edit)
        self.error = QtWidgets.QLabel(); form.addRow(self.error)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.commit); buttons.rejected.connect(self.reject); form.addRow(buttons)
        decorate_buttons(buttons)

    def commit(self):
        try:
            self.session.options = review.settings({k: w.currentText() if k=='mode' else float(w.text()) for k,w in self.fields.items()})
            if self.session.panel:
                self.session.panel.refresh()
            self.accept()
        except ValueError as e:
            self.error.setText(diagnostic(e))


class History(QtWidgets.QWidget):
    def __init__(self):
        super().__init__(); self.setObjectName('FCSTHistory'); self.setMinimumHeight(125)
        self.sample = 0
        self.points, self.unit = [], 'K'

    def paintEvent(self, event):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.fillRect(self.rect(), QtGui.QColor('#122535'))
        p.setPen(QtGui.QColor('#9fb4c5')); p.drawText(14,22,'NODE HISTORY  /  '+self.unit)
        if not self.points:
            p.drawText(16,65,'Select a current result and thermal node.'); return
        xs, ys = zip(*self.points); lo, hi = min(ys), max(ys)
        start, end = min(xs), max(xs)
        p.drawText(12,48,format(hi,'.5g')); p.drawText(12,self.height()-26,format(lo,'.5g'))
        p.drawText(self.width()-95,self.height()-8,format(max(xs),'.4g')+' s')
        path = QtGui.QPainterPath()
        for i, (x,y) in enumerate(self.points):
            point = QtCore.QPointF(65+(self.width()-85)*(x-start)/(end-start or 1),
                self.height()-32-(self.height()-90)*(y-lo)/(hi-lo or 1))
            if i == min(self.sample, len(xs)-1): probe = point
            if i: path.lineTo(point)
            else: path.moveTo(point)
        p.setPen(QtGui.QPen(QtGui.QColor('#42c6bb'),2.5)); p.drawPath(path)
        p.setPen(QtGui.QPen(QtGui.QColor('#b0d5ec'), 1, QtCore.Qt.DashLine))
        p.drawLine(QtCore.QPointF(probe.x(), 32), QtCore.QPointF(probe.x(), self.height()-24))
        p.setBrush(QtGui.QColor('#42c6bb'))
        p.drawEllipse(probe, 4, 4)


class NativeJob(QtCore.QObject):
    """Qt event-loop process supervision. All store/host mutations stay on this thread."""
    changed = QtCore.Signal(str)
    def __init__(self, session, worker, *, timeout_ms=120000):
        super().__init__()
        self.session, self.worker = session, Path(worker).resolve()
        if session.diverged or session.check_bindings(): reject('host_reconciliation_required')
        if not self.worker.is_file(): reject('worker_unavailable')
        self.model = session.store.snapshot()
        from fcst_app.radiation_case import read_case_mission
        mission = read_case_mission(session.store._manifest(), self.model, session.case_id,
                                    session.read_artifact) if session.case_id else None
        self.flag, self.input = review.request(self.model, session.options, session.case_id, session.thermal_input,
                                               read_mesh=session.read_artifact, mission=mission)
        self.worker_hash = sha256(self.worker.read_bytes()).hexdigest()
        self.id = str(uuid.uuid4()); self.state = 'queued'; self.output = bytearray(); self.error_bytes = 0
        session.store.db.execute('CREATE TABLE IF NOT EXISTS host_runs (id TEXT PRIMARY KEY, state TEXT NOT NULL, revision INTEGER NOT NULL, worker_sha256 TEXT NOT NULL)')
        # An abandoned operational run can never publish after restart.
        session.store.db.execute("UPDATE host_runs SET state='interrupted' WHERE state IN ('queued','running')")
        session.store.db.execute('INSERT INTO host_runs VALUES(?,?,?,?)', (self.id,self.state,self.model['revision'],self.worker_hash))
        self.process = QtCore.QProcess(self)
        env = QtCore.QProcessEnvironment.systemEnvironment()
        for key in ('PYTHONPATH','PYTHONHOME','FREECAD_LIB','SINDAPATH','ESATAN'):
            env.remove(key)
        env.insert('PATH',str(self.worker.parent)); env.insert('OMP_NUM_THREADS','1')
        self.process.setProcessEnvironment(env)
        self.process.setWorkingDirectory(str(session.workspace))
        self.process.started.connect(self.started)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.process.readyReadStandardError.connect(self.read_error)
        self.process.finished.connect(self.finished)
        self.process.errorOccurred.connect(self.failed)
        self.timer = QtCore.QTimer(self); self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.stop('timeout'))
        self.timeout_ms = timeout_ms

    def update(self, state):
        self.state = state
        if not self.session.closed:
            self.session.store.db.execute('UPDATE host_runs SET state=? WHERE id=?',(state,self.id))
        self.changed.emit(state)

    def start(self):
        self.timer.start(self.timeout_ms)
        self.process.start(str(self.worker), [self.flag])

    def started(self):
        if self.state != 'queued': return
        self.update('running')
        if self.state != 'running': return
        self.process.write(encode(self.input)); self.process.closeWriteChannel()

    def read_output(self):
        self.output.extend(bytes(self.process.readAllStandardOutput()))
        if len(self.output)>1048576: self.stop('output_limit')

    def read_error(self):
        self.error_bytes += len(bytes(self.process.readAllStandardError()))
        if self.error_bytes>65536: self.stop('output_limit')

    def finished(self, code, status):
        self.timer.stop(); self.read_output(); self.read_error()
        if self.state not in ('queued','running'): return
        if self.session.closed: return
        if status != QtCore.QProcess.NormalExit:
            self.update('interrupted'); return
        if code != 0 or self.error_bytes:
            self.update('failed'); return
        try:
            if sha256(self.worker.read_bytes()).hexdigest()!=self.worker_hash:reject('worker_changed')
            value = loads(bytes(self.output))
            result_id = review.attach_result(self.session.store,value,self.model,self.input,self.worker_hash)
            self.session.load_result(result_id)
            self.update('succeeded')
        except (ValueError,OSError):
            self.update('rejected')

    def failed(self, error):
        if self.state in ('queued','running'):
            self.stop('interrupted' if error == QtCore.QProcess.Crashed else 'failed')

    def stop(self, reason):
        if self.state not in ('queued','running'): return
        self.timer.stop(); self.update(reason); self.process.kill()

    def cancel(self):
        self.stop('cancelled')


class ReviewPanel(QtWidgets.QDockWidget):
    def __init__(self, session, parent=None):
        super().__init__('FCST • Model browser', parent)
        self.setObjectName('FCSTReviewDock')
        self.session, self.selected, self.selecting = session, None, False
        self.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable)
        self.setMinimumWidth(245)
        body = QtWidgets.QWidget()
        self.setWidget(body)
        layout = QtWidgets.QVBoxLayout(body)
        layout.setContentsMargins(6, 5, 6, 5)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName('FCSTEntityTree')
        self.tree.setHeaderLabels(['Thermal model', 'Identity'])
        self.tree.setMinimumHeight(100)
        self.tree.setAlternatingRowColors(True)
        self.tree.itemSelectionChanged.connect(self.selection_changed)
        self.tree.itemDoubleClicked.connect(lambda *_: self.edit_selected())
        layout.addWidget(self.tree, 1)
        self.inspector = QtWidgets.QLabel()
        self.inspector.setObjectName('FCSTInspector')
        self.inspector.setTextFormat(QtCore.Qt.PlainText)
        self.inspector.setWordWrap(True)
        self.inspector.setStyleSheet('border-left: 3px solid #239b99; padding: 5px')
        layout.addWidget(self.inspector)
        row = QtWidgets.QHBoxLayout()
        self.edit = self.button('Edit', 'Edit', self.edit_selected)
        row.addWidget(self.edit)
        row.addWidget(self.button('Undo', 'Undo', self.undo))
        layout.addLayout(row)
        self.revision = QtWidgets.QLabel()
        layout.addWidget(self.revision)
        self.cases = QtWidgets.QComboBox()
        self.cases.setObjectName('FCSTCase')
        self.cases.setAccessibleName('Active thermal case')
        self.cases.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cases.currentIndexChanged.connect(self.case_changed)
        layout.addWidget(self.cases)
        row = QtWidgets.QHBoxLayout()
        self.run = self.button('Solve', 'Solve', self.solve)
        self.cancel = self.button('Cancel', 'Cancel', self.cancel_job)
        row.addWidget(self.run)
        row.addWidget(self.cancel)
        layout.addLayout(row)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setObjectName('FCSTJobProgress')
        layout.addWidget(self.progress)
        self.status = QtWidgets.QLabel()
        self.status.setObjectName('FCSTValidity')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.build_lower_panel(parent)
        self.worker=None; session.on_change=self.refresh; session.panel=self
        self.refresh()

    @staticmethod
    def button(name, title, callback):
        button = QtWidgets.QPushButton(icon(name), title)
        button.setObjectName('FCST'+name)
        button.clicked.connect(callback)
        return button

    def build_lower_panel(self, window):
        self.lower = QtWidgets.QDockWidget('FCST • Tasks', window)
        self.lower.setObjectName('FCSTLowerDock')
        self.lower.setFeatures(QtWidgets.QDockWidget.NoDockWidgetFeatures)
        self.lower.setAllowedAreas(QtCore.Qt.BottomDockWidgetArea)
        header = QtWidgets.QWidget()
        line = QtWidgets.QHBoxLayout(header)
        line.setContentsMargins(6, 2, 6, 2)
        self.task = QtWidgets.QComboBox()
        self.task.setObjectName('FCSTTask')
        self.task.setAccessibleName('Lower panel task')
        line.addWidget(self.task)
        line.addStretch()
        self.fold = self.button('Collapse', 'Collapse', self.toggle_lower)
        line.addWidget(self.fold)
        self.lower.setTitleBarWidget(header)
        self.expanded_height = 210
        self.pages = QtWidgets.QStackedWidget()
        self.lower.setWidget(self.pages)
        self.assignments = QtWidgets.QTableWidget(0, 3)
        self.assignments.setObjectName('FCSTAssignments')
        self.assignments.setHorizontalHeaderLabels(['Entity', 'Mapping', 'State'])
        self.assignments.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.assignments.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.assignments.cellClicked.connect(
            lambda row, col: self.select_entity(self.assignments.item(row, 0).data(QtCore.Qt.UserRole)))
        self.case_table = QtWidgets.QTableWidget(0, 3)
        self.case_table.setObjectName('FCSTCaseManager')
        self.case_table.setHorizontalHeaderLabels(['Case', 'Mode', 'Identity'])
        self.case_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.case_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.case_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.case_table.currentCellChanged.connect(
            lambda row, *_: self.cases.setCurrentIndex(row) if row >= 0 else None)
        self.history = History()
        self.budget = QtWidgets.QPlainTextEdit()
        self.budget.setReadOnly(True)
        self.budget.setObjectName('FCSTEnergyBudget')
        self.result_page = QtWidgets.QWidget()
        result = QtWidgets.QVBoxLayout(self.result_page)
        result.setContentsMargins(6, 2, 6, 4)
        self.results = QtWidgets.QStackedWidget()
        self.results.addWidget(self.history)
        self.results.addWidget(self.budget)
        result.addWidget(self.results)
        self.overlay_mode = QtWidgets.QComboBox()
        self.overlay_mode.setObjectName('FCSTOverlay')
        for name, title, key in [('Contours','Temperature contour','temperature'),
                                 ('Flux','Heat flux vectors','heat_flux'),
                                 ('Normals','Surface normals','normals'), ('Axes','Material axes','material_axes')]:
            self.overlay_mode.addItem(icon(name), title, key)
        self.overlay_mode.currentIndexChanged.connect(self.render_spatial)
        self.field_vertex = QtWidgets.QComboBox()
        self.field_vertex.setObjectName('FCSTFieldVertex')
        self.field_vertex.setAccessibleName('Field vertex')
        self.field_vertex.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.field_vertex.currentIndexChanged.connect(self.render_spatial)
        self.unit = QtWidgets.QComboBox()
        self.unit.setObjectName('FCSTDisplayUnit')
        self.unit.setAccessibleName('Temperature unit')
        self.unit.addItems(['K','degC'])
        self.unit.currentTextChanged.connect(self.render)
        self.time = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.time.setObjectName('FCSTResultTime')
        self.time.setAccessibleName('Result sample')
        self.time.setRange(0, 0)
        self.time.valueChanged.connect(self.render)
        self.legend = QtWidgets.QLabel('Temperature / no current data')
        self.legend.setObjectName('FCSTContourLegend')
        self.legend.setStyleSheet('padding: 4px; border-bottom: 5px solid '
            'qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #243880,stop:0.5 #19a6a3,stop:1 #facc38)')
        controls = QtWidgets.QHBoxLayout()
        for widget in (self.overlay_mode, self.field_vertex, self.unit, self.time, self.legend):
            controls.addWidget(widget, 1 if widget is self.time else 0)
        result.addLayout(controls)
        for page in (self.assignments, self.case_table, self.result_page):
            self.pages.addWidget(page)
        for name, label in [('Assignments','Assignments'), ('Cases','Case manager'),
                            ('History','History'), ('Budget','Heat flow and balance')]:
            self.task.addItem(icon(name), label, name)
        self.task.currentIndexChanged.connect(self.switch_page)
        self.task.setCurrentIndex(2 if self.session.result or self.session.spatial_view else 0)
        self.switch_page(self.task.currentIndex())

    def show_project(self, visible):
        self.setVisible(visible)
        self.lower.setVisible(visible)

    def toggle_lower(self):
        collapse = not self.pages.isHidden()
        if collapse:
            self.expanded_height = self.lower.height()
        self.pages.setHidden(collapse)
        self.fold.setIcon(icon('Expand' if collapse else 'Collapse'))
        self.fold.setText('Expand' if collapse else 'Collapse')
        self.lower.setMaximumHeight(self.lower.titleBarWidget().sizeHint().height()+4
                                    if collapse else 16777215)
        if not collapse:
            self.parentWidget().resizeDocks([self.lower], [self.expanded_height], QtCore.Qt.Vertical)

    def switch_page(self, index):
        self.pages.setCurrentIndex(min(index, 2))
        if index >= 2:
            self.results.setCurrentIndex(index-2)
        if self.pages.isHidden():
            self.toggle_lower()

    def open_task(self, name):
        overlay = {'Contours':'temperature', 'Flux':'heat_flux', 'Normals':'normals', 'Axes':'material_axes'}
        if name in overlay:
            self.overlay_mode.setCurrentIndex(self.overlay_mode.findData(overlay[name]))
            name = 'History' if name in ('Contours','Flux') else 'Budget'
        self.task.setCurrentIndex(self.task.findData(name))
        if self.pages.isHidden():
            self.toggle_lower()
        self.lower.raise_()

    def inspect_selection(self):
        from .workbench import RIBBON
        obj = self.session.objects.get(self.selected)
        self.edit.setEnabled(obj is not None)
        self.inspector.setText(f'{obj.FCSTKind.title()} • {obj.Label}\n{obj.FCSTAttachmentState}'
                               if obj else 'Select an entity or CAD face')
        if RIBBON is not None:
            RIBBON.sync()

    def refresh(self):
        if self.session.closed: return
        running=self.session.job is not None and self.session.job.state in ('queued','running')
        self.progress.setVisible(running); self.cancel.setEnabled(running)
        self.tree.blockSignals(True); self.cases.blockSignals(True)
        model = self.session.store.snapshot()
        self.revision.setText('FCST native • Revision '+str(int(model['revision'])))
        self.tree.clear(); self.cases.clear(); self.cases.addItem('Network • '+self.session.options['mode'],None)
        modes = [self.session.options['mode']]
        if self.selected not in self.session.objects: self.selected = None
        self.assignments.setRowCount(0)
        groups={}
        for entity in model['entities']:
            kind=entity['kind']
            if kind not in groups:
                groups[kind]=QtWidgets.QTreeWidgetItem(self.tree,[kind.title()+'s',''])
            item=QtWidgets.QTreeWidgetItem(groups[kind],[entity.get('label') or kind.title(),entity['id'][-8:]])
            item.setData(0,QtCore.Qt.UserRole,entity['id'])
            row=self.assignments.rowCount();self.assignments.insertRow(row)
            obj=self.session.doc.getObject(self.session.objects[entity['id']].Name)
            state=obj.FCSTAttachmentState if obj else 'invalid / missing host object'
            for col,text in enumerate((entity.get('label') or kind.title(),entity['id'][-8:],state)):
                cell=QtWidgets.QTableWidgetItem(text);cell.setData(QtCore.Qt.UserRole,entity['id'])
                if 'invalid' in state or state=='unassigned':cell.setForeground(QtGui.QColor('#d0953b'))
                self.assignments.setItem(row,col,cell)
            if entity['id']==self.selected: item.setSelected(True)
            if kind=='case':
                self.cases.addItem(entity.get('label') or entity['id'],entity['id'])
                modes.append(entity['mode'])
        self.case_table.setRowCount(len(modes))
        for row, mode in enumerate(modes):
            for col, text in enumerate((self.cases.itemText(row), mode, self.cases.itemData(row) or 'Default')):
                self.case_table.setItem(row, col, QtWidgets.QTableWidgetItem(text))
        index=self.cases.findData(self.session.case_id); self.cases.setCurrentIndex(max(0,index))
        self.case_table.setCurrentCell(self.cases.currentIndex(), 0)
        self.tree.expandAll(); self.tree.resizeColumnToContents(0)
        self.tree.blockSignals(False); self.cases.blockSignals(False)
        spatial=self.session.spatial_view
        self.overlay_mode.setVisible(spatial is not None)
        self.inspect_selection()
        self.field_vertex.setVisible(spatial is not None)
        if spatial is not None:
            self.field_vertex.blockSignals(True)
            previous=self.field_vertex.currentText();self.field_vertex.clear();self.field_vertex.addItems(spatial.value['vertex_ids'])
            index=self.field_vertex.findText(previous);self.field_vertex.setCurrentIndex(max(0,index));self.field_vertex.blockSignals(False)
        if self.session.result is None and spatial is None:
            self.status.setText('Model edited / host dirty • result unavailable or stale'
                                if self.session.diverged or self.session.result_id else 'Ready • no current result')
            self.history.points=[]; self.history.update(); self.budget.clear()
            self.legend.setText('Temperature / no current data'); self.time.setEnabled(False)
        elif self.session.result is not None:
            self.time.setEnabled(True); self.time.setMaximum(len(self.session.result['samples'])-1); self.render()
        else:
            self.time.setEnabled(True);self.time.setMaximum(len(spatial.value['times'])-1);self.render_spatial()

    def case_changed(self, index):
        self.session.case_id=self.cases.itemData(index)
        if self.case_table.currentRow() != index:
            self.case_table.setCurrentCell(index, 0)
        if self.session.result is not None and self.session.result['case_id'] != self.session.case_id:
            self.session.clear_display()
            self.refresh()
            self.status.setText('Case changed • solve to view current results')

    def selection_changed(self):
        import FreeCADGui as Gui
        items=self.tree.selectedItems()
        self.selected=items[0].data(0,QtCore.Qt.UserRole) if items else None
        self.selecting=True
        try:
            Gui.Selection.clearSelection()
            if self.selected:
                obj=self.session.objects[self.selected]
                Gui.Selection.addSelection(obj)
                if obj.FCSTAttachment:
                    target,names=obj.FCSTAttachment
                    Gui.Selection.addSelection(target,names[0])
        finally:self.selecting=False
        self.inspect_selection()
        self.render()

    def select_entity(self, entity_id):
        iterator=QtWidgets.QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            item=iterator.value()
            if item.data(0,QtCore.Qt.UserRole)==entity_id:
                self.tree.setCurrentItem(item); return
            iterator+=1

    def edit_selected(self):
        if self.selected in self.session.subdivisions:
            from .subdivision import open_dialog
            return open_dialog()
        entity=next((e for e in self.session.store.snapshot()['entities'] if e['id']==self.selected),None)
        if entity:
            dialog=EntityEditor(self.session,entity,self); dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose); dialog.show()

    def edit_settings(self):
        dialog=SettingsEditor(self.session,self); dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose); dialog.show()

    def undo(self):
        try: self.session.undo(); self.refresh()
        except ValueError as e: self.status.setText(diagnostic(e))

    def solve(self):
        if self.session.job and self.session.job.state in ('queued','running'): return
        if not self.worker:
            path,_=QtWidgets.QFileDialog.getOpenFileName(self,'Select the FCST native worker','','Executable (*.exe)')
            if not path: return
            self.worker=path
        try:
            self.session.job=NativeJob(self.session,self.worker)
            self.session.job.changed.connect(self.job_changed)
            self.session.job.start()
        except (ValueError,OSError) as e: self.status.setText(diagnostic(e))

    def job_changed(self,state):
        from .workbench import RIBBON
        if RIBBON is not None: RIBBON.sync()
        self.status.setText('Native solve • '+state)
        running=state in ('queued','running')
        self.progress.setVisible(running)
        self.run.setEnabled(not running); self.cancel.setEnabled(running)
        self.cases.setEnabled(not running)
        self.case_table.setEnabled(not running)
        self.progress.setRange(0,0 if running else 1); self.progress.setValue(1 if state=='succeeded' else 0)
        if state=='succeeded':
            self.refresh()
            if not self.pages.isHidden() and self.task.currentData() == 'Cases':
                self.task.setCurrentIndex(self.task.findData('History'))

    def cancel_job(self):
        if self.session.job: self.session.job.cancel()

    def render(self,*_):
        if self.session.spatial_view is not None:
            self.render_spatial()
        if self.session.result is None: return
        try:
            selected=self.session.radiation_nodes.get(self.selected, self.selected)
            if selected not in self.session.result['node_ids']: selected=None
            value=self.session.show_sample(self.time.value(),selected,self.unit.currentText())
            self.status.setText('CURRENT • native result • t = '+format(value['time_s'],'.6g')+' s')
            self.legend.setText(f"{value['lower']:.4g} — {value['upper']:.4g} {value['unit']}  /  fixed scale")
            self.history.sample=self.time.value()
            self.history.points=value['history']; self.history.unit=value['unit']; self.history.update()
            lines=['HEAT FLOW / W','Node order: '+', '.join(self.session.result['node_ids'])]
            native=self.session.result['native']
            if 'conductor_ids' in native:lines.append('Conductor order: '+', '.join(native['conductor_ids']))
            if 'equation_node_ids' in native:lines.append('Residual equation order: '+', '.join(native['equation_node_ids']))
            lines += [k.replace('_',' ')+': '+', '.join(format(v,'.5g') for v in values) for k,values in value['powers'].items()]
            lines += ['ENERGY / J',json.dumps(value['energy'],sort_keys=True),'HEATER DUTY / fraction',json.dumps(value['duty'],sort_keys=True)]
            self.budget.setPlainText('\n'.join(lines))
        except ValueError as e:
            self.session.clear_display(); self.refresh(); self.status.setText(diagnostic(e))

    def render_spatial(self,*_):
        if self.session.spatial_view is None:return
        try:
            from fcst_contracts.spatial import field_global
            import math
            view=self.session.spatial_view;descriptor=view.value
            quantity=self.overlay_mode.currentData();sample=min(self.time.value(),len(descriptor['times'])-1)
            value=view.show(quantity,sample)
            self.status.setText('CURRENT • spatial field • t = '+format(value['time_s'],'.6g')+' s')
            if quantity in ('temperature','heat_flux'):
                rows=[field_global(descriptor,quantity,i) for i in range(len(descriptor['times']))]
                scalars=[[v[0] if len(v)==1 else math.sqrt(sum(c*c for c in v)) for v in row] for row in rows]
                offset=273.15 if quantity=='temperature' and self.unit.currentText()=='degC' else 0
                unit=self.unit.currentText() if quantity=='temperature' else 'W/m2'
                all_values=[v-offset for row in scalars for v in row]
                vertex=max(0,self.field_vertex.currentIndex())
                self.legend.setText(f'{min(all_values):.4g} — {max(all_values):.4g} {unit} / fixed scale')
                self.history.points=[(t,row[vertex]-offset) for t,row in zip(descriptor['times'],scalars)]
                self.history.sample=sample
                self.history.unit=unit;self.history.update()
            else:
                self.history.points=[];self.history.update()
                self.legend.setText(self.overlay_mode.currentText())
            self.budget.setPlainText(json.dumps(value,indent=2))
        except ValueError as e:
            self.status.setText(diagnostic(e));self.history.points=[];self.history.update()
            self.legend.setText('Spatial field unavailable or stale');self.time.setEnabled(False)
