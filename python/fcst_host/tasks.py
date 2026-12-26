# SPDX-License-Identifier: LGPL-2.1-or-later
"""Modeless, document-scoped windows for FreeCAD commands."""
from PySide6 import QtCore, QtWidgets as W

from .icons import icon, decorate_buttons


def scroll_page(content):
    area = W.QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(W.QFrame.NoFrame)
    area.setWidget(content)
    return area


def form_column():
    form = W.QFormLayout()
    form.setRowWrapPolicy(W.QFormLayout.WrapLongRows)
    form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
    form.setVerticalSpacing(12)
    form.setHorizontalSpacing(18)
    return form


class QuantityBox(W.QDoubleSpinBox):
    """Keep the configured calculation precision without padding the displayed number."""
    def textFromValue(self, value):
        text = super().textFromValue(value)
        locale = self.locale()
        if locale.decimalPoint() in text:
            text = text.rstrip(locale.zeroDigit()).removesuffix(locale.decimalPoint())
        return text


class TaskWindow(W.QDialog):
    """Close dismisses a review. Switching documents only hides it."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.requested = False
        self.setSizeGripEnabled(True)
        self.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        self.setStyleSheet("""
            QDialog, QLabel, QComboBox, QLineEdit, QAbstractSpinBox, QPlainTextEdit,
            QTableWidget, QPushButton, QTabBar, QCheckBox { font-size: 10.5pt; }
            QLineEdit, QComboBox, QAbstractSpinBox { min-height: 30px; }
            QAbstractSpinBox QLineEdit, QComboBox QLineEdit { min-height: 0; }
            QPushButton { min-height: 32px; padding: 0 12px; }
            QTabBar::tab { padding: 9px 14px; }
            QTableView::item { padding: 3px; }
        """)
        self.finished.connect(self.dismiss)

    def dismiss(self, result):
        self.requested = False

    def prepare(self, symbol, width, height):
        self.setWindowIcon(icon(symbol))
        self.layout().setContentsMargins(18, 16, 18, 14)
        self.layout().setSpacing(14)
        for table in self.findChildren(W.QTableWidget):
            table.verticalHeader().setDefaultSectionSize(36)
            table.verticalHeader().hide()
            table.setAlternatingRowColors(True)
        screen = self.parentWidget().screen().availableGeometry()
        self.resize(min(width, screen.width()-48), min(height, screen.height()-90))

    def reveal(self):
        self.requested = True
        self.showNormal()
        self.raise_()
        self.activateWindow()


# Includes CAD-only documents and the primitive command before a project exists.
_editors = {}


class Editor(TaskWindow):
    preferred_size = (660, 540)

    def footer(self, layout, status, buttons):
        decorate_buttons(buttons)
        status.setTextFormat(QtCore.Qt.PlainText)
        status.setWordWrap(True)
        status.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        layout.addWidget(status)
        layout.addWidget(buttons)

    def slotActivateDocument(self, doc):
        from .workbench import ACTIVE
        self.setVisible(ACTIVE and self.owner == doc)

    def slotDeletedDocument(self, doc):
        if self.owner == doc:
            self.reject()

    def dismiss(self, result):
        import FreeCAD as App
        super().dismiss(result)
        if _editors.get(getattr(self, 'key', None)) is self:
            _editors.pop(self.key)
            App.removeDocumentObserver(self)
            self.deleteLater()


def active_editor():
    import FreeCAD as App
    return _editors.get(App.ActiveDocument.Name if App.ActiveDocument else '')


def editing():
    editor = active_editor()
    if editor is None:
        return False
    editor.reveal()
    return True


def sync_editors(active):
    import FreeCAD as App
    for editor in tuple(_editors.values()):
        editor.setVisible(active and editor.owner == App.ActiveDocument)


def close_editor(doc):
    editor = _editors.get(doc.Name)
    if editor is not None:
        editor.reject()


def present(editor, symbol):
    import FreeCAD as App
    import FreeCADGui as Gui
    if editing():
        editor.deleteLater()
        return active_editor()
    editor.setParent(Gui.getMainWindow(), editor.windowFlags())
    editor.owner = App.ActiveDocument
    editor.key = editor.owner.Name if editor.owner else ''
    editor.prepare(symbol, *editor.preferred_size)
    _editors[editor.key] = editor
    App.addDocumentObserver(editor)
    editor.reveal()
    return editor
