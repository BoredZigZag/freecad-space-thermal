# SPDX-License-Identifier: LGPL-2.1-or-later
"""Select exterior faces by their FreeCAD references and build typed boundary cards."""
from uuid import UUID
from PySide6 import QtWidgets as W
from fcst_app.persistence import reject
from .forms import choice, number
from .tasks import form_column


class FaceCondition(W.QWidget):
    def __init__(self, part):
        super().__init__()
        form = form_column()
        self.setLayout(form)
        self.kind = choice([('temperature','Temperature'), ('total_power','Total power'),
                            ('surface_flux','Surface flux'), ('convection','Convection'),
                            ('contact','Contact between faces')])
        faces = [(f'Face{i}', f'Face {i}   ·   {face.Area*1e-6:.6g} m²')
                 for i,face in enumerate(part.Shape.Faces,1)]
        self.face = choice(faces)
        self.other = choice(faces)
        self.other.setCurrentIndex(min(1,len(faces)-1))
        form.addRow('Condition', self.kind)
        form.addRow('Face', self.face)
        form.addRow('To face', self.other)
        self.fields = {}
        for key, title in [('temperature','Temperature (K)'), ('total_power','Total power (W)'),
                           ('surface_flux','Surface flux (W/m²)'), ('ambient','Ambient temperature (K)'),
                           ('coefficient','Coefficient (W/m² K)'), ('area_m2','Contact area (m²)'),
                           ('minimum_temperature_K','Minimum temperature (K)'),
                           ('maximum_temperature_K','Maximum temperature (K)'),
                           ('maximum_power_W','Maximum power (W)'), ('calibration_id','Calibration ID')]:
            self.fields[key] = number('')
            form.addRow(title,self.fields[key])
        self.fields['calibration_id'].setPlaceholderText('Calibration record UUID')
        self.kind.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def refresh(self):
        kind = self.kind.currentData()
        form = self.layout()
        form.labelForField(self.face).setText('From face' if kind=='contact' else 'Face')
        form.setRowVisible(self.other,kind=='contact')
        visible = {'contact':{'area_m2','coefficient','minimum_temperature_K','maximum_temperature_K',
                               'maximum_power_W','calibration_id'}, 'convection':{'ambient','coefficient'}}
        for key, widget in self.fields.items():
            form.setRowVisible(widget,key in visible.get(kind,{kind}))

    def value(self):
        def read(key):
            try:
                return float(self.fields[key].text())
            except ValueError:
                reject('cad_boundary_card')
        kind, face = self.kind.currentData(), self.face.currentData()
        if kind=='contact':
            calibration = self.fields['calibration_id'].text().strip()
            try:
                if str(UUID(calibration))!=calibration:
                    reject('cad_contact_card')
            except ValueError:
                reject('cad_contact_card')
            if face==self.other.currentData():
                reject('cad_contact_selection')
            return dict(kind=kind, from_face_ref=face, to_face_ref=self.other.currentData(),
                        area_m2=read('area_m2'), coefficient_SI=read('coefficient'), gap_m=0,
                        minimum_temperature_K=read('minimum_temperature_K'),
                        maximum_temperature_K=read('maximum_temperature_K'),
                        maximum_power_W=read('maximum_power_W'), calibration_id=calibration)
        if kind=='convection':
            return dict(kind=kind,face_ref=face,coefficient_W_per_m2_K=read('coefficient'),
                        ambient_temperature=dict(value=read('ambient'),unit='K'))
        unit = {'temperature':'K','surface_flux':'W/m2','total_power':'W'}[kind]
        return dict(kind=kind,face_ref=face,value=dict(value=read(kind),unit=unit))
