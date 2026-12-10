"""The app's fusion decisions."""

from gateway.fusion import RestTimer, end_set_call, estimated_rpe, next_load, speed_loss


def reps(*lifts: float) -> list[dict]:
    return [{"lift_s": x} for x in lifts]


def test_speed_loss_compares_last_reps_with_first():
    assert speed_loss(reps(1.0, 1.0, 1.0)) is None  # too few
    assert abs(speed_loss(reps(1.0, 1.0, 1.0, 1.25, 1.25, 1.25)) - 0.2) < 1e-9


def test_end_set_needs_two_votes_and_effort_alone_never_fires():
    steady = reps(1.0, 1.0, 1.0, 1.0, 1.0, 1.0)
    falling = [1.0, 1.0, 1.0, 1.0, 0.6, 0.6]
    only_effort = end_set_call(steady, falling, [])
    assert only_effort.votes["effort"] and not only_effort.fire
    slow = reps(1.0, 1.0, 1.0, 1.1, 1.4, 1.4)
    assert not end_set_call(slow, [None] * 6, []).fire  # slowing alone: one vote
    both = end_set_call(slow, [None] * 6, ["swing"])
    assert both.fire and "swing" in both.reason
    assert end_set_call(steady, falling, ["drift"]).fire  # effort + momentum


def test_no_last_rep_call_in_the_first_reps():
    early = end_set_call(reps(0.8, 0.6, 1.5, 1.3), [1.0, 1.0, 0.7, 0.7], ["swing"])
    assert not early.fire and "waiting" in early.reason


def test_rest_timer_waits_for_heart_rate_or_three_minutes():
    timer = RestTimer(rest_bpm=70, started_s=0.0)
    timer.update(10.0, 120.0)
    assert not timer.state(30.0)["ready"]  # under the 45 s minimum
    assert not timer.state(60.0)["ready"]  # 120 bpm > 90
    timer.update(70.0, 88.0)
    assert timer.state(75.0)["ready"]
    no_pulse = RestTimer(rest_bpm=None, started_s=0.0)
    assert not no_pulse.state(100.0)["ready"] and no_pulse.state(181.0)["ready"]


def test_next_load():
    assert next_load(reps(1, 1, 1, 1, 1, 1, 1, 1), False, 0).change_kg == 1.0
    assert next_load(reps(1, 1, 1, 1.5, 1.5, 1.5), False, 0).change_kg == -1.0
    assert next_load(reps(1, 1, 1, 1, 1, 1), True, 0).change_kg == -1.0
    assert next_load(reps(1, 1, 1, 1.15, 1.15, 1.15), False, 1).change_kg == 0.0


def test_estimated_rpe_from_speed_loss():
    assert estimated_rpe(reps(1, 1, 1), None, None)[0] is None
    assert estimated_rpe(reps(1, 1, 1, 1, 1, 1), None, None)[0] == 6.0
    rpe, why = estimated_rpe(reps(1, 1, 1, 1.25, 1.25, 1.25), 130, 70)  # 20 % loss: 2 RIR
    assert rpe == 8.5 and "heart" in why  # RPE 8, +0.5 for heart +60 bpm
