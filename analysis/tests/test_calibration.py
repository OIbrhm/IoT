# Calibration tests: made-up sensors with a known offset and scale

import numpy as np

from analysis.calibration import apply, fit_accel, still_poses

OFFSET = np.array([0.05, -0.08, 0.12])  # g
SCALE = np.array([1.06, 0.93, 0.98])


# What a faulty sensor would read for a true (unit) gravity direction
def raw_reading(true_g):
    return true_g / SCALE + OFFSET


def directions():
    # The six faces plus a few tilted poses, like the s14_calib recording
    d = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1], [1, 1, 0], [0, 1, -1]]
    d = np.array(d, dtype=float)
    return d / np.linalg.norm(d, axis=1, keepdims=True)


# Fit test: recover the known offset and scale from noisy poses
def test_fit_recovers_offset_and_scale():
    rng = np.random.default_rng(1)
    poses = raw_reading(directions()) + rng.normal(0, 0.002, (8, 3))
    offset, scale = fit_accel(poses)
    assert np.allclose(offset, OFFSET, atol=0.01)
    assert np.allclose(scale, SCALE, atol=0.01)
    # After correction every pose reads 1 g
    assert np.allclose(np.linalg.norm(apply(poses, offset, scale), axis=1), 1, atol=0.01)


# Still-pose test: 3 still stretches separated by turning; the turning is not a pose
def test_still_poses_finds_each_still_stretch():
    fs = 100
    acc, gyro = [], []
    for pose in directions()[:3]:
        acc.append(np.tile(raw_reading(pose), (2 * fs, 3 // 3)))  # 2 s still
        gyro.append(np.tile([2.0, -1.0, 0.5], (2 * fs, 1)))  # just the gyro bias
        acc.append(np.tile(raw_reading(pose), (fs // 2, 1)))  # 0.5 s turning
        gyro.append(np.tile([80.0, 0.0, 0.0], (fs // 2, 1)))
    poses = still_poses(np.vstack(acc), np.vstack(gyro), fs=fs)
    assert len(poses) == 3
    assert np.allclose(poses, raw_reading(directions()[:3]), atol=1e-9)
