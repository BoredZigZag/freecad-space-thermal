# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD adapter for SI finite-difference recipes. Only the UI thread touches Part."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import math
import tempfile

from PySide6 import QtCore, QtGui, QtWidgets as W
from fcst_app import subdivision as fd
from fcst_app.persistence import reject
from fcst_contracts import loads
from .controller import Session, shape_signature


def from_shape(shape):
    """Recognize a full local box, planar rectangle or straight edge, never fill a cutout."""
    import FreeCAD as App
    if shape.isNull() or not shape.isValid():
        reject('subdivision_geometry')
    local = shape.copy()
    placement = local.Placement
    local.Placement = App.Placement()
    box = local.BoundBox
    lengths = [box.XLength, box.YLength, box.ZLength]
    rotation = placement.Rotation
    origin = App.Vector(box.XMin,box.YMin,box.ZMin)
    axes = [App.Vector(1,0,0),App.Vector(0,1,0),App.Vector(0,0,1)]
    kind = None
    if local.Solids:
        if (len(local.Solids)==1 and len(local.Faces)==6 and len(local.Vertexes)==8
                and math.isclose(local.Volume,math.prod(lengths),rel_tol=1e-8)):
            kind, dims = 'brick', [x*.001 for x in lengths]
        else:
            kind, dims = 'body', [local.Volume*1e-9]
    elif local.Faces:
        directions = [i for i,x in enumerate(lengths) if x>1e-7]
        if (len(local.Faces)==1 and len(directions)==2 and len(local.Edges)==4
                and math.isclose(local.Area,math.prod(lengths[i] for i in directions),rel_tol=1e-8)):
            x,y = (axes[i] for i in directions)
            axes = [x,y,x.cross(y)]
            kind, dims = 'plate', [lengths[i]*.001 for i in directions]+[.001]
        else:
            kind, dims = 'shell', [local.Area*1e-6,.001]
    elif len(local.Edges)==1 and len(local.Vertexes)==2:
        a,b = (v.Point for v in local.Vertexes)
        if math.isclose((b-a).Length,local.Length,rel_tol=1e-9):
            rotation = rotation.multiply(App.Rotation(axes[0],b-a))
            origin = a
            kind, dims = 'rod', [local.Length*.001,.0001]
    if not kind:
        reject('subdivision_geometry')
    rank=fd.RANK[kind]
    if not rank:
        origin=local.CenterOfMass
    matrix = [list(rotation.multVec(axis)) for axis in axes]
    return fd.recipe(kind,dims,[2]*rank,mode='manual' if rank else 'lumped',
        rotation=[list(row) for row in zip(*matrix)],source_hash=shape_signature(shape),
        origin_m=[v*.001 for v in placement.multVec(origin)])


def shapes(r,view):
    """Render the actual ownership regions. Keep the physical node locations for links."""
    import FreeCAD as App
    import Part
    def xyz(x):
        return App.Vector(*(v*1000 for v in x))
    matrix=App.Matrix()
    for i,row in enumerate(r['rotation']):
        for j,x in enumerate(row):
            setattr(matrix,f'A{i+1}{j+1}',x)
    pose=App.Placement(xyz(r['origin_m']),App.Rotation(matrix))
    scale = min(r['lengths_m'][:len(r['counts'])] or [.1])
    for p in view['points']:
        bounds=p['bounds_m']
        position=xyz(p['position_m'])
        if not bounds:
            shape=Part.makeSphere(max(.01,scale*10),position)
        else:
            starts=[a*1000 for a,b in bounds]
            widths=[(b-a)*1000 for a,b in bounds]
            if len(bounds)==1:
                shape=Part.makeCylinder(1000*math.sqrt(r['lengths_m'][1]/math.pi),widths[0],
                                         App.Vector(starts[0],0,0),App.Vector(1,0,0))
            elif len(bounds)==2:
                shape=Part.makePlane(*widths,App.Vector(*starts,0))
            else:
                shape=Part.makeBox(*widths,App.Vector(*starts))
            shape.Placement=pose.multiply(shape.Placement)
        yield p['id'],shape,position


