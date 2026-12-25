# SPDX-License-Identifier: MIT OR Apache-2.0
from copy import deepcopy
import argparse
from pathlib import Path
import tempfile
import unittest

from assembly_fixture import fixture
from fcst_app import assembly, subdivision
from fcst_app.discretization import identity
from fcst_app.persistence import Package, PersistenceError, encode
from fcst_app.store import ProjectStore
from fcst_cli import discretization as cli
from fcst_host import review


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.fem,self.package,self.doc=fixture()
        self.store=ProjectStore.create(':memory:',package=self.package)
        self.addCleanup(self.store.close)

    def test_portable_refinement_undo_and_integrity(self):
        s=self.store
        initial=s.state()
        view=assembly.preview(s,self.doc,0)
        self.assertEqual(initial,s.state())
        self.assertEqual((view['physical_nodes'],view['fem_nodes'],view['capacity_J_K'],view['power_W']),(3,4,13,12))
        first=assembly.apply(s,self.doc,0,'first')
        self.assertEqual(first,assembly.apply(s,self.doc,0,'first'))
        before=s.snapshot()
        dependency=identity('campaign')
        s.register_derived(dependency,'comparison',[e['id'] for e in before['entities'] if assembly.marker(e)],expected_revision=1)
        self.doc['grids'][1]['counts']=[4,1]
        with self.assertRaisesRegex(PersistenceError,'stale_revision'):
            assembly.apply(s,self.doc,0,'wrong')
        self.assertIn(dependency,assembly.apply(s,self.doc,1,'refine')['invalidated'])
        package=Package.from_zip(s.export_package().zip_bytes())
        self.assertEqual(assembly.current(package.model,package.files),self.doc)
        value=assembly.thermal_input(package.model,package.files.__getitem__)
        self.assertEqual(value['spatial'],self.fem['spatial'])
        altered=deepcopy(package.model)
        next(e for e in altered['entities'] if e['kind']=='conductor')['conductance']['value']+=1
        with self.assertRaisesRegex(PersistenceError,'assembly_assignment'):
            assembly.verify(altered,package.files)
        with ProjectStore.create(':memory:',package=package) as reopened:
            reopened.apply('test',{'changes.undo'},before['project_id'],2,'undo',dict(revision=2),operation='changes.undo')
            self.assertCountEqual(reopened.snapshot()['entities'],before['entities'])
            with self.assertRaisesRegex(PersistenceError,'stale_result'):
                reopened.derived(dependency)

    def test_reject_missing_links_weights_mesh_and_double_storage(self):
        initial=self.store.state()
        for issue in ('weight','stale','missing','foreign','duplicate','storage','property'):
            with self.subTest(issue=issue):
                doc=deepcopy(self.doc)
                link=doc['links'][1]
                if issue=='weight':link['b']['points'][0]['weight']=.25
                if issue=='stale':doc['mesh_sha256']='0'*64
                if issue=='missing':doc['links'].pop()
                if issue=='foreign':link['b']['points'][0]['point_id']=identity('unknown')
                if issue=='duplicate':doc['links'].append(link)
                if issue=='storage':doc['grids'][0]['object_id']=self.fem['spatial']['points'][0]['node_id']
                if issue=='property':link['conductance_W_K']=0
                with self.assertRaises(PersistenceError):
                    assembly.apply(self.store,doc,0,'bad')
                self.assertEqual(initial,self.store.state())
                self.assertEqual(len(self.store._artifacts()),1)

    def test_explicit_partition_coverage(self):
        parts=[dict(signature=identity(i),measure=1,center_m=[i,0,0],primitive=None,brep='synthetic') for i in range(3)]
        data=dict(kind='body',source_hash=identity('source'),parts=parts,total=3)
        key=assembly.digest(data)
        files={assembly.CAPTURES+key+'.json':encode(data)}
        grids,groups=[],[]
        for i,p in enumerate(parts):
            obj=identity('piece'+str(i))
            geometry=assembly.region_geometry(key,data,[p['signature']])
            grids.append(subdivision.recipe(counts=[],object_id=obj,mode='lumped',density=2,specific_heat=5,**geometry))
            groups.append(dict(object_id=obj,members=[p['signature']]))
        ports=[dict(object_id=g['object_id'],port='lump') for g in groups]
        partition=dict(capture=key,groups=groups)
        doc=dict(version=1,mesh_sha256=None,partitions=[partition],grids=grids,
                 links=[dict(a=ports[0],b=port,conductance_W_K=1) for port in ports[1:]])
        model=review.new_model()
        for bad in (groups[:2],groups+[groups[0]],[],[dict(groups[0],members=[identity('split')])]):
            with self.assertRaises(PersistenceError):
                assembly.prepare(model,files,dict(doc,partitions=[dict(partition,groups=bad)]))
        with self.assertRaisesRegex(PersistenceError,'reassignment'):
            assembly.prepare(model,files,dict(doc,grids=[dict(grids[0],lengths_m=[2])]+grids[1:]))
        with ProjectStore.create(':memory:',model) as s:
            self.assertEqual(assembly.preview(s,doc,0,files)['capacity_J_K'],30)
            assembly.apply(s,doc,0,'capture',captures=files)
            package=Package.from_zip(s.export_package().zip_bytes())
            self.assertEqual(assembly.current(package.model,package.files),doc)

    def test_cli_preview_apply_and_current_input(self):
        parser=argparse.ArgumentParser()
        cli.parsers(parser.add_subparsers(dest='command'))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'model.fcst'
            fem=path.with_suffix('.json')
            recipe=path.with_name('doc.json')
            fem.write_bytes(encode(self.fem))
            recipe.write_bytes(encode(self.doc))
            common=[str(recipe),'--expected-revision','0','--fem',str(fem)]
            view=cli.execute(parser.parse_args(['assembly-preview',*common]))
            self.assertFalse(path.exists())
            result=cli.execute(parser.parse_args(['assembly-apply',*common,'--output',str(path)]))
            self.assertEqual(result['sha256'],view['sha256'])
            package=Package.open(path)
            flag,value=review.request(package.model,dict(review.DEFAULT_SETTINGS,mode='steady'),
                                      read_mesh=package.files.__getitem__)
            self.assertEqual(flag,'--thermal-steady')
            self.assertEqual(value['spatial'],self.fem['spatial'])
            with self.assertRaisesRegex(PersistenceError,'assembly_mesh'):
                review.request(package.model,review.DEFAULT_SETTINGS)
