"""Track-loss hints on successfully decoded frames, with no dependency on simulator labels."""
from math import isfinite


def inner_zone(box, zone, margin=.04):
    """Exclude contacts last seen close to a configured edge (likely to leave the image)."""
    x0,y0,x1,y1 = zone
    x,y = (box[0]+box[2])/2,(box[1]+box[3])/2
    dx,dy = (x1-x0)*margin,(y1-y0)*margin
    return x0+dx < x < x1-dx and y0+dy < y < y1-dy


class Hints:
    def __init__(self, zone, missing_seconds):
        if not isfinite(missing_seconds) or missing_seconds <= 0:
            raise ValueError('Spurverlust-Schwelle muss positiv und endlich sein')
        self.zone, self.missing_seconds = zone, missing_seconds
        self.last, self.open = {}, {}
        self.events = []
        self.previous = -1

    def step(self, time, tracks):
        """Advance only on a decoded frame. Returns newly raised events."""
        if not isfinite(time) or time < 0 or time <= self.previous:
            raise ValueError('Ungültige oder nicht aufsteigende Bildzeit')
        self.previous = time
        new = []
        for track in tracks:
            tid = track['id']
            if track['state'] == 'confirmed':
                if tid in self.open:
                    self.open.pop(tid)['reacquired_s'] = round(time,6)
                self.last[tid] = (time, list(track['box']))
                continue
            if track['state'] != 'lost' or tid not in self.last or tid in self.open:
                continue
            seen, box = self.last[tid]
            if time-seen+1e-8 >= self.missing_seconds and inner_zone(box,self.zone):
                event = {'id':len(self.events)+1,'track_id':tid,'raised_s':round(time,6),'last_seen_s':round(seen,6),
                         'missing_s':round(time-seen,2),'box':box,'kind':'track_lost','reacquired_s':None}
                self.events.append(event)
                self.open[tid] = event
                new.append(event)
        ids = {track['id'] for track in tracks}
        self.last = {tid:value for tid,value in self.last.items() if tid in ids}
        self.open = {tid:event for tid,event in self.open.items() if tid in ids}
        return new
