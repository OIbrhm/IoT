# Clean - Mask - Resample - Filter the data 

import numpy as np
from scipy.signal import butter, sosfiltfilt

# Resample
# Linear interpolation across short gaps - long gaps are set to NaN
def resample(t, y, t_grid, max_gap_s = 0.25):
    t = np.asarray(t, dtype = float)
    y = np.asarray(y, dtype = float)

    # what are y and t what are the arguments in the rest of the functions like searchsorted?
    ok = ~np.isnan(y)

    t_ok, y_ok = t[ok], y[ok]

    # Draw lines between valid samples
    y_grid = np.interp(t_grid, t_ok, y_ok)

    # Check gap size for each grid point
    i = np.searchsorted(t_ok, t_grid, side = "right")
    i = np.clip(i, 1, len(t_ok) - 1)
    gap = t_ok[i] - t_ok[i-1]
    y_grid[gap > max_gap_s] = np.nan

    return y_grid

# Butterworth Lowpass Filter
def lowpass(y, cuttoff_freq, fs, order = 2, min_len = 30):
    sos = butter(order, cuttoff_freq, fs = fs, output = "sos")
    y = np.asarray(y, dtype = float)
    out = np.full_like(y, np.nan)

    # Find where each section of valid values begins and ends 
    # I don't understand what's happening herer - go through the syntax and the arguments in plain english linking it to the code
    ok = ~np.isnan(y)
    edges = np.flatnonzero(np.diff(np.r_[0, ok.astype(int), 0]))

    for start, stop in zip(edges[::2], edges[1::2]):
        if stop - start >= min_len:
            out[start:stop] = sosfiltfilt(sos, y[start:stop])
    
    return out

# Central Differenence Derivatives of sampled signal (What is this exactly?)
def differentiate(y, fs):

    return np.gradient(np.asarray(y, dtype = float), 1 / fs)