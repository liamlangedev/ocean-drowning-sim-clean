"""Frozen-head and real last-block fine-tuning with restartable checkpoints."""
import argparse
from pathlib import Path
from random import Random
import time

from .clips import ClipSource, FEATURES, flip_for, tensor_example
from .config import LABELS, dump
from .episode import sha256
from .evaluate import report, row


def require_classes(clips, name):
    if set(c.label for c in clips) != set(LABELS):
        raise ValueError(f'{name}: nicht alle vier Klassen in sichtbaren Clips')


def batches(values, size):
    for i in range(0,len(values),size):
        yield values[i:i+size]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',type=Path)
    p.add_argument('--output',required=True,type=Path)
    p.add_argument('--mode',choices=['frozen','finetune','fusion'],required=True)
    p.add_argument('--epochs',type=int,default=3)
    p.add_argument('--batch',type=int,default=2)
    p.add_argument('--lr',type=float,default=1e-4)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--stride',type=int,default=8)
    p.add_argument('--variant',choices=['clean','degraded'],default='clean')
    p.add_argument('--train-condition',choices=['low_variation','variable'])
    p.add_argument('--device',choices=['auto','cpu','cuda'],default='auto')
    p.add_argument('--resume',action='store_true')
    args=p.parse_args()
    if args.batch<1 or args.epochs<1 or args.stride<1 or not 0<args.lr<=.1:
        p.error('Ungültige Batch-, Epochen-, Stride- oder LR-Angabe')
    import torch
    from torch import nn
    from torch.nn import functional as F
    from .video_model import CLIP_FRAMES, CLIP_SIZE, LICENSE, MODEL_ID, REVISION, SHA256, create_model

    torch.set_num_threads(4)
    torch.manual_seed(args.seed)
    device=('cuda' if torch.cuda.is_available() else 'cpu') if args.device=='auto' else args.device
    if device=='cuda' and not torch.cuda.is_available():
        p.error('CUDA nicht verfügbar')
    source=ClipSource(args.dataset)
    subsets={s:list(source.iter_clips(s,CLIP_FRAMES,args.stride,condition=args.train_condition if s=='train' else None))
             for s in ('train','val','test')}
    for subset,values in subsets.items():
        require_classes(values,subset)
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    checkpoint=out/'checkpoint.pt'
    if checkpoint.exists() and not args.resume:
        p.error('Ausgabe enthält Checkpoint; --resume oder neuen Ordner verwenden')
    if args.resume and not checkpoint.exists():
        p.error('Kein Checkpoint zum Fortsetzen')
    settings={'mode':args.mode,'batch':args.batch,'lr':args.lr,'seed':args.seed,'stride':args.stride,
              'input_variant':args.variant,'train_condition':args.train_condition,'frames':CLIP_FRAMES,
              'size':CLIP_SIZE,'manifest_sha256':sha256(source.root/'manifest.json'), 'splits':source.manifest['splits'],
              'clip_counts':{key:len(v) for key,v in subsets.items()},'model_id':MODEL_ID,'revision':REVISION,
              'checkpoint_sha256':SHA256,'license_source':LICENSE,'device':device,'torch':str(torch.__version__)}
    model=create_model(train_backbone=args.mode!='frozen').to(device)
    if args.mode=='fusion':
        model.classifier=nn.Linear(model.config.hidden_size+len(FEATURES),len(LABELS)).to(device)
    trainable={n:p for n,p in model.named_parameters() if p.requires_grad}
    backbone=next((n for n in trainable if n.startswith('vivit.')),None)
    initial=({backbone:trainable[backbone].detach().cpu().clone()} if backbone else {})
    optimizer=torch.optim.AdamW(trainable.values(),lr=args.lr)
    feature_data=torch.tensor([source.features(c) for c in subsets['train']],device=device,dtype=torch.float32)
    mean=feature_data.mean(0)
    std=feature_data.std(0,unbiased=False).clamp_min(1e-5)
    settings['trainable_parameters']={n:p.numel() for n,p in trainable.items()}
    logs=[]
    start_epoch=0
    if args.resume:
        state=torch.load(checkpoint,map_location='cpu',weights_only=True)
        if state['settings']!=settings or set(state['trainable'])!=set(trainable):
            raise ValueError('Resume benötigt identische Parameter, Umgebung und Dataset-Manifest')
        with torch.no_grad():
            for name,values in state['trainable'].items():
                trainable[name].copy_(values)
        optimizer.load_state_dict(state['optimizer'])
        logs,start_epoch=state['logs'],state['epoch']
        if args.epochs<start_epoch:
            p.error('--epochs liegt vor dem gespeicherten Epochenstand')
    dump(out/'settings.json',settings)

    def tensors(chunk, variant, epoch=None, offset=0):
        examples=[tensor_example(source,c,torch,variant,CLIP_SIZE,epoch is not None and flip_for(args.seed,epoch,offset+i))
                  for i,c in enumerate(chunk)]
        rgb,gt,labels=zip(*examples)
        return torch.stack(rgb).to(device),torch.stack(gt).to(device),torch.tensor(labels,device=device)

    def forward(rgb,gt):
        if args.mode!='fusion':
            return model(pixel_values=rgb).logits
        visual=model.vivit(pixel_values=rgb).last_hidden_state[:,0]
        return model.classifier(torch.cat((visual,(gt-mean)/std),dim=1))

    @torch.no_grad()
    def evaluate(split, variant):
        model.eval()
        preds=[]
        for chunk in batches(subsets[split],args.batch):
            x,y,_=tensors(chunk,variant)
            scores=forward(x,y).softmax(-1).cpu().tolist()
            preds.extend(row(c,s) for c,s in zip(chunk,scores))
        return report(preds)

    for epoch in range(start_epoch,args.epochs):
        t0=time.perf_counter()
        items=list(subsets['train'])
        Random(args.seed+epoch).shuffle(items)
        model.train()
        total=0.0
        for bi,chunk in enumerate(batches(items,args.batch)):
            x,gt,y=tensors(chunk,args.variant,epoch,bi*args.batch)
            optimizer.zero_grad(set_to_none=True)
            loss=F.cross_entropy(forward(x,gt),y)
            if not torch.isfinite(loss):
                raise RuntimeError('Nicht endlicher Trainings-Loss')
            loss.backward()
            optimizer.step()
            total+=len(chunk)*loss.item()
        val=evaluate('val',args.variant)
        entry={'epoch':epoch+1,'train_loss':total/len(items),'val_macro_f1':val['clip_metrics']['macro_f1'],
               'seconds':round(time.perf_counter()-t0,3),
               'backbone_tensor_changed':bool(backbone and not torch.equal(initial[backbone],trainable[backbone].detach().cpu()))}
        if backbone and not entry['backbone_tensor_changed']:
            raise RuntimeError('Letzter Backbone-Block wurde nicht aktualisiert')
        logs.append(entry)
        pending=checkpoint.with_suffix('.pending')
        torch.save({'settings':settings,'trainable':{k:v.detach().cpu() for k,v in trainable.items()},
                    'optimizer':optimizer.state_dict(),'epoch':epoch+1,'logs':logs},pending)
        pending.replace(checkpoint)
        dump(out/'curves.json',logs)
        print(entry,flush=True)
    fits={v:{s:evaluate(s,v) for s in ('val','test')} for v in ('clean','degraded')}
    result={'scope':'synthetischer Prototyp; GT-Crops sind keine automatischen Tracks; Fusion nutzt Simulator-GT',
            'settings':settings,'trained_backbone_tensor':backbone,'training':logs,
            'training_checkpoint_sha256':sha256(checkpoint),'reports':fits}
    dump(out/'results.json',result)
    print(out/'results.json')


if __name__=='__main__':
    main()
