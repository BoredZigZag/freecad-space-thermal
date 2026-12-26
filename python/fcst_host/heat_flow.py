# SPDX-License-Identifier: LGPL-2.1-or-later
"""Named heat-flow tables. Each quantity keeps its own solver ordering."""
from collections import Counter
import re
from PySide6 import QtCore as C, QtWidgets as W


def readable_names(entities):
    counts = Counter()
    names = {}
    for entity in entities:
        kind = entity['kind']
        counts[kind] += 1
        names[entity['id']] = entity.get('label') or f'{kind.title()} {counts[kind]}'
    duplicates = Counter(names.values())
    seen = Counter()
    for identifier, label in names.items():
        seen[label] += 1
        if duplicates[label] > 1:
            names[identifier] = f'{label} ({seen[label]})'
    for e in entities:
        if e['kind']=='conductor' and not e.get('label'):
            a, b = names[e['from_node_id']], names[e['to_node_id']]
            names[e['id']] += f'   ·   {a} → {b}'
    return names


class FlowTable(C.QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.headers, self.rows = (), []

    def replace(self, headers, rows):
        self.beginResetModel()
        self.headers, self.rows = headers, rows
        self.endResetModel()

    def rowCount(self, parent=C.QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=C.QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role):
        if role==C.Qt.DisplayRole and orientation==C.Qt.Horizontal:
            return self.headers[section]

    def data(self, index, role):
        if not index.isValid():
            return None
        identifier, label, values = self.rows[index.row()]
        column = index.column()
        if role==C.Qt.UserRole:
            return identifier
        if role==C.Qt.ToolTipRole:
            return identifier if not column else str(values[column-1])
        if role==C.Qt.TextAlignmentRole:
            return C.Qt.AlignVCenter | (C.Qt.AlignRight if column else C.Qt.AlignLeft)
        if role==C.Qt.DisplayRole:
            return format(values[column-1],'.6g') if column else label


class HeatFlow(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('FCSTEnergyBudget')
        layout = W.QVBoxLayout(self)
        line = W.QHBoxLayout()
        self.quantity = W.QComboBox()
        self.quantity.setAccessibleName('Heat flow quantity')
        self.search = W.QLineEdit()
        self.search.setPlaceholderText('Filter by name')
        self.search.setClearButtonEnabled(True)
        line.addWidget(self.quantity, 1)
        line.addWidget(self.search, 1)
        layout.addLayout(line)
        self.table = W.QTableView()
        self.model = FlowTable()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        layout.addWidget(self.table)
        self.summary = W.QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.names = {}
        self.pending = False
        self.quantity.currentIndexChanged.connect(self.populate)
        self.search.textChanged.connect(self.populate)
        self.clear()

    def clear(self):
        self.set_groups({}, 'No current result')

    def set_groups(self, groups, summary):
        self.groups = groups
        self.summary.setText(summary)
        previous = self.quantity.currentText()
        if list(groups) != [self.quantity.itemText(i) for i in range(self.quantity.count())]:
            self.quantity.blockSignals(True)
            self.quantity.clear()
            self.quantity.addItems(list(groups))
            self.quantity.setCurrentIndex(max(0, self.quantity.findText(previous)))
            self.quantity.blockSignals(False)
        if self.isVisible() or not groups:
            self.populate()
        else:
            self.pending = True

    def showEvent(self,event):
        super().showEvent(event)
        if self.pending:
            self.populate()

    def populate(self, *_):
        self.pending = False
        headers, ids, values = self.groups.get(self.quantity.currentText(), ((), (), ()))
        query = self.search.text().casefold()
        rows = []
        for i, row in enumerate(zip(*values)):
            key = ids[i] if i < len(ids) else ''
            label = self.names.get(key) or (key if headers[0]=='Balance' else f'{headers[0]} {i+1}')
            if query in label.casefold():
                rows.append((key, label, row))
        if headers and headers[0]=='Node':
            rows.sort(key=lambda row: [int(p) if p.isdigit() else p.casefold()
                                       for p in re.split(r'(\d+)',row[1])])
        self.model.replace(headers,rows)
        if headers:
            header = self.table.horizontalHeader()
            header.setMinimumSectionSize(120)
            header.setSectionResizeMode(0,W.QHeaderView.Stretch)
            for i in range(1,len(headers)):
                header.setSectionResizeMode(i,W.QHeaderView.ResizeToContents)

    def network(self, result, value):
        groups, balance = {}, {}
        nodes, native = result['node_ids'], result['native']
        for key, numbers in value['powers'].items():
            if key in ('energy_defect_W','internal_exchange_defect_W'):
                balance[key] = numbers[0]
                continue
            column, ids = 'Node', nodes
            if key=='conductor_power_W':
                column, ids = 'Conductor', native.get('conductor_ids',[])
            elif key=='residual_W':
                ids = native.get('equation_node_ids',[])
            label = key.removesuffix('_W').replace('_',' ').capitalize()
            if len(numbers):
                groups[label] = ((column,'Power (W)'),ids,[numbers])
        for key, numbers in value['energy'].items():
            if isinstance(numbers,list):
                label = key.removesuffix('_J').replace('_',' ').capitalize()
                groups[label] = (('Node','Energy (J)'),nodes,[numbers])
            else:
                balance[key] = numbers
        if value['duty']:
            duty = value['duty']
            groups['Heater duty'] = (('Control','Duty (%)'),list(duty),[[100*v for v in duty.values()]])
        summary = []
        for key, scalar in balance.items():
            name, _, unit = key.rpartition('_')
            if not name:
                name,unit=key,'J'
            title = 'Energy defect' if name=='defect' else name.replace('_',' ').capitalize()
            summary.append(f'{title}   {scalar:.5g} {unit}')
        self.set_groups(groups, '     ·     '.join(summary))

    def spatial(self, value):
        flux = value['integrated_flux_W']
        groups = {'Integrated heat flow': (('Face','Power (W)'),list(flux),[list(flux.values())])} if flux else {}
        self.set_groups(groups, f"{len(value['vertex_ids'])} vertices   ·   {len(flux)} faces with flux")
