# SPDX-License-Identifier: LGPL-2.1-or-later
"""One compact toolbar per FreeCAD window. All dispatch uses FreeCAD command IDs."""
from PySide6 import QtCore, QtWidgets as W
from .icons import icon


PROJECT = ('New', 'Open', 'Save', 'Example', 'SpatialModel', 'Undo', 'Reconcile')
# Caption, symbol, primary actions and overflow. Never publish inert placeholders.
AREAS = (
    ('Model', 'Model', ('NewPrimitive', 'Surface', 'Subdivision', 'Regions'),
     ('MeshCAD', 'Bind', 'Add_submodel', 'Add_node', 'Add_face', 'Add_facet', 'Add_frame')),
    ('Properties', 'Properties', ('Add_material', 'Add_optics', 'Edit', 'Assignments'),
     ('Bind', 'Axes')),
    ('Analysis', 'Analysis', ('Add_conductor', 'Add_load', 'Add_environment', 'Add_control'),
     ('Normals', 'Add_facet', 'Regions')),
    ('Cases & Solve', 'Cases', ('Cases', 'Add_case', 'Settings', 'Solve'),
     ('Cancel', 'Add_control')),
    ('Results', 'Results', ('Contours', 'History', 'Budget', 'Field'),
     ('Flux', 'Normals', 'Axes')),
)
SHORT = {
    'NewPrimitive':'Primitive', 'Surface':'Capture face', 'Subdivision':'Subdivide',
    'Regions':'Regions', 'Assignments':'Check mappings', 'Edit':'Edit selection',
    'Settings':'Settings', 'Solve':'Solve', 'Cases':'Cases', 'Contours':'Contours',
    'History':'History', 'Budget':'Heat flow', 'Field':'Open field',
    'Add_material':'Material', 'Add_optics':'Optics', 'Add_conductor':'Conductor',
    'Add_load':'Heat load', 'Add_environment':'Environment', 'Add_control':'Control',
    'Add_case':'New case',
}


class Ribbon(W.QToolBar):
    def __init__(self, window, commands):
        super().__init__('FCST Thermal', window)
        self.setObjectName('FCSTCompactRibbon')
        self.setAllowedAreas(QtCore.Qt.TopToolBarArea)
        self.setMovable(False)
        self.commands = commands
        self.actions_by_id = {}
        body = W.QWidget()
        rows = W.QVBoxLayout(body)
        rows.setContentsMargins(3, 0, 3, 0)
        rows.setSpacing(1)
        header = W.QHBoxLayout()
        rows.addLayout(header)
        header.addWidget(self.dropdown('Open', 'Project', PROJECT))
        self.tabs = W.QTabBar()
        self.tabs.setObjectName('FCSTWorkflows')
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setStyleSheet('QTabBar::tab {padding: 5px 10px;}'
                                'QTabBar::tab:selected {border-bottom: 3px solid #239b99;}')
        header.addWidget(self.tabs, 1)
        self.pages = W.QStackedWidget()
        rows.addWidget(self.pages)
        for title, symbol, primary, extra in AREAS:
            self.tabs.addTab(icon(symbol), title.replace('&', '&&'))
            page = W.QWidget()
            row = W.QHBoxLayout(page)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(2)
            for name in primary:
                button = W.QToolButton()
                button.setObjectName('FCSTPrimary_'+name)
                button.setAutoRaise(True)
                button.setIconSize(QtCore.QSize(20, 20))
                button.setDefaultAction(self.action_for(name))
                button.setAccessibleName(commands[name].name)
                button.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
                row.addWidget(button)
            row.addWidget(self.dropdown('More', 'More', extra))
            row.addStretch()
            self.pages.addWidget(page)
        self.tabs.currentChanged.connect(self.pages.setCurrentIndex)
        self.addWidget(body)
        window.addToolBarBreak(QtCore.Qt.TopToolBarArea)
        window.addToolBar(QtCore.Qt.TopToolBarArea, self)
        self.sync()

    def action_for(self, name):
        import FreeCADGui as Gui
        if name not in self.actions_by_id:
            command = self.commands[name]
            action = self.add_command_action(name, command.name)
            action.triggered.connect(lambda checked=False: Gui.runCommand('FCST_'+name))
            self.actions_by_id[name] = action
        return self.actions_by_id[name]

    def add_command_action(self, name, title):
        from PySide6 import QtGui
        action = QtGui.QAction(icon(name), title, self)
        action.setIconText(SHORT.get(name, title))
        action.setToolTip(title)
        action.setObjectName('FCSTRibbon_'+name)
        return action

    def dropdown(self, symbol, label, names):
        button = W.QToolButton()
        button.setObjectName('FCST'+label+'Menu')
        button.setText(label)
        button.setIcon(icon(symbol))
        button.setAutoRaise(True)
        button.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        button.setPopupMode(W.QToolButton.InstantPopup)
        menu = W.QMenu(button)
        for name in names:
            menu.addAction(self.action_for(name))
        menu.aboutToShow.connect(self.sync)
        button.setMenu(menu)
        return button

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'pages'):
            style = (QtCore.Qt.ToolButtonIconOnly if self.width() < 650
                     else QtCore.Qt.ToolButtonTextBesideIcon)
            for button in self.pages.findChildren(W.QToolButton):
                if button.defaultAction():
                    button.setToolButtonStyle(style)

    def sync(self):
        for name, action in self.actions_by_id.items():
            command = self.commands[name]
            enabled = command.IsActive()
            action.setEnabled(enabled)
            action.setToolTip(command.name if enabled else command.name+' — '+command.prerequisite())
