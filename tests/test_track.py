import random
import unittest

from ocean_sim.track import Tracker, mot_metrics, run


def walk(start, velocity, frames, size=(20, 30)):
    return {f: [start[0]+velocity[0]*f, start[1]+velocity[1]*f, start[0]+velocity[0]*f+size[0], start[1]+velocity[1]*f+size[1]]
            for f in frames}


class TrackerTests(unittest.TestCase):
    def test_two_people_with_dropouts_keep_their_ids(self):
        frames = list(range(120))
        people = {1: walk((100, 100), (1.5, 0.3), frames), 2: walk((400, 120), (-1.0, 0.5), frames)}
        rng = random.Random(0)
        dets, truth = {}, {}
        for f in frames:
            truth[f] = [(g, people[g][f]) for g in people]
            dets[f] = [[*(c + rng.uniform(-1.5, 1.5) for c in people[g][f]), rng.uniform(.6, .95)]
                       for g in people if rng.random() > .2]  # 20 % missed detections
        out = run(dets, frames, Tracker(min_hits=2))
        hyps = {f: [(t['id'], t['box']) for t in out[f] if t['frames_lost'] == 0] for f in frames}
        m = mot_metrics(truth, hyps)
        self.assertEqual(m['id_switches'], 0)
        self.assertEqual(m['hyp_tracks'], 2)
        self.assertGreater(m['idf1'], .75)
        self.assertTrue(any(t['state'] == 'lost' for f in frames for t in out[f]))  # dropouts show up as `lost`

    def test_disappearing_person_is_lost_then_removed(self):
        tracker = Tracker(min_hits=2, max_lost=10)
        box = [10, 10, 30, 40, .9]
        for f in range(5):
            tracker.step(f, [box])
        visible = tracker.step(5, [])
        self.assertEqual([(t['state'], t['frames_lost'], t['last_seen']) for t in visible], [('lost', 1, 4)])
        self.assertEqual(tracker.step(14, [])[0]['frames_lost'], 10)
        self.assertEqual(tracker.step(15, []), [])
        # reappearing within max_lost resumes the same id
        tracker = Tracker(min_hits=2, max_lost=10)
        for f in range(5):
            tracker.step(f, [box])
        tracker.step(5, [])
        again = tracker.step(8, [box])
        self.assertEqual([(t['id'], t['state']) for t in again], [(1, 'confirmed')])

    def test_low_scores_never_start_tracks_but_continue_them(self):
        tracker = Tracker(min_hits=1)
        self.assertEqual(tracker.step(0, [[0, 0, 10, 10, .2]]), [])
        tracker.step(1, [[100, 100, 110, 110, .9]])
        tracker.step(2, [[100, 100, 110, 110, .9]])
        cont = tracker.step(3, [[101, 100, 111, 110, .2]])
        self.assertEqual([(t['id'], t['frames_lost']) for t in cont], [(1, 0)])

    def test_mot_metrics(self):
        truth = {f: [(1, [0, 0, 10, 10]), (2, [50, 0, 60, 10])] for f in range(4)}
        perfect = {f: [('a', [0, 0, 10, 10]), ('b', [50, 0, 60, 10])] for f in range(4)}
        m = mot_metrics(truth, perfect)
        self.assertEqual((m['mota'], m['idf1'], m['id_switches']), (1.0, 1.0, 0))
        swapped = {f: perfect[f] if f < 2 else [('b', [0, 0, 10, 10]), ('a', [50, 0, 60, 10])] for f in range(4)}
        m = mot_metrics(truth, swapped)
        self.assertEqual((m['id_switches'], m['idf1']), (2, .5))
        m = mot_metrics(truth, {f: [] for f in range(4)})
        self.assertEqual((m['mota'], m['fn'], m['idf1']), (0.0, 8, 0.0))


if __name__ == '__main__':
    unittest.main()
