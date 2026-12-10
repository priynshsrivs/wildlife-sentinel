"""Reproduce software-only checks; does not simulate forest acoustics or hardware."""
import json
import gc
import math
from pathlib import Path
import sqlite3
import sys
import tempfile

import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ai_service.acoustic_localization import AcousticSensorNode, AcousticTriangulationSolver
from ai_service.offline_queue import DelayTolerantQueue


def main():
    rng = np.random.default_rng(20261005)
    origin = (12.9698, 79.1559)
    scale = np.array([111000 * math.cos(math.radians(origin[0])), 111000])
    coordinates = np.array([[-100., -100.], [100., -100.], [100., 100.], [-100., 100.]])
    nodes = [AcousticSensorNode(str(i), origin[0] + y / scale[1], origin[1] + x / scale[0])
             for i, (x, y) in enumerate(coordinates)]
    solver = AcousticTriangulationSolver(nodes)
    # Uniform-area disk, 150 m radius, independent of microphone geometry.
    angles = rng.uniform(0, 2 * np.pi, 100)
    radii = 150 * np.sqrt(rng.uniform(0, 1, 100))
    targets = np.column_stack([radii * np.cos(angles), radii * np.sin(angles)])
    localization = []
    for jitter_ms in [0., 0.1, 1., 10.]:
        errors = []
        reference_errors = []
        for target in targets:
            times = np.linalg.norm(coordinates - target, axis=1) / 343.
            times += rng.normal(0, jitter_ms / 1000, 4)
            result = solver.triangulate(dict(zip([str(i) for i in range(4)], times)), origin)
            estimate = np.array([(result.estimated_longitude-origin[1])*scale[0],
                                 (result.estimated_latitude-origin[0])*scale[1]])
            errors.append(float(np.linalg.norm(target-estimate)))
            observed = 343. * (times[1:] - times[0])
            def residual(point):
                ranges = np.linalg.norm(coordinates - point, axis=1)
                return ranges[1:] - ranges[0] - observed
            fit = least_squares(residual, [0.,0.], bounds=([-150.,-150.],[150.,150.]),
                                xtol=1e-12, ftol=1e-12, gtol=1e-12)
            reference_errors.append(float(np.linalg.norm(target-fit.x)))
        localization.append({'arrival_jitter_sd_ms':jitter_ms,'n':100,
                             'mean_error_m':float(np.mean(errors)),
                             'median_error_m':float(np.median(errors)),
                             'p95_error_m':float(np.percentile(errors,95)),
                             'reference_mean_error_m':float(np.mean(reference_errors)),
                             'reference_p95_error_m':float(np.percentile(reference_errors,95))})
    with tempfile.TemporaryDirectory() as d:
        db = Path(d)/'queue.db'
        q = DelayTolerantQueue(db)
        expected = {f'item-{i}':{'sequence':i,'label':'person'} for i in range(1000)}
        for uid, payload in expected.items():
            q.enqueue(payload, 'HIGH', uid)
            q.enqueue(payload, 'HIGH', uid)
        reopened = DelayTolerantQueue(db)
        actual = {x.item_id:x.payload for x in reopened.get_pending(2000)}
        with sqlite3.connect(db) as conn:
            journal = conn.execute('PRAGMA journal_mode').fetchone()[0]
        result_queue = {'insert_calls':2000,'unique_events':1000,'recovered':len(actual),
                        'payload_equality':actual==expected,'journal_mode':journal,
                        'scope':'clean reopen; no crash, power-loss, network or elapsed-outage test'}
        assert actual == expected
        conn.close()
        gc.collect()  # sqlite connection context managers commit but do not close.
    result = {'seed':20261005,'speed_of_sound_m_s':343.,'localization':localization,
              'queue':result_queue,'limitations':'Ideal range-derived timestamps; no waveform, SNR, reverberation, clock drift or physical device.'}
    out = Path(__file__).with_name('software_check_results.json')
    out.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
