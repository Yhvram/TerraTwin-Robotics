import math

from terratwin_uav import core


def test_coverage_spans_field_with_bounded_spacing():
    path = core.coverage_path([(5, -14), (45, -14), (45, 14), (5, 14)], 7.0)
    ys = sorted({round(p[1], 6) for p in path})
    assert ys[0] == -14 and ys[-1] == 14
    assert max(b - a for a, b in zip(ys, ys[1:])) <= 7.0
    assert path[1][0] == path[2][0] == 45  # serpentine turn


def test_battery_return_trips_earlier_when_far_from_dock():
    args = dict(soc=0.27, capacity_wh=355, speed_mps=4, power_w=961, reserve_soc=0.25)
    assert not core.must_return_for_battery(distance_home_m=1, descent_s=0, **args)
    assert core.must_return_for_battery(distance_home_m=60, descent_s=20, **args)


def test_lighter_tank_uses_less_power():
    model = core.PowerModel()
    assert math.isclose(model.power_w(2.0), 961.0)
    assert model.power_w(0.0) < model.power_w(2.0)


def test_dose():
    assert math.isclose(core.spray_dose_l(10000, 25), 25)


def test_merge_and_order():
    merged = core.merge_detections([(1, 1, 3), (1.2, 1, 5), (20, 0, 4)], 3.0)
    assert len(merged) == 2 and merged[0][2] == 5
    assert core.visit_order((19, 0), merged)[0][0] == 20


def test_projection_level_and_heading():
    level = (1.0, 0.0, 0.0, 0.0)
    assert core.pixel_to_ground(160, 120, 320, 240, 1.4, level, 8) == (0.0, 0.0)
    n, e = core.pixel_to_ground(320, 120, 320, 240, 1.4, level, 8)  # right edge
    assert math.isclose(n, 0) and math.isclose(e, 8 * math.tan(0.7))
    yaw90 = (math.cos(math.pi / 4), 0.0, 0.0, math.sin(math.pi / 4))  # facing east
    n, e = core.pixel_to_ground(160, 0, 320, 240, 1.4, yaw90, 8)      # top edge
    assert n == 0 or abs(n) < 1e-9
    assert e > 0
