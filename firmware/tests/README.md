# Board tests

Small programs that check the sensors on a real board. You read the output and decide pass or fail.
They use the drivers in `../components/`.

From `firmware/tests/`, with ESP-IDF active (change COM5 if your port differs):

```powershell
idf.py -DTEST=test_imu -p COM5 flash monitor
```

| Test | Checks | Pass |
|---|---|---|
| `test_i2c_scan` | Which sensors answer | Wrist pins: one of 0x68/0x69. Upper-arm pins: one of 0x68/0x69, and 0x57 |
| `test_imu` | Both IMUs are found and give readings | Both found; total acceleration about 1 g when still; numbers change when moved |
| `test_ppg` | The pulse sensor is found and gives readings | `PART_ID` = 0x15; 198–202 samples/s; `level` jumps with a finger on it |
| `test_sample_rate` | Readings arrive on a steady 10 ms beat | IMU 99–101/s; PPG 198–202/s; `bad` and `dropped` = 0 |

Running a test replaces the program on the board. To go back, run `idf.py -p COM5 flash` from `firmware/`.

Pins: wrist IMU on D19 (SDA) and D21 (SCL). Upper-arm IMU and pulse sensor on D22 (SDA) and D23 (SCL).
