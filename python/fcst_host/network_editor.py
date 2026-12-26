# SPDX-License-Identifier: LGPL-2.1-or-later
"""Index-based inspection of the current sparse project, without a widget per node."""
from PySide6 import QtWidgets as W
from .tasks import Editor, form_column


class NetworkEditor(Editor):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.network = session.network
        self.setWindowTitle("Steady network")
        layout = W.QVBoxLayout(self)
        form = form_column()
        layout.addLayout(form)
        self.kind = W.QComboBox()
        self.kind.addItem(f"Nodes  ({self.network.nodes:,})", "nodes")
        if self.network.links:
            self.kind.addItem(f"Conductors  ({self.network.links:,})", "links")
        self.index = W.QSpinBox()
        self.details = W.QLabel()
        self.field = W.QComboBox()
        self.value = W.QLineEdit()
        for label, control in [("Inspect", self.kind), ("Index (zero-based)", self.index),
                               ("Current values", self.details), ("Edit", self.field), ("New value", self.value)]:
            form.addRow(label, control)
        self.error = W.QLabel()
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel)
        self.footer(layout, self.error, buttons)
        buttons.accepted.connect(self.commit)
        buttons.rejected.connect(self.reject)
        self.kind.currentIndexChanged.connect(self.change_kind)
        self.index.valueChanged.connect(self.show_row)
        self.field.currentIndexChanged.connect(self.show_row)
        self.change_kind()

    def change_kind(self):
        nodes = self.kind.currentData() == "nodes"
        self.field.blockSignals(True)
        self.field.clear()
        for label, key in ([("Power (W)", "power_W"), ("Sink conductance (W/K)", "sink_W_K"),
                            ("Reservoir temperature (K)", "reservoir_K")] if nodes
                           else [("Conductance (W/K)", "conductance_W_K")]):
            self.field.addItem(label, key)
        self.field.blockSignals(False)
        self.index.setMaximum((self.network.nodes if nodes else self.network.links)-1)
        self.show_row()

    def show_row(self):
        values = self.network.page(self.kind.currentData(), self.index.value(), 1)["columns"]
        if "power_W" in values:
            t = values["temperature_K"][0] if "temperature_K" in values else None
            summary = "Unsolved" if t is None else f"{t:.9g} K"
            summary += (f"\nPower  {values['power_W'][0]:.9g} W"
                        f"\nSink  {values['sink_W_K'][0]:.9g} W/K at {values['reservoir_K'][0]:.9g} K")
        else:
            summary = (f"Node {values['source'][0]} ↔ node {values['target'][0]}"
                       f"\n{values['conductance_W_K'][0]:.9g} W/K")
        self.details.setText(summary)
        self.value.setText(str(values[self.field.currentData()][0]))

    def commit(self):
        try:
            self.session.edit_network(self.network.revision, self.field.currentData(),
                                      self.index.value(), float(self.value.text()))
        except (ValueError, OSError):
            self.error.setText("Check the value and reopen the editor if the revision has changed.")
            return
        self.accept()
        if self.session.on_change:
            self.session.on_change()
