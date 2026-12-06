import csv
from http.client import HTTPConnection
import json
import shutil
import tempfile
from threading import Thread
import unittest
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from ocean_sim.clips import ClipSource, crop_box, flip_for, water_crop_box
from ocean_sim.config import LABELS, load
from ocean_sim.dashboard import Library, byte_range, server
from ocean_sim.dataset import build, check_manifest, open_manifest
from ocean_sim.episode import artifact, check_episode, check_video, frame_path, render, replay_video, sensor_image, sha256
from ocean_sim.evaluate import baselines
from ocean_sim.teachable import evaluate, prepare

ROOT = Path(__file__).resolve().parents[1]


class PipelineUnitTests(unittest.TestCase):
    def test_crops(self):
        self.assertIsNone(crop_box([],100,100))
        box=crop_box([[0,0,3,5],[97,95,100,100]],100,100)
        self.assertEqual(box,(0,0,100,100))
        self.assertEqual([flip_for(42,0,i) for i in range(20)],[flip_for(42,0,i) for i in range(20)])

    def test_water_band_and_degraded_coordinate_transform(self):
        meta={'config':{'width':1280,'height':720},'cameras':{'C-M':{'water_band_xyxy_px':[0,317,1280,720]}},
              'videos':{'C-M':{'clean':{'size':[1280,720]},'degraded':{'size':[640,360],'bbox_scale':[.5,.5]}}}}
        self.assertIsNone(water_crop_box([[100,30,120,200]],meta,'C-M'))
        box=water_crop_box([[608,314,640,350]],meta,'C-M')
        self.assertEqual(box[1],317)
        low=water_crop_box([[608,314,640,350]],meta,'C-M','degraded')
        self.assertEqual(low[1],158)
        self.assertLessEqual(low[2],640)
        self.assertEqual(box[2]-box[0],box[3]-box[1])

    def test_crop_preserves_ray_geometry(self):
        from ocean_sim.physics import cameras, cropped_camera, project, water_render_box
        from ocean_sim.triangulate import ray
        camera = cameras(load(ROOT/'configs/scene_defaults.json'))['C-M']
        box = water_render_box(camera)
        cropped = cropped_camera(camera, box)
        self.assertEqual(cropped['size'], [1280, 402])
        point = (1, -.8, .1)
        u, v = project(camera, point)
        uc, vc = project(cropped, point)
        self.assertAlmostEqual(u-box[0], uc)
        self.assertAlmostEqual(v-box[1], vc)
        for a, b in zip(ray(camera, (u, v)), ray(cropped, (uc, vc))):
            self.assertAlmostEqual(a, b)

    def test_sensor(self):
        cfg=load(ROOT/'configs/scene_defaults.json')
        rgb=Image.new('RGB',(64,32),'blue')
        a,b,c=[sensor_image(rgb,cfg,i) for i in (1,1,2)]
        self.assertEqual(a.size,(32,16))
        self.assertEqual(a.tobytes(),b.tobytes())
        self.assertNotEqual(a.tobytes(),c.tobytes())

    def test_range_and_path(self):
        for header,result in (('bytes=1-4',(1,4,206)),('bytes=-10',(10,19,206)),(None,(0,19,200))):
            self.assertEqual(byte_range(header,20),result)
        for invalid in ('bytes=-','bytes=20-30','bytes=1-0','bytes=1-2,3-4'):
            with self.assertRaises(ValueError):
                byte_range(invalid,20)
        with self.assertRaises(ValueError):
            artifact(ROOT,'../README.md')


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'ffmpeg/ffprobe required')
class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)/'pilot'
        cls.cfg=load(ROOT/'configs/scene_defaults.json')
        cls.kw=dict(count=4,seed_start=200,frames=16,small=True,blender='unused',engine='preview',samples=1,shards=2)
        # Two shards simulate an interrupted build and re-use already published episodes.
        first=build(cls.root,cls.cfg,shard=0,**cls.kw)
        if not first['partial']:
            raise AssertionError('first shard must be partial')
        result=build(cls.root,cls.cfg,shard=1,**cls.kw)
        if result['partial']:
            raise AssertionError('second shard must complete the manifest')
        cls.root,cls.manifest=open_manifest(cls.root,check=True)
        cls.source=ClipSource(cls.root)

    def test_splits_reject_duplicate_seed(self):
        entries=self.manifest['episodes']
        duplicate={**entries[-1],'seed':entries[0]['seed']}
        with self.assertRaisesRegex(ValueError,'Leakage'):
            check_manifest(self.root,{**self.manifest,'episodes':entries[:-1]+[duplicate]})
        self.assertEqual(set(self.manifest['splits']),{'train','val','test'})
        self.assertEqual(len(self.manifest['splits']['test']),2)

    def test_scene_repeat_and_resume(self):
        entry=self.manifest['episodes'][0]
        root=self.root/'episodes'/entry['episode_id']
        meta=check_episode(root)
        replay=Path(self.temp.name)/'repeated'
        result,created=render(meta['config'],replay,engine='preview',samples=1)
        self.assertTrue(created)
        self.assertEqual(sha256(root/'labels.jsonl'),sha256(replay/'labels.jsonl'))
        self.assertEqual(meta['videos'],result['videos'])
        _,created=render(meta['config'],root,engine='preview',samples=1)
        self.assertFalse(created)

    def test_water_frame_pipeline(self):
        pilot=Path(self.temp.name)/'frames-only'
        params={**self.kw,'shards':1,'media_profile':'water-frames'}
        manifest=build(pilot,self.cfg,shard=0,**params)
        self.assertEqual(self.manifest['splits'],manifest['splits'])
        source=ClipSource(pilot)
        clip=next(source.iter_clips('train'))
        episode=pilot/'episodes'/clip.episode_id
        meta=check_episode(episode,decode=True)
        self.assertEqual(meta['videos'],{})
        self.assertFalse(any(pilot.rglob('*.mp4')))
        self.assertEqual(len(list(episode.glob('frames/*/*.png'))),48)
        for variant in ('clean','degraded'):
            images=source.images(clip,variant)
            self.assertEqual([im.size for im in images],[(112,112)]*16)
        _,created=render(meta['config'],episode,engine='preview',samples=1,media_profile='water-frames')
        self.assertFalse(created)
        # Inference/tracking sidecars must not change the dataset fingerprint on resume.
        manifest_path = pilot/'manifest.json'
        before = sha256(manifest_path)
        (episode/'yolo.json').write_text('{}')
        (episode/'yolo-tracks.json').write_text('{}')
        build(pilot,self.cfg,shard=0,**params)
        self.assertEqual(sha256(manifest_path),before)
        package=Path(self.temp.name)/'tm-frames-only'
        prepare(pilot,package,samples=2)
        self.assertTrue((package/'TRAIN-ONLY.zip').is_file())
        proxy=Path(self.temp.name)/'proxy.mp4'
        replay_video(episode,'C-M',proxy,width=112)
        check_video(proxy,112,38,meta['config']['fps'],16,decode=True)
        with (episode/frame_path('C-M',0)).open('ab') as stream:
            stream.write(b'tampered')
        with self.assertRaisesRegex(ValueError,'Datei-Hash'):
            check_episode(episode)

    def test_clips_and_metrics(self):
        c=next(self.source.iter_clips('train'))
        rgb=self.source.images(c,size=112)
        low=self.source.images(c,'degraded',112)
        self.assertEqual(len(rgb),16)
        self.assertTrue(all(im.size==(112,112) for im in rgb+low))
        self.assertEqual(len(self.source.features(c)),8)
        self.assertNotEqual(rgb[0].tobytes(),low[0].tobytes())
        self.assertEqual(rgb[0].transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes(),self.source.images(c,flip=True)[0].tobytes())
        metrics=baselines(self.source)
        test=metrics['majority']['test']
        self.assertEqual(len(test['clip_metrics']['confusion_matrix']),4)
        self.assertIn('holdout',test['by_condition'])

    def test_triangulation_and_map(self):
        from ocean_sim.physics import cameras, project
        from ocean_sim.triangulate import episode_map, triangulate
        views=cameras(self.cfg)
        point=(1.3,-.7,.25)
        estimate=triangulate([(c,project(c,point)) for c in views.values()])
        self.assertLess(max(abs(a-b) for a,b in zip(estimate,point)),1e-9)
        self.assertIsNone(triangulate([(views['C-M'],(10,10))]))
        result=episode_map(self.root/'episodes'/self.manifest['episodes'][0]['episode_id'])
        self.assertGreater(result['summary']['estimates'],0)
        for frame in result['frames']:
            for person in frame['people']:
                self.assertIn(person['status'],('ok','insufficient_views'))
                self.assertEqual('range_m' in person,person['status']=='ok')
                if person['status']=='insufficient_views':
                    self.assertLess(len(person['views']),2)

    def test_contact_sheet(self):
        from ocean_sim.contact_sheet import sheet
        out=sheet(self.root,Path(self.temp.name)/'sheet.jpg',width=112)
        with Image.open(out) as image:
            self.assertEqual(image.width,2*112+6)
            self.assertGreater(image.height,4*60)

    def test_teachable_machine_package(self):
        pkg=Path(self.temp.name)/'tm'
        prepare(self.root,pkg,samples=2)
        meta=json.loads((pkg/'examples.json').read_text())
        rows=[r for r in meta['examples'] if r['split']=='val']
        with ZipFile(pkg/'TRAIN-ONLY.zip') as archive:
            self.assertEqual({n.split('/')[1] for n in archive.namelist()},set(LABELS))
            self.assertTrue(all(n.startswith('train/') for n in archive.namelist()))
        with self.assertRaisesRegex(ValueError,'Vorhersage'):
            evaluate(pkg,pkg/'val-predictions-template.csv','val')
        predictions=pkg/'fixture.csv'
        with predictions.open('w',newline='') as file:
            w=csv.writer(file)
            w.writerow(['example_id','prediction'])
            w.writerows((r['example_id'],r['label']) for r in rows)
        self.assertEqual(evaluate(pkg,predictions,'val')['clip_metrics']['macro_f1'],1)

    def test_replay_http(self):
        with server(Library(self.root),0) as http:
            worker=Thread(target=http.serve_forever,daemon=True)
            worker.start()
            try:
                c=HTTPConnection('127.0.0.1',http.server_port,timeout=5)
                c.request('GET','/api/episodes')
                response=c.getresponse()
                eid=json.loads(response.read())['episodes'][0]
                for uri,headers,status in ((f'/api/episodes/{eid}/labels',{},200),
                    (f'/api/episodes/{eid}/video/C-M/clean',{'Range':'bytes=0-15'},206),
                    (f'/api/episodes/{eid}/video/C-M/typo',{},404),('/app.js',{},200),
                    ('/ui/base.css',{},200),('/pipeline.html',{},200),('/ui/../pyproject.toml',{},404)):
                    c.request('GET',uri,headers=headers)
                    response=c.getresponse()
                    self.assertEqual(response.status,status)
                    if status==206:
                        self.assertEqual(len(response.read()),16)
                    else:
                        self.assertTrue(response.read())
                c.close()
            finally:
                http.shutdown()
                worker.join()
