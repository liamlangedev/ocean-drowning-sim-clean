"""Compare saved evaluations; export representative error clips and loss curves."""
import argparse
import json
from pathlib import Path
import statistics as st

from PIL import Image, ImageDraw

from .clips import Clip, ClipSource
from .config import dump
from .episode import encode
from .evaluate import metrics


def comparison(runs):
    result=[]
    for key,data in runs.items():
        for variant,reports in data['reports'].items():
            for split,report in reports.items():
                predictions=report['predictions']
                groups={'all':predictions,
                        'seen_conditions':[r for r in predictions if r['condition']!='holdout'],
                        'holdout':[r for r in predictions if r['condition']=='holdout']}
                for condition,rows in groups.items():
                    if not rows:
                        continue
                    by_episode={eid:metrics([r for r in rows if r['episode_id']==eid])['macro_f1'] for eid in {r['episode_id'] for r in rows}}
                    result.append({'run':key,'mode':data['settings']['mode'],'train_condition':data['settings']['train_condition'],
                                   'input_variant':variant,'split':split,'condition_group':condition, 'metrics':metrics(rows),
                                   'by_episode_macro_f1':by_episode,
                                   'between_episode_sd':st.stdev(by_episode.values()) if len(by_episode)>1 else None})
    return result


def save_plot(directory,runs):
    im=Image.new('RGB',(850,340),'white')
    draw=ImageDraw.Draw(im)
    draw.text((25,10),'Train-Loss je Epoche · synthetische Eingaben',fill='black')
    draw.rectangle((60,42,820,259),outline='grey')
    max_epoch=max(e['epoch'] for d in runs.values() for e in d['training'])
    max_loss=max(e['train_loss'] for d in runs.values() for e in d['training'])
    for i,(name,d) in enumerate(runs.items()):
        color=['#1c718c','#cf542e','#5d9a23','#a054b7','#334c8a'][i%5]
        pts=[(60+750*(e['epoch']-1)/max(1,max_epoch-1),255-210*e['train_loss']/max(1e-9,max_loss)) for e in d['training']]
        if len(pts)>1:
            draw.line(pts,fill=color,width=2)
        for x,y in pts:
            draw.ellipse((x-3,y-3,x+3,y+3),fill=color)
        draw.text((63+(i%4)*184,278+(i//4)*17),name,fill=color)
    im.save(directory/'training-curves.png')


def save_errors(source, directory, runs, limit):
    summary=[]
    for n,(name,data) in enumerate(runs.items()):
        for variant,reports in data['reports'].items():
            candidates=reports['test']['errors']
            # Select distinct true→predicted pairs before repeating common errors.
            selected={}
            for sample in candidates:
                key=(sample['label'],sample['prediction'])
                selected.setdefault(key,sample)
            for j,r in enumerate(list(selected.values())[:limit]):
                output=directory/f'error-{n:02d}-{variant}-{j:02d}'
                output.mkdir(exist_ok=True)
                clip=Clip(r['episode_id'],r['actor_id'],r['label'],r['condition'],'test',r['camera'],r['start'],r['frames'])
                for i,image in enumerate(source.images(clip,variant=variant,size=224)):
                    draw=ImageDraw.Draw(image)
                    draw.rectangle((0,0,224,29),fill='black')
                    draw.text((2,1),'GT: '+r['label']+'\nModell: '+r['prediction'],fill='white')
                    image.save(output/f'{i:06d}.png')
                video=output.with_suffix('.mp4')
                encode(output,video,source.records[r['episode_id']][2]['config']['fps'],20)
                for path in output.glob('*.png'):
                    path.unlink()
                output.rmdir()
                summary.append({**r,'variant':variant,'run':name,'video':video.name,
                                'false_positive_for':r['prediction'],'false_negative_for':r['label'],
                                'visible_frames':sum(a['views'][r['camera']]['visible'] for a in source.tracks(clip)),
                                'mean_head_offset_m':st.mean(a['head_water_offset_m'] for a in source.tracks(clip))})
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',type=Path)
    p.add_argument('results',type=Path,nargs='+')
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--max-errors',type=int,default=3)
    args=p.parse_args()
    source=ClipSource(args.dataset)
    from .episode import sha256
    expected=sha256(source.root/'manifest.json')
    runs={}
    for path in args.results:
        name=path.parent.name
        data=json.loads(path.read_text(encoding='utf-8'))
        if name in runs or data['settings']['manifest_sha256']!=expected:
            raise ValueError('Eindeutige Run-Namen, identisches Dataset-Manifest für alle Ablationen nötig')
        runs[name]=data
    args.output.mkdir(parents=True,exist_ok=True)
    save_plot(args.output,runs)
    dump(args.output/'comparison.json',{'comparison':comparison(runs),'error_clips':save_errors(source,args.output,runs,args.max_errors),
          'notes':['Zahlen nur für die synthetische Verteilung, keine realen Diagnosen.',
                   'Holdout koppelt Wellen, Licht und Distanz; der Unterschied ist nicht einer einzelnen Ursache zuweisbar.',
                   'GT-gestützte Kinematik/Fusion sind keine vom Modell gemessenen 3D-Positionen.',
                   'SD ist Streuung über Episoden, kein Konfidenzintervall. Ein Pilot ist keine belastbare Studie.']})
    print(args.output/'comparison.json')


if __name__=='__main__':
    main()
