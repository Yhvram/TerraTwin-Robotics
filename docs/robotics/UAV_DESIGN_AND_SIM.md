# Kultiva UAV: design and simulation (v0.1)

## What exists
- `ros2_ws/src/terratwin_uav`: mission node (implements the `ExecuteMission` action from `terratwin_interfaces`), patch detector, virtual dock/battery/tank, pure-Python core logic with unit tests.
- `ros2_ws/src/terratwin_simulation`: Gazebo model of the UAV, a 40 x 28 m field with 5 red "stressed crop" patches, a rover-shaped dock, PX4 settings, `scripts/run_sim.sh`.
- Mission: take off, lawnmower survey, detect patches from the down camera, spray each one (virtual pump), return to the dock when tank or battery runs low, charge and refill, resume where it left off.

## Design point (a sizing estimate, not a build list)
| Item | Value |
|---|---|
| Layout | quad, 4 x 20-inch props, 0.68 m motor square |
| Mass, full | 8.3 kg (6.3 kg dry + 2 L tank) |
| Battery | 6S 16 Ah = 355 Wh, 25 % reserve |
| Hover power, full / empty | about 960 W / about 640 W (momentum theory, scaled as mass^1.5) |
| Usable flight time, full | about 16 min |
| 2 L tank at 25 L/ha | about 800 m2 of spot spraying |

The 961 W hover figure is an assumed full-mass value from the model, not measured. The Gazebo model uses the same mass and motor constants, but PX4 hovering in simulation has not been compared against it.

## Result of the demo run (PX4 1.17 SITL, Gazebo Harmonic, headless)
Mission completed: 5 of 5 patches found within 0.5 m of their true centres and sprayed, 2 automatic tank-driven dock stops, landings 0.09 to 0.22 m from dock centre, about 271 s of simulated time. Plot and log: `docs/robotics/uav-sim/`.

## Limits, stated plainly
- **Demo values are not the design values.** The demo uses a 0.07 L tank so that refill stops happen in a small field, and charges 90x faster than real time (`config/demo.yaml`).
- **The battery-triggered return did not fire in the run.** It is unit-tested (`test/test_core.py`) but not demonstrated in flight.
- **Battery, tank and dock are virtual** (`dock_sim.py`). The dock is a static box, not the UGV. There is no real docking, charging or pump interface yet.
- **Patch detection is a colour threshold** on flat red discs. It is not a crop-health model.
- **The field must be a rectangle aligned with x/y** (`core.coverage_path` uses the bounding box).
- **Sensor and power numbers, hardware prices and Indian drone-rule compliance (type certification, pesticide spraying rules) have not been checked.** Do that before buying parts or flying outdoors.
- Spraying is off unless `allow_virtual_spray` is true. Nothing here drives a real pump.

## Run it
Needs ROS 2 Jazzy, Gazebo Harmonic, a built PX4 1.17 (`make px4_sitl_default`), px4_msgs 1.17, and Micro XRCE-DDS Agent v2.4.x.
```
export PX4_DIR=/path/to/PX4-Autopilot XRCE_AGENT=/path/to/MicroXRCEAgent
colcon build && source install/setup.bash
ros2_ws/src/terratwin_simulation/scripts/run_sim.sh ./sim_out
```
Regenerate model and world after editing numbers: `python3 ros2_ws/src/terratwin_simulation/scripts/generate.py`.
Unit tests: `cd ros2_ws/src/terratwin_uav && python -m pytest test`.

## Next
1. Replace the virtual dock with the real UGV pad: rover pose topic, precision landing (e.g. AprilTag).
2. Exercise the battery-return path in sim with a lower start charge.
3. Real field boundaries, then a trained crop-health detector.
4. Hardware, cost and regulatory review.
