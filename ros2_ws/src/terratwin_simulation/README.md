# terratwin_simulation

Gazebo (Jetty) field world and the launch file that spawns the UGV and brings up its controllers.

## Run

```bash
cd ros2_ws && colcon build --symlink-install && source install/setup.bash
ros2 launch terratwin_simulation sim.launch.py
```

In a VirtualBox VM, run the server without the GUI and use RViz for viewing:

```bash
ros2 launch terratwin_simulation sim.launch.py gz_extra_args:='-s'
```

Launch arguments: `world`, `gz_extra_args`, spawn pose `x y z yaw` (default `-5 0 0.1 0`).

## Drive it

The controller listens on `/ugv/cmd_vel` and publishes odometry on `/ugv/odom`. In Lyrical `diff_drive_controller` takes a stamped twist:

```bash
ros2 topic pub -r 10 /ugv/cmd_vel geometry_msgs/msg/TwistStamped \
  "{header: {frame_id: ugv/base_footprint}, twist: {linear: {x: 0.2}}}"
ros2 topic echo /ugv/odom --once
ros2 control list_controllers -c /ugv/controller_manager
```

Expect `joint_state_broadcaster` and `diff_drive_controller` both `active`, and the rover to move forward along the corridor.

## The world

![Top-down layout of the field world](../../../docs/images/terratwin_field_layout.png)

*Layout diagram generated from the SDF, not a Gazebo screenshot. Regenerate it after editing the world:*
`python3 scripts/render_world_layout.py ros2_ws/src/terratwin_simulation/worlds/terratwin_field.sdf docs/images/terratwin_field_layout.png`

`worlds/terratwin_field.sdf`, metres, x along the rows:

- Six crop rows, 8 m long, 0.9 m apart (0.70 m clear corridors for a 0.31 m rover)
- 2 m headlands at both ends for turning, boundary walls, one rock on the +x headland
- Spawn at (-5, 0) in the middle corridor, facing +x
- The GNSS datum is a placeholder (0, 0); set it to the real field before using GPS geofencing

## Gazebo screenshots

Screenshots of the running simulation are added from a machine that can run Gazebo (save them as `docs/images/gazebo_<what>.png`, for example `gazebo_world.png` and `gazebo_rover_in_row.png`). In the Gazebo window, the camera icon in the toolbar saves a screenshot, or use the OS screenshot tool. Start without `gz_extra_args:='-s'` so the GUI opens.

## Tests

```bash
colcon test --packages-select terratwin_simulation terratwin_ugv && colcon test-result --verbose
```

These check structure and consistency (corridor width vs rover width, controller geometry vs model, physics step vs controller rate, launch description builds). They do not start Gazebo.

## Not done yet

Sensors (LiDAR, IMU, GNSS, camera) and their bridge entries, odometry accuracy against ground truth, wheel-slip calibration (`wheel_separation_multiplier`), and the safety `cmd_vel` gate.
