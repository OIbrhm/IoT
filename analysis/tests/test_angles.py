import numpy as np
from analysis.angles import angle_at, segment_angle
from analysis.angles import angle_between_vectors as angle


# Straight arm
def test_straight_arm_is_180():
    to_shoulder = np.array([0, -1])
    to_wrist = np.array([0, 1])

    assert np.isclose(angle(to_shoulder, to_wrist), 180)


# Bent arm (right angle)
def test_right_angle_is_90():
    to_shoulder = np.array([0, -1])
    to_wrist = np.array([1, 0])

    assert np.isclose(angle(to_shoulder, to_wrist), 90)


# Folded arm (0 angle)
def test_folded_arm_is_0():
    to_shoulder = np.array([0, -1])
    to_wrist = np.array([0, -1])

    assert np.isclose(angle(to_shoulder, to_wrist), 0)


# Vector length must not change the angle
def test_length_does_not_matter():
    assert np.isclose(angle(np.array([0, -3]), np.array([5, 0])), 90)


# Many frames at once: (N, 2) in -> N angles out
def test_works_on_arrays():
    to_shoulder = np.array([[0, -1], [0, -1]])
    to_wrist = np.array([[0, 1], [1, 0]])

    assert np.allclose(angle(to_shoulder, to_wrist), [180, 90])


# From joint positions: straight arm hanging down (pixel coordinates, y down)
def test_angle_at_elbow_from_points():
    shoulder, elbow, wrist = np.array([100, 100]), np.array([100, 200]), np.array([100, 300])

    assert np.isclose(angle_at(elbow, shoulder, wrist), 180)

# Test for segment angles
def test_segment_angle_directions():
    tail = np.array([[0, 0], [0, 0], [0, 0]])
    tip = np.array([[1, 0], [0, -1], [0, 1]])        # right, up (y-down!), down
    assert np.allclose(segment_angle(tail, tip), [0, 90, -90])

def test_segment_angle_unwraps():
    tail = np.zeros((3, 2))
    tip = np.array([[-1, -0.01], [-1, 0], [-1, 0.01]])  # sweeping through 180°
    out = segment_angle(tail, tip)
    assert np.all(np.abs(np.diff(out)) < 5)    