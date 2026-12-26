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
from .forms import Pages, Records
from .grid_forms import GridOptions, Interface, Patch
from .controller import Session, shape_signature
from .tasks import Editor, QuantityBox, editing, present, scroll_page, form_column
from .icons import icon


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


def curved_shape(r, bounds):
    """Revolve the meridian at the starting azimuth of the cell."""
    import FreeCAD as App
    import Part
    k = r['kind']
    index = fd.AZIMUTH[k]
    start,stop = bounds[index]
    def point(u,z=0):
        params = [u,start,z] if index else [start,u]
        return App.Vector(*(1000*x for x in fd.local_point(r,params)))
    lo,hi = bounds[1-index]
    if k == 'cylinder':
        a,b = bounds[2]
        corners=[point(lo,a),point(hi,a),point(hi,b),point(lo,b)]
        section=Part.Face(Part.makePolygon(corners+corners[:1]))
    elif k == 'sphere':
        section=Part.Arc(point(lo),point((lo+hi)/2),point(hi)).toShape()
    else:
        section=Part.makeLine(point(lo),point(hi))
    return section.revolve(App.Vector(),App.Vector(0,0,1),math.degrees(stop-start))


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
        elif r['kind'] in fd.AZIMUTH:
            shape=curved_shape(r,bounds)
            shape.Placement=pose.multiply(shape.Placement)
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
    recipe=None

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
        curved=self.recipe['kind'] in fd.AZIMUTH
        lines=[]
        for cell in bounds:
            for corner in product(*cell):
                for axis,(lo,hi) in enumerate(cell):
                    if corner[axis]!=lo:
                        continue
                    steps=16 if curved else 1
                    samples=[]
                    for i in range(steps+1):
                        value=list(corner)
                        value[axis]=lo+(hi-lo)*i/steps
                        samples.append(fd.local_point(self.recipe,value))
                    lines.extend(zip(samples,samples[1:]))
        pixels=[xy(p['local_m']) for p in points]+[xy(v) for pair in lines for v in pair]
        xs,ys=zip(*pixels)
        x,y=(min(xs)+max(xs))/2,(min(ys)+max(ys))/2
        factor=min((self.width()-68)/(max(xs)-min(xs) or 1),(self.height()-66)/(max(ys)-min(ys) or 1))
        def project(values):
            a,b=xy(values)
            return QtCore.QPointF(self.width()/2+(a-x)*factor,self.height()/2+(b-y)*factor)
        painter.setPen(QtGui.QPen(QtGui.QColor('#456578'),1))
        for a,b in lines:
            painter.drawLine(project(a),project(b))
        coords=[project(p['local_m']) for p in points]
        painter.setPen(QtGui.QPen(QtGui.QColor('#76cace'),1.4))
        for a,b in self.view['links']:
            painter.drawLine(coords[a],coords[b])
        painter.setPen(QtCore.Qt.NoPen)
        for i,pt in enumerate(coords):
            painter.setBrush(QtGui.QColor('#ffb666' if i>=self.view['physical_nodes'] else '#b1f6ed'))
            painter.drawEllipse(pt,4,4)
            if 'number' in points[i] and len(points)<=48:
                painter.setPen(QtGui.QColor('white'))
                painter.drawText(pt+QtCore.QPointF(5,-4),str(points[i]['number']))
                painter.setPen(QtCore.Qt.NoPen)
        painter.setPen(QtGui.QColor('white'))
        painter.drawText(12,19,'Local grid   '+'   '.join(['X →','Y ↑','Z ↗'][:len(extent)]))
        painter.end()


