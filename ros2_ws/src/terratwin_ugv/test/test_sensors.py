"""The simulated sensors must match the sensor spec and the rover's frames."""
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest
import xacro

PACKAGE = Path(__file__).resolve().parent.parent
XACRO_FILE = PACKAGE / 'urdf' / 'terratwin_ugv.urdf.xacro'

# docs/robotics/SENSOR_INTERFACE_SPEC.md: UGV topics
EXPECTED = {
    'lidar': ('gpu_lidar', 'lidar_link', '/ugv/scan'),
    'imu': ('imu', 'imu_link', '/ugv/imu'),
    'gnss': ('navsat', 'gnss_link', '/ugv/fix'),
}
CAMERA = ('camera', 'camera_link', '/ugv/camera/image_raw')


def load(**mappings):
    return ET.fromstring(xacro.process_file(str(XACRO_FILE), mappings=mappings).toxml())


def sensors_of(robot):
    found = {}
    for gazebo in robot.findall('gazebo'):
        for sensor in gazebo.findall('sensor'):
            found[sensor.get('name')] = (sensor, gazebo.get('reference'))
    return found


@pytest.fixture(scope='module')
def default_robot():
    return load()


@pytest.fixture(scope='module')
def link_names(default_robot):
    return {link.get('name') for link in default_robot.findall('link')}


def test_default_has_lidar_imu_gnss_and_no_camera(default_robot):
    assert set(sensors_of(default_robot)) == set(EXPECTED)


def test_sensors_off_removes_them_but_keeps_ground_truth():
    robot = load(sensors='false')
    assert sensors_of(robot) == {}
    assert any(p.get('name') == 'gz::sim::systems::OdometryPublisher'
               for g in robot.findall('gazebo') for p in g.findall('plugin'))


def test_camera_is_opt_in():
    sensors = sensors_of(load(camera='true'))
    assert set(sensors) == set(EXPECTED) | {'camera'}
    sensor, reference = sensors['camera']
    assert (sensor.get('type'), reference, sensor.find('topic').text) == CAMERA
    assert sensor.find('gz_frame_id').text == 'ugv/camera_optical_frame'
    assert sensor.find('camera/image/format').text == 'R8G8B8'


@pytest.mark.parametrize('name', sorted(EXPECTED))
def test_sensor_type_mount_topic_and_frame(default_robot, link_names, name):
    sensor, reference = sensors_of(default_robot)[name]
    sensor_type, link, topic = EXPECTED[name]
    assert sensor.get('type') == sensor_type
    assert reference == link and link in link_names
    assert sensor.find('topic').text == topic
    assert sensor.find('gz_frame_id').text == f'ugv/{link}'  # matches robot_state_publisher prefix
    assert float(sensor.find('update_rate').text) > 0


def test_lidar_covers_full_circle_and_the_corridor(default_robot):
    lidar = sensors_of(default_robot)['lidar'][0].find('lidar')
    horizontal = lidar.find('scan/horizontal')
    span = float(horizontal.find('max_angle').text) - float(horizontal.find('min_angle').text)
    assert span >= 6.28
    assert int(horizontal.find('samples').text) >= 180
    low, high = float(lidar.find('range/min').text), float(lidar.find('range/max').text)
    assert 0 < low < 0.15 and high >= 5.0, 'range must see crop rows and obstacles'


def test_imu_noise_is_configured_on_all_axes(default_robot):
    imu = sensors_of(default_robot)['imu'][0].find('imu')
    for group in ('angular_velocity', 'linear_acceleration'):
        for axis in 'xyz':
            noise = imu.find(f'{group}/{axis}/noise')
            assert noise.get('type') == 'gaussian'
            assert float(noise.find('stddev').text) > 0


def test_sensor_frames_have_no_collision(default_robot):
    # Sensor mounts must not be hit by the LiDAR or add contacts.
    for link in default_robot.findall('link'):
        if link.get('name') in {'lidar_link', 'imu_link', 'gnss_link', 'camera_link'}:
            assert link.find('collision') is None


def test_ground_truth_odometry_topic_and_frames(default_robot):
    plugins = [p for g in default_robot.findall('gazebo') for p in g.findall('plugin')
               if p.get('name') == 'gz::sim::systems::OdometryPublisher']
    assert len(plugins) == 1
    plugin = plugins[0]
    assert plugin.get('filename') == 'gz-sim-odometry-publisher-system'
    assert plugin.find('odom_topic').text == '/ugv/ground_truth/odom'
    assert plugin.find('robot_base_frame').text == 'ugv/base_footprint'
    assert plugin.find('odom_topic').text != '/ugv/odom', 'ground truth must not shadow odometry'
