"""Export actual watch results and optional track classifier scores to the station UI."""
import argparse
from pathlib import Path

from score_watch import load_json, read_watch
from ocean_sim.config import dump


def example(kind, title, watch, port, score_path):
    _, source, review = read_watch(watch)
    score = load_json(score_path) if score_path else None
    if score is not None and (score['status'] != 'complete' or score['source']['sha256'] != source['sha256']):
        raise ValueError('Classifier score does not match the analyzed video')
    classifier = score['classifier'] if score else {}
    return {'kind':kind, 'title':title, 'review_url':f'http://127.0.0.1:{port}/',
            'yolox_detections':sum(frame['detections'] for frame in review['frames']),
            'track_loss_events':len(review['events']),
            'classifier_score':classifier.get('max_drowning_score'),
            'classifier_threshold':classifier.get('threshold')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('station', type=Path)
    for kind, port in (('positive', 8781), ('safe', 8782)):
        parser.add_argument(f'--{kind}', type=Path, required=True)
        parser.add_argument(f'--{kind}-title', required=True)
        parser.add_argument(f'--{kind}-port', type=int, default=port)
        parser.add_argument(f'--{kind}-score', type=Path)
    args = parser.parse_args()
    payload = {'examples':[example(kind, getattr(args, f'{kind}_title'), getattr(args, kind),
                                   getattr(args, f'{kind}_port'), getattr(args, f'{kind}_score'))
                           for kind in ('positive', 'safe')]}
    pending = args.station/'evidence.pending'
    dump(pending, payload)
    pending.replace(args.station/'evidence.json')


if __name__ == '__main__':
    main()
