from types import SimpleNamespace

from terratwin_uav.mission_node import UavMission


def landed_at(x):
    node = SimpleNamespace(counter=1, armed=False, pos=(x, 0.0, 0.0), cancelled=False,
                           resume=('SURVEY', None), detail='',
                           get_logger=lambda: SimpleNamespace(info=lambda _: None))
    UavMission._s_land(node, 0.1)
    return node


def test_landing_off_the_dock_aborts_with_reason():
    node = landed_at(1.58)
    assert node.state == 'ABORTED' and 'off the dock' in node.detail


def test_landing_on_the_dock_is_serviced():
    assert landed_at(0.2).state == 'SERVICE'
