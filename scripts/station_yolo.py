"""Run the pinned OpenCV Zoo YOLOX-S COCO person detector on water-band clips."""
import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

MODEL_SHA = 'c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063'


class PersonDetector:
    def __init__(self, model):
        if hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_SHA:
            raise ValueError('Unexpected YOLOX weights')
        self.net = cv2.dnn.readNetFromONNX(str(model))
        grids, strides = [], []
        for stride in (8, 16, 32):
            side = 640 // stride
            yy, xx = np.indices((side, side))
            grids.append(np.stack([xx, yy], axis=-1).reshape(-1, 2))
            strides.extend([stride] * side**2)
        self.grid = np.concatenate(grids)
        self.strides = np.array(strides)[:, None]

    def __call__(self, frame, threshold):
        h, w = frame.shape[:2]
        ratio = min(640/w, 640/h)
        rw, rh = int(w*ratio), int(h*ratio)
        image = np.full((640, 640, 3), 114, np.uint8)
        image[:rh, :rw] = cv2.resize(frame, (rw, rh))
        self.net.setInput(cv2.dnn.blobFromImage(image, swapRB=True))
        pred = self.net.forward()[0]
        score = pred[:, 4] * pred[:, 5]  # COCO person = 0
        keep = score >= threshold
        if not np.any(keep):
            return []
        centers = (pred[keep, :2] + self.grid[keep])*self.strides[keep]/ratio
        sizes = np.exp(pred[keep, 2:4])*self.strides[keep]/ratio
        corners = centers - sizes/2
        scores = score[keep].tolist()
        indices = cv2.dnn.NMSBoxes(np.column_stack([corners,sizes]).tolist(), scores, threshold, .45)
        detections = []
        for i in np.asarray(indices, dtype=int).ravel():
            box = np.clip([*corners[i], *(corners[i]+sizes[i])], 0, [w,h,w,h]).round(2).tolist()
            if box[2] > box[0] and box[3] > box[1]:
                detections.append([*box, round(scores[i],4)])
        return detections


def run(site, model):
    cv2.setNumThreads(1)
    detector = PersonDetector(model)
    threshold = .10
    for scene in json.loads((site/'catalog.json').read_text())['scenes']:
        folder = site/'media'/scene['id']
        data = json.loads((folder/'pipeline.json').read_text())
        frames = {}
        for camera in data['sizes']:
            cap = cv2.VideoCapture(str(folder/f'{camera}.mp4'))
            result = []
            try:
                while True:
                    ok, image = cap.read()
                    if not ok:
                        break
                    result.append(detector(image, threshold))
            finally:
                cap.release()
            if len(result) != len(data['frames']):
                raise ValueError(f'Incomplete clip {scene["id"]}/{camera}')
            frames[camera] = result
        data['yolo'] = {'model':'YOLOX-S COCO', 'threshold':threshold, 'weights_sha256':MODEL_SHA, 'frames':frames}
        pending = folder/'pipeline.pending'
        pending.write_text(json.dumps(data, separators=(',', ':')))
        pending.replace(folder/'pipeline.json')
        print(scene['id'], sum(len(row) for stream in frames.values() for row in stream), 'boxes', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('weights', type=Path)
    args = parser.parse_args()
    run(args.site, args.weights)
