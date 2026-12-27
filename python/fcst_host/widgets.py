# SPDX-License-Identifier: LGPL-2.1-or-later
"""Native Qt editors and linked result review. No external plotting dependency."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import SpooledTemporaryFile
import uuid

from PySide6 import QtCore, QtGui, QtWidgets
from fcst_contracts import BUNDLE, ContractError, loads, MAX_BYTES, MAX_MODEL_BYTES
from fcst_app.persistence import PersistenceError, document, encode, reject
from . import review
from .icons import icon
from .forms import Pages, StructuredField
from .heat_flow import HeatFlow, readable_names
from .tasks import Editor, TaskWindow, editing, present, form_column, scroll_page


def diagnostic(error):
    if isinstance(error, ContractError):
        d = error.diagnostic
        return 'Validation: '+d.code+' '+d.pointer
    if isinstance(error, PersistenceError):
        return 'Project: '+error.code
    return 'Operation failed; project remains available for recovery.'


class EntityEditor(Editor):
    """Schema-derived scalar/quantity/reference form plus inert structured fields."""
    def __init__(self, session, entity, parent=None):
        super().__init__(parent)
        self.setObjectName('FCSTEntityEditor')
        model = session.store.snapshot()
        identifiers, by_label = {}, {}
        for item in model['entities']:
            identifier = item['id']
            title = (item.get('label') or item['kind'].title())+'  ·  '+identifier[-8:]
            if title in by_label:
                title = identifier
            identifiers[identifier] = title
            by_label[title] = identifier
        creating = entity['id'] not in identifiers
        self.setWindowTitle(('Add ' if creating else 'Edit ')+entity['kind'].title())
        self.session, self.entity = session, deepcopy(entity)
        self.revision = model['revision']
        self.fields = {}
        layout = QtWidgets.QVBoxLayout(self)
        tabs = Pages()
        layout.addWidget(tabs, 1)
        properties, details = form_column(), form_column()
        for form, name, symbol in [(properties,'Properties','Properties'),(details,'Details','More')]:
            page = QtWidgets.QWidget()
            page.setLayout(form)
            tabs.addTab(scroll_page(page), icon(symbol), name)
        schema = BUNDLE['schemas']['model']['$defs'][entity['kind']]
        for key, value in {'label':entity.get('label',''), **entity}.items():
            form = details if key in ('id','kind') else properties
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
                for identifier, label in identifiers.items():
                    widget.addItem(label, identifier)
                widget.setCurrentText(identifiers.get(value, str(value)))
                self.fields[key] = ('entity', widget, by_label)
            elif 'enum' in field_schema:
                widget = QtWidgets.QComboBox(); widget.addItems(field_schema['enum']); widget.setCurrentText(value)
                self.fields[key] = ('reference', widget)
            elif isinstance(value, (dict, list)):
                form = details
                widget = StructuredField(key,value,model['entities'])
                self.fields[key] = ('structured',widget)
            else:
                widget = QtWidgets.QLineEdit(str(value))
                self.fields[key] = ('number' if type(value) in (int,float) else 'text', widget)
            widget.setObjectName('FCSTField_'+key)
            form.addRow(key.removesuffix('_id').replace('_',' ').capitalize(), widget)
        self.error = QtWidgets.QLabel(); self.error.setObjectName('FCSTEditorError'); self.error.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.setObjectName('FCSTEditorButtons'); buttons.accepted.connect(self.commit); buttons.rejected.connect(self.reject)
        self.footer(layout, self.error, buttons)

    def value(self):
        entity = deepcopy(self.entity)
        for key, field in self.fields.items():
            kind, widget, *rest = field
            if kind == 'quantity':
                entity[key] = dict(value=float(widget.text()), unit=rest[0].currentText())
            elif kind == 'entity':
                entity[key] = rest[0].get(widget.currentText(), widget.currentText())
            elif kind == 'reference':
                entity[key] = widget.currentText()
            elif kind == 'structured':
                entity[key] = widget.read()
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


class SettingsEditor(Editor):
    def __init__(self, session, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Solver settings'); self.setObjectName('FCSTSolverSettings')
        self.session = session; self.fields = {}
        layout = QtWidgets.QVBoxLayout(self)
        tabs = Pages()
        layout.addWidget(tabs, 1)
        timing, precision = form_column(), form_column()
        for form, name, symbol in [(timing,'Time settings','Cases'),(precision,'Tolerances','Settings')]:
            page = QtWidgets.QWidget()
            page.setLayout(form)
            tabs.addTab(scroll_page(page), icon(symbol), name)
        for key, value in session.options.items():
            form = timing if key in ('mode','start','end','samples') else precision
            if key=='mode':
                edit=QtWidgets.QComboBox();edit.addItems(['steady','transient']);edit.setCurrentText(value)
            else:edit = QtWidgets.QLineEdit(str(value))
            edit.setObjectName('FCSTSetting_'+key)
            self.fields[key] = edit
            label = {'start':'Start time (s)', 'end':'End time (s)'}.get(key,key.replace('_',' ').capitalize())
            form.addRow(label, edit)
        self.error = QtWidgets.QLabel()
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.commit); buttons.rejected.connect(self.reject)
        self.footer(layout, self.error, buttons)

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
        self.network = session.network
        if self.network is not None:
            from fcst_app.sparse import FLAG
            if self.model != self.network.model:
                reject("stale_revision")
            self.flag, self.input = FLAG, self.network.request(session.case_id)
        else:
            from fcst_app.radiation_case import read_case_mission
            mission = read_case_mission(session.store._manifest(), self.model, session.case_id,
                                        session.read_artifact) if session.case_id else None
            self.flag, self.input = review.request(self.model, session.options, session.case_id, session.thermal_input,
                                                   read_mesh=session.read_artifact, mission=mission)
        self.json_limit = MAX_BYTES if self.flag == "--thermal-sparse-steady" else MAX_MODEL_BYTES
        self.request_bytes = self.input if self.network is not None else document(self.input, self.json_limit)
        if self.network is None and len(self.request_bytes) > self.json_limit:
            reject("input_limit")
        self.worker_hash = sha256(self.worker.read_bytes()).hexdigest()
        self.id = str(uuid.uuid4()); self.state = 'queued'; self.output = SpooledTemporaryFile(max_size=8 << 20); self.error_bytes = 0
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
        self.sent = 0
        self.process.bytesWritten.connect(self.pump)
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
        if state not in ('queued','running'):
            self.output.close()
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
        self.pump()

    def pump(self, *_):
        if self.state != 'running' or self.sent >= len(self.request_bytes):
            return
        while self.process.bytesToWrite() < 262144 and self.sent < len(self.request_bytes):
            size = self.process.write(self.request_bytes[self.sent:self.sent+65536])
            if size <= 0:
                self.stop("failed")
                return
            self.sent += size
        if self.sent == len(self.request_bytes):
            self.process.closeWriteChannel()

    def read_output(self):
        if self.output.closed: return
        while self.process.bytesAvailable():
            block = bytes(self.process.read(65536))
            if not block:
                break
            if self.output.tell()+len(block)>self.json_limit:
                self.stop('output_limit')
                return
            self.output.write(block)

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
            self.output.seek(0)
            if sha256(self.worker.read_bytes()).hexdigest()!=self.worker_hash:reject('worker_changed')
            if self.network is not None:
                if self.session.network is not self.network or self.session.diverged:
                    reject("stale_result")
                self.network.attach(self.session.store, self.output.read(self.json_limit), self.worker_hash)
            else:
                value = loads(self.output, max_bytes=self.json_limit)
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
        self.setFeatures(QtWidgets.QDockWidget.NoDockWidgetFeatures)
        self.setAllowedAreas(QtCore.Qt.LeftDockWidgetArea)
        self.setMinimumWidth(220)
        # FreeCAD already supplies the tab caption beside its own model tree.
        self.setTitleBarWidget(QtWidgets.QWidget())
        self.tree = QtWidgets.QTreeWidget()
        self.setWidget(self.tree)
        self.tree.setObjectName('FCSTEntityTree')
        self.tree.setHeaderHidden(True)
        self.tree.setAccessibleName('Thermal model features')
        self.tree.setIndentation(18)
        self.tree.setStyleSheet('QTreeView { font-size: 10.5pt; } QTreeView::item { min-height: 28px; }')
        self.tree.itemSelectionChanged.connect(self.selection_changed)
        self.tree.itemDoubleClicked.connect(lambda item, _: self.edit_selected()
                                            if item.data(0,QtCore.Qt.UserRole) else None)
        self.windows = {}
        self.build_reviews(parent)
        self.worker=None; session.on_change=self.refresh; session.panel=self
        self.refresh()

    @staticmethod
    def button(name, title, callback):
        button = QtWidgets.QPushButton(icon(name), title)
        button.setObjectName('FCST'+name)
        button.setAutoDefault(False)
        button.clicked.connect(callback)
        return button

    def review_window(self, parent, name, title, body, size, actions=()):
        window = TaskWindow(parent)
        window.setWindowTitle(title)
        window.setObjectName('FCST'+name+'Window')
        layout = QtWidgets.QVBoxLayout(window)
        layout.addWidget(body, 1)
        row = QtWidgets.QHBoxLayout()
        for button in actions:
            row.addWidget(button)
        row.addStretch()
        row.addWidget(self.button('Cancel','Close',window.close))
        layout.addLayout(row)
        window.prepare(name, *size)
        self.windows[name] = window

    def build_reviews(self, parent):
        self.assignments = QtWidgets.QTableWidget(0, 3)
        self.assignments.setObjectName('FCSTAssignments')
        self.assignments.setHorizontalHeaderLabels(['Entity', 'Mapping', 'State'])
        self.assignments.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.assignments.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.assignments.cellClicked.connect(
            lambda row, col: self.select_entity(self.assignments.item(row, 0).data(QtCore.Qt.UserRole)))
        self.review_window(parent,'Assignments','Thermal assignments',self.assignments,(820,540))
        manager = QtWidgets.QWidget()
        cases = QtWidgets.QVBoxLayout(manager)
        cases.setContentsMargins(0,0,0,0)
        cases.setSpacing(12)
        self.case_table = QtWidgets.QTableWidget(0, 2)
        self.case_table.setObjectName('FCSTCaseManager')
        self.case_table.setHorizontalHeaderLabels(['Case', 'Mode'])
        self.case_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.case_table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.case_table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.case_table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.case_table.currentCellChanged.connect(self.case_changed)
        cases.addWidget(self.case_table, 1)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setObjectName('FCSTJobProgress')
        cases.addWidget(self.progress)
        self.status = QtWidgets.QLabel()
        self.status.setObjectName('FCSTValidity')
        self.status.setWordWrap(True)
        cases.addWidget(self.status)
        self.run = self.button('Solve','Run selected case',self.solve)
        self.cancel = self.button('Cancel','Cancel solve',self.cancel_job)
        self.review_window(parent,'Cases','Case manager',manager,(700,470),
                           (self.run,self.cancel,self.button('Settings','Settings…',self.edit_settings)))
        self.history = History()
        self.budget = HeatFlow()
        self.result_page = QtWidgets.QWidget()
        result = QtWidgets.QVBoxLayout(self.result_page)
        result.setContentsMargins(6, 2, 6, 4)
        self.results = Pages()
        self.results.addTab(self.history,icon('History'),'History')
        self.results.addTab(self.budget,icon('Budget'),'Heat flow and balance')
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
        fields = QtWidgets.QHBoxLayout()
        fields.addWidget(self.overlay_mode)
        fields.addWidget(self.field_vertex, 1)
        result.addLayout(fields)
        sample = QtWidgets.QHBoxLayout()
        self.sample_label = QtWidgets.QLabel('Time')
        sample.addWidget(self.sample_label)
        sample.addWidget(self.time, 1)
        sample.addWidget(self.unit)
        result.addLayout(sample)
        result.addWidget(self.legend)
        self.review_window(parent,'Results','Thermal results',self.result_page,(840,580))

    def show_project(self, visible):
        self.setVisible(visible)
        for window in self.windows.values():
            window.setVisible(visible and window.requested)

    def close_windows(self):
        from .tasks import close_editor
        close_editor(self.session.doc)
        for window in self.windows.values():
            window.close()
            window.deleteLater()

    def open_task(self, name):
        overlay = {'Contours':'temperature', 'Flux':'heat_flux', 'Normals':'normals', 'Axes':'material_axes'}
        if name in overlay:
            self.overlay_mode.setCurrentIndex(self.overlay_mode.findData(overlay[name]))
            name = 'History' if name in ('Contours','Flux') else 'Budget'
        if name in ('History','Budget'):
            self.results.setCurrentIndex(0 if name=='History' else 1)
            name = 'Results'
        if name == 'Assignments':
            self.populate_assignments()
        self.windows[name].reveal()

    def notify(self, message):
        self.status.setText(message)
        self.parentWidget().statusBar().showMessage(message, 8000)

    def inspect_selection(self):
        from .workbench import RIBBON
        if RIBBON is not None:
            RIBBON.sync()

    def populate_assignments(self):
        self.assignments.setRowCount(len(self.entries))
        for row,(identifier,label) in enumerate(self.entries):
            obj = self.session.objects.get(identifier)
            state = obj.FCSTAttachmentState if obj else 'invalid / missing host object'
            for col,text in enumerate((label,identifier[-8:],state)):
                cell=QtWidgets.QTableWidgetItem(text)
                cell.setData(QtCore.Qt.UserRole,identifier)
                if 'invalid' in state or state=='unassigned':
                    cell.setForeground(QtGui.QColor('#d0953b'))
                self.assignments.setItem(row,col,cell)

    def refresh(self):
        if self.session.closed: return
        running=self.session.job is not None and self.session.job.state in ('queued','running')
        self.show_running(running)
        self.tree.blockSignals(True)
        self.case_table.blockSignals(True)
        model = self.session.store.snapshot()
        self.windows['Cases'].setWindowTitle('Case manager  ·  Revision '+str(int(model['revision'])))
        cases = [] if self.session.network else [('Network',self.session.options['mode'],None)]
        if self.selected not in self.session.objects: self.selected = None
        expanded = {self.tree.topLevelItem(i).text(0):self.tree.topLevelItem(i).isExpanded()
                    for i in range(self.tree.topLevelItemCount())}
        self.tree.clear()
        groups={}
        self.entries=[]
        self.budget.names = readable_names(model['entities'])
        for entity in model['entities']:
            kind=entity['kind']
            if kind not in groups:
                title={'optics':'Optical properties','geometry':'Geometry','mesh':'Meshes'}.get(kind,kind.title()+'s')
                group=QtWidgets.QTreeWidgetItem(self.tree,[title])
                group.setIcon(0,icon('Cases'))
                group.setExpanded(expanded.get(title,False))
                groups[kind]=group
            group=groups[kind]
            label=entity.get('label') or kind.title()+' '+str(group.childCount()+1)
            self.entries.append((entity['id'],label))
            item=QtWidgets.QTreeWidgetItem(group,[label])
            item.setToolTip(0,entity['id'])
            item.setData(0,QtCore.Qt.UserRole,entity['id'])
            if entity['id']==self.selected:
                self.tree.setCurrentItem(item)
            if kind=='case':
                cases.append((label,entity['mode'],entity['id']))
        if self.windows['Assignments'].requested:
            self.populate_assignments()
        self.case_table.setRowCount(len(cases))
        for row,(label,mode,identifier) in enumerate(cases):
            cell=QtWidgets.QTableWidgetItem(label)
            cell.setData(QtCore.Qt.UserRole,identifier)
            cell.setToolTip(identifier or 'Default network')
            self.case_table.setItem(row,0,cell)
            self.case_table.setItem(row,1,QtWidgets.QTableWidgetItem(mode.capitalize()))
            if identifier == self.session.case_id:
                self.case_table.setCurrentCell(row,0)
        self.tree.blockSignals(False)
        self.case_table.blockSignals(False)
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
            self.sample_label.setText('Time')
            self.legend.setText('Temperature / no current data'); self.time.setEnabled(False)
            network = self.session.network
            if network:
                t = network.temperatures
                detail = 'Ready to solve' if t is None else f'{t.min():.6g} – {t.max():.6g} K'
                self.status.setText(f'{network.nodes:,} nodes • {network.links:,} links • {detail}')
                self.legend.setText(detail + ' • Double-click Steady network to inspect nodes and links')
        elif self.session.result is not None:
            self.time.setEnabled(True); self.time.setMaximum(len(self.session.result['samples'])-1); self.render()
        else:
            self.time.setEnabled(True);self.time.setMaximum(len(spatial.value['times'])-1);self.render_spatial()

    def case_changed(self, index, *_):
        if index < 0:
            return
        self.session.case_id=self.case_table.item(index,0).data(QtCore.Qt.UserRole)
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
                item.parent().setExpanded(True)
                self.tree.setCurrentItem(item); return
            iterator+=1

    def edit_selected(self):
        if editing():
            return
        if self.session.network and self.selected == str(self.session.network.namespace):
            from .network_editor import NetworkEditor
            return present(NetworkEditor(self.session), 'Edit')
        if self.selected in self.session.subdivisions:
            from .subdivision import open_dialog
            return open_dialog()
        entity=next((e for e in self.session.store.snapshot()['entities'] if e['id']==self.selected),None)
        if entity:
            return present(EntityEditor(self.session, entity), 'Edit')

    def edit_settings(self):
        if not editing():
            return present(SettingsEditor(self.session), 'Settings')

    def undo(self):
        if editing():
            return
        try: self.session.undo(); self.refresh()
        except ValueError as e: self.notify(diagnostic(e))

    def solve(self):
        if editing():
            return
        if self.session.job and self.session.job.state in ('queued','running'): return
        self.open_task('Cases')
        if not self.worker:
            path,_=QtWidgets.QFileDialog.getOpenFileName(self,'Select the FCST native worker','','Executable (*.exe)')
            if not path: return
            self.worker=path
        try:
            self.session.job=NativeJob(self.session,self.worker)
            self.session.job.changed.connect(self.job_changed)
            self.session.job.start()
        except (ValueError,OSError) as e: self.notify(diagnostic(e))

    def show_running(self, running):
        self.progress.setVisible(running)
        self.run.setVisible(not running)
        self.run.setEnabled(not running)
        self.cancel.setVisible(running)
        self.cancel.setEnabled(running)
        self.case_table.setEnabled(not running)

    def job_changed(self,state):
        from .workbench import RIBBON
        if RIBBON is not None: RIBBON.sync()
        self.status.setText('Native solve • '+state)
        running=state in ('queued','running')
        self.show_running(running)
        self.progress.setRange(0,0 if running else 1); self.progress.setValue(1 if state=='succeeded' else 0)
        if state=='succeeded':
            self.refresh()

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
            self.sample_label.setText(format(value['time_s'],'.6g')+' s')
            self.status.setText('CURRENT • native result • t = '+format(value['time_s'],'.6g')+' s')
            self.legend.setText(f"{value['lower']:.4g} — {value['upper']:.4g} {value['unit']}  /  fixed scale")
            self.history.sample=self.time.value()
            self.history.points=value['history']; self.history.unit=value['unit']; self.history.update()
            self.budget.network(self.session.result,value)
        except ValueError as e:
            self.session.clear_display(); self.refresh(); self.notify(diagnostic(e))

    def render_spatial(self,*_):
        if self.session.spatial_view is None:return
        try:
            from fcst_contracts.spatial import field_global
            import math
            view=self.session.spatial_view;descriptor=view.value
            quantity=self.overlay_mode.currentData();sample=min(self.time.value(),len(descriptor['times'])-1)
            value=view.show(quantity,sample)
            self.sample_label.setText(format(value['time_s'],'.6g')+' s')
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
            self.budget.spatial(value)
        except ValueError as e:
            self.budget.clear()
            self.notify(diagnostic(e));self.history.points=[];self.history.update()
            self.legend.setText('Spatial field unavailable or stale');self.time.setEnabled(False)
