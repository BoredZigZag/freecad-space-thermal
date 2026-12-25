# SPDX-License-Identifier: MIT OR Apache-2.0
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import unittest
import uuid

from fcst_app import subdivision as fd
from fcst_app.discretization import plate
from fcst_app.store import ProjectStore
from fcst_app.persistence import Package, PersistenceError, encode
from fcst_host.review import new_model
from fcst_cli import discretization as cli


class SubdivisionTests(unittest.TestCase):
    def setUp(self):
        self.store = ProjectStore.create(':memory:', new_model())
        self.addCleanup(self.store.close)
        self.r = fd.recipe('plate',[4,3,.1],[4,3],density=2,specific_heat=5,power_W=12)

    def test_centers_edges_and_local_axes(self):
        self.assertEqual(len(plate(4,3)['spatial']['points']),20)
        for placement in ('edge','centered'):
            r = dict(self.r, placement=placement, origin_m=[4,5,6],
                     rotation=[[0,-1,0],[1,0,0],[0,0,1]])
            entities,view=fd.generate(r)
            self.assertEqual((view['physical_nodes'],len(view['links'])),(12,17))
            self.assertAlmostEqual(view['capacity_J_K'],12)
            self.assertAlmostEqual(sum(e['power']['value'] for e in entities if e['kind']=='load'),12)
            self.assertEqual(view['points'][0]['position_m'], [4,5,6] if placement=='edge' else [3.5,5.5,6.0])
            self.assertEqual(view['points'][-1]['position_m'], [1,9,6] if placement=='edge' else [1.5,8.5,6.0])
            capacities=[e['capacity']['value'] for e in entities if e['kind']=='node']
            self.assertAlmostEqual(capacities[0],capacities[5]/(4 if placement=='edge' else 1))
        _,v=fd.generate(fd.recipe('brick',[1,1,1],[4,3,2]))
        self.assertEqual((v['physical_nodes'],len(v['links'])),(24,46))
        _,v=fd.generate(fd.recipe('shell',[2,.005],[],mode='lumped',density=2,specific_heat=3))
        self.assertAlmostEqual(v['capacity_J_K'],.06)

    def test_atomic_edit_replay_undo_and_independent_objects(self):
        s=self.store
        before=s.state()
        first=fd.preview(s,self.r,0)
        self.assertEqual(before,s.state())
        result=fd.apply(s,self.r,0,'one')
        self.assertEqual(result,fd.apply(s,self.r,0,'one'))
        other=fd.recipe('rod',[3,.1],[3])
        fd.apply(s,other,1,'two')
        model=s.snapshot()
        derived=str(uuid.uuid4())
        s.register_derived(derived,'solve',[first['points'][0]['id']],expected_revision=2)
        changed=dict(self.r,counts=[5,3])
        with self.assertRaisesRegex(PersistenceError,'stale_revision'):
            fd.apply(s,changed,1,'stale')
        self.assertIn(derived,fd.apply(s,changed,2,'three')['invalidated'])
        for entity in fd.generate(other)[0]:
            self.assertIn(entity,s.snapshot()['entities'])
        with ProjectStore.create(':memory:',package=Package.from_zip(s.export_package().zip_bytes())) as reopened:
            self.assertEqual(reopened.snapshot(),s.snapshot())
            reopened.apply('test',{'changes.undo'},model['project_id'],3,'undo',{'revision':3},operation='changes.undo')
            self.assertCountEqual(reopened.snapshot()['entities'],model['entities'])

    def test_invalid_and_orphaned_assignments_fail_without_side_effects(self):
        for override in [dict(counts=[True,2]),dict(counts=[1.5,3]),dict(counts=[-1,2]),
                         dict(counts=[1,3],placement='edge'),dict(counts=[17,17]),
                         dict(lengths_m=[1,0,1]),dict(rotation=[[1,0,0],[1,0,0],[0,0,1]]),
                         dict(mode='lumped'),dict(kind='disk'),dict(version=2)]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                fd.apply(self.store,self.r|override,0,'bad')
        self.assertEqual(self.store.snapshot()['revision'],0)
        fd.apply(self.store,self.r,0,'one')
        s=self.store
        m=s.snapshot()
        node=next(e for e in m['entities'] if e['kind']=='node')
        def upsert(entity):
            s.apply('test',{'changes.apply'},m['project_id'],1,'edit',dict(upsert=[entity],delete=[]))
        with self.assertRaisesRegex(PersistenceError,'subdivision_assignment'):
            upsert(dict(node,capacity=dict(value=99,unit='J/K')))
        with self.assertRaisesRegex(PersistenceError,'subdivision_assignment'):
            s.apply('test',{'changes.apply'},m['project_id'],1,'delete',
                    dict(upsert=[],delete=[self.r['object_id']]))
        with self.assertRaisesRegex(PersistenceError,'subdivision_source'):
            fd.apply(s,dict(self.r,source_hash='1'*64),1,'replace')
        upsert(dict(kind='load',id=str(uuid.uuid4()),node_id=node['id'],power=dict(value=1,unit='W')))
        before=s.state()
        with self.assertRaisesRegex(PersistenceError,'subdivision_reassignment_required'):
            fd.apply(s,dict(self.r,counts=[5,3]),2,'two')
        self.assertEqual(before,s.state())

    def test_cli_preview_apply_and_package_tamper(self):
        p=argparse.ArgumentParser()
        cli.parsers(p.add_subparsers(dest='command'))
        with TemporaryDirectory() as directory:
            path=Path(directory)/'manual.fcst'
            source=path.with_suffix('.json')
            source.write_bytes(encode(self.r))
            args=[str(source),'--expected-revision','0']
            result=cli.execute(p.parse_args(['subdivision-preview',*args]))
            self.assertEqual(result,fd.preview(self.store,self.r,0))
            self.assertFalse(path.exists())
            cli.execute(p.parse_args(['subdivision-apply',*args,'--output',str(path)]))
            package=Package.open(path)
            changed=deepcopy(package.files)
            name=next(k for k in changed if k.startswith('subdivisions/'))
            changed[name]=encode(dict(self.r,counts=[5,3]))
            with self.assertRaises(ValueError):
                Package(package.manifest,changed)
            source.write_bytes(changed[name])
            new=path.with_name('edited.fcst')
            cli.execute(p.parse_args(['subdivision-apply',str(source),'--project',str(path),
                                      '--expected-revision','1','--output',str(new)]))
            self.assertEqual(sum(e['kind']=='node' for e in Package.open(new).model['entities']),15)
