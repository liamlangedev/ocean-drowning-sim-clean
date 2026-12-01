"""Build the portable simulation and Teachable Machine demo from local artifacts."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
TITLES = ['Ruhige See', 'Bewegte Oberfläche', 'Schwimmen bei wenig Wind', 'Hoher Wellengang',
          'Sichtwechsel am Wellenkamm', 'Wassertreten in der Gruppe', 'Bewegung bei Seitenwellen', 'Verdeckung bei Dünung']
CAMERAS = ['C-L', 'C-M', 'C-R']


def build(output, pilot, package, extra):
    if output.exists():
        raise FileExistsError(f'Bitte einen neuen Ausgabeordner wählen: {output}')
    episodes = sorted((pilot/'episodes').glob('*/episode.json'))
    if not episodes:
        raise ValueError('Pilot enthält keine Episoden')
    if extra:
        episodes.append(extra/'episode.json')
    scenes = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        site = Path(tmp)/'site'
        shutil.copytree(ROOT/'src/ocean_sim/station_web', site)
        for file in (ROOT/'assets/fonts').iterdir():
            shutil.copyfile(file, site/file.name)
        for file in episodes:
            meta = json.loads(file.read_text())
            seed = meta['seed']
            key = file.parent.name
            title = TITLES[seed-200] if 200 <= seed < 208 else f'Küstenszene {seed}'
            if extra and file.parent == extra:
                title = 'Rundblick vom Wachturm'
            for cam in CAMERAS:
                source = file.parent/meta['videos'][cam]['clean']['path']
                dest = site/'media'/key
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, dest/f'{cam}.mp4')
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', str(source), '-frames:v', '1',
                                '-vf', 'scale=600:-2', '-threads', '1', str(dest/f'{cam}.jpg')], check=True)
            scenes.append({'id': key, 'title': title, 'seed': seed, 'seconds': meta['config']['frames']/meta['config']['fps']})
        examples = json.loads((package/'examples.json').read_text())
        train = [row for row in examples['examples'] if row['split'] == 'train']
        if not train or {r['label'] for r in train} != set(examples['labels']):
            raise ValueError('Beispiele für alle Trainingsklassen erforderlich')
        with ZipFile(site/'Trainingsbilder.zip', 'w') as archive:
            for row in train:
                path = Path(row['path'])
                if path.parts != ('train', row['label'], row['example_id']+'.jpg'):
                    raise ValueError('Ungültiger Trainingspfad')
                archive.write(package/path, path)
        samples = []
        for label in examples['labels']:
            group = [row for row in train if row['label'] == label]
            row = group[len(group)//2]
            shutil.copyfile(package/row['path'], site/f'{label}.jpg')
            samples.append({'label': label, 'count': len(group)})
        (site/'catalog.json').write_text(json.dumps({'scenes': scenes, 'samples': samples}, ensure_ascii=False))
        site.rename(output)
    print(f'{len(scenes)} Simulationen · {len(train)} Trainingsbilder · {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'outputs/strand-demo')
    parser.add_argument('--pilot', type=Path, default=ROOT/'outputs/hd/dataset')
    parser.add_argument('--teachable', type=Path, default=ROOT/'outputs/hd/teachable-machine')
    parser.add_argument('--long-episode', type=Path)
    args = parser.parse_args()
    build(args.output, args.pilot, args.teachable, args.long_episode)
