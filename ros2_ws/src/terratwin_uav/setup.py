from glob import glob
from setuptools import setup

setup(
    name='terratwin_uav', version='0.1.0', packages=['terratwin_uav'],
    data_files=[('share/ament_index/resource_index/packages', ['resource/terratwin_uav']),
                ('share/terratwin_uav', ['package.xml']),
                ('share/terratwin_uav/launch', glob('launch/*.py')),
                ('share/terratwin_uav/config', glob('config/*.yaml'))],
    install_requires=['setuptools'], zip_safe=True, license='Apache-2.0',
    entry_points={'console_scripts': [
        f'{n} = terratwin_uav.{n}:main'
        for n in ('mission_node', 'dock_sim', 'detector', 'demo_client')]},
)
