# Kultiva UAV: design and simulation (v0.1)

## What exists
- `ros2_ws/src/terratwin_uav`: mission node (implements the `ExecuteMission` action from `terratwin_interfaces`), patch detector, virtual dock/battery/tank, pure-Python core logic with unit tests.
- `ros2_ws/src/terratwin_simulation`: Gazebo model of the UAV, a 40 x 28 m field with 5 red "stressed crop" patches, a fixed ground station, PX4 settings, `scripts/run_sim.sh`.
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
- **Battery-triggered return** (`PARAMS=battery_test.yaml scripts/run_sim.sh`, 20 Wh test pack): two full missions passed, each with 8 battery stops and 5 of 5 patches; lowest charge 30 % against a 25 % reserve; 18 landings within 0.4 m (Gazebo ground truth).
- **One earlier landing failed:** 1.6 m off the dock by PX4's estimate, with a roll attitude failure logged. It was 1 of 24 landings and the cause is unknown. The mission now aborts with "landed off the dock" (unit-tested, not re-flown). Ground truth was not recorded for that run.
- **Docking design:** the UAV charges and refills at a fixed station near the farm, not on the UGV (the rover chassis, 0.30 x 0.24 m, is too small to carry it). The 1.2 x 1.0 m station size is a placeholder.
- **Battery, tank and dock are virtual** (`dock_sim.py`). The ground station is a static box. There is no real docking, charging or pump interface yet.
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
1. Design the station hardware: charging contacts, refill coupling, power and weather cover.
2. Precision landing on the pad (e.g. AprilTag), and find the cause of the failed landing.
3. Real field boundaries, then a trained crop-health detector.
4. Hardware, cost and regulatory review.
