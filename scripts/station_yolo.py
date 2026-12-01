"""Run the pinned OpenCV Zoo YOLOX-S COCO person detector on water-band clips."""
import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

THRESHOLD = .10
FRAME_INFERENCE_VERSION = 1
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
    threshold = THRESHOLD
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


def run_episode(root, model, load_detector=None):
    """Run on the canonical PNGs without encoding or decoding a video."""
    from ocean_sim.config import CAMERAS, dump
    from ocean_sim.episode import check_episode, frame_fingerprint, frame_path, sha256

    meta = check_episode(root)
    if meta.get('media_profile') != 'water-frames':
        raise ValueError('Einzelbild-Inferenz benötigt --media-profile water-frames')
    if sha256(model) != MODEL_SHA:
        raise ValueError('Unexpected YOLOX weights')
    provenance = {'input_sha256': frame_fingerprint(meta),
                  'weights_sha256': MODEL_SHA, 'threshold': THRESHOLD, 'version': FRAME_INFERENCE_VERSION,
                  'opencv_version': cv2.__version__}
    output = root/'yolo.json'
    n = meta['config']['frames']
    if output.is_file():
        try:
            cached = json.loads(output.read_text())
            if (cached['provenance'] == provenance and set(cached['frames']) == set(CAMERAS)
                    and all(len(frames) == n for frames in cached['frames'].values())):
                print(f'{root.name}: YOLO wiederverwendet')
                return cached
        except (ValueError, TypeError, KeyError, AttributeError):
            pass
    cv2.setNumThreads(1)
    detector = load_detector() if load_detector is not None else PersonDetector(model)
    result = {'model': 'YOLOX-S COCO', 'threshold': THRESHOLD, 'weights_sha256': MODEL_SHA,
              'provenance': provenance, 'frames': {}}
    for camera in CAMERAS:
        rows = result['frames'][camera] = []
        for i in range(n):
            path = root/frame_path(camera, i)
            image = cv2.imread(str(path))
            if image is None:
                raise ValueError(f'Bild nicht lesbar: {path}')
            rows.append(detector(image, THRESHOLD))
    dump(output, result)
    print(f'{root.name}: {n*len(CAMERAS)} Bilder ausgewertet → {output}')
    return result


def run_dataset(root, model):
    from functools import lru_cache
    from ocean_sim.dataset import open_manifest

    root, manifest = open_manifest(root)

    @lru_cache(maxsize=1)
    def detector():
        return PersonDetector(model)

    for entry in manifest['episodes']:
        run_episode(root/'episodes'/entry['episode_id'], model, detector)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Replay-Ordner oder Frame-Episode')
    parser.add_argument('weights', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--episode', action='store_true', help='Einzelframes lesen und yolo.json in der Episode speichern')
    mode.add_argument('--dataset', action='store_true', help='Alle Frame-Episoden aus dem Dataset-Manifest auswerten')
    args = parser.parse_args()
    (run_dataset if args.dataset else run_episode if args.episode else run)(args.source, args.weights)
