"""The live coach's plumbing: the clock link between the boards and the calibration buffer."""

from gateway import frames as fr
from gateway.live_coach import LiveCoach

CAL = {arm: {s: {"offset_g": [0, 0, 0], "scale": [1, 1, 1]} for s in ("upper", "wrist")}
       for arm in (0, 1)}


def imu_frame(arm: int, seq: int, t_us: int) -> fr.Frame:
    row = {"t_us": t_us, "upper_ok": True, "wrist_ok": True,
           **{c: 0 for c in fr.IMU_COLUMNS}}
    return fr.Frame(fr.FRAME_IMU, arm, seq, [row])


def sync_frame(seq: int, arrival_arm0_us: int, sent_arm1_us: int) -> fr.Frame:
    return fr.Frame(fr.FRAME_SYNC, 0, seq, [{"t_us": arrival_arm0_us, "peer_t_us": sent_arm1_us}])


def test_left_arm_waits_for_the_clock_link_then_uses_the_smallest_gap():
    live = LiveCoach(None, None, "none", accel_cal=CAL)
    live.feed(imu_frame(0, 0, 5_000_000), 0.0)
    live.feed(imu_frame(1, 0, 1_000_000), 0.0)
    assert live.buffer[1] == [] and not live.ready  # no link yet: can't place it in time
    # true offset 4 s; radio delays of 3 ms, 0.4 ms and 9 ms on top
    live.feed(sync_frame(0, 5_003_000, 1_000_000), 0.0)
    live.feed(sync_frame(1, 6_000_400, 2_000_000), 0.0)
    live.feed(sync_frame(2, 7_009_000, 3_000_000), 0.0)
    assert live.offset_us == 4_000_400
    live.feed(imu_frame(1, 1, 3_000_000), 0.0)
    assert live.ready
    assert abs(live.buffer[1][-1]["rec_s"] - 7.0004) < 1e-9  # on arm 0's clock


def test_pose_marks_use_arm0_time():
    live = LiveCoach(None, None, "none", accel_cal=CAL)
    live.feed(imu_frame(0, 0, 12_500_000), 0.0)
    live.mark_pose("pose_down")
    assert live.pose_times == {"pose_down": 12.5}


def test_pose_free_calibration_then_coaching():
    """Both arms hang still, curl 3 times (calibration), then once more (judged)."""
    from analysis.tests.test_rep_calibration import CURL, arm_moves

    live = LiveCoach(None, None, "none", accel_cal=CAL)
    offset = 4_000_000  # arm 1's clock runs 4 s behind arm 0's
    live.feed(sync_frame(0, 5_000_000, 1_000_000), 0.0)
    live.listening = True
    rows = arm_moves([(2.0, 0, 0)] + CURL * 4 + [(10.0, 0, 0)], start_s=5.0)
    for seq, row in enumerate(rows):
        for arm in (0, 1):
            t_us = row["t_us"] - (offset if arm else 0)
            live.feed(fr.Frame(fr.FRAME_IMU, arm, seq, [{**row, "t_us": t_us}]), 0.0)
    assert live.coach is not None
    assert len(live.coach.base) == 2  # both arms' baselines from the 3 calibration curls
    assert len(live.coach.verdicts) == 1  # the 4th curl, paired across arms and judged
