# analysis

Python **reference implementations** of every signal-processing algorithm (filtering, orientation, elbow angle, rep segmentation, fault detection, PPG features, activation model).

Each algorithm here is later ported to C in `firmware/components/algorithms/`, and **parity tests** check that both produce the same output on the same recorded session.

`notebooks/` holds exploratory work; anything that's reused moves into a module with tests.