class SubdivisionDialog(Editor):
    preferred_size = (1020, 650)

    def __init__(self,session,part,existing,parent,*,draft=None):
        super().__init__(parent)
        self.setWindowTitle('Thermal subdivision')
        self.setObjectName('FCSTSubdivision')
        self.draft=draft
        self.session,self.part=session,part
        self.model=session.store.snapshot() if session else None
        self.revision=self.model['revision'] if session else 0
        self.files={a[2]:a[3] for a in session.store._artifacts() if a[2].startswith(fd.PREFIX)} if session else {}
        self.base=existing or (from_shape(part.Shape) if part else fd.recipe('plate',[1,.6,.002],[4,3]))
        self.editing=existing is not None
        r=self.base
        outer=W.QVBoxLayout(self)
        split=W.QSplitter(QtCore.Qt.Horizontal)
        outer.addWidget(split,1)
        self.tabs=tabs=Pages()
        split.addWidget(tabs)
        split.setChildrenCollapsible(False)
        main,physics=W.QWidget(),W.QWidget()
        tabs.addTab(scroll_page(main),icon('Subdivision'),'Grid')
        tabs.addTab(scroll_page(physics),icon('Add_material'),'Material')
        form=form_column()
        main.setLayout(form)
        props=form_column()
        physics.setLayout(props)
        def combo(label,values,initial):
            widget=W.QComboBox()
            widget.addItems(values)
            widget.setCurrentText(initial)
            widget.setAccessibleName(label)
            form.addRow(label,widget)
            return widget
        self.kind=combo('Object',list(fd.RANK) if existing or r['source_hash'] else ['rod','plate','brick',*fd.AZIMUTH],r['kind'])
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
            length=QuantityBox()
            length.setDecimals(10)
            length.setRange(0,1e9)
            length.setValue(r['lengths_m'][i] if i<len(r['lengths_m']) else .1)
            count=W.QSpinBox()
            count.setObjectName('FCSTCount'+axis)
            count.setRange(1,fd.MAX_NODES)
            count.setSuffix(' nodes')
            count.setValue(int(r['counts'][i]) if i<len(r['counts']) else 2)
            line.setSpacing(12)
            line.addWidget(length,1)
            line.addWidget(count)
            form.addRow(label,line)
            self.axes.append((label,length,count))
        self.sweep=QuantityBox()
        self.sweep.setRange(.001,360)
        self.sweep.setDecimals(6)
        self.sweep.setValue(r.get('sweep_deg',360))
        form.addRow('Azimuth sweep (°)',self.sweep)
        self.sweep_label = form.labelForField(self.sweep)
        self.options=GridOptions(r)
        self.widths=self.options.widths
        tabs.addTab(scroll_page(self.options),icon('Settings'),'Spacing')
        extras=W.QWidget()
        extra=W.QVBoxLayout(extras)
        peers=[(e['id'],e['label']+' '+str(i+1))
               for i,e in enumerate(e for e in (self.model or {}).get('entities',[]) if fd.is_grid(e))
               if e['id']!=r['object_id']]
        if draft is not None:
            peers=[(g['object_id'],g['kind'].title()+' '+str(i+1)) for i,g in enumerate(draft['grids'])
                   if g['object_id']!=r['object_id']]
        self.interfaces=Records('interface',lambda v:Interface(v,peers),r.get('interfaces',[]))
        self.interfaces.add_button.setEnabled(bool(peers))
        if not peers:
            self.interfaces.add_button.setToolTip('Create a second grid before adding an interface.')
        self.incident=Records('incident load',Patch,r.get('incident',[]))
        extra.addWidget(self.interfaces)
        extra.addWidget(self.incident)
        extra.addStretch()
        tabs.addTab(scroll_page(extras),icon('Bind'),'Links')
        self.preview=GridPreview()
        self.preview.setMinimumSize(190,125)
        split.addWidget(self.preview)
        split.setSizes([570,410])
        self.values={}
        for key,label in [('density','Density (kg/m³)'),('specific_heat','Specific heat (J/kg/K)'),
                          ('conductivity','Conductivity (W/m/K)'),('temperature_K','Initial temperature (K)'),
                          ('power_W','Total uniform power (W)'),('left','X minimum (K)'),('right','X maximum (K)')]:
            value=QuantityBox()
            value.setDecimals(8)
            value.setRange(-1e10 if key=='power_W' else 0,1e10)
            value.setValue(r.get(key,(r['ends_K'] or [300,400])[int(key=='right')]))
            props.addRow(label,value)
            self.values[key]=value
        self.ends=W.QCheckBox('Prescribe temperatures at both X ends')
        self.ends.setChecked(bool(r['ends_K']))
        props.insertRow(5,self.ends)
        origin_row=W.QHBoxLayout()
        form.addRow('Origin (m)',origin_row)
        self.origin=[]
        for axis,x in zip('XYZ',r['origin_m']):
            field=QuantityBox()
            field.setRange(-1e9,1e9)
            field.setDecimals(10)
            field.setValue(x)
            field.setReadOnly(bool(r['source_hash']))
            field.setAccessibleName('Origin '+axis+' (m)')
            origin_row.addWidget(W.QLabel(axis))
            origin_row.addWidget(field,1)
            self.origin.append(field)
        self.status=W.QLabel()
        self.status.setWordWrap(True)
        self.buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel)
        self.footer(outer,self.status,self.buttons)
        self.ok=self.buttons.button(W.QDialogButtonBox.Ok)
        self.ok.setText('Apply')
        self.buttons.accepted.connect(self.commit)
        self.buttons.rejected.connect(self.reject)
        for w in self.findChildren(W.QAbstractSpinBox):
            w.valueChanged.connect(self.refresh)
        for w in (self.kind,self.mode,self.placement):
            w.currentIndexChanged.connect(self.refresh)
        for section in (self.options,self.interfaces,self.incident):
            section.changed.connect(self.refresh)
        self.ends.toggled.connect(self.refresh)
        self.refresh()

    def request(self):
        r=deepcopy(self.base)
        kind=self.kind.currentText()
        rank=fd.RANK[kind]
        manual=self.mode.currentText()=='Manual'
        labels={'rod':['Length (m)','Area (m²)'],'plate':['X (m)','Y (m)','Thickness (m)'],
                'brick':['X (m)','Y (m)','Z (m)'],'body':['Volume (m³)'],'shell':['Area (m²)','Thickness (m)'],
                'cylinder_shell':['Radius (m) / angle','Length (m) / Z','Thickness (m)'],
                'cylinder':['Inner radius (m) / R','Outer radius (m) / angle','Length (m) / Z'],
                'disk':['Inner radius (m) / R','Outer radius (m) / angle','Thickness (m)'],
                'sphere':['Radius (m) / latitude','Thickness (m) / longitude'],
                'cone':['Base radius (m) / angle','Slant (m) / slope','Thickness (m)']}[kind]
        self.sweep.setVisible(kind in fd.AZIMUTH)
        self.sweep_label.setVisible(kind in fd.AZIMUTH)
        self.ends.setEnabled(manual and kind not in ('sphere','cone','cylinder_shell'))
        self.ends.setText('Prescribe both radii (inner, outer)' if kind in fd.AZIMUTH else 'Prescribe temperatures at both X ends')
        self.placement.setEnabled(manual)
        lengths,counts=[],[]
        for i,(label,length,count) in enumerate(self.axes):
            active=i<len(labels)
            label.setVisible(active)
            length.setVisible(active)
            count.setVisible(i<rank and manual)
            if active:
                label.setText(labels[i])
                length.setAccessibleName(labels[i])
                count.setAccessibleName('XYZ'[i]+' physical nodes')
                locked=bool(r['source_hash']) and (i<rank or i==0)
                length.setReadOnly(locked)
                lengths.append(r['lengths_m'][i] if locked else length.value())
            if i<rank:
                counts.append(count.value() if manual else 1)
        fixed=self.ends.isEnabled() and self.ends.isChecked()
        for name in ('left','right'):
            self.values[name].setEnabled(fixed)
        r.update(kind=kind,lengths_m=lengths,counts=counts,mode=self.mode.currentText().lower(),
                 placement=self.placement.currentText().lower() if manual else 'centered',
                 ends_K=[self.values[k].value() for k in ('left','right')] if fixed else None)
        r.update({key:w.value() for key,w in self.values.items() if key in r})
        if not r['source_hash']:
            r['origin_m']=[field.value() for field in self.origin]
        for key in fd.OPTIONS:
            r.pop(key,None)
        values=self.options.values(kind,counts,r['placement']=='edge',self.sweep.value())
        for key,section in [('interfaces',self.interfaces),('incident',self.incident)]:
            if section.rows:
                values[key]=section.value()
        r['version']=1
        if values or kind in fd.AZIMUTH:
            r.update(version=2,spacing=[None]*rank,numbering=None,interfaces=[],incident=[],
                     sweep_deg=self.sweep.value() if kind in fd.AZIMUTH else 360)
            r.update(values)
        return r

    def refresh(self):
        self.preview.view=None
        self.widths.clear()
        self.preview.update()
        self.ok.setEnabled(False)
        automatic=self.mode.currentText()=='Automatic FEM'
        self.ok.setText('Mesh settings' if automatic else 'Apply')
        try:
            r=self.request()
            if automatic:
                self.status.setText('Continue to the existing Gmsh size and face settings.')
            else:
                from .review import new_model
                if self.draft is not None:
                    fd.validate(r)
                    view=fd.generate(r)[1]
                elif self.session and self.session.assembly:
                    from fcst_app import assembly
                    doc=deepcopy(self.session.assembly)
                    if not self.editing:reject('use_assembly_editor')
                    doc['grids']=[r if x['object_id']==r['object_id'] else x for x in doc['grids']]
                    summary=assembly.preview(self.session.store,doc,self.revision)
                    view=fd.generate(r)[1]
                    view['project_nodes']=summary['physical_nodes']+summary['fem_nodes']
                else:
                    view=fd.prepare(self.model or new_model(),self.files,r)[1]
                rows=[]
                for i in range(len(r['counts'])):
                    widths=dict.fromkeys(tuple(p['bounds_m'][i]) for p in view['points'] if p['bounds_m'])
                    unit='rad' if i==fd.AZIMUTH.get(r['kind']) or r['kind']=='sphere' else 'm'
                    rows.append(f'Axis {i} ({unit})  '+', '.join(f'{b-a:.6g}' for a,b in widths))
                self.widths.setPlainText('\n'.join(rows))
                self.preview.recipe=r
                self.preview.view=view
                self.status.setText(f"{view['physical_nodes']} physical nodes  ·  {view['reservoirs']} reservoirs  ·  "
                                    f"{len(view['links'])} links  ·  {view['capacity_J_K']:.6g} J/K  ·  "
                                    f"{view.get('project_nodes',len(view['points']))} project nodes")
            self.ok.setEnabled(True)
        except ValueError as error:
            self.status.setText(str(error).replace('_',' '))

    def commit(self):
        from . import workbench
        try:
            if self.draft is not None:
                self.edited_recipe=self.request()
                fd.validate(self.edited_recipe)
                self.accept()
                return
            if self.part and shape_signature(self.part.Shape)!=self.base['source_hash']:
                reject('subdivision_source_changed')
            if self.mode.currentText()=='Automatic FEM':
                from .cad_dialog import open_selected
                open_selected(self.part, previous=self)
                return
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
    if editing():
        return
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
    return present(SubdivisionDialog(session,part,existing,None),'Subdivision')
