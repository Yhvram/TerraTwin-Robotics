"""The simulation launch description must build and wire up the expected pieces."""
import importlib.util
from pathlib import Path

from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, RegisterEventHandler
from launch_ros.actions import Node

LAUNCH_FILE = Path(__file__).resolve().parent.parent / 'launch' / 'sim.launch.py'


def load():
    spec = importlib.util.spec_from_file_location('sim_launch', LAUNCH_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.generate_launch_description()


def test_launch_description_builds():
    description = load()
    entities = description.entities
    arguments = {e.name for e in entities if isinstance(e, DeclareLaunchArgument)}
    assert arguments >= {'world', 'gz_extra_args', 'sensors', 'camera', 'x', 'y', 'z', 'yaw'}
    assert sum(isinstance(e, IncludeLaunchDescription) for e in entities) == 1
    assert sum(isinstance(e, Node) for e in entities) == 4  # state publisher, spawn, bridge, camera bridge
    assert sum(isinstance(e, RegisterEventHandler) for e in entities) == 2  # controllers in order
