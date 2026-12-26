# SPDX-License-Identifier: LGPL-2.1-or-later
"""Small Qt form controls. Structured values stay typed until the contract boundary."""
from PySide6 import QtCore, QtWidgets as W
from fcst_contracts import BUNDLE
from .icons import icon
from .tasks import form_column


class Pages(W.QWidget):
    """Substitute a named page picker when the full set of tabs won't fit."""
    def __init__(self):
        super().__init__()
        box = W.QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.bar = W.QTabBar()
        self.bar.setExpanding(False)
        self.bar.setElideMode(QtCore.Qt.ElideNone)
        self.picker = W.QComboBox()
        self.picker.setAccessibleName('Choose page')
        self.picker.hide()
        self.stack = W.QStackedWidget()
        for widget in (self.bar, self.picker, self.stack):
            box.addWidget(widget)
        self.bar.currentChanged.connect(self.setCurrentIndex)
        self.picker.currentIndexChanged.connect(self.setCurrentIndex)

    def addTab(self, page, symbol, caption):
        self.stack.addWidget(page)
        self.bar.addTab(symbol, caption)
        self.picker.addItem(symbol, caption)

    def setCurrentIndex(self, index):
        self.stack.setCurrentIndex(index)
        self.bar.setCurrentIndex(index)
        self.picker.setCurrentIndex(index)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        compact = self.width() < self.bar.sizeHint().width() + 8
        self.bar.setHidden(compact)
        self.picker.setVisible(compact)


def choice(items, selected=None):
    field = W.QComboBox()
    for key, title in items:
        field.addItem(title, key)
    if selected is not None:
        field.setCurrentIndex(field.findData(selected))
    return field


def number(text):
    value = W.QLineEdit(str(text))
    value.setClearButtonEnabled(True)
    return value


class Records(W.QWidget):
    """Independent add/remove rows for a variable-length set of typed values."""
    changed = QtCore.Signal()

    def __init__(self, title, factory, values=()):
        super().__init__()
        self.rows = []
        self.factory = factory
        self.box = W.QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.add_button = W.QPushButton(icon('New'), 'Add '+title)
        self.add_button.setAutoDefault(False)
        self.add_button.clicked.connect(lambda: self.add())
        self.box.addWidget(self.add_button, 0, QtCore.Qt.AlignLeft)
        for value in values:
            self.add(value)

    def add(self, value=None):
        row = self.factory(value)
        self.rows.append(row)
        container = W.QFrame()
        line = W.QHBoxLayout(container)
        line.setContentsMargins(0, 6, 0, 6)
        line.addWidget(row, 1)
        remove = W.QPushButton(icon('Cancel'), 'Remove')
        remove.setAutoDefault(False)
        line.addWidget(remove, 0, QtCore.Qt.AlignTop)
        self.box.addWidget(container)
        def discard():
            self.rows.remove(row)
            self.box.removeWidget(container)
            container.hide()
            container.deleteLater()
            self.changed.emit()
        remove.clicked.connect(discard)
        for field in row.findChildren(W.QLineEdit):
            field.textChanged.connect(lambda *_: self.changed.emit())
        for field in row.findChildren(W.QComboBox):
            field.currentIndexChanged.connect(lambda *_: self.changed.emit())
        self.changed.emit()
        return row

    def value(self):
        return [row.value() for row in self.rows]


class Overlay(W.QWidget):
    def __init__(self, value, entities):
        super().__init__()
        form = form_column()
        self.setLayout(form)
        self.types = {'node': ('temperature','K'), 'load': ('power','W'),
                      'conductor': ('conductance','W/K')}
        self.kinds = {e['id']:e['kind'] for e in entities if e['kind'] in self.types}
        self.target = choice([(e['id'], e.get('label') or e['kind'].title()+' '+str(i+1))
                              for i,e in enumerate(entities) if e['id'] in self.kinds],
                             value['entity_id'] if value else None)
        self.scalar = number(value['value']['value'] if value else '')
        self.unit = choice([(u,u) for u in sorted(BUNDLE['units'])])
        form.addRow('Target', self.target)
        form.addRow('Value', self.scalar)
        form.addRow('Unit', self.unit)
        def refresh():
            if self.target.currentData() in self.kinds:
                key, unit = self.types[self.kinds[self.target.currentData()]]
                form.labelForField(self.scalar).setText(key.title())
                self.unit.setCurrentText(unit)
        self.target.currentIndexChanged.connect(refresh)
        refresh()
        if value:
            self.unit.setCurrentText(value['value']['unit'])

    def value(self):
        target = self.target.currentData()
        if target not in self.kinds:
            raise ValueError('overlay_target')
        return dict(entity_id=target, field=self.types[self.kinds[target]][0],
                    value=dict(value=float(self.scalar.text()), unit=self.unit.currentText()))


