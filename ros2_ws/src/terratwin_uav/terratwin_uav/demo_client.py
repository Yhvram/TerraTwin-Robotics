"""Send one field mission, print progress and log the flight to CSV."""
import csv
import sys

import rclpy
from rclpy.action import ActionClient
from rclpy.duration import Duration
from rclpy.node import Node
from std_msgs.msg import Bool, Float32
from terratwin_interfaces.action import ExecuteMission
from terratwin_interfaces.msg import MissionRequest, MissionWaypoint, RobotStatus, UavTelemetry

FIELD = [(5.0, -14.0), (45.0, -14.0), (45.0, 14.0), (5.0, 14.0)]


class Client(Node):
    def __init__(self):
        super().__init__('uav_demo_client')
        self.log_path = self.declare_parameter('log_path', 'flight_log.csv').value
        self.client = ActionClient(self, ExecuteMission, '/terratwin/execute_mission')
        self.tank, self.pump, self.rows, self.last, self.ready = 0.0, False, [], None, False
        self.create_subscription(Float32, '/uav/tank_litres',
                                 lambda m: setattr(self, 'tank', m.data), 10)
        self.create_subscription(Bool, '/uav/spray_pump_sim',
                                 lambda m: setattr(self, 'pump', m.data), 10)
        self.create_subscription(RobotStatus, '/terratwin/robot_status', self._status, 10)
        self.create_subscription(UavTelemetry, '/uav/telemetry', self._telemetry, 10)

    def _status(self, m):
        self.ready = m.readiness == RobotStatus.READY

    def _telemetry(self, m):
        p = m.pose.pose.pose.position
        t = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
        self.rows.append((round(t, 2), round(p.x, 2), round(p.y, 2), round(p.z, 2), m.flight_mode,
                          round(m.battery.percentage, 4), round(self.tank, 4), int(self.pump)))

    def run(self):
        while rclpy.ok() and not self.ready:
            rclpy.spin_once(self, timeout_sec=0.5)
        self.client.wait_for_server()
        now = self.get_clock().now()
        r = MissionRequest(request_id=f'req-{now.nanoseconds}', mission_id='field-a-scout-spray',
                           platform=MissionRequest.UAV, platform_id='kultiva_uav_1',
                           field_id='field-a', operation='SURVEY_AND_SPOT_SPRAY',
                           max_speed_mps=4.0)
        r.header.stamp = now.to_msg()
        r.expires_at = (now + Duration(seconds=60)).to_msg()
        r.waypoints = [MissionWaypoint(frame_id='uav/map', x_m=x, y_m=y) for x, y in FIELD]
        send = self.client.send_goal_async(ExecuteMission.Goal(request=r), feedback_callback=self._fb)
        rclpy.spin_until_future_complete(self, send)
        handle = send.result()
        if not handle.accepted:
            print('REJECTED', flush=True)
            return 1
        done = handle.get_result_async()
        rclpy.spin_until_future_complete(self, done)
        res = done.result().result.result
        print(f'RESULT status={res.status} {res.reason}', flush=True)
        with open(self.log_path, 'w', newline='') as fh:
            w = csv.writer(fh)
            w.writerow(['t', 'x', 'y', 'z', 'state', 'soc', 'tank_l', 'pump'])
            w.writerows(self.rows)
        return 0 if res.status == res.SUCCEEDED else 1

    def _fb(self, m):
        f = m.feedback.feedback
        if f.state != self.last:
            self.last = f.state
            print(f'STATE {f.state} ({f.detail}) progress={f.progress:.0%} tank={self.tank:.2f}L',
                  flush=True)


def main():
    rclpy.init()
    sys.exit(Client().run())
