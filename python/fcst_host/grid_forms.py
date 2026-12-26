# SPDX-License-Identifier: LGPL-2.1-or-later
"""Subdivision options in model units, with normalized face and spacing inputs."""
from itertools import permutations
from PySide6 import QtCore as C, QtWidgets as W
from fcst_app import subdivision as fd
from .forms import choice, number
from .tasks import form_column


class Cuts(W.QWidget):
    changed = C.Signal()

    def __init__(self, values):
        super().__init__()
        self.initial = values
        self.intervals = None
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.custom = W.QCheckBox('Custom spacing')
        self.custom.setChecked(values is not None)
        layout.addWidget(self.custom)
        self.table = W.QTableWidget(1,0)
        self.table.setFixedHeight(92)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setDefaultSectionSize(110)
        layout.addWidget(self.table)
        self.table.setVisible(self.custom.isChecked())
        self.table.itemChanged.connect(lambda *_: self.changed.emit())
        self.custom.toggled.connect(self.table.setVisible)
        self.custom.toggled.connect(lambda *_: self.changed.emit())

    def configure(self, intervals):
        if self.intervals==intervals or not self.custom.isChecked():
            return
        self.intervals = intervals
        self.table.blockSignals(True)
        self.table.setColumnCount(intervals+1)
        self.table.setHorizontalHeaderLabels(['Start']+[str(i) for i in range(1,intervals)]+['End'])
        for i in range(intervals+1):
            item = W.QTableWidgetItem(str(self.initial[i]) if self.initial else format(i/intervals,'.10g'))
            if i in (0,intervals):
                item.setFlags(item.flags() & ~C.Qt.ItemIsEditable)
            self.table.setItem(0,i,item)
        self.initial = None
        self.table.blockSignals(False)

    def value(self):
        if self.custom.isChecked():
            return [float(self.table.item(0,i).text()) for i in range(self.table.columnCount())]
        return None


class Interface(W.QWidget):
    def __init__(self, item, peers):
        super().__init__()
        item = item or {}
        layout = form_column()
        self.setLayout(layout)
        self.mode = choice([('share','Shared nodes'), ('contact','Thermal contact')],item.get('mode'))
        self.side = choice([('min','Minimum'), ('max','Maximum')],item.get('side'))
        self.peer = choice(peers,item.get('peer'))
        self.coefficient = number(item.get('h_W_m2K',''))
        layout.addRow('Connection',self.mode)
        layout.addRow('End',self.side)
        layout.addRow('Other grid',self.peer)
        layout.addRow('Coefficient (W/m² K)',self.coefficient)
        def refresh():
            layout.setRowVisible(self.coefficient,self.mode.currentData()=='contact')
        self.mode.currentIndexChanged.connect(refresh)
        refresh()

    def value(self):
        item = dict(mode=self.mode.currentData(),side=self.side.currentData(),peer=self.peer.currentData())
        if item['mode']=='contact':
            item['h_W_m2K'] = float(self.coefficient.text())
        return item


class Patch(W.QWidget):
    def __init__(self, item):
        super().__init__()
        item = item or {}
        layout = form_column()
        self.setLayout(layout)
        self.source = choice([(v,v.title()) for v in ('surface','environment','radiation')],item.get('source'))
        self.face = choice([(v,v.title()) for v in ('surface','top','bottom','inner','outer')],item.get('face'))
        key = 'flux_W_m2' if 'flux_W_m2' in item else 'power_W'
        self.metric = choice([('power_W','Power (W)'),('flux_W_m2','Flux (W/m²)')],key)
        self.amount = number(item.get(key,''))
        layout.addRow('Source',self.source)
        layout.addRow('Face',self.face)
        layout.addRow(self.metric,self.amount)
        self.bounds = []
        for axis, pair in zip('UV',item.get('bounds',[[0,1],[0,1]])):
            row = W.QHBoxLayout()
            fields = [number(v) for v in pair]
            row.addWidget(fields[0])
            row.addWidget(W.QLabel('to'))
            row.addWidget(fields[1])
            self.bounds.append(fields)
            layout.addRow(axis+' (0–1)',row)

    def value(self):
        return {'source':self.source.currentData(),'face':self.face.currentData(),
                self.metric.currentData():float(self.amount.text()),
                'bounds':[[float(field.text()) for field in row] for row in self.bounds]}


class GridOptions(W.QWidget):
    changed = C.Signal()

    def __init__(self, recipe):
        super().__init__()
        form = form_column()
        self.setLayout(form)
        numbering = recipe.get('numbering') or {}
        self.enabled = W.QCheckBox('Custom node numbers')
        self.enabled.setChecked(bool(numbering))
        form.addRow(self.enabled)
        self.name = W.QLineEdit(numbering.get('submodel',''))
        self.start = W.QSpinBox()
        self.start.setRange(1,2147483647)
        self.start.setValue(int(numbering.get('start',1)))
        self.order = W.QComboBox()
        self.initial = numbering.get('order')
        self.axes = ()
        form.addRow('Submodel',self.name)
        form.addRow('First node',self.start)
        form.addRow('Fastest first',self.order)
        hint = W.QLabel('Fractions run from 0 to 1. Changing the node count resets cuts on that axis.')
        hint.setWordWrap(True)
        form.addRow(hint)
        self.cuts = []
        spacing = recipe.get('spacing',[])
        for index in range(3):
            cuts = Cuts(spacing[index] if index<len(spacing) else None)
            self.cuts.append(cuts)
            form.addRow('Axis',cuts)
            cuts.changed.connect(lambda *_: self.changed.emit())
        self.enabled.toggled.connect(lambda *_: self.changed.emit())
        self.order.currentIndexChanged.connect(lambda *_: self.changed.emit())
        self.name.textChanged.connect(lambda *_: self.changed.emit())
        self.widths = W.QPlainTextEdit()
        self.widths.setReadOnly(True)
        self.widths.setMaximumHeight(110)
        form.addRow('Cell widths',self.widths)

    def values(self, kind, counts, edge, sweep):
        names = {'sphere':('Latitude','Longitude'), 'cone':('Angle','Slope'),
                 'cylinder_shell':('Angle','Z'), 'disk':('Radius','Angle'),
                 'cylinder':('Radius','Angle','Z')}.get(kind,tuple('XYZ'[:len(counts)]))
        form = self.layout()
        if names!=self.axes:
            self.axes = names
            self.order.blockSignals(True)
            self.order.clear()
            for order in permutations(range(len(names))):
                self.order.addItem(' → '.join(names[i] for i in order),list(order))
                if self.initial==list(order):
                    self.order.setCurrentIndex(self.order.count()-1)
            self.initial = None
            self.order.blockSignals(False)
        for field in (self.name,self.start,self.order):
            form.setRowVisible(field,self.enabled.isChecked())
        values = {}
        if self.enabled.isChecked():
            values['numbering'] = dict(submodel=self.name.text(),start=self.start.value(),
                                       order=self.order.currentData())
        spacing = []
        for i,cuts in enumerate(self.cuts):
            form.setRowVisible(cuts,i<len(counts))
            if i<len(counts):
                form.labelForField(cuts).setText(names[i])
                closed = i==fd.AZIMUTH.get(kind) and sweep==360
                cuts.configure(max(1,counts[i]-int(edge and not closed)))
                spacing.append(cuts.value())
        if any(spacing):
            values['spacing'] = spacing
        return values
