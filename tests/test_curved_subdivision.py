# SPDX-License-Identifier: MIT OR Apache-2.0
import math
import unittest

from fcst_app import subdivision as fd
from fcst_app.persistence import Package, PersistenceError
from fcst_app.store import ProjectStore
from fcst_host.review import new_model


class CurvedTests(unittest.TestCase):
    def setUp(self):
        self.store=ProjectStore.create(':memory:',new_model())
        self.addCleanup(self.store.close)

    def test_analytic_measures_and_periodic_links(self):
        for k,d,c,v,links in [
                ('cylinder_shell',[2,3,.1],[12,4],1.2,84),
                ('cylinder',[0,2,3],[3,12,4],12,348),
                ('disk',[0,2,.1],[4,12],.4,84),
                ('cone',[2,3,.1],[12,4],.6,84),
                ('sphere',[2,.1],[6,12],1.6,132)]:
            with self.subTest(kind=k):
                r=fd.recipe(k,d,c,density=2,specific_heat=3)
                entities,view=fd.generate(r)
                self.assertEqual(view['physical_nodes'],math.prod(c))
                self.assertAlmostEqual(view['volume_m3'],math.pi*v)
                self.assertAlmostEqual(view['capacity_J_K'],6*math.pi*v)
                self.assertEqual(len(view['links']),links)
                points={tuple(p['position_m']) for p in view['points']}
                self.assertEqual(len(points),math.prod(c))
                self.assertTrue(all(e['conductance']['value']>0 for e in entities if e['kind']=='conductor'))
                partial=fd.generate(dict(r,sweep_deg=180))[1]
                self.assertAlmostEqual(partial['capacity_J_K'],3*math.pi*v)
                self.assertEqual(len(partial['links']),links-math.prod(c)//12)
                if k!='cylinder_shell':
                    with self.assertRaisesRegex(PersistenceError,'use_centered'):
                        fd.generate(dict(r,placement='edge'))

    def test_spacing_numbering_and_seam(self):
        r=fd.recipe('cylinder_shell',[1,2,.1],[3,2],placement='edge',spacing=[[0,.1,.5,1],[0,1]],
                    incident=[dict(source='radiation',face='surface',bounds=[[.95,1],[0,1]],flux_W_m2=2)],
                    numbering=dict(submodel='Tank',start=40,order=[1,0]))
        view=fd.preview(self.store,r,0)
        self.assertEqual([p['number'] for p in view['points']],[40,42,44,41,43,45])
        self.assertAlmostEqual(view['power_W'],.4*math.pi)
        self.assertEqual({row['node_id'] for row in view['incident_map']},{view['points'][i]['id'] for i in (0,3)})
        self.assertIn([2,0],view['links'])
        for cuts in ([0,.1,.1,1],[0,1],[0,.2,.5,.99],[0,-.2,.5,1],[0,True,.5,1]):
            with self.assertRaisesRegex(PersistenceError,'spacing'):
                fd.preview(self.store,dict(r,spacing=[cuts,None]),0)
        for extra in (dict(bounds=[[0,1],[.5,.5]]),dict(power_W=1),dict(face='bottom')):
            with self.assertRaises(PersistenceError):
                fd.preview(self.store,dict(r,incident=[dict(r['incident'][0],**extra)]),0)
        fd.apply(self.store,r,0,'first')
        other=fd.recipe('plate',[1,1,.1],[2,2],numbering=dict(submodel='tank',start=45,order=[0,1]))
        with self.assertRaisesRegex(PersistenceError,'collision'):
            fd.apply(self.store,other,1,'other')
        other['numbering']['order']=[0,0]
        with self.assertRaisesRegex(PersistenceError,'numbering'):
            fd.preview(self.store,other,1)
        r['numbering']['start']=1
        self.assertEqual([p['id'] for p in view['points']],[p['id'] for p in fd.preview(self.store,r,1)['points']])

    def test_shared_owners_portable_undo(self):
        s=self.store
        a=fd.recipe('plate',[1,2,.1],[2,3],placement='edge',density=2,specific_heat=5)
        b=fd.recipe('plate',[1,2,.1],[2,3],placement='edge',density=3,specific_heat=5,
                    origin_m=[1,0,0],interfaces=[dict(mode='share',peer=a['object_id'],side='min')])
        fd.apply(s,a,0,'left')
        before=s.snapshot()
        self.assertEqual(fd.preview(s,dict(b,interfaces=[]),1)['project_nodes'],12)
        self.assertEqual(fd.preview(s,b,1)['project_nodes'],9)
        fd.apply(s,b,1,'right')
        nodes=[e for e in s.snapshot()['entities'] if e['kind']=='node']
        self.assertAlmostEqual(sum(e['capacity']['value'] for e in nodes),5)
        with self.assertRaisesRegex(PersistenceError,'share'):
            fd.apply(s,dict(a,counts=[2,4]),2,'mismatch')
        with ProjectStore.create(':memory:',package=Package.from_zip(s.export_package().zip_bytes())) as reopened:
            self.assertEqual(reopened.snapshot(),s.snapshot())
            reopened.apply('test',{'changes.undo'},before['project_id'],2,'undo',{'revision':2},operation='changes.undo')
            self.assertCountEqual(reopened.snapshot()['entities'],before['entities'])

    def test_annular_interfaces(self):
        for kind in ('cylinder','disk'):
            with self.subTest(kind=kind):
                c=[2,4,2] if kind=='cylinder' else [2,4]
                a=fd.recipe(kind,[1,2,3],c,conductivity=4,placement='edge')
                b=fd.recipe(kind,[2,4,3],[1,3]+c[2:],conductivity=2,
                            interfaces=[dict(mode='contact',side='min',peer=a['object_id'],h_W_m2K=10)])
                def assemble():
                    return fd.assemble({r['object_id']:r for r in (a,b)})[0]
                entities=assemble()
                inner={p['id'] for p in fd.generate(a)[1]['points']}
                links=[e for e in entities.values() if e['kind']=='conductor' and
                       (e['from_node_id'] in inner)!=(e['to_node_id'] in inner)]
                expected=12*math.pi/(.1+math.log(1.5))
                self.assertAlmostEqual(sum(e['conductance']['value'] for e in links),expected)
                b.update(placement='edge',counts=c,interfaces=[dict(mode='share',side='min',peer=a['object_id'])])
                self.assertEqual(sum(e['kind']=='node' for e in assemble().values()),3*math.prod(c[1:]))
                b['lengths_m'][0]=2.1
                with self.assertRaisesRegex(PersistenceError,'geometry'):
                    assemble()

    def test_contact_rebuild_and_partial_flux(self):
        s=self.store
        a=fd.recipe('brick',[1,2,1],[1,2,1],conductivity=2,spacing=[None,[0,.25,1],None],
                    incident=[dict(source='environment',face='top',bounds=[[.25,.75],[0,1]],flux_W_m2=12)])
        b=fd.recipe('brick',[1,2,1],[1,3,2],conductivity=4,origin_m=[1,0,0],
                    interfaces=[dict(mode='contact',peer=a['object_id'],side='min',h_W_m2K=8)])
        self.assertEqual([x['power_W'] for x in fd.preview(s,a,0)['incident_map']],[3,9])
        fd.apply(s,a,0,'left')
        fd.apply(s,b,1,'right')
        for count in (2,4):
            if count==4:
                a.update(counts=[1,4,1],spacing=[None,None,None])
                fd.apply(s,a,2,'refine')
            entities=Package.from_zip(s.export_package().zip_bytes()).model['entities']
            left={p['id'] for p in fd.generate(a)[1]['points']}
            contacts=[e for e in entities if e['kind']=='conductor' and
                      (e['from_node_id'] in left)!=(e['to_node_id'] in left)]
            self.assertEqual(len(contacts),8 if count==2 else 12)
            self.assertAlmostEqual(sum(e['conductance']['value'] for e in contacts),4)
            self.assertAlmostEqual(sum(e['power']['value'] for e in entities if e['kind']=='load'),12)
        for override in [dict(origin_m=[2,0,0]),dict(interfaces=b['interfaces']*2)]:
            with self.assertRaisesRegex(PersistenceError,'interface'):
                fd.apply(s,dict(b,**override),3,'bad')
