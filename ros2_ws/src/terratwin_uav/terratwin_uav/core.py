"""Pure mission logic (no ROS): coverage, energy, tank, patches, projection.

Local frame is ENU metres, origin at the dock: x east, y north.
"""
import math
from dataclasses import dataclass


def coverage_path(corners, spacing, margin=0.0):
    """Boustrophedon lanes over the bounding box of the field polygon.

    ponytail: bounding box only, so fields must be rectangles aligned with x/y.
    Clip lanes to the polygon when a real field boundary is irregular.
    """
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    x0, x1 = min(xs) + margin, max(xs) - margin
    y0, y1 = min(ys) + margin, max(ys) - margin
    lanes = max(1, math.ceil((y1 - y0) / spacing)) + 1
    step = (y1 - y0) / (lanes - 1)
    path = []
    for i in range(lanes):
        y = y0 + i * step
        ends = (x0, x1) if i % 2 == 0 else (x1, x0)
        path += [(ends[0], y), (ends[1], y)]
    return path


@dataclass
class PowerModel:
    """Momentum-theory scaling from one hover figure: P is proportional to m^1.5."""
    hover_w_full: float = 961.0
    mass_full_kg: float = 8.3
    dry_mass_kg: float = 6.3

    def power_w(self, tank_l):
        return self.hover_w_full * ((self.dry_mass_kg + tank_l) / self.mass_full_kg) ** 1.5


def must_return_for_battery(soc, capacity_wh, distance_home_m, speed_mps,
                            power_w, reserve_soc, descent_s=20.0):
    """True when flying home now would leave only the reserve."""
    home_wh = power_w * (distance_home_m / speed_mps + descent_s) / 3600.0
    return soc - home_wh / capacity_wh <= reserve_soc


def spray_dose_l(area_m2, rate_l_per_ha):
    return area_m2 * rate_l_per_ha / 10000.0


def merge_detections(points, radius):
    """Cluster (x, y, area) detections of the same patch from different frames."""
    clusters = []
    for x, y, area in points:
        for c in clusters:
            if math.hypot(x - c[0], y - c[1]) <= radius:
                n = c[3] + 1
                c[0] += (x - c[0]) / n
                c[1] += (y - c[1]) / n
                c[2] = max(c[2], area)  # a clipped view under-reports area
                c[3] = n
                break
        else:
            clusters.append([x, y, area, 1])
    return clusters


def visit_order(start, patches):
    """Greedy nearest-neighbour order; good enough for tens of patches."""
    left, here, order = list(patches), start, []
    while left:
        nxt = min(left, key=lambda p: math.hypot(p[0] - here[0], p[1] - here[1]))
        left.remove(nxt)
        order.append(nxt)
        here = nxt
    return order


def rotate(q, v):
    """Rotate vector v by quaternion q = (w, x, y, z)."""
    w, x, y, z = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + y * tz - z * ty,
            vy + w * ty + z * tx - x * tz,
            vz + w * tz + x * ty - y * tx)


def pixel_to_ground(u, v, width, height, hfov, q_frd_to_ned, height_m):
    """Ground offset (north, east) of a pixel seen by the down-facing camera.

    Returns None if the ray does not hit the ground.
    """
    f = (width / 2) / math.tan(hfov / 2)
    ray_body = (-(v - height / 2) / f, (u - width / 2) / f, 1.0)  # FRD
    n, e, d = rotate(q_frd_to_ned, ray_body)
    if d <= 0.2:
        return None
    return n * height_m / d, e * height_m / d
