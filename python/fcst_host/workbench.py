# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD workbench entry points; commands dispatch to canonical operations."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import uuid

from fcst_contracts import read
from .controller import Session
from . import review

SESSIONS = {}
RIBBON = None
ACTIVE = False


def sync_ui():
    """Keep window-level tools bound to the active document only."""
    from .tasks import sync_drafts
    sync_drafts(ACTIVE)
    session = current()
    for item in tuple(SESSIONS.values()):
        if not item.closed and item.panel:
            item.panel.show_project(ACTIVE and item is session)
    if RIBBON is not None:
        RIBBON.sync()


def current():
    import FreeCAD as App
    session = SESSIONS.get(App.ActiveDocument.Name if App.ActiveDocument else '')
    return session if session and not session.closed else None


class Selection:
    def addSelection(self, document, obj_name, sub, point):
        import FreeCAD as App
        session = current()
        if session and session.panel:
            if session.panel.selecting:return
            obj=App.getDocument(document).getObject(obj_name)
            if sub and hasattr(obj,'FCSTKind') and obj.FCSTKind in ('geometry','face'):
                nodes=[]
                for key,item in session.objects.items():
                    if item.FCSTKind=='node' and item.FCSTAttachment:
                        target,names=item.FCSTAttachment
                        if target==obj and sub in names:nodes.append(key)
                if len(nodes)>1:
                    session.panel.status.setText('Ambiguous review mapping • select an entity explicitly');return
                if len(nodes)==1:
                    session.panel.select_entity(nodes[0]);return
                selected=session.objects.get(session.panel.selected)
                if selected and selected.FCSTKind=='node':return
            if hasattr(obj,'FCSTEntityId') and session.panel.selected != obj.FCSTEntityId:
                session.panel.select_entity(obj.FCSTEntityId)


SELECTION = Selection()


def show(session):
    import FreeCADGui as Gui
    from PySide6 import QtCore, QtWidgets
    from .widgets import ReviewPanel
    SESSIONS[session.doc.Name]=session
    panel=ReviewPanel(session,Gui.getMainWindow())
    window = Gui.getMainWindow()
    window.addDockWidget(QtCore.Qt.LeftDockWidgetArea, panel)
    # Stacking two trees vertically consumes the space needed for a CAD
    # preview. Preserve the host browser as a tab when it occupies this edge.
    browser = window.findChild(QtWidgets.QDockWidget, 'Model')
    if (browser and browser.isVisible() and not browser.isFloating()
            and window.dockWidgetArea(browser) == QtCore.Qt.LeftDockWidgetArea):
        window.tabifyDockWidget(browser, panel)
    window.addDockWidget(QtCore.Qt.BottomDockWidgetArea, panel.lower)
    sync_ui()
    panel.raise_()
    panel.lower.raise_()
    Gui.activeDocument().activeView().viewAxonometric()
    Gui.activeDocument().activeView().fitAll()
    return panel


def template(kind, model):
    templates=json.loads(Path(__file__).with_name('templates.json').read_bytes())
    entity=deepcopy(templates[kind]); entity['id']=str(uuid.uuid4()); entity['label']='New '+kind.title()
    # Resolve template references by their declared synthetic target kind.
    references={'submodel_id':'submodel','node_id':'node','sensor_node_id':'node',
        'from_node_id':'node','to_node_id':'node','frame_id':'frame','geometry_id':'geometry',
        'mesh_id':'mesh','material_id':'material','optics_id':'optics','load_id':'load',
        'environment_id':'environment','facet_ids':'facet','load_ids':'load','control_ids':'control'}
    def remap(value, key=''):
        if isinstance(value,dict): return {k:remap(v,k) for k,v in value.items()}
        if isinstance(value,list): return [remap(v,key) for v in value]
        if isinstance(value,str) and (key.endswith('_id') or key.endswith('_ids')):
            wanted=references.get(key)
            matches=[e['id'] for e in model['entities'] if e['kind']==wanted]
            match=matches[min(1,len(matches)-1)] if matches and key=='to_node_id' else matches[0] if matches else None
            return match or value
        return value
    # Stable user identity must not be remapped to an existing entity.
    entity=remap(entity)
    if kind=='load': entity.pop('expression_id',None)
    if kind=='case': entity.update(load_ids=[],control_ids=[],overlays=[])
    if kind=='node': entity.update(classification='capacitive',temperature=dict(value=300,unit='K'),capacity=dict(value=1,unit='J/K'))
    if kind=='material': entity.pop('frame_id',None); entity.pop('conductivity_tensor',None)
    return entity


