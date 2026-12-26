# SPDX-License-Identifier: LGPL-2.1-or-later
"""Original FCST line icons shared by FreeCAD commands, Qt menus and editors."""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import QtGui, QtWidgets


# Paths use a common 24-unit grid. FreeCAD's command registry needs a file
# name, so materialize the same vectors locally for both native and Qt actions.
PATHS = {
    'Model': 'M3 7L12 2 21 7V17L12 22 3 17Z M3 7L12 12 21 7 M12 12V22',
    'Properties': 'M2 7L12 2 22 7 12 12Z M2 12L12 17 22 12 M2 17L12 22 22 17',
    'Analysis': 'M5 19C-5 10 15 -2 20 5S12 25 5 19Z M9 12a3 3 0 1 0 6 0a3 3 0 1 0 -6 0',
    'Cases': 'M3 6H10L12 9H21V20H3Z M6 3H13L15 6H20',
    'Results': 'M3 3V21H22 M6 16L10 10 14 13 21 5',
    'New': 'M4 2H15L20 7V22H4Z M14 2V8H20 M8 14H16 M12 10V18',
    'Open': 'M2 19V5H9L12 8H20V11 M2 19L6 11H23L19 19Z',
    'Save': 'M3 3H17L21 7V21H3Z M8 3V9H16V3 M7 21V14H17V21',
    'Undo': 'M9 4L3 10 9 16 M4 10H15Q21 10 21 16V20',
    'Reconcile': 'M4 10A8 8 0 0 1 19 7L21 9 M21 4V9H16 M20 14A8 8 0 0 1 5 17L3 15 M3 20V15H8',
    'Edit': 'M4 16L16 4 20 8 8 20 3 21Z M13 7L17 11',
    'Settings': 'M3 6H8M12 6H21 M3 18H12M16 18H21 M8 4H12V8H8Z M12 16H16V20H12Z',
    'Solve': 'M6 3L21 12 6 21Z',
    'Cancel': 'M5 5L19 19 M5 19L19 5',
    'Apply': 'M3 12L9 19 21 5',
    'More': 'M4 11H6V13H4Z M11 11H13V13H11Z M18 11H20V13H18Z',
    'Collapse': 'M5 9L12 16 19 9',
    'Expand': 'M5 15L12 8 19 15',
    'Surface': 'M3 9V3H9 M15 3H21V9 M21 15V21H15 M9 21H3V15 M8 8H16V16H8Z',
    'Subdivision': 'M3 3H21V21H3Z M9 3V21 M15 3V21 M3 9H21 M3 15H21',
    'Regions': 'M3 3H13V13H3Z M11 16V21H21V11H16 M13 13L19 19',
    'MeshCAD': 'M12 2L22 21H2Z M7 12H17L12 21Z',
    'Bind': 'M9 14L15 8 M7 11L4 14A4 4 0 0 0 10 20L13 17 M11 7L14 4A4 4 0 0 1 20 10L17 13',
    'Assignments': 'M3 3H21V21H3Z M3 9H21 M3 15H21 M10 3V21',
    'Add_node': 'M8 12a4 4 0 1 0 8 0a4 4 0 1 0 -8 0 M2 12H8 M16 12H22 M12 2V8 M12 16V22',
    'Add_face': 'M3 7L20 3V17L3 21Z',
    'Add_frame': 'M12 2V15L3 20 M12 15L21 20 M9 5L12 2 15 5',
    'Add_material': 'M12 5Q8 2 2 4V19Q8 17 12 21Q16 17 22 19V4Q16 2 12 5V21',
    'Add_optics': 'M2 18H22 M4 21H20 M3 5L12 15 21 5 M15 5H21V11',
    'Add_conductor': 'M2 9H7V15H2Z M17 9H22V15H17Z M7 12H9L11 7 13 17 15 12H17',
    'Add_load': 'M14 2L4 14H11L10 22 20 9H13Z',
    'Add_environment': 'M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0 M3 12H21 M12 3Q4 12 12 21Q20 12 12 3',
    'Add_control': 'M3 16H8V8H16V16H21 M4 4H20 M4 20H20',
    'Add_case': 'M3 5H10L13 8H21V21H3Z M8 14H16 M12 10V18',
    'Field': 'M10 4a2 2 0 0 1 4 0V13a5 5 0 1 1 -4 0Z M12 10V18 M18 5H21 M18 10H20',
    'Budget': 'M3 8H21L16 3 M21 16H3L8 21',
    'Flux': 'M4 20L18 6 M9 6H18V15 M4 11L10 5 M13 20L19 14',
    'Example': 'M3 3H9V9H3Z M15 15H21V21H15Z M9 6H18V15 M6 9V18H15',
    'SpatialModel': 'M3 3H21V21H3Z M3 3L21 21 M3 21L21 3 M12 3V21',
}
ALIASES = {'NewPrimitive': 'Model', 'Add_submodel': 'Properties', 'Add_facet': 'MeshCAD',
           'History': 'Results', 'Contours': 'Field', 'Normals': 'Flux', 'Axes': 'Add_frame'}


@lru_cache(maxsize=1)
def _directory():
    return TemporaryDirectory(prefix='fcst-icons-')


@lru_cache(maxsize=None)
def path(name):
    shape = PATHS[ALIASES.get(name, name)]
    file = Path(_directory().name) / (name + '.svg')
    file.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
                    'viewBox="0 0 24 24"><path fill="none" stroke="#2983b9" stroke-width="1.9" '
                    'stroke-linecap="round" stroke-linejoin="round" d="'+shape+'"/></svg>', encoding='ascii')
    return str(file)


def icon(name):
    return QtGui.QIcon(path(name))


def decorate_buttons(box):
    for standard, name in ((QtWidgets.QDialogButtonBox.Ok, 'Apply'),
                           (QtWidgets.QDialogButtonBox.Apply, 'Apply'),
                           (QtWidgets.QDialogButtonBox.Save, 'Save'),
                           (QtWidgets.QDialogButtonBox.Cancel, 'Cancel')):
        button = box.button(standard)
        if button:
            button.setIcon(icon(name))
