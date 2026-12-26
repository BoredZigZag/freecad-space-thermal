# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD boundary for explicit shell groups, solid partitions and mixed projects."""
import math
import uuid

from PySide6 import QtWidgets as W
from fcst_app import assembly, subdivision as fd
from fcst_app.persistence import encode, reject
from fcst_contracts import loads
from .controller import shape_signature
from .subdivision import from_shape, SubdivisionDialog
from .forms import Pages, Records, choice, number
from .icons import icon
from .tasks import Editor, QuantityBox, editing, present, scroll_page


def signature(shape):
    """Independent of the order of faces. Never match by FaceN alone."""
    return assembly.digest(sorted(shape_signature(f) for f in shape.Faces))


def capture(source, solids=None):
    """Check the actual solids, not just the sum of their bounding volumes."""
    if source.isNull() or not source.isValid():
        reject('region_source')
    shell=solids is None
    shapes=list(source.Faces if shell else solids)
    if not 1<=len(shapes)<=64:
        reject('region_count')
    if shell:
        measure=lambda shape:shape.Area*1e-6
    else:
        measure=lambda shape:shape.Volume*1e-9
        if not source.Solids or source.Volume<=0:
            reject('region_solid_required')
        for i,piece in enumerate(shapes):
            if (piece.isNull() or not piece.isValid() or piece.ShapeType!='Solid'
                    or not piece.isClosed() or piece.Volume<=0):
                reject('region_solid_required')
            if not math.isclose(piece.common(source).Volume,piece.Volume,rel_tol=1e-8):
                reject('region_outside')
            for other in shapes[:i]:
                if piece.common(other).Volume>1e-8*min(piece.Volume,other.Volume):
                    reject('region_overlap')
    if not math.isclose(math.fsum(map(measure,shapes)),measure(source),rel_tol=1e-8):
        reject('region_gap')
    parts=[]
    for shape in shapes:
        primitive=from_shape(shape)
        allowed='plate' if shell else 'brick'
        params=None
        if primitive['kind']==allowed:
            params=dict(kind=allowed,origin_m=primitive['origin_m'],rotation=primitive['rotation'],
                        lengths_m=primitive['lengths_m'][:fd.RANK[allowed]])
        parts.append(dict(signature=signature(shape),measure=measure(shape),
                          center_m=[v*.001 for v in shape.CenterOfMass],
                          brep=shape.exportBrepToString(),primitive=params))
    if len({p['signature'] for p in parts})!=len(parts):
        reject('region_ambiguous')
    data=dict(kind='shell' if shell else 'body',source_hash=signature(source),total=measure(source),parts=parts)
    loads(encode(data))
    return data


def reconcile(data, source, solids=None):
    shapes=source.Faces if solids is None else solids
    old=[p['signature'] for p in data['parts']]
    actual=[signature(s) for s in shapes]
    if (signature(source)!=data['source_hash'] or sorted(old)!=sorted(actual)
            or len(set(actual))!=len(actual)):
        reject('region_reassignment_required')
    return [actual.index(s) for s in old]


def regions(data, assignments, *, previous=None):
    """Build one lump per group or a local Cartesian grid on one recognized piece."""
    if len(assignments)!=len(data['parts']):
        reject('region_gap')
    grouped={}
    for part,(name,counts) in zip(data['parts'],assignments):
        if not name.strip():
            reject('region_gap')
        grouped.setdefault(name,[]).append((part['signature'],counts))
    key=assembly.digest(data)
    groups=[]
    grids=[]
    for rows in grouped.values():
        members=[s for s,_ in rows]
        manual=any(counts for _,counts in rows)
        geometry=assembly.region_geometry(key,data,members,manual)
        kind=geometry['kind']
        old=(previous or {}).get(tuple(sorted(members)))
        lengths=geometry.pop('lengths_m')
        if kind in ('shell','plate'):
            lengths=lengths+[(old['lengths_m'][-1] if old else .001)]
        r=fd.recipe(kind,lengths,rows[0][1],object_id=old['object_id'] if old else str(uuid.uuid4()),
                    origin_m=geometry['origin_m'],rotation=geometry['rotation'],source_hash=geometry['source_hash'],
                    mode='manual' if manual else 'lumped')
        if old:
            for field in ('density','specific_heat','conductivity','power_W','temperature_K'):
                r[field]=old[field]
        fd.validate(r)
        groups.append(dict(object_id=r['object_id'],members=members))
        grids.append(r)
    return dict(capture=key,groups=groups),grids


