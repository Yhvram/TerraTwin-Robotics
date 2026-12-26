"""UAV adapter: ExecuteMission Action server flying PX4 in offboard mode.

SIMULATION ONLY. The spray output is a Bool on /uav/spray_pump_sim; nothing
drives a real pump, and it stays off unless allow_virtual_spray is true.

Frames: this node works in ENU ("uav/map", origin at the dock). PX4 is NED, so
north = y, east = x, down = -z. The conversion happens only in _ned()/_pos_cb().
"""
import json
import math
import time

import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data

from geometry_msgs.msg import PointStamped, PoseStamped
from px4_msgs.msg import (OffboardControlMode, TrajectorySetpoint, VehicleCommand,
                          VehicleLocalPosition, VehicleStatus)
from sensor_msgs.msg import BatteryState
from std_msgs.msg import Bool, Float32, String
from terratwin_interfaces.action import ExecuteMission
from terratwin_interfaces.msg import MissionResult, MissionWaypoint, RobotStatus, UavTelemetry

from . import core

OPERATIONS = ('SURVEY', 'SURVEY_AND_SPOT_SPRAY')


class UavMission(Node):
    def __init__(self):
        super().__init__('uav_mission')
        d = self.declare_parameter
        self.p = {n: d(n, v).value for n, v in {
            'allow_virtual_spray': False, 'platform_id': 'kultiva_uav_1',
            'survey_alt_m': 8.0, 'spray_alt_m': 2.5, 'transit_alt_m': 6.0,
            'lane_spacing_m': 6.0, 'speed_mps': 4.0, 'geofence_radius_m': 100.0,
            'capacity_wh': 355.0, 'reserve_soc': 0.25, 'critical_soc': 0.15,
            'spray_flow_l_min': 0.9, 'spray_rate_l_per_ha': 25.0,
            'service_timeout_s': 180.0,
        }.items()}
        self.power = core.PowerModel()

        px4_out = qos_profile_sensor_data   # PX4 writers are best-effort, volatile
        cb = ReentrantCallbackGroup()
        sub = lambda t, m, f, q=10: self.create_subscription(m, t, f, q, callback_group=cb)
        sub('/fmu/out/vehicle_local_position_v1', VehicleLocalPosition, self._pos_cb, px4_out)
        sub('/fmu/out/vehicle_status_v1', VehicleStatus, self._status_cb, px4_out)
        sub('/uav/battery', BatteryState, self._battery_cb)
        sub('/uav/tank_litres', Float32, lambda m: setattr(self, 'tank', m.data))
        sub('/uav/dock/ready', Bool, lambda m: setattr(self, 'dock_ready', m.data))
        sub('/uav/patch_detections', PointStamped, self._detection_cb, qos_profile_sensor_data)

        pub = self.create_publisher
        self.mode_pub = pub(OffboardControlMode, '/fmu/in/offboard_control_mode', 10)
        self.sp_pub = pub(TrajectorySetpoint, '/fmu/in/trajectory_setpoint', 10)
        self.cmd_pub = pub(VehicleCommand, '/fmu/in/vehicle_command', 10)
        self.pump_pub = pub(Bool, '/uav/spray_pump_sim', 10)
        self.state_pub = pub(String, '/uav/mission_state', 10)
        self.tel_pub = pub(UavTelemetry, '/uav/telemetry', 10)
        self.status_pub = pub(RobotStatus, '/terratwin/robot_status', 10)

        self.pos = self.vel = None          # ENU
        self.pos_time = self.bat_time = 0.0
        self.armed = False
        self.failsafe = False
        self.soc, self.voltage, self.tank = None, 0.0, 0.0
        self.dock_ready = False
        self.busy = False
        self.detections = []
        self._reset()
        self.create_timer(0.1, self._tick, callback_group=cb)
        ActionServer(self, ExecuteMission, '/terratwin/execute_mission',
                     execute_callback=self._execute, goal_callback=self._accept,
                     cancel_callback=lambda _: CancelResponse.ACCEPT, callback_group=cb)

    # ---------- inputs ----------
    def _pos_cb(self, m):
        if not (m.xy_valid and m.z_valid):
            return
        self.pos = (m.y, m.x, -m.z)         # NED -> ENU
        self.vel = (m.vy, m.vx, -m.vz)
        self.pos_time = time.monotonic()
        self.sim_us = m.timestamp

    def _status_cb(self, m):
        self.armed = m.arming_state == VehicleStatus.ARMING_STATE_ARMED
        self.offboard = m.nav_state == VehicleStatus.NAVIGATION_STATE_OFFBOARD
        self.failsafe = m.failsafe

    def _battery_cb(self, m):
        self.soc, self.voltage = m.percentage, m.voltage
        self.bat_time = time.monotonic()

    def _detection_cb(self, m):
        if self.state == 'SURVEY':
            self.detections.append((m.point.x, m.point.y, m.point.z))  # z = area m2

    # ---------- action ----------
    def _fresh(self):
        now = time.monotonic()
        return self.pos is not None and now - self.pos_time < 2.0 and now - self.bat_time < 2.0

    def _reject(self, why):
        self.get_logger().warning(f'Rejecting mission: {why}')
        return GoalResponse.REJECT

    def _accept(self, goal):
        r = goal.request
        now = self.get_clock().now().nanoseconds
        if self.busy:
            return self._reject('already flying')
        if r.platform != r.UAV or r.platform_id != self.p['platform_id']:
            return self._reject('not addressed to this UAV')
        if not r.request_id or not r.mission_id or r.operation not in OPERATIONS:
            return self._reject('missing ID or unknown operation')
        if r.expires_at.sec * 10**9 + r.expires_at.nanosec <= now:
            return self._reject('expired')
        if len(r.waypoints) < 3:
            return self._reject('field boundary needs at least 3 corners')
        for w in r.waypoints:
            if w.coordinate_type != MissionWaypoint.CARTESIAN or w.frame_id != 'uav/map':
                return self._reject('corners must be Cartesian in uav/map')
            if not math.hypot(w.x_m, w.y_m) <= self.p['geofence_radius_m']:
                return self._reject('corner outside geofence')
        if not self._fresh():
            return self._reject('position or battery data missing or stale')
        if self.soc <= self.p['critical_soc']:
            return self._reject('battery too low')
        self.busy = True
        return GoalResponse.ACCEPT

    def _execute(self, handle):
        r = handle.request.request
        self._reset()
        self.operation = r.operation
        self.speed = min(r.max_speed_mps or self.p['speed_mps'], self.p['speed_mps'])
        self.path = core.coverage_path([(w.x_m, w.y_m) for w in r.waypoints],
                                       self.p['lane_spacing_m'])
        self.state = 'TAKEOFF'
        while rclpy.ok() and self.state not in ('DONE', 'ABORTED'):
            if handle.is_cancel_requested and not self.cancelled:
                self.cancelled = True
                if self.state not in ('RETURN', 'LAND', 'SERVICE'):
                    self._go_home('cancelled')
            fb = ExecuteMission.Feedback()
            f = fb.feedback
            f.state, f.detail = self.state, self.detail
            f.current_waypoint_index = self.index
            f.progress = float(self._progress())
            if self.pos:
                f.current_pose, f.current_pose_valid = self._pose(), True
            handle.publish_feedback(fb)
            time.sleep(0.5)

        res = MissionResult(request_id=r.request_id, mission_id=r.mission_id)
        if self.state == 'ABORTED':
            res.status, res.reason = MissionResult.FAILED, self.detail
            handle.abort()
        elif self.cancelled:
            res.status, res.reason = MissionResult.CANCELED, 'canceled, returned to dock'
            handle.canceled()
        else:
            res.status = MissionResult.SUCCEEDED
            res.reason = json.dumps({'patches': [[round(v, 2) for v in p[:3]] for p in self.patches],
                                     'sprayed': self.sprayed, 'service_stops': self.stops})
            handle.succeed()
        res.completed_at = self.get_clock().now().to_msg()
        self.state, self.busy = 'IDLE', False
        return ExecuteMission.Result(result=res)

    def _reset(self):
        self.state, self.detail, self.operation = 'IDLE', '', ''
        self.path, self.patches, self.detections, self.stops = [], [], [], []
        self.index = self.sprayed = 0
        self.speed = 4.0
        self.cancelled = False
        self.resume = None                  # (state, point) after a service stop
        self.target = self.cmd = None
        self.spray_left = self.sim_us = self.last_us = self.counter = 0
        self.dosed = 0.0
        self.offboard = False

    def _progress(self):
        survey = self.index / max(1, len(self.path))
        if self.operation == 'SURVEY':
            return 1.0 if self.state == 'DONE' else survey
        if not self.patches:
            return 0.5 * survey
        return 0.5 + 0.5 * self.sprayed / len(self.patches)

    # ---------- flight ----------
    def _command(self, command, p1=0.0, p2=0.0):
        m = VehicleCommand(command=command, param1=float(p1), param2=float(p2),
                           target_system=1, target_component=1, source_system=1,
                           source_component=1, from_external=True)
        m.timestamp = self.get_clock().now().nanoseconds // 1000
        self.cmd_pub.publish(m)

    def _dist(self, pt, vertical=True):
        dz = pt[2] - self.pos[2] if vertical and len(pt) > 2 else 0.0
        return math.sqrt((pt[0] - self.pos[0]) ** 2 + (pt[1] - self.pos[1]) ** 2 + dz ** 2)

    def _setpoint(self, goal, dt):
        """Move a carrot towards goal at the mission speed and send it to PX4."""
        if self.cmd is None:
            self.cmd = list(self.pos)
        delta = [g - c for g, c in zip(goal, self.cmd)]
        dist = math.sqrt(sum(v * v for v in delta))
        step = self.speed * dt
        ff = [0.0, 0.0, 0.0]
        if dist > step > 0:
            self.cmd = [c + v / dist * step for c, v in zip(self.cmd, delta)]
            ff = [v / dist * self.speed for v in delta]
        else:
            self.cmd = list(goal)
        stamp = self.get_clock().now().nanoseconds // 1000
        self.mode_pub.publish(OffboardControlMode(timestamp=stamp, position=True))
        nan = float('nan')
        self.sp_pub.publish(TrajectorySetpoint(
            timestamp=stamp, position=self._ned(self.cmd), velocity=self._ned(ff),
            acceleration=[nan] * 3, jerk=[nan] * 3, yaw=0.0, yawspeed=nan))

    @staticmethod
    def _ned(enu):
        return [float(enu[1]), float(enu[0]), float(-enu[2])]

    def _go_home(self, why):
        self.detail = why
        self.pump_pub.publish(Bool(data=False))
        self.spray_left = 0
        if not self.armed:
            self.state = 'SERVICE' if not self.cancelled else 'DONE'
            return
        self.state = 'RETURN'
        self.cmd = None

    def _service_stop(self, why):
        self.resume = (self.state, self.pos)
        self.stops.append(why)
        self.get_logger().info(f'Returning to dock: {why}')
        self.dock_ready = False
        self._go_home(why)

    def _check_supplies(self):
        if core.must_return_for_battery(
                self.soc, self.p['capacity_wh'], math.hypot(*self.pos[:2]), self.speed,
                self.power.power_w(self.tank), self.p['reserve_soc']):
            self._service_stop('battery')
            return True
        return False

    # ---------- state machine, 10 Hz ----------
    def _tick(self):
        self._publish_status()
        if self.state in ('IDLE', 'DONE', 'ABORTED'):
            return
        # sim time from PX4, so a slow simulator does not rush the vehicle
        dt = min(max((self.sim_us - self.last_us) * 1e-6, 0.0), 0.3) if self.last_us else 0.0
        self.last_us = self.sim_us

        if not self._fresh():
            # Stop sending offboard setpoints: PX4's offboard-loss failsafe takes over.
            self.state, self.detail = 'ABORTED', 'position or battery data stale'
            self.pump_pub.publish(Bool(data=False))
            return
        if self.armed and self.soc <= self.p['critical_soc']:
            self._command(VehicleCommand.VEHICLE_CMD_NAV_LAND)
            self.state, self.detail = 'ABORTED', 'critical battery, landing in place'
            self.pump_pub.publish(Bool(data=False))
            return
        getattr(self, '_s_' + self.state.lower())(dt)

    def _s_takeoff(self, dt):
        alt = self.p['survey_alt_m'] if not self.patches else self.p['transit_alt_m']
        if self.cmd is None:
            self.cmd, self.home_xy = list(self.pos), self.pos[:2]
        goal = (self.home_xy[0], self.home_xy[1], alt)
        if not (self.armed and self.offboard):
            goal = tuple(self.cmd)          # hold the carrot until PX4 is ready
            self.counter += 1
            if self.counter > 15 and self.counter % 10 == 0:
                self._command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1, 6)
                self._command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1)
            if self.counter > 300:
                self.state, self.detail = 'ABORTED', 'PX4 refused to arm'
        self._setpoint(goal, dt)
        if self.armed and self._dist(goal) < 0.5 and self.pos[2] > alt - 0.6:
            self.counter = 0
            if self.resume:
                self.state = 'REJOIN'
            else:
                self.state, self.detail = 'SURVEY', 'mapping the field'

    def _s_rejoin(self, dt):
        state, point = self.resume
        alt = self.p['survey_alt_m'] if state == 'SURVEY' else self.p['transit_alt_m']
        goal = (point[0], point[1], alt)
        self._setpoint(goal, dt)
        if self._dist(goal) < 0.6:
            self.state, self.detail, self.resume = state, 'resumed', None

    def _s_survey(self, dt):
        if self._check_supplies():
            return
        x, y = self.path[self.index]
        goal = (x, y, self.p['survey_alt_m'])
        self._setpoint(goal, dt)
        if self._dist(goal) < 0.6:
            self.index += 1
            if self.index == len(self.path):
                self._survey_done()

    def _survey_done(self):
        # A patch must be seen in several frames to count.
        seen = [c for c in core.merge_detections(self.detections, 3.0) if c[3] >= 3]
        self.patches = core.visit_order(self.pos[:2], seen)
        self.get_logger().info(f'Survey complete: {len(self.patches)} patches')
        if self.operation == 'SURVEY_AND_SPOT_SPRAY' and self.patches \
                and self.p['allow_virtual_spray']:
            self.state, self.detail = 'TRANSIT', 'spot spraying (virtual)'
        else:
            self._go_home('survey complete')

    def _dose(self):
        return core.spray_dose_l(self.patches[self.sprayed][2], self.p['spray_rate_l_per_ha'])

    def _s_transit(self, dt):
        if self._check_supplies():
            return
        if self.tank < self._dose() - self.dosed:
            self._service_stop('tank')
            return
        x, y = self.patches[self.sprayed][:2]
        above = self.pos[:2]
        # cruise high, then descend once over the patch
        over = math.hypot(x - above[0], y - above[1]) < 0.5
        goal = (x, y, self.p['spray_alt_m'] if over else self.p['transit_alt_m'])
        self._setpoint(goal, dt)
        if over and abs(self.pos[2] - self.p['spray_alt_m']) < 0.3:
            self.spray_left = (self._dose() - self.dosed) / self.p['spray_flow_l_min'] * 60.0
            self.state = 'SPRAY'

    def _s_spray(self, dt):
        if self._check_supplies():
            return
        x, y = self.patches[self.sprayed][:2]
        self._setpoint((x, y, self.p['spray_alt_m']), dt)
        self.spray_left -= dt
        self.dosed += dt * self.p['spray_flow_l_min'] / 60.0
        done = self.spray_left <= 0
        self.pump_pub.publish(Bool(data=not done))
        if done:
            self.sprayed += 1
            self.dosed = 0.0
            if self.sprayed == len(self.patches):
                self._go_home('all patches sprayed')
            else:
                self.state = 'TRANSIT'

    def _s_return(self, dt):
        high = max(self.p['transit_alt_m'], self.pos[2] if self.pos[2] > 7 else 0)
        over = math.hypot(*self.pos[:2]) < 0.4
        goal = (0.0, 0.0, 2.0 if over else high)
        self._setpoint(goal, dt)
        if over and self.pos[2] < 2.3 and math.hypot(*self.pos[:2]) < 0.25:
            self.state, self.counter = 'LAND', 0

    def _s_land(self, _dt):
        if self.counter % 20 == 0 and self.armed:
            self._command(VehicleCommand.VEHICLE_CMD_NAV_LAND)
        self.counter += 1
        if not self.armed:
            miss = math.hypot(*self.pos[:2])
            self.get_logger().info(f'Landed {miss:.2f} m from dock centre')
            if miss > 0.6:                  # same radius dock_sim treats as docked
                self.state, self.detail = 'ABORTED', f'landed {miss:.1f} m off the dock'
                return
            finished = self.cancelled or self.resume is None
            self.state, self.counter = ('DONE' if finished else 'SERVICE'), 0
            self.dock_ready, self.service_start = False, time.monotonic()

    def _s_service(self, _dt):
        self.detail = 'charging and refilling at dock'
        if self.cancelled:
            self.state = 'DONE'
        elif self.dock_ready and time.monotonic() - self.service_start > 3.0:
            self.state, self.cmd, self.counter = 'TAKEOFF', None, 0
        elif time.monotonic() - self.service_start > self.p['service_timeout_s']:
            self.state, self.detail = 'ABORTED', 'dock service timed out'

    # ---------- outputs ----------
    def _pose(self):
        p = PoseStamped()
        p.header.stamp = self.get_clock().now().to_msg()
        p.header.frame_id = 'uav/map'
        p.pose.position.x, p.pose.position.y, p.pose.position.z = map(float, self.pos)
        return p

    def _publish_status(self):
        self.state_pub.publish(String(data=self.state))
        s = RobotStatus(platform_id=self.p['platform_id'], platform_type=RobotStatus.UAV)
        s.header.stamp = self.get_clock().now().to_msg()
        fresh = self._fresh()
        s.localization_valid = self.pos is not None and time.monotonic() - self.pos_time < 2.0
        s.battery_percentage = -1.0 if self.soc is None else float(self.soc)
        s.readiness = (RobotStatus.NOT_READY if not fresh else
                       RobotStatus.DEGRADED if self.failsafe else
                       RobotStatus.BUSY if self.busy else RobotStatus.READY)
        self.status_pub.publish(s)
        if self.pos:
            t = UavTelemetry(platform_id=self.p['platform_id'], armed=self.armed,
                             gps_valid=s.localization_valid, flight_mode=self.state)
            t.header = self._pose().header
            t.pose.header = t.header
            t.pose.pose.pose = self._pose().pose
            t.velocity.header = t.header
            v = t.velocity.twist.linear
            v.x, v.y, v.z = map(float, self.vel)
            t.battery.percentage, t.battery.voltage = float(s.battery_percentage), float(self.voltage)
            t.relative_altitude_m, t.relative_altitude_valid = float(self.pos[2]), True
            self.tel_pub.publish(t)


def main():
    rclpy.init()
    node = UavMission()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
