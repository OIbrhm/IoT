import struct

import pytest

from gateway import frames as fr
from gateway.session import Session


def imu_frame(seq, times, arm=0, flags=0b11):
    body = b"".join(struct.pack("<IB12h", t, flags, *range(1, 13)) for t in times)
    return struct.pack("<BBHB", fr.FRAME_IMU, arm, seq, len(times)) + body


def ppg_frame(seq, t_batch, samples, arm=0):
    body = struct.pack("<I", t_batch)
    for red, ir in samples:
        body += red.to_bytes(3, "little") + ir.to_bytes(3, "little")
    return struct.pack("<BBHB", fr.FRAME_PPG, arm, seq, len(samples)) + body


def test_imu_frame_decodes_every_value():
    f = fr.decode(imu_frame(7, [1000, 11000]))
    assert (f.type, f.arm, f.seq, len(f.rows)) == (fr.FRAME_IMU, 0, 7, 2)
    assert f.rows[1]["t_us"] == 11000
    assert f.rows[0]["upper_ax"] == 1
    assert f.rows[0]["wrist_gz"] == 12


def test_frame_sizes_match_adr_014():
    assert len(imu_frame(0, [1, 2, 3, 4])) == 121


def test_validity_flags():
    rows = fr.decode(imu_frame(0, [1], flags=0b10)).rows
    assert rows[0]["upper_ok"] is False
    assert rows[0]["wrist_ok"] is True


def test_invalid_readings_are_reported():
    s = Session("test")
    s.add(fr.decode(imu_frame(0, [0, 10_000], flags=0b11)), 0.0)
    s.add(fr.decode(imu_frame(1, [20_000, 30_000], flags=0b01)), 0.02)
    out = s.summary()
    assert out["upper_invalid_pct"] == 0
    assert out["wrist_invalid_pct"] == 50


def test_negative_imu_values_survive():
    header = struct.pack("<BBHB", fr.FRAME_IMU, 0, 0, 1)
    data = header + struct.pack("<IB12h", 0, 3, -32768, *[0] * 11)
    assert fr.decode(data).rows[0]["upper_ax"] == -32768


def test_ppg_frame_decodes_18_bit_values():
    f = fr.decode(ppg_frame(3, 5000, [(0x3FFFF, 1), (2, 0x20000)]))
    assert [r["red"] for r in f.rows] == [0x3FFFF, 2]
    assert [r["ir"] for r in f.rows] == [1, 0x20000]
    assert all(r["t_batch_us"] == 5000 and r["n"] == 2 for r in f.rows)


def test_status_frame():
    data = struct.pack("<BBHB", fr.FRAME_STATUS, 1, 9, 0) + struct.pack("<IIII", 42, 3, 4, 5)
    f = fr.decode(data)
    assert f.arm == 1
    assert f.rows == [{"t_us": 42, "bad_reads": 3, "dropped": 4, "resets": 5}]


@pytest.mark.parametrize(
    "data",
    [b"", b"\x01\x00\x00", imu_frame(0, [1])[:-1], b"\x09\x00\x00\x00\x00"],
    ids=["empty", "short header", "cut off", "unknown type"],
)
def test_bad_frames_are_rejected(data):
    with pytest.raises(fr.FrameError):
        fr.decode(data)


def test_seq_tracker_counts_gaps_and_wraps():
    t = fr.SeqTracker()
    for seq in [65533, 65534, 1, 2]:  # 65535 and 0 are missing
        t.update(seq)
    assert (t.received, t.lost) == (4, 2)


def test_unwrapper_keeps_counting_past_the_wrap():
    u = fr.Unwrapper()
    near_end = (1 << 32) - 5000
    assert u(near_end) == near_end
    assert u(5000) == (1 << 32) + 5000
    assert u(near_end + 100) == near_end + 100  # a slightly late, older reading


def test_session_rates_and_losses():
    s = Session("test")
    for k in range(100):
        if k == 50:
            continue  # one lost frame
        times = [(4 * k + i) * 10_000 for i in range(4)]
        s.add(fr.decode(imu_frame(k, times)), host_t=k * 0.04)
    out = s.summary()
    assert out["imu_rate_esp_clock"] == pytest.approx(100, rel=1e-3)
    assert out["arm0_imu_lost"] == 1
    assert abs(out["esp_clock_error_ppm"]) < 1e3


def test_board_restart_is_detected():
    s = Session("test")
    s.add(fr.decode(imu_frame(500, [60_000_000])), 0.0)
    s.add(fr.decode(imu_frame(0, [400_000])), 0.1)
    assert s.restarts == 1
    assert s.summary()["arm0_imu_lost"] == 0


def status_frame(seq, t_us):
    return struct.pack("<BBHB", fr.FRAME_STATUS, 0, seq, 0) + struct.pack("<IIII", t_us, 0, 0, 0)


def test_old_queued_readings_are_not_a_restart():
    # A status frame is stamped when sent; motion readings that waited in the queue are older
    s = Session("test")
    s.add(fr.decode(imu_frame(0, [10_000_000])), 0.0)
    s.add(fr.decode(status_frame(0, 13_000_000)), 0.1)
    s.add(fr.decode(imu_frame(1, [10_040_000])), 0.2)
    assert s.restarts == 0
