"""Find reddish crop patches in the down camera and place them on the ground.

A colour threshold stands in for a trained crop-health model: it only works on
the flat red markers in the simulated field.
"""
import math

import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PointStamped
from px4_msgs.msg import VehicleAttitude, VehicleLocalPosition
from sensor_msgs.msg import Image

from . import core


def red_blobs(rgb, min_pixels=30):
    """Return (u, v, pixel_count, touches_edge) for each connected red region."""
    r, g, b = (rgb[..., i].astype(int) for i in range(3))
    todo = set(zip(*np.nonzero((r > 90) & (r > 1.8 * g) & (r > 1.8 * b))))
    h, w = r.shape
    blobs = []
    while todo:
        stack, px = [todo.pop()], []
        while stack:
            y, x = stack.pop()
            px.append((y, x))
            for n in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if n in todo:
                    todo.remove(n)
                    stack.append(n)
        if len(px) >= min_pixels:
            ys, xs = zip(*px)
            edge = min(ys) == 0 or min(xs) == 0 or max(ys) == h - 1 or max(xs) == w - 1
            blobs.append((float(np.mean(xs)), float(np.mean(ys)), len(px), edge))
    return blobs


class Detector(Node):
    def __init__(self):
        super().__init__('uav_patch_detector')
        self.hfov = self.declare_parameter('camera_hfov', 1.4).value
        # camera height above ground when PX4 local z is zero (parked on dock)
        self.offset = self.declare_parameter('camera_height_offset', 0.69).value
        self.pos = self.q = None
        q = qos_profile_sensor_data   # PX4 writers are best-effort, volatile
        self.create_subscription(VehicleLocalPosition, '/fmu/out/vehicle_local_position_v1',
                                 lambda m: setattr(self, 'pos', m), q)
        self.create_subscription(VehicleAttitude, '/fmu/out/vehicle_attitude',
                                 lambda m: setattr(self, 'q', m.q), q)
        self.create_subscription(Image, '/kultiva/camera', self._image, qos_profile_sensor_data)
        self.pub = self.create_publisher(PointStamped, '/uav/patch_detections',
                                         qos_profile_sensor_data)

    def _image(self, msg):
        if self.pos is None or self.q is None or -self.pos.z < 4.0:
            return
        img = np.frombuffer(msg.data, np.uint8).reshape(msg.height, msg.width, 3)
        height = -self.pos.z + self.offset
        f = (msg.width / 2) / math.tan(self.hfov / 2)
        for u, v, count, edge in red_blobs(img):
            if edge:
                continue  # a clipped patch would give a wrong centre
            hit = core.pixel_to_ground(u, v, msg.width, msg.height, self.hfov,
                                       [float(a) for a in self.q], height)
            if hit is None:
                continue
            out = PointStamped()
            out.header.stamp, out.header.frame_id = msg.header.stamp, 'uav/map'
            out.point.x = float(self.pos.y + hit[1])
            out.point.y = float(self.pos.x + hit[0])
            out.point.z = float(count * (height / f) ** 2)  # carries area in m2
            self.pub.publish(out)


def main():
    rclpy.init()
    try:
        rclpy.spin(Detector())
    except KeyboardInterrupt:
        pass