class GridPreview(W.QWidget):
    view=None

    def paintEvent(self,event):
        painter=QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.fillRect(self.rect(),QtGui.QColor('#142937'))
        if not self.view:
            painter.end()
            return
        points=self.view['points']
        def xy(values):
            x,y,z=(values+[0,0,0])[:3]
            return x+.45*z,-y-.35*z
        bounds=[p['bounds_m'] for p in points if p['bounds_m']]
        extent=[max(b[i][1] for b in bounds) for i in range(len(bounds[0]))] if bounds else []
        x,y=xy(extent)
        factor=min((self.width()-68)/(x or 1),(self.height()-66)/(-y or 1) if y else float('inf'))
        def project(values):
            a,b=xy(values)
            return QtCore.QPointF(self.width()/2+(a-x/2)*factor,self.height()/2+(b-y/2)*factor)
        painter.setPen(QtGui.QPen(QtGui.QColor('#456578'),1))
        for cell in bounds:
            for corner in product(*cell):
                for axis,(lo,hi) in enumerate(cell):
                    if corner[axis]==lo:
                        end=list(corner)
                        end[axis]=hi
                        painter.drawLine(project(list(corner)),project(end))
        coords=[project(p['local_m']) for p in points]
        painter.setPen(QtGui.QPen(QtGui.QColor('#76cace'),1.4))
        for a,b in self.view['links']:
            painter.drawLine(coords[a],coords[b])
        painter.setPen(QtCore.Qt.NoPen)
        for i,pt in enumerate(coords):
            painter.setBrush(QtGui.QColor('#ffb666' if i>=self.view['physical_nodes'] else '#b1f6ed'))
            painter.drawEllipse(pt,4,4)
        painter.setPen(QtGui.QColor('white'))
        painter.drawText(12,19,'Local grid   '+'   '.join(['X →','Y ↑','Z ↗'][:len(extent)]))
        painter.end()