class StructuredField(W.QWidget):
    """Edit matrices, vectors, references, case overrides and nested contract records."""
    def __init__(self, key, value, entities):
        super().__init__()
        self.parts = []
        self.cells = []
        self.original = value
        form = form_column()
        form.setContentsMargins(0, 0, 0, 0)
        self.setLayout(form)
        if key == 'overlays':
            self.rows = Records('override', lambda v: Overlay(v, entities), value)
            form.addRow(self.rows)
            self.read = self.rows.value
        elif key.endswith('_ids'):
            kind = key.removeprefix('excluded_')[:-4]
            titles = {e['id']:e.get('label') or kind.title()+' '+str(i+1)
                      for i,e in enumerate(entities) if e['kind']==kind}
            self.choices = W.QListWidget()
            self.choices.setMinimumHeight(110)
            self.choices.setMaximumHeight(175)
            for identifier in dict.fromkeys([*value, *titles]):
                item = W.QListWidgetItem(titles.get(identifier,'Missing '+kind), self.choices)
                item.setToolTip(identifier)
                item.setData(QtCore.Qt.UserRole, identifier)
                item.setCheckState(QtCore.Qt.Checked if identifier in value else QtCore.Qt.Unchecked)
            form.addRow(self.choices)
            self.read = lambda: [self.choices.item(i).data(QtCore.Qt.UserRole)
                                 for i in range(self.choices.count())
                                 if self.choices.item(i).checkState()==QtCore.Qt.Checked]
        elif key in ('rotation','conductivity_tensor'):
            for axis, row in zip('XYZ', value):
                line = W.QHBoxLayout()
                cells = [number(n) for n in row]
                self.cells.append(cells)
                for column, cell in zip('XYZ', cells):
                    cell.setAccessibleName(axis+' '+column)
                    line.addWidget(cell)
                form.addRow(axis, line)
            self.read = lambda: [[float(cell.text()) for cell in row] for row in self.cells]
        elif isinstance(value, dict) and set(value)=={'value','unit'}:
            self.scalar = number(value['value'])
            self.unit = choice([(u,u) for u in sorted(BUNDLE['units'])],value['unit'])
            line = W.QHBoxLayout()
            line.addWidget(self.scalar, 2)
            line.addWidget(self.unit, 1)
            form.addRow(line)
            self.read = lambda: dict(value=float(self.scalar.text()),unit=self.unit.currentText())
        elif isinstance(value, (dict,list)):
            labels = {'origin':'XYZ', 'valid_temperature':('Minimum','Maximum')}
            for name, part in (value.items() if isinstance(value,dict) else enumerate(value)):
                field = StructuredField(str(name),part,entities)
                self.parts.append(field)
                label = (str(name).replace('_',' ').capitalize() if isinstance(value,dict)
                         else labels[key][name] if key in labels else str(name+1))
                form.addRow(label, field)
            self.read = self.collect
        elif isinstance(value, bool):
            field = W.QCheckBox()
            field.setChecked(value)
            form.addRow(field)
            self.read = field.isChecked
        else:
            field = W.QLineEdit(str(value) if value is not None else '')
            form.addRow(field)
            self.read = lambda: type(value)(field.text()) if value is not None else None

    def collect(self):
        values = [p.read() for p in self.parts]
        return dict(zip(self.original,values)) if isinstance(self.original,dict) else values
