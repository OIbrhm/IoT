# DSP test to check the filter

import numpy as np

from analysis.dsp import differentiate, lowpass

# Constants

FS = 100
t = np.arrange(0, 5, 1 / FS)

# Derivative test
def test_derivative_of_sin():  
    y = np.sin(2 * np.pi * 1 * t)   # Why do we multiply by 1 in both of these
    expected = 2 * np.pi * np.cos(2 * np.pi * 1 * t)

    assert np.allclose(differentiate(y, FS)[1:-1], expected[1:-1], atol = 0.01) # How do the arguments work here exaclty

# Lowpass filter test
def test_lowpass():
    slow = np.sin(2 * np.pi * 1 * t)                 # 1 Hz: movement
    fast = np.sin(2 * np.pi * 20 * t)                # 20 Hz: jitter
    
    out = lowpass(slow + fast, 6, FS)

     # Ignore edge effects
    middle = slice(100, -100)
    
    assert np.allclose(out[middle], slow[middle], atol=0.05)