# SPDX-License-Identifier: LGPL-2.1-or-later
"""Document-owned, nonmodal workbench editors and the shared bottom dock."""
from PySide6 import QtCore, QtGui, QtWidgets as W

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
    form.setVerticalSpacing(6)
    return form


class Editor(W.QWidget):
    """Keep completion signals compatible with the existing command consumers."""
    finished = QtCore.Signal(object)
    rejected = QtCore.Signal()
    progress = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._result = None
        self.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Ignored)

    def footer(self, layout, status, buttons):
        decorate_buttons(buttons)
        status.setTextFormat(QtCore.Qt.PlainText)
        status.setWordWrap(True)
        status.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        line = W.QHBoxLayout()
        line.addWidget(status, 1)
        line.addWidget(buttons)
        layout.addLayout(line)

    def result(self):
        return self._result

    def accept(self):
        self._finish(W.QDialog.Accepted)

    def reject(self):
        self._finish(W.QDialog.Rejected)

    def _finish(self, result):
        if self._result is not None:
            return
        self._result = result
        self.hide()
        self.finished.emit(result)
        if result == W.QDialog.Rejected:
            self.rejected.emit()


class TaskDock(W.QDockWidget):
    """An editor temporarily takes the place of the current review page."""
    def __init__(self, window):
        super().__init__('FCST • Tasks', window)
        self.setObjectName('FCSTLowerDock')
        self.setFeatures(W.QDockWidget.NoDockWidgetFeatures)
        self.setAllowedAreas(QtCore.Qt.BottomDockWidgetArea)
        self.editor = None
        self.busy = False
        self.pages = W.QStackedWidget()
        self.setWidget(self.pages)
        self.expanded_height = 210
        self.task = W.QComboBox()
        self.task.setObjectName('FCSTTask')
        self.task.setAccessibleName('Lower panel task')
        self.symbol = W.QLabel()
        self.title = W.QLabel()
        self.title.setObjectName('FCSTEditorTitle')
        self.title.setTextFormat(QtCore.Qt.PlainText)
        self.title.setSizePolicy(W.QSizePolicy.Preferred, W.QSizePolicy.Preferred)
        self.title.setMinimumWidth(60)
        self.title.setStyleSheet('font-weight:600; border-left:3px solid #239b99; padding-left:7px')
        self.message = W.QLabel()
        self.message.setTextFormat(QtCore.Qt.PlainText)
        self.message.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        self.stop = W.QPushButton(icon('Cancel'), 'Cancel mesh')
        self.stop.clicked.connect(self.cancel_editor)
        self.stop.hide()
        self.fold = W.QPushButton(icon('Collapse'), 'Collapse')
        self.fold.setObjectName('FCSTCollapse')
        self.fold.clicked.connect(self.toggle)
        header = W.QWidget()
        row = W.QHBoxLayout(header)
        row.setContentsMargins(6, 2, 6, 2)
        for widget in (self.task, self.symbol, self.title, self.message, self.stop, self.fold):
            row.addWidget(widget, 1 if widget is self.message else 0)
        self.setTitleBarWidget(header)
        self.symbol.hide()
        self.title.hide()
        self.escape = QtGui.QShortcut(QtGui.QKeySequence('Esc'), self)
        self.escape.setContext(QtCore.Qt.WidgetWithChildrenShortcut)
        self.escape.activated.connect(self.cancel_editor)
        self.escape.setEnabled(False)
        # FreeCAD restores dock sizes after a document is activated. Request
        # editor space once the new page has been laid out, not on each edit.
        self.fit_timer = QtCore.QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self.fit_editor)

    def fit_editor(self):
        if self.editor is not None and self.pages.isVisible():
            height = self.parentWidget().height()
            target = max(200, min(330, height*2//5))
            self.resize_height(target)

    def resize_height(self, height):
        self.parentWidget().resizeDocks([self], [height], QtCore.Qt.Vertical)

    def toggle(self):
        collapse = not self.pages.isHidden()
        if collapse:
            self.expanded_height = self.height()
        self.pages.setHidden(collapse)
        self.stop.setVisible(collapse and self.busy)
        self.fold.setIcon(icon('Expand' if collapse else 'Collapse'))
        self.fold.setText('Expand' if collapse else 'Collapse')
        self.setMaximumHeight(self.titleBarWidget().sizeHint().height()+4 if collapse else 16777215)
        if not collapse:
            self.resize_height(self.expanded_height)

    def resume(self):
        if self.editor is None:
            return False
        if self.pages.isHidden():
            self.toggle()
        if not self.busy:
            self.message.setText('Apply or cancel this edit first.')
        self.raise_()
        return True

    def begin(self, editor, symbol):
        if self.resume():
            raise ValueError('editor_already_open')
        self.previous = self.pages.currentWidget()
        self.was_folded = self.pages.isHidden()
        self.previous_height = self.expanded_height if self.was_folded else self.height()
        if self.was_folded:
            self.toggle()
        self.editor = editor
        editor.progress.connect(self.show_progress)
        self.task.hide()
        self.title.setText(editor.windowTitle())
        self.title.setToolTip(editor.windowTitle())
        self.title.show()
        self.symbol.setPixmap(icon(symbol).pixmap(20, 20))
        self.symbol.show()
        self.escape.setEnabled(True)
        self.pages.addWidget(editor)
        self.pages.setCurrentWidget(editor)
        editor.finished.connect(self.end)
        self.show()
        self.raise_()
        self.fit_timer.start(0)
        return editor

    def show_progress(self, text):
        self.busy = bool(text)
        self.message.setText(text)
        self.stop.setVisible(self.busy and self.pages.isHidden())

    def cancel_editor(self):
        if self.editor is not None:
            self.editor.reject()

    def end(self, result):
        self.fit_timer.stop()
        editor, self.editor = self.editor, None
        self.show_progress('')
        self.escape.setEnabled(False)
        self.pages.removeWidget(editor)
        editor.deleteLater()
        if self.previous is None:
            self.dispose()
            return
        self.pages.setCurrentWidget(self.previous)
        self.title.hide()
        self.symbol.hide()
        self.task.show()
        if self.was_folded != self.pages.isHidden():
            self.toggle()
        self.expanded_height = self.previous_height
        if not self.was_folded and self.isVisible():
            self.resize_height(self.previous_height)


# CAD-only documents and the no-document primitive command have no Session
# yet. Do not create an empty thermal project just to host an uncommitted form.
_drafts = {}


class DraftDock(TaskDock):
    def __init__(self, window, doc):
        import FreeCAD as App
        super().__init__(window)
        self.doc = doc
        self.key = doc.Name if doc else ''
        _drafts[self.key] = self
        App.addDocumentObserver(self)
        window.addDockWidget(QtCore.Qt.BottomDockWidgetArea, self)

    def slotActivateDocument(self, doc):
        from .workbench import ACTIVE
        self.setVisible(ACTIVE and doc == self.doc)

    def slotDeletedDocument(self, doc):
        if doc == self.doc:
            self.cancel_editor()

    def dispose(self):
        import FreeCAD as App
        App.removeDocumentObserver(self)
        _drafts.pop(self.key, None)
        self.parentWidget().removeDockWidget(self)
        self.close()
        self.deleteLater()


def sync_drafts(active):
    import FreeCAD as App
    for dock in _drafts.values():
        dock.setVisible(active and dock.doc == App.ActiveDocument)


def active_dock():
    import FreeCAD as App
    from .workbench import current
    session = current()
    if session and session.panel:
        return session.panel.lower
    return _drafts.get(App.ActiveDocument.Name if App.ActiveDocument else '')


def editing():
    dock = active_dock()
    return dock is not None and dock.resume()


def present(editor, symbol):
    import FreeCAD as App
    import FreeCADGui as Gui
    dock = active_dock() or DraftDock(Gui.getMainWindow(), App.ActiveDocument)
    return dock.begin(editor, symbol)
