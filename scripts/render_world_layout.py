#!/usr/bin/env python3
"""Render a top-down layout diagram of a TerraTwin SDF world.

This is a diagram generated from the world file, NOT a Gazebo screenshot. It keeps the
documentation in sync with worlds/terratwin_field.sdf.

Usage:
    python3 scripts/render_world_layout.py \
        ros2_ws/src/terratwin_simulation/worlds/terratwin_field.sdf \
        docs/images/terratwin_field_layout.png
"""
import argparse
import xml.etree.ElementTree as ET

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrow, Rectangle  # noqa: E402

COLORS = {'row': '#3f9a3f', 'wall': '#8a8a8a', 'rock': '#59595f', 'rover': '#1f5fbf'}


def floats(text):
    return [float(v) for v in text.split()]


def load(path):
    world = ET.parse(path).getroot().find('world')
    items = []
    for model in world.findall('model'):
        name = model.get('name')
        if name == 'ground':
            continue
        x, y = floats(model.find('pose').text)[:2]
        box = model.find('link/collision/geometry/box/size')
        cyl = model.find('link/collision/geometry/cylinder/radius')
        if box is not None:
            sx, sy, _ = floats(box.text)
            items.append((name, 'box', x, y, sx, sy))
        elif cyl is not None:
            items.append((name, 'cylinder', x, y, float(cyl.text), 0.0))
    return items


def render(items, out, rover_length, rover_width, spawn_x, spawn_y):
    fig, ax = plt.subplots(figsize=(10, 6.4))
    rows = sorted([i for i in items if i[0].startswith('crop_row_')], key=lambda i: i[3])

    for name, kind, x, y, a, b in items:
        if kind == 'box':
            colour = COLORS['row'] if name.startswith('crop_row_') else COLORS['wall']
            ax.add_patch(Rectangle((x - a / 2, y - b / 2), a, b, color=colour, zorder=2))
        else:
            ax.add_patch(Circle((x, y), a, color=COLORS['rock'], zorder=2))
            ax.annotate('obstacle', (x, y + a + 0.12), ha='center', fontsize=9)

    ax.add_patch(Rectangle((spawn_x - rover_length / 2, spawn_y - rover_width / 2),
                           rover_length, rover_width, color=COLORS['rover'], zorder=3))
    ax.add_patch(FancyArrow(spawn_x + 0.2, spawn_y, 0.6, 0, width=0.04, head_width=0.18,
                            color=COLORS['rover'], zorder=3))
    ax.annotate('rover spawn\n(%.0f, %.0f), faces +x' % (spawn_x, spawn_y),
                (spawn_x, spawn_y - 0.55), ha='center', va='top', fontsize=9)

    if len(rows) >= 2:
        spacing = rows[1][3] - rows[0][3]
        corridor = spacing - rows[0][5]
        mid = (rows[2][3] + rows[3][3]) / 2 if len(rows) >= 4 else rows[0][3] + spacing / 2
        ax.annotate('', (-3.2, mid - corridor / 2 - 0.0), (-3.2, mid + corridor / 2),
                    arrowprops=dict(arrowstyle='<->', color='black'))
        ax.annotate('%.2f m clear\ncorridor' % corridor, (-3.1, mid), va='center', fontsize=9)
        row_end = rows[0][2] + rows[0][4] / 2
        east = max(i[2] - i[4] / 2 for i in items if i[0] == 'wall_east')
        ax.annotate('', (row_end, -2.95), (east, -2.95),
                    arrowprops=dict(arrowstyle='<->', color='black'))
        ax.annotate('%.0f m headland' % (east - row_end), ((row_end + east) / 2, -2.8),
                    ha='center', fontsize=9)

    ax.set_xlim(-6.5, 6.5)
    ax.set_ylim(-4.0, 4.0)
    ax.set_aspect('equal')
    ax.set_xlabel('x (m), along the crop rows')
    ax.set_ylabel('y (m)')
    ax.grid(True, linewidth=0.3, alpha=0.5)
    ax.set_title('TerraTwin field world, top view\n'
                 'Generated from terratwin_field.sdf (layout diagram, not a Gazebo screenshot)',
                 fontsize=11)
    fig.tight_layout()
    fig.savefig(out, dpi=160)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sdf')
    parser.add_argument('output')
    parser.add_argument('--rover-length', type=float, default=0.30)
    parser.add_argument('--rover-width', type=float, default=0.31)
    parser.add_argument('--spawn-x', type=float, default=-5.0)
    parser.add_argument('--spawn-y', type=float, default=0.0)
    args = parser.parse_args()
    render(load(args.sdf), args.output, args.rover_length, args.rover_width,
           args.spawn_x, args.spawn_y)


if __name__ == '__main__':
    main()