class Command:
    def __init__(self,name,action,active=True):
        self.name,self.action,self.active=name,action,active

    def GetResources(self):
        from .icons import path
        return dict(MenuText=self.name,ToolTip=self.name,Pixmap=path(self.key))

    def prerequisite(self):
        if not current(): return 'Open or create a thermal model'
        if self.key == 'Edit': return 'Select a thermal entity'
        if self.key in ('Flux','Normals','Axes'): return 'Open a spatial field'
        if self.key == 'Cancel': return 'No solve in progress'
        return 'Wait for the current solve'

    def IsActive(self):
        if not self.active: return True
        session = current()
        if not session or not session.panel: return False
        if self.key == 'Edit': return bool(session.panel.selected)
        if self.key in ('Flux','Normals','Axes'): return session.spatial_view is not None
        running = session.job is not None and session.job.state in ('queued','running')
        if self.key == 'Solve': return not running
        if self.key == 'Cancel': return running
        return True

    def Activated(self):
        import FreeCADGui as Gui
        from .widgets import diagnostic
        from .tasks import editing
        if self.key not in ('Cancel', 'New', 'Open', 'Example', 'SpatialModel') and editing():
            return
        try: self.action()
        except (ValueError,OSError) as error:
            session=current()
            if session and session.panel: session.panel.status.setText(diagnostic(error))
            else: Gui.getMainWindow().statusBar().showMessage(diagnostic(error))


def create(example=False):
    return show(Session.create(Path(tempfile.mkdtemp(prefix='fcst-host-')),
                              review.example_model() if example else review.new_model()))


def open_project():
    from PySide6 import QtWidgets
    path,_=QtWidgets.QFileDialog.getOpenFileName(None,'Open FCST project','','FCST project (*.fcst)')
    if path: show(Session.open(path,Path(tempfile.mkdtemp(prefix='fcst-host-'))))


def open_spatial_model():
    from PySide6 import QtWidgets
    from fcst_contracts import loads
    from fcst_app.discretization import read_input
    from fcst_app.persistence import reject
    path,_=QtWidgets.QFileDialog.getOpenFileName(None,'Open spatial thermal model','','Spatial thermal input (*.json)')
    if path:
        path=Path(path)
        if path.stat().st_size>1048576:reject('spatial_input_limit')
        value=read_input(loads(path.read_bytes()))
        show(Session.create(Path(tempfile.mkdtemp(prefix='fcst-host-')),thermal_input=value))


def save_project():
    from PySide6 import QtWidgets
    path,_=QtWidgets.QFileDialog.getSaveFileName(None,'Save coordinated FCST project','','FCST project (*.fcst)')
    if path:
        path=Path(path).with_suffix('.fcst')
        current().save(path.with_suffix('.FCStd'),path)
        current().panel.status.setText('Saved • host and portable project synchronized')


def add_entity(kind):
    from .widgets import EntityEditor
    session=current()
    if not session.panel.lower.resume():
        entity = template(kind,session.store.snapshot())
        return session.panel.lower.begin(EntityEditor(session, entity), 'Add_'+kind)


def capture_surface():
    import FreeCADGui as Gui
    selected=Gui.Selection.getSelectionEx()
    if len(selected)!=1 or len(selected[0].SubElementNames)!=1:
        from fcst_app.persistence import reject
        reject('select_one_face')
    current().capture_surface(selected[0].Object,selected[0].SubElementNames[0])
    current().panel.refresh()


def open_field():
    from PySide6 import QtWidgets
    from .spatial import SpatialView
    from fcst_contracts import loads
    path,_=QtWidgets.QFileDialog.getOpenFileName(None,'Open canonical spatial field','','Spatial descriptor (*.json)')
    if path:
        value=read('spatial',loads(Path(path).read_bytes()))
        session=current();session.import_field(value)
        session.panel.refresh()
        session.panel.open_task('History')
        sync_ui()


