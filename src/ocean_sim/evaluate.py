"""Save four-class metrics and condition-specific false positives/negatives."""
import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
import statistics as st

from .clips import ClipSource
from .config import LABELS, dump


def metrics(preds):
    n=len(LABELS)
    matrix=[[0]*n for _ in range(n)]
    for e in preds:
        matrix[LABELS.index(e['label'])][LABELS.index(e['prediction'])] += 1
    per={}
    for i,label in enumerate(LABELS):
        tp=matrix[i][i]
        support=sum(matrix[i])
        chosen=sum(row[i] for row in matrix)
        precision=tp/chosen if chosen else 0
        recall=tp/support if support else 0
        negatives=len(preds)-support
        per[label]={'support':support,'precision':precision,'recall':recall,
                    'f1':2*precision*recall/(precision+recall) if precision+recall else 0,
                    'false_positive_rate':(chosen-tp)/negatives if negatives else None}
    return {'count':len(preds),'labels':list(LABELS),'confusion_matrix':matrix,
            'macro_f1':st.mean(r['f1'] for r in per.values()) if preds else None,
            'balanced_accuracy':st.mean(r['recall'] for r in per.values() if r['support']) if preds else None,
            'per_class':per}


def actor_aggregate(preds):
    groups=defaultdict(list)
    for row in preds:
        groups[row['episode_id'],row['actor_id']].append(row)
    out=[]
    for rows in groups.values():
        scores=[st.mean(r['scores'][i] for r in rows) for i in range(len(LABELS))]
        out.append({**rows[0], 'scores':scores, 'prediction':LABELS[max(range(len(LABELS)), key=scores.__getitem__)]})
    return out


def row(clip,scores):
    return {'clip_id':clip.key,'episode_id':clip.episode_id,'actor_id':clip.actor_id,'camera':clip.camera,
            'start':clip.start,'frames':clip.frames,'condition':clip.condition,'label':clip.label,
            'prediction':LABELS[max(range(len(LABELS)),key=scores.__getitem__)],'scores':list(scores)}


def report(preds):
    return {'clip_metrics':metrics(preds),'episode_actor_metrics':metrics(actor_aggregate(preds)),
            'by_condition':{c:metrics([p for p in preds if p['condition']==c]) for c in sorted({p['condition'] for p in preds})},
            'errors':[p for p in preds if p['label'] != p['prediction']], 'predictions':preds}


def baselines(source, frames=16, stride=8):
    train=list(source.iter_clips('train',frames,stride))
    counts=Counter(c.label for c in train)
    if set(counts) != set(LABELS):
        raise ValueError('Nicht alle Klassen haben sichtbare Trainingsclips; Pilot prüfen oder kürzere Clips wählen')
    xs=[source.features(c) for c in train]
    columns=list(zip(*xs))
    scales=[max(st.pstdev(x),1e-5) for x in columns]
    centers={}
    for label in LABELS:
        centers[label]=[st.mean(x) for x in zip(*(v for c,v in zip(train,xs) if c.label==label))]
    prior=[float(x == max(LABELS,key=counts.__getitem__)) for x in LABELS]
    out={'majority':{},'kinematic_gt_nearest_centroid':{},'settings':{'frames':frames,'stride':stride},
         'scope':'synthetisch; Kinematik nutzt Simulator-GT, nicht aus Video geschätzte Positionen'}
    for split in ('val','test'):
        clips=list(source.iter_clips(split,frames,stride))
        if set(c.label for c in clips)!=set(LABELS):
            raise ValueError(f'{split}: nicht alle Klassen in sichtbaren Clips')
        out['majority'][split]=report([row(c,prior) for c in clips])
        preds=[]
        for c in clips:
            distances=[sum(((v-mean)/sd)**2 for v,mean,sd in zip(source.features(c),centers[label],scales)) for label in LABELS]
            values=[math.exp(-.5*(d-min(distances))) for d in distances]
            preds.append(row(c,[x/sum(values) for x in values]))
        out['kinematic_gt_nearest_centroid'][split]=report(preds)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',type=Path)
    p.add_argument('--output',type=Path,default=Path('outputs/baselines.json'))
    p.add_argument('--frames',type=int,default=16)
    p.add_argument('--stride',type=int,default=8)
    args=p.parse_args()
    results=baselines(ClipSource(args.dataset),args.frames,args.stride)
    dump(args.output,results)
    print(args.output)


if __name__=='__main__':
    main()