def region_shapes(doc,files):
    import Part
    shapes={}
    for part in doc['partitions']:
        data=assembly.capture_data(part['capture'],files)
        by_id={}
        for p in data['parts']:
            shape=Part.Shape()
            shape.importBrepFromString(p['brep'])
            if not shape.isValid() or signature(shape)!=p['signature']:
                reject('region_reassignment_required')
            by_id[p['signature']]=shape
        for group in part['groups']:
            shapes[group['object_id']]=Part.makeCompound([by_id[s] for s in group['members']])
    return shapes


class PointWeight(W.QWidget):
    def __init__(self, point, options):
        super().__init__()
        point=point or {}
        row=W.QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        self.point=choice(options,point.get('point_id'))
        self.weight=number(point.get('weight',''))
        self.point.setAccessibleName('Mesh point')
        self.weight.setAccessibleName('Weight')
        row.addWidget(self.point,2)
        row.addWidget(W.QLabel('Weight'))
        row.addWidget(self.weight,1)

    def value(self):
        return dict(point_id=self.point.currentData(),weight=float(self.weight.text()))


class AssemblyDialog(Editor):
    preferred_size = (840, 560)

    def __init__(self,session,selection,parent=None):
        super().__init__(parent)
        self.setWindowTitle('Thermal regions and interfaces')
        self.setObjectName('FCSTAssembly')
        self.session=session
        self.selection=selection
        self.model=session.store.snapshot()
        self.revision=self.model['revision']
        self.files={a[2]:a[3] for a in session.store._artifacts()}
        self.doc=assembly.current(self.model,self.files)
        self.data=None
        self.live=False
        self.pending={}
        self.captures={}
        outer=W.QVBoxLayout(self)
        self.tabs=Pages()
        outer.addWidget(self.tabs,1)
        page=W.QWidget()
        self.tabs.addTab(scroll_page(page),icon('Regions'),'CAD coverage')
        layout=W.QVBoxLayout(page)
        bar=W.QHBoxLayout()
        layout.addLayout(bar)
        def button(title,action,row):
            symbol = {'Capture faces':'Surface', 'Check solids':'Apply', 'Add link':'Bind',
                      'Add lump':'Add_node', 'Add plate':'Add_face',
                      'Edit grid…':'Edit', 'Remove grid':'Cancel', 'Remove link':'Cancel',
                      'Update link':'Apply', 'Weight source points…':'Bind', 'Weight target points…':'Bind'}.get(title, 'Regions')
            widget=W.QPushButton(icon(symbol), title)
            widget.clicked.connect(action)
            row.addWidget(widget)
        self.which=W.QComboBox()
        self.which.addItem('New partition')
        for i,_ in enumerate(self.doc['partitions']):
            self.which.addItem('Partition '+str(i+1))
        bar.addWidget(self.which)
        self.which.currentIndexChanged.connect(self.load_partition)
        button('Capture faces',lambda:self.measure(True),bar)
        button('Check solids',lambda:self.measure(False),bar)
        self.table=W.QTableWidget(0,4)
        self.table.setMinimumHeight(85)
        self.table.setHorizontalHeaderLabels(['Piece','SI measure','Group','Counts or blank'])
        self.table.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table)
        build=W.QHBoxLayout()
        layout.addLayout(build)
        hint=W.QLabel('Share a group for one lump. Enter counts such as 4,3 for a plate.')
        hint.setWordWrap(True)
        build.addWidget(hint,1)
        button('Build groups and review interfaces',self.group,build)
        page=W.QWidget()
        self.tabs.addTab(scroll_page(page),icon('Bind'),'Assembly')
        layout=W.QVBoxLayout(page)
        layout.setSpacing(12)
        layout.addWidget(W.QLabel('Thermal links'))
        self.links=W.QTableWidget(0,3)
        self.links.setHorizontalHeaderLabels(['From','To','Conductance (W/K)'])
        self.links.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.links.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.links.setSelectionMode(W.QAbstractItemView.SingleSelection)
        self.links.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.links.currentCellChanged.connect(lambda row,*_:self.select_link(row) if row>=0 else None)
        layout.addWidget(self.links,1)
        bar=W.QHBoxLayout()
        layout.addLayout(bar)
        self.left,self.right=W.QComboBox(),W.QComboBox()
        for field,name in ((self.left,'From port'),(self.right,'To port')):
            field.setAccessibleName(name)
            field.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            field.setMinimumContentsLength(10)
        self.coefficient=QuantityBox()
        self.coefficient.setDecimals(6)
        self.coefficient.setRange(.000001,1e9)
        self.coefficient.setValue(1)
        self.coefficient.setSuffix(' W/K')
        for title,field in [('From',self.left),('To',self.right),('Conductance',self.coefficient)]:
            bar.addWidget(W.QLabel(title))
            bar.addWidget(field,1)
        bar=W.QHBoxLayout()
        layout.addLayout(bar)
        button('Add link',self.link,bar)
        button('Update link',lambda:self.change_link(False),bar)
        button('Remove link',lambda:self.change_link(True),bar)
        if self.session.thermal_input:
            bar=W.QHBoxLayout()
            layout.addLayout(bar)
            button('Weight source points…',lambda:self.weighted(self.left),bar)
            button('Weight target points…',lambda:self.weighted(self.right),bar)
        page=W.QWidget()
        self.tabs.addTab(scroll_page(page),icon('Subdivision'),'Grids')
        layout=W.QVBoxLayout(page)
        self.grids=W.QTableWidget(0,3)
        self.grids.setHorizontalHeaderLabels(['Component','Method','Node counts'])
        self.grids.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.grids.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.grids.setSelectionMode(W.QAbstractItemView.SingleSelection)
        self.grids.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.grids.cellDoubleClicked.connect(lambda *_:self.edit_grid())
        layout.addWidget(self.grids,1)
        bar=W.QHBoxLayout()
        layout.addLayout(bar)
        button('Add lump',lambda:self.add(fd.recipe('body',[.001],[],mode='lumped')),bar)
        button('Add plate',lambda:self.add(fd.recipe('plate',[1,1,.001],[4,3])),bar)
        button('Edit grid…',self.edit_grid,bar)
        button('Remove grid',self.remove_grid,bar)
        self.status=W.QLabel()
        self.status.setWordWrap(True)
        controls=W.QDialogButtonBox(W.QDialogButtonBox.Apply|W.QDialogButtonBox.Cancel)
        self.footer(outer,self.status,controls)
        controls.rejected.connect(self.reject)
        self.commit_button=controls.button(W.QDialogButtonBox.Apply)
        self.commit_button.clicked.connect(self.commit)
        self.table.itemChanged.connect(lambda:self.commit_button.setEnabled(False))
        self.write()
        if not self.doc['grids'] and not self.doc['partitions']:
            self.status.setText('Capture one shell or check a solid and its partitions.'
                                if selection else 'Add a lump or plate to start an assembly.')
        if not selection:
            self.tabs.setCurrentIndex(1 if self.doc['links'] else 2)

    def load_partition(self,index):
        self.live=False
        self.data=None
        self.table.setRowCount(0)
        if index:
            part=self.doc['partitions'][index-1]
            self.data=assembly.capture_data(part['capture'],self.files|self.captures)
            self.fill(part)

    def fill(self,part=None):
        self.table.setRowCount(len(self.data['parts']))
        recipes={r['object_id']:r for r in self.doc['grids']}
        for i,p in enumerate(self.data['parts']):
            name,counts=str(i+1),''
            if part:
                for j,g in enumerate(part['groups']):
                    if p['signature'] in g['members']:
                        name=str(j+1)
                        counts=','.join(str(int(n)) for n in recipes[g['object_id']]['counts'])
            for col,value in enumerate((str(i+1),format(p['measure'],'.8g'),name,counts)):
                item=W.QTableWidgetItem(value)
                if col<2:
                    from PySide6 import QtCore
                    item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                self.table.setItem(i,col,item)
        self.commit_button.setEnabled(False)

    def measure(self,shell):
        try:
            if not self.selection or shell and len(self.selection)!=1:
                reject('region_selection')
            self.solids=None if shell else self.selection[1:]
            self.data=capture(self.selection[0].Shape,None if shell else [s.Shape for s in self.solids])
            self.live=True
            self.fill()
            self.status.setText('Coverage checked. Review group assignments before applying.')
        except (ValueError,RuntimeError,ReferenceError) as error:
            self.status.setText(str(error))

    def group(self):
        try:
            if not self.data:
                reject('region_selection')
            rows=[]
            for i in range(self.table.rowCount()):
                text=self.table.item(i,3).text().strip()
                rows.append((self.table.item(i,2).text().strip(),[int(n) for n in text.split(',')] if text else []))
            index=self.which.currentIndex()-1
            old=self.doc['partitions'][index]['groups'] if index>=0 else []
            ids={g['object_id'] for g in old}
            previous={tuple(sorted(g['members'])):r for g in old for r in self.doc['grids']
                      if r['object_id']==g['object_id']}
            part,grids=regions(self.data,rows,previous=previous)
            if index>=0:
                self.doc['partitions'][index]=part
            else:
                self.doc['partitions'].append(part)
                self.which.addItem('Partition '+str(len(self.doc['partitions'])))
                self.which.blockSignals(True)
                self.which.setCurrentIndex(len(self.doc['partitions']))
                self.which.blockSignals(False)
            self.doc['grids']=[r for r in self.doc['grids'] if r['object_id'] not in ids]+grids
            self.captures[assembly.CAPTURES+part['capture']+'.json']=encode(self.data)
            if self.live:
                self.pending[part['capture']]=(self.data,self.solids)
            self.tabs.setCurrentIndex(1)
            self.write()
        except (ValueError,KeyError,IndexError,TypeError) as error:
            self.status.setText(str(error))

    def write(self):
        self.grids.setRowCount(len(self.doc['grids']))
        for i,r in enumerate(self.doc['grids']):
            title=f"{i+1}  {r['kind'].replace('_',' ').title()}"
            for col,text in enumerate((title,r['mode'].title(),' × '.join(str(int(n)) for n in r['counts']) or '1')):
                self.grids.setItem(i,col,W.QTableWidgetItem(text))
        self.preview()

    def add(self,r):
        self.doc['grids'].append(r)
        self.write()
        self.grids.selectRow(len(self.doc['grids'])-1)

    def edit_grid(self):
        row=self.grids.currentRow()
        if row<0:
            self.status.setText('Select a grid to edit.')
            return
        dialog=SubdivisionDialog(self.session,None,self.doc['grids'][row],self,draft=self.doc)
        dialog.prepare('Subdivision',*dialog.preferred_size)
        if dialog.exec()==W.QDialog.Accepted:
            self.doc['grids'][row]=dialog.edited_recipe
            self.write()
        dialog.deleteLater()

    def remove_grid(self):
        row=self.grids.currentRow()
        if row<0:
            self.status.setText('Select a grid to remove.')
            return
        key=self.doc['grids'][row]['object_id']
        if any(g['object_id']==key for p in self.doc['partitions'] for g in p['groups']):
            self.status.setText('Edit this group on the CAD coverage page.')
            return
        if any(link[side].get('object_id')==key for link in self.doc['links'] for side in ('a','b')):
            self.status.setText('Remove the links to this grid first.')
            return
        self.doc['grids'].pop(row)
        self.write()

    def weighted(self, field):
        window=Editor(self)
        window.setWindowTitle('Weighted FEM port')
        box=W.QVBoxLayout(window)
        box.addWidget(W.QLabel('Choose distinct mesh points with positive weights that sum to one.'))
        options=[(p['id'],f"Point {i+1} · "+', '.join(f'{v:g}' for v in p['position'])+' m')
                 for i,p in enumerate(self.session.thermal_input['spatial']['points'])]
        rows=Records('point',lambda v:PointWeight(v,options),(field.currentData() or {}).get('points',[]))
        box.addWidget(scroll_page(rows),1)
        message=W.QLabel()
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok | W.QDialogButtonBox.Cancel)
        window.footer(box,message,buttons)
        buttons.rejected.connect(window.reject)
        def apply():
            try:
                spec=dict(points=rows.value())
                assembly.port(spec,{},dict(options))
            except ValueError:
                message.setText('Check the points and weights. The total must be 1.')
                return
            field.addItem(f"Weighted port ({len(spec['points'])} points)",spec)
            field.setCurrentIndex(field.count()-1)
            window.accept()
        buttons.accepted.connect(apply)
        window.prepare('Bind',670,450)
        window.exec()
        window.deleteLater()

    def link_value(self):
        a,b=self.left.currentData(),self.right.currentData()
        if not a or not b or a==b:
            self.status.setText('Choose two different ports.')
            return
        return dict(a=a,b=b,conductance_W_K=self.coefficient.value())

    def link(self):
        value=self.link_value()
        if value:
            self.doc['links'].append(value)
            self.write()

    def select_link(self,row,*_):
        link=self.doc['links'][row]
        for field,key in ((self.left,'a'),(self.right,'b')):
            field.setCurrentIndex(next((i for i in range(field.count()) if field.itemData(i)==link[key]),-1))
        self.coefficient.setValue(link['conductance_W_K'])

    def change_link(self,remove):
        row=self.links.currentRow()
        if row<0:
            self.status.setText('Select a link first.')
            return
        if remove:
            self.doc['links'].pop(row)
        else:
            value=self.link_value()
            if not value:
                return
            self.doc['links'][row]=value
        self.write()

    def preview(self):
        self.commit_button.setEnabled(False)
        try:
            options=[]
            for i,r in enumerate(self.doc['grids']):
                fd.validate(r)
                ports=['lump'] if math.prod(r['counts'])==1 else []
                if r['kind'] in ('rod','plate','brick') and r['ends_K'] is None:
                    ports+=['min','max']
                for port in ports:
                    options.append((f"{i+1} {r['kind']} {port}",dict(object_id=r['object_id'],port=port)))
            if self.session.thermal_input:
                for i,p in enumerate(self.session.thermal_input['spatial']['points']):
                    options.append((f"FEM {i+1} {p['position']}",dict(points=[dict(point_id=p['id'],weight=1)])))
            self.links.blockSignals(True)
            self.links.setCurrentCell(-1,-1)
            self.links.setRowCount(len(self.doc['links']))
            for i,link in enumerate(self.doc['links']):
                for col,key in enumerate(('a','b')):
                    port=link[key]
                    title=next((label for label,spec in options if spec==port),None)
                    if title is None and 'points' in port:
                        title=f"Weighted FEM port {i+1}{key}"
                        options.append((title,port))
                    self.links.setItem(i,col,W.QTableWidgetItem(title or 'Unassigned'))
                self.links.setItem(i,2,W.QTableWidgetItem(str(link['conductance_W_K'])))
            self.links.blockSignals(False)
            for field in (self.left,self.right):
                field.clear()
                for text,value in options:
                    field.addItem(text,value)
            if self.right.count()>1:
                self.right.setCurrentIndex(1)
            view=assembly.preview(self.session.store,self.doc,self.revision,self.captures)
            self.status.setText(f"{view['regions']} CAD regions   {view['physical_nodes']} manual nodes   "
                                f"{view['fem_nodes']} FEM nodes   {view['capacity_J_K']:.6g} J/K   {view['power_W']:.6g} W")
            self.commit_button.setEnabled(True)
        except (ValueError,KeyError,TypeError,AttributeError) as error:
            self.status.setText(str(error))

    def commit(self):
        try:
            captures={}
            for part in self.doc['partitions']:
                key=part['capture']
                if key in self.pending:
                    data,solids=self.pending[key]
                    reconcile(data,self.selection[0].Shape,None if solids is None else [s.Shape for s in solids])
                    path=assembly.CAPTURES+key+'.json'
                    captures[path]=self.captures[path]
            self.session.assemble(self.doc,self.revision,captures)
            self.session.panel.refresh()
            self.accept()
        except (ValueError,RuntimeError,ReferenceError) as error:
            self.status.setText(str(error))


def open_regions():
    import FreeCADGui as Gui
    from . import workbench
    if editing():
        return
    session=workbench.current()
    selection=[s for s in Gui.Selection.getSelection() if hasattr(s,'Shape') and not hasattr(s,'FCSTEntityId')]
    new=session is None
    if new:
        from pathlib import Path
        import tempfile
        from .controller import Session
        session=Session.create(Path(tempfile.mkdtemp(prefix='fcst-assembly-')))
        workbench.show(session)
    dialog=AssemblyDialog(session,selection)
    if new:
        def cancel(result):
            if result != W.QDialog.Rejected:
                return
            import FreeCAD as App
            if (not session.closed and session.doc.Name in workbench.SESSIONS
                    and session.store.snapshot()['revision']==0):
                session.close()
                App.closeDocument(session.doc.Name)
        dialog.finished.connect(cancel)
    return present(dialog,'Regions')