def bind_selection():
    import FreeCADGui as Gui
    from fcst_app.persistence import reject
    session=current()
    selected=[s for s in Gui.Selection.getSelectionEx() if s.SubElementNames]
    if not session.panel.selected or len(selected)!=1 or len(selected[0].SubElementNames)!=1:
        reject('select_entity_and_one_face')
    session.bind(session.panel.selected,selected[0].Object,selected[0].SubElementNames[0])
    session.panel.refresh()


def register():
    import FreeCADGui as Gui
    if 'FCSTWorkbench' in Gui.listWorkbenches(): return
    from .cad_dialog import open_selected
    from .subdivision import open_dialog
    from .regions import open_regions
    from .ribbon import PROJECT, AREAS, Ribbon
    commands = {}

    def add(key, title, callback, active=True):
        command = Command(title, callback, active)
        command.key = key
        commands[key] = command
        Gui.addCommand('FCST_'+key, command)

    for name,title,action,active in (
        ('New','New thermal model',create,False),
        ('Example','Open analytic network',lambda:create(True),False),
        ('Open','Open project',open_project,False),
        ('SpatialModel','Open spatial thermal model',open_spatial_model,False),
        ('Subdivision','Thermal subdivision…',open_dialog,False),
        ('Regions','Thermal regions and interfaces…',open_regions,False),
        ('NewPrimitive','Add thermal primitive…',lambda:open_dialog(new=True),False),
        ('MeshCAD','Mesh selected CAD thermal model',open_selected,False),
        ('Save','Save project',save_project,True),
        ('Undo','Undo thermal edit',lambda:current().panel.undo(),True),
        ('Reconcile','Rebuild host from project',lambda:(current().reconcile(),current().panel.refresh()),True),
        ('Settings','Solver settings',lambda:current().panel.edit_settings(),True),
        ('Surface','Capture selected CAD face',capture_surface,True),
        ('Field','Open canonical spatial field',open_field,True),
        ('Bind','Link selected entity to CAD face',bind_selection,True),
        ('Edit','Edit selected thermal entity',lambda:current().panel.edit_selected(),True),
        ('Cancel','Cancel solve',lambda:current().panel.cancel_job(),True),
        ('Solve','Solve thermal model',lambda:current().panel.solve(),True)):
        add(name,title,action,active)
    for kind in ('submodel','node','face','facet','material','optics','conductor','load','environment','case','frame','control'):
        add('Add_'+kind,'Add '+kind.title(),lambda k=kind:add_entity(k))
    for name, title in [('Assignments','Inspect assignments'), ('Cases','Case manager'),
                        ('History','Temperature history'), ('Budget','Heat flow and balance'),
                        ('Contours','Temperature contours'), ('Flux','Heat flux vectors'),
                        ('Normals','Surface normals'), ('Axes','Material axes')]:
        add(name, title, lambda task=name:current().panel.open_task(task))

    class FCSTWorkbench(Gui.Workbench):
        MenuText='FCST Thermal'; ToolTip='Spacecraft thermal modeling and result review'

        def Initialize(self):
            self.appendMenu('FCST Thermal',['FCST_'+n for n in PROJECT])
            for title, _, primary, extra in AREAS:
                self.appendMenu(['FCST Thermal',title.replace('&','&&')],['FCST_'+n for n in primary+extra])

        def Activated(self):
            global ACTIVE, RIBBON
            ACTIVE = True
            if RIBBON is None:
                RIBBON = Ribbon(Gui.getMainWindow(), commands)
            RIBBON.show()
            Gui.Selection.addObserver(SELECTION)
            sync_ui()

        def Deactivated(self):
            global ACTIVE
            ACTIVE = False
            Gui.Selection.removeObserver(SELECTION)
            if RIBBON is not None: RIBBON.hide()
            sync_ui()

        def GetClassName(self):
            return 'Gui::PythonWorkbench'

    Gui.addWorkbench(FCSTWorkbench())
