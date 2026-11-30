"""Prepare a manually uploaded Teachable Machine image benchmark without split leakage."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_STORED

from PIL import Image, ImageDraw

from .clips import ClipSource, crop, water_crop_box
from .config import LABELS, dump
from .episode import artifact, sha256
from .evaluate import report


def prepare(root, destination, samples=12, size=224):
    if not 1 <= samples <= 200 or not 64 <= size <= 512:
        raise ValueError('1–200 Beispiele pro Klasse/Episode, 64–512 px')
    source = ClipSource(root)
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f'{destination} existiert bereits; neuen Ausgabepfad wählen')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        folder=Path(temp)/'package'
        folder.mkdir()
        records = []
        for eid,(entry,_,meta,frames) in source.records.items():
            for ai,label in enumerate(meta['config']['actors']):
                visible = []
                for r in frames:
                    box=water_crop_box([r['actors'][ai]['views']['C-M']['bbox_xyxy_px']],meta,'C-M',padding=2.8)
                    if box is not None:
                        visible.append((r['frame'],box))
                n=min(samples,len(visible))
                indices=[round(i*(len(visible)-1)/max(1,n-1)) for i in range(n)]
                for j in indices:
                    frame,box=visible[j]
                    actor=f'a{ai:02d}'
                    item=f'{eid}-{actor}-{frame:06d}'
                    split=entry['split']
                    relative=f'{split}/{label}/{item}.jpg'
                    im=source.image(eid,'C-M','clean',frame)
                    out=folder/relative
                    out.parent.mkdir(parents=True,exist_ok=True)
                    crop(im,box,size).save(out,quality=93,subsampling=0)
                    records.append({'example_id':item,'path':relative,'split':split,'label':label,'episode_id':eid,
                                    'actor_id':actor,'frame':frame,'camera':'C-M','condition':entry['condition'],'crop_xyxy_px':list(box),
                                    'sha256':sha256(out)})
        classes={s:Counter(r['label'] for r in records if r['split']==s) for s in ('train','val','test')}
        if any(set(v)!=set(LABELS) for v in classes.values()):
            raise ValueError(f'Nicht alle Klassen in allen sichtbaren Splits: {classes}')
        hashes=defaultdict(set)
        for row in records:
            hashes[row['sha256']].add(row['split'])
        if any(len(splits)>1 for splits in hashes.values()):
            raise ValueError('Byte-identische Bildbeispiele in verschiedenen Splits')
        dump(folder/'examples.json', {'schema_version':1,'labels':LABELS,'image_size':[size,size], 'examples':records,
                                       'class_counts':classes,'dataset_manifest_sha256':sha256(source.root/'manifest.json')})
        for split in ('val','test'):
            with (folder/f'{split}-predictions-template.csv').open('w',encoding='utf-8',newline='') as file:
                writer=csv.writer(file)
                writer.writerow(['example_id','prediction'])
                writer.writerows((r['example_id'],'') for r in records if r['split']==split)
        if Path('docs/teachable-machine.md').is_file():
            shutil.copy2('docs/teachable-machine.md',folder/'ANLEITUNG.md')
        with ZipFile(folder/'TRAIN-ONLY.zip','w',compression=ZIP_STORED) as z:
            for row in records:
                if row['split']=='train':
                    z.write(folder/row['path'],row['path'])
        sheet=Image.new('RGB',(4*170,3*147),'#172231')
        draw=ImageDraw.Draw(sheet)
        for y,split in enumerate(('train','val','test')):
            for x,label in enumerate(LABELS):
                row=next(r for r in records if r['split']==split and r['label']==label)
                with Image.open(folder/row['path']) as image:
                    sheet.paste(image.resize((124,124)),(x*170+15,y*147))
                draw.text((x*170+5,y*147+126),f'{split}: {label}',fill='white')
        sheet.save(folder/'contact-sheet.jpg',quality=92)
        folder.rename(destination)
    return classes


def evaluate(package, predictions, split):
    meta=json.loads(artifact(package,'examples.json').read_text(encoding='utf-8'))
    expected={r['example_id']:r for r in meta['examples'] if r['split']==split}
    preds=[]
    seen=set()
    with Path(predictions).open(encoding='utf-8-sig',newline='') as file:
        reader=csv.DictReader(file)
        if not {'example_id','prediction'}.issubset(reader.fieldnames or []):
            raise ValueError('CSV benötigt example_id,prediction')
        for row in reader:
            key=row['example_id'].strip()
            label=row['prediction'].strip()
            if key not in expected or key in seen or label not in LABELS:
                raise ValueError(f'Ungültige, doppelte oder split-fremde Vorhersage: {key}, {label}')
            seen.add(key)
            scores=[float(k==label) for k in LABELS]
            preds.append({**expected[key],'prediction':label,'scores':scores})
    if not expected or seen != set(expected):
        raise ValueError(f'{len(set(expected)-seen)} Vorhersagen fehlen; der Split muss vollständig sein')
    return {'split':split,'scope':'manuelle Bildbaseline, Top-1-Klassen statt kalibrierter Scores',**report(preds)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    b=sub.add_parser('prepare')
    b.add_argument('dataset',type=Path)
    b.add_argument('--output',type=Path,default=Path('outputs/teachable-machine'))
    b.add_argument('--samples',type=int,default=12)
    e=sub.add_parser('evaluate')
    e.add_argument('package',type=Path)
    e.add_argument('predictions',type=Path)
    e.add_argument('--split',choices=('val','test'),required=True)
    e.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.command=='prepare':
        print(json.dumps(prepare(args.dataset,args.output,args.samples),indent=2))
    else:
        dump(args.output,evaluate(args.package,args.predictions,args.split))
        print(args.output)


if __name__=='__main__':
    main()
