"""SIMULATION ONLY: virtual battery, spray tank and fixed ground station.

Stands in for hardware that does not exist yet. On a real aircraft /uav/battery
comes from PX4 and /uav/tank_litres from a level sensor.
"""
import math

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from px4_msgs.msg import VehicleLocalPosition, VehicleStatus
from sensor_msgs.msg import BatteryState
from std_msgs.msg import Bool, Float32

from . import core


class DockSim(Node):
    def __init__(self):
        super().__init__('uav_dock_sim')
        d = self.declare_parameter
        self.capacity_wh = d('capacity_wh', 355.0).value
        self.soc = d('initial_soc', 1.0).value
        self.tank = d('initial_tank_l', 2.0).value
        self.fill_l = d('dock_fill_l', 2.0).value
        self.charge_w = d('charge_power_w', 355.0).value        # 1C
        self.speedup = d('charge_speedup', 1.0).value
        self.refill_l_s = d('refill_l_per_s', 0.05).value
        self.flow = d('spray_flow_l_min', 0.9).value
        self.power = core.PowerModel()
        self.armed, self.pump, self.dist, self.last_us = False, False, 0.0, None
        q = qos_profile_sensor_data   # PX4 writers are best-effort, volatile
        self.create_subscription(VehicleLocalPosition, '/fmu/out/vehicle_local_position_v1',
                                 self._pos, q)
        self.create_subscription(VehicleStatus, '/fmu/out/vehicle_status_v1', self._status, q)
        self.create_subscription(Bool, '/uav/spray_pump_sim',
                                 lambda m: setattr(self, 'pump', m.data), 10)
        self.bat = self.create_publisher(BatteryState, '/uav/battery', 10)
        self.tank_pub = self.create_publisher(Float32, '/uav/tank_litres', 10)
        self.ready = self.create_publisher(Bool, '/uav/dock/ready', 10)

    def _status(self, m):
        self.armed = m.arming_state == VehicleStatus.ARMING_STATE_ARMED

    def _pos(self, m):
        # Integrate on PX4's clock so energy use matches simulated flight time.
        if self.last_us is None:
            self.last_us = m.timestamp
            return
        dt = (m.timestamp - self.last_us) * 1e-6
        if dt < 0.1:
            return
        self.last_us = m.timestamp
        dt = min(dt, 0.5)
        ready = False
        if self.armed:
            self.soc -= self.power.power_w(self.tank) * dt / 3600.0 / self.capacity_wh
            if self.pump:
                self.tank -= self.flow * dt / 60.0
        elif math.hypot(m.x, m.y) < 0.6:
            self.soc = min(1.0, self.soc + self.charge_w * self.speedup * dt / 3600.0 / self.capacity_wh)
            self.tank = max(self.tank, min(self.fill_l, self.tank + self.refill_l_s * dt))
            ready = self.soc >= 0.999 and self.tank >= self.fill_l - 1e-6
        self.soc, self.tank = max(self.soc, 0.0), max(self.tank, 0.0)
        msg = BatteryState(percentage=float(self.soc), voltage=float(19.8 + 5.4 * self.soc),
                           present=True)
        msg.header.stamp = self.get_clock().now().to_msg()
        self.bat.publish(msg)
        self.tank_pub.publish(Float32(data=float(self.tank)))
        self.ready.publish(Bool(data=ready))


def main():
    rclpy.init()
    try:
        rclpy.spin(DockSim())
    except KeyboardInterrupt:
        pass
