"""Structural checks for the field world and its consistency with the rover and bridge config."""
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
import xacro
import yaml

PACKAGE = Path(__file__).resolve().parent.parent
WORLD_FILE = PACKAGE / 'worlds' / 'terratwin_field.sdf'
BRIDGE_FILE = PACKAGE / 'config' / 'ugv_bridge.yaml'
UGV_XACRO = PACKAGE.parent / 'terratwin_ugv' / 'urdf' / 'terratwin_ugv.urdf.xacro'

CLEARANCE_MARGIN = 0.15  # each side, between the widest part of the rover and a crop row


def floats(text):
    return [float(v) for v in text.split()]



@pytest.fixture(scope='module')
def world():
    root = ET.parse(WORLD_FILE).getroot()
    assert root.tag == 'sdf'
    return root.find('world')


@pytest.fixture(scope='module')
def models(world):
    return {model.get('name'): model for model in world.findall('model')}


def size_of(model):
    return floats(model.find('link/collision/geometry/box/size').text)


def pose_of(model):
    return floats(model.find('pose').text)[:3]  # x y z (roll pitch yaw ignored)


def rows(models):
    return sorted((m for n, m in models.items() if n.startswith('crop_row_')),
                  key=lambda m: pose_of(m)[1])


def test_required_gazebo_systems_are_loaded(world):
    plugins = {p.get('name') for p in world.findall('plugin')}
    assert plugins >= {
        'gz::sim::systems::Physics',
        'gz::sim::systems::UserCommands',
        'gz::sim::systems::SceneBroadcaster',
        'gz::sim::systems::Sensors',
        'gz::sim::systems::Imu',
        'gz::sim::systems::NavSat',
    }


def test_physics_step_divides_the_controller_rate(world):
    step = float(world.find('physics/max_step_size').text)
    controllers = yaml.safe_load(
        (PACKAGE.parent / 'terratwin_ugv' / 'config' / 'ugv_controllers.yaml').read_text())
    rate = controllers['/ugv/controller_manager']['ros__parameters']['update_rate']
    ratio = (1.0 / rate) / step
    assert abs(ratio - round(ratio)) < 1e-9 and round(ratio) >= 1, \
        'controller period must be a whole number of physics steps'


def test_world_has_ground_rows_walls_and_obstacle(models):
    assert 'ground' in models and 'obstacle_rock' in models
    assert {'wall_north', 'wall_south', 'wall_east', 'wall_west'} <= set(models)
    assert len(rows(models)) >= 4
    assert all(m.find('static').text == 'true' for m in models.values())


def test_every_model_has_collision_and_visual(models):
    for name, model in models.items():
        assert model.find('link/collision') is not None, name
        assert model.find('link/visual') is not None, name


def test_crop_rows_are_parallel_evenly_spaced_and_inside_the_walls(models):
    crop_rows = rows(models)
    ys = [pose_of(m)[1] for m in crop_rows]
    gaps = [b - a for a, b in zip(ys, ys[1:])]
    assert max(gaps) - min(gaps) < 1e-9
    assert len({tuple(size_of(m)) for m in crop_rows}) == 1
    south, north = pose_of(models['wall_south'])[1], pose_of(models['wall_north'])[1]
    west, east = pose_of(models['wall_west'])[0], pose_of(models['wall_east'])[0]
    for row in crop_rows:
        x, y, _ = pose_of(row)
        length, width, _ = size_of(row)
        assert south < y - width / 2 and y + width / 2 < north
        assert west < x - length / 2 and x + length / 2 < east


def test_corridors_are_wide_enough_for_the_rover(models):
    robot = ET.fromstring(xacro.process_file(str(UGV_XACRO)).toxml())
    wheel = next(link for link in robot.findall('link')
                 if link.get('name') == 'front_left_wheel_link')
    wheel_width = float(wheel.find('collision/geometry/cylinder').get('length'))
    track = next(float(j.find('origin').get('xyz').split()[1]) for j in robot.findall('joint')
                 if j.get('name') == 'front_left_wheel_joint') * 2
    rover_width = track + wheel_width

    crop_rows = rows(models)
    row_width = size_of(crop_rows[0])[1]
    spacing = pose_of(crop_rows[1])[1] - pose_of(crop_rows[0])[1]
    corridor = spacing - row_width
    assert corridor >= rover_width + 2 * CLEARANCE_MARGIN, \
        f'corridor {corridor:.2f} m too narrow for a {rover_width:.2f} m rover'


def test_headlands_are_long_enough_to_turn_the_rover(models):
    crop_rows = rows(models)
    row_end = pose_of(crop_rows[0])[0] + size_of(crop_rows[0])[0] / 2
    east_inner = pose_of(models['wall_east'])[0] - size_of(models['wall_east'])[0] / 2
    assert east_inner - row_end >= 1.0


def test_spawn_point_is_in_a_free_corridor(models):
    spawn_x, spawn_y = -5.0, 0.0  # default launch arguments
    for model in models.values():
        if model.get('name') == 'ground':
            continue
        x, y, _ = pose_of(model)
        sx, sy, _ = size_of(model) if model.find('link/collision/geometry/box') is not None \
            else (0.5, 0.5, 0)
        assert not (abs(spawn_x - x) < sx / 2 + 0.3 and abs(spawn_y - y) < sy / 2 + 0.3), \
            f"spawn point collides with {model.get('name')}"


def test_obstacle_is_on_a_headland_not_in_a_corridor(models):
    crop_rows = rows(models)
    row_end = pose_of(crop_rows[0])[0] + size_of(crop_rows[0])[0] / 2
    assert abs(pose_of(models['obstacle_rock'])[0]) > row_end


def test_datum_and_bridge_config(world):
    coords = world.find('spherical_coordinates')
    assert coords.find('surface_model').text == 'EARTH_WGS84'
    bridge = yaml.safe_load(BRIDGE_FILE.read_text())
    clock = next(entry for entry in bridge if entry['ros_topic_name'] == '/clock')
    assert clock['ros_type_name'] == 'rosgraph_msgs/msg/Clock'
    assert clock['gz_type_name'] == 'gz.msgs.Clock'
    assert clock['direction'] == 'GZ_TO_ROS'