class SubdivisionDialog(W.QDialog):
    def __init__(self,session,part,existing,parent):
        super().__init__(parent)
        self.setWindowTitle('Thermal subdivision')
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setObjectName('FCSTSubdivision')
        self.session,self.part=session,part
        self.model=session.store.snapshot() if session else None
        self.revision=self.model['revision'] if session else 0
        self.files={a[2]:a[3] for a in session.store._artifacts() if a[2].startswith(fd.PREFIX)} if session else {}
        self.base=existing or (from_shape(part.Shape) if part else fd.recipe('plate',[1,.6,.002],[4,3]))
        self.editing=existing is not None
        r=self.base
        outer=W.QVBoxLayout(self)
        tabs=W.QTabWidget()
        outer.addWidget(tabs)
        main,physics=W.QWidget(),W.QWidget()
        tabs.addTab(main,'Subdivision')
        tabs.addTab(physics,'Material and loads')
        form=W.QFormLayout(main)
        props=W.QFormLayout(physics)
        def combo(label,values,initial):
            widget=W.QComboBox()
            widget.addItems(values)
            widget.setCurrentText(initial)
            form.addRow(label,widget)
            return widget
        self.kind=combo('Object',list(fd.RANK) if r['source_hash'] else ['rod','plate','brick'],r['kind'])
        self.kind.setEnabled(not self.editing and not part)
        modes=['Manual','Lumped'] if fd.RANK[r['kind']] else ['Lumped']
        if part and part.Shape.Faces:
            modes.append('Automatic FEM')
        self.mode=combo('Method',modes,r['mode'].title())
        self.placement=combo('Placement',['Centered','Edge'],r['placement'].title())
        self.axes=[]
        for i,axis in enumerate('XYZ'):
            line=W.QHBoxLayout()
            label=W.QLabel()
            length=W.QDoubleSpinBox()
            length.setDecimals(10)
            length.setRange(0,1e9)
            length.setValue(r['lengths_m'][i] if i<len(r['lengths_m']) else .1)
            count=W.QSpinBox()
            count.setObjectName('FCSTCount'+axis)
            count.setRange(1,fd.MAX_NODES)
            count.setSuffix(' nodes')
            count.setValue(int(r['counts'][i]) if i<len(r['counts']) else 2)
            line.addWidget(label)
            line.addWidget(length,1)
            line.addWidget(count)
            form.addRow(line)
            self.axes.append((label,length,count))
        self.preview=GridPreview()
        self.preview.setMinimumSize(390,215)
        form.addRow(self.preview)
        self.values={}
        for key,label in [('density','Density (kg/m³)'),('specific_heat','Specific heat (J/kg/K)'),
                          ('conductivity','Conductivity (W/m/K)'),('temperature_K','Initial temperature (K)'),
                          ('power_W','Total uniform power (W)'),('left','X minimum (K)'),('right','X maximum (K)')]:
            value=W.QDoubleSpinBox()
            value.setDecimals(8)
            value.setRange(-1e10 if key=='power_W' else 0,1e10)
            value.setValue(r.get(key,(r['ends_K'] or [300,400])[int(key=='right')]))
            props.addRow(label,value)
            self.values[key]=value
        self.ends=W.QCheckBox('Prescribe temperatures at both X ends')
        self.ends.setChecked(bool(r['ends_K']))
        props.insertRow(5,self.ends)
        self.origin=[]
        for axis,x in zip('XYZ',r['origin_m']):
            field=W.QDoubleSpinBox()
            field.setRange(-1e9,1e9)
            field.setDecimals(10)
            field.setValue(x)
            field.setReadOnly(bool(r['source_hash']))
            props.addRow('Origin '+axis+' (m)',field)
            self.origin.append(field)
        self.status=W.QLabel()
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel)
        outer.addWidget(self.buttons)
        self.ok=self.buttons.button(W.QDialogButtonBox.Ok)
        self.ok.setText('Apply')
        self.buttons.accepted.connect(self.commit)
        self.buttons.rejected.connect(self.reject)
        for w in self.findChildren(W.QAbstractSpinBox):
            w.valueChanged.connect(self.refresh)
        for w in (self.kind,self.mode,self.placement):
            w.currentIndexChanged.connect(self.refresh)
        self.ends.toggled.connect(self.refresh)
        self.refresh()

    def request(self):
        r=deepcopy(self.base)
        kind=self.kind.currentText()
        rank=fd.RANK[kind]
        manual=self.mode.currentText()=='Manual'
        labels={'rod':['Length (m)','Area (m²)'],'plate':['X (m)','Y (m)','Thickness (m)'],
                'brick':['X (m)','Y (m)','Z (m)'],'body':['Volume (m³)'],'shell':['Area (m²)','Thickness (m)']}[kind]
        self.ends.setEnabled(manual)
        self.placement.setEnabled(manual)
        lengths,counts=[],[]
        for i,(label,length,count) in enumerate(self.axes):
            active=i<len(labels)
            label.setVisible(active)
            length.setVisible(active)
            count.setVisible(i<rank and manual)
            if active:
                label.setText(labels[i])
                locked=bool(r['source_hash']) and (i<rank or i==0)
                length.setReadOnly(locked)
                lengths.append(r['lengths_m'][i] if locked else length.value())
            if i<rank:
                counts.append(count.value() if manual else 1)
        fixed=manual and self.ends.isChecked()
        for name in ('left','right'):
            self.values[name].setEnabled(fixed)
        r.update(kind=kind,lengths_m=lengths,counts=counts,mode=self.mode.currentText().lower(),
                 placement=self.placement.currentText().lower() if manual else 'centered',
                 ends_K=[self.values[k].value() for k in ('left','right')] if fixed else None)
        r.update({key:w.value() for key,w in self.values.items() if key in r})
        if not r['source_hash']:
            r['origin_m']=[field.value() for field in self.origin]
        return r

    def refresh(self):
        self.preview.view=None
        self.preview.update()
        self.ok.setEnabled(False)
        automatic=self.mode.currentText()=='Automatic FEM'
        try:
            r=self.request()
            if automatic:
                self.status.setText('Continue to the existing Gmsh size and face settings.')
            else:
                view=fd.prepare(self.model,self.files,r)[1] if self.model else fd.generate(r)[1]
                self.preview.view=view
                self.status.setText(f"{view['physical_nodes']} physical nodes  ·  {view['reservoirs']} reservoirs  ·  "
                                    f"{len(view['links'])} links  ·  {view['capacity_J_K']:.6g} J/K")
            self.ok.setEnabled(True)
        except ValueError as error:
            self.status.setText(str(error).replace('_',' '))

    def commit(self):
        from . import workbench
        try:
            if self.part and shape_signature(self.part.Shape)!=self.base['source_hash']:
                reject('subdivision_source_changed')
            if self.mode.currentText()=='Automatic FEM':
                from .cad_dialog import open_selected
                open_selected(self.part)
            else:
                r=self.request()
                session=self.session
                if session is None:
                    session=Session.create(Path(tempfile.mkdtemp(prefix='fcst-host-')))
                try:
                    session.subdivide(r,self.revision)
                except Exception:
                    if self.session is None:
                        import FreeCAD as App
                        session.close()
                        App.closeDocument(session.doc.Name)
                    raise
                if self.session is None:
                    self.session=session
                    workbench.show(session)
                else:
                    session.panel.refresh()
                    import FreeCADGui as Gui
                    Gui.activeDocument().activeView().fitAll()
                session.panel.select_entity(r['object_id'])
            self.accept()
        except (ValueError,RuntimeError,ReferenceError) as error:
            self.status.setText(str(error).replace('_',' '))


def open_dialog(new=False):
    import FreeCADGui as Gui
    from .workbench import current
    session=current()
    selected=[] if new else Gui.Selection.getSelection()
    if len(selected)>1:
        reject('select_one_cad_object')
    part=existing=None
    if session and not new:
        key=getattr(selected[0],'FCSTEntityId',None) if selected else session.panel.selected
        if key in session.subdivisions:
            existing=session.subdivisions[key]
        elif selected and not hasattr(selected[0],'FCSTEntityId'):
            part=selected[0]
    elif selected:
        part=selected[0]
    if part and not hasattr(part,'Shape'):
        reject('select_one_cad_object')
    dialog=SubdivisionDialog(session,part,existing,Gui.getMainWindow())
    dialog.show()
    return dialog
