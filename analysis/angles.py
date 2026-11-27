# Extract angles from joint positions

import numpy as np

# Vector pointing FROM tail to top
# works on ONE POINT (2,) or any (N,2)
def vector_from_points(tail, tip):

    return np.asarray(tip, dtype=float) - np.asarray(tail, dtype=float)

# Unsigned angle between 2D vectors in deg (0-180)
# Works on one PAIR of vectors (2,) or a WHOLE VIDEO worth (N,2)
def angle_between_vectors(a, b):

    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)

    # Dot and 2D cross product, written out: np.cross no longer accepts 2D vectors (NumPy 2.x)
    dot = np.sum(a * b, axis=-1)
    cross = a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]

    return np.degrees(np.arctan2(np.abs(cross), dot))

# Angle at `vertex` between the lines vertex→p1 and vertex→p2, in degrees.
# Elbow angle: angle_at(elbow, shoulder, wrist)
# Upper arm vs torso (drift): angle_at(shoulder, elbow, hip)
def angle_at(vertex, p1, p2):

    return angle_between_vectors(vector_from_points(vertex, p1), vector_from_points(vertex, p2))

# Direction of the segment tail -> tip in deg, anticlockwise from the +x axis
# Works on PIXEL COORDINATES (y points DOWN)
# Output is unwrapped so it doesn't jumps by 360deg
def segment_angle(tail, tip):

    v = vector_from_points(tail, tip)
    ang = np.degrees(np.arctan2(-v[..., 1], v[..., 0])) # I don't get the syntax here and below (until the return)

    ok = ~np.isnan(ang)
    ang[ok] = np.unwrap(ang[ok], period = 360)

    return ang