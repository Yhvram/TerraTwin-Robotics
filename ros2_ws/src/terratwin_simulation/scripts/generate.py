#!/usr/bin/env python3
"""Generate the Kultiva UAV model and field world. Edit the numbers here, rerun."""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent.parent
MASS, ROTOR_MASS, ARM = 8.3, 0.06, 0.34           # kg, kg, m (x and y offset of each motor)
MOTOR_K, MAX_W = 1.63e-4, 520                     # ~44 N per motor at MAX_W
LEG_Z = -0.44                                     # underside of landing skids
PATCHES = [(12, -8), (20, 5), (29, -3), (36, 9), (39, -10)]
PATCH_R, PAD_TOP = 2.0, 0.35


def mat(c):
    return f'<material><ambient>{c} 1</ambient><diffuse>{c} 1</diffuse></material>'


def visual(name, pose, geom, colour):
    return f'<visual name="{name}"><pose>{pose}</pose><geometry>{geom}</geometry>{mat(colour)}</visual>'


def box(x, y, z):
    return f'<box><size>{x} {y} {z}</size></box>'


def cyl(r, length):
    return f'<cylinder><radius>{r}</radius><length>{length}</length></cylinder>'


def model():
    body = [visual('hub', '0 0 0 0 0 0', box(.26, .2, .1), '0.1 0.1 0.1'),
            visual('tank', '0 0 -0.1 0 0 0', box(.14, .14, .08), '0.85 0.85 0.85'),
            visual('arm_a', '0 0 0.02 0 0 0.7854', box(.96, .03, .03), '0.1 0.1 0.1'),
            visual('arm_b', '0 0 0.02 0 0 -0.7854', box(.96, .03, .03), '0.1 0.1 0.1')]
    for i, y in enumerate((-.32, .32)):
        body.append(visual(f'skid{i}', f'0 {y} {LEG_Z + .01} 0 0 0', box(.45, .02, .02), '0.2 0.2 0.2'))
        body.append(visual(f'strut{i}', f'0 {y} {LEG_Z / 2} 0 0 0', box(.02, .02, -LEG_Z), '0.2 0.2 0.2'))
    collisions = ''.join(
        f'<collision name="skid{i}"><pose>0 {y} {LEG_Z + .01} 0 0 0</pose>'
        f'<geometry>{box(.45, .02, .02)}</geometry></collision>' for i, y in enumerate((-.32, .32)))
    sensors = ''.join(
        f'<sensor name="{n}" type="{t}"><gz_frame_id>base_link</gz_frame_id><always_on>1</always_on>'
        f'<update_rate>{r}</update_rate>{extra}</sensor>' for n, t, r, extra in [
            ('air_pressure_sensor', 'air_pressure', 50,
             '<air_pressure><pressure><noise type="gaussian"><mean>0</mean><stddev>3</stddev></noise></pressure></air_pressure>'),
            ('magnetometer_sensor', 'magnetometer', 100, '<magnetometer><!-- TODO: update to fix units and coordinate system when we move past Harmonic --><!-- See https://github.com/gazebosim/gz-sim/pull/2460 --><!-- 3mgauss RMS: NOTE: noise is in tesla but sensor reports data in gauss --><!-- Noise modeled after IIS2MDC --><x><noise type="gaussian"><stddev>0.0001</stddev></noise></x><y><noise type="gaussian"><stddev>0.0001</stddev></noise></y><z><noise type="gaussian"><stddev>0.0001</stddev></noise></z></magnetometer>'),
            ('imu_sensor', 'imu', 250, '<imu><angular_velocity><!-- Noise modeled after IIM42653 --><!-- 0.05 deg/s converted to rad/s --><x><noise type="gaussian"><mean>0.0</mean><stddev>0.0008726646</stddev></noise></x><y><noise type="gaussian"><mean>0.0</mean><stddev>0.0008726646</stddev></noise></y><z><noise type="gaussian"><mean>0.0</mean><stddev>0.0008726646</stddev></noise></z></angular_velocity><linear_acceleration><!-- Noise modeled after IIM42653 --><!-- X & Y axis: 0.65 mg-rms converted to m/ss --><x><noise type="gaussian"><mean>0.0</mean><stddev>0.00637</stddev></noise></x><y><noise type="gaussian"><mean>0.0</mean><stddev>0.00637</stddev></noise></y><!-- Z axis: 0.70 mg-rms converted to m/ss--><z><noise type="gaussian"><mean>0.0</mean><stddev>0.00686</stddev></noise></z></linear_acceleration></imu>'),
            ('navsat_sensor', 'navsat', 30, '')])
    camera = ('<sensor name="down_camera" type="camera"><pose>0 0 -0.1 0 1.5707963 0</pose>'
              '<always_on>1</always_on><update_rate>4</update_rate><topic>/kultiva/camera</topic>'
              '<camera><horizontal_fov>1.4</horizontal_fov><image><width>320</width><height>240</height>'
              '<format>R8G8B8</format></image></camera></sensor>')
    links, joints, plugins = [], [], []
    for n, (x, y, turn) in enumerate([(ARM, -ARM, 'ccw'), (-ARM, ARM, 'ccw'),
                                      (ARM, ARM, 'cw'), (-ARM, -ARM, 'cw')]):
        colour = '0.1 0.3 0.9' if x > 0 else '0.3 0.3 0.3'
        links.append(
            f'<link name="rotor_{n}"><pose>{x} {y} 0.07 0 0 0</pose><inertial><mass>{ROTOR_MASS}</mass>'
            '<inertia><ixx>2e-05</ixx><iyy>1.3e-03</iyy><izz>1.3e-03</izz></inertia></inertial>'
            f'{visual("prop", "0 0 0 0 0 0", box(.5, .035, .006), colour)}</link>')
        joints.append(f'<joint name="rotor_{n}_joint" type="revolute"><parent>base_link</parent>'
                      f'<child>rotor_{n}</child><axis><xyz>0 0 1</xyz><limit><lower>-1e16</lower>'
                      '<upper>1e16</upper></limit></axis></joint>')
        plugins.append(
            '<plugin filename="gz-sim-multicopter-motor-model-system" '
            'name="gz::sim::systems::MulticopterMotorModel">'
            f'<jointName>rotor_{n}_joint</jointName><linkName>rotor_{n}</linkName>'
            f'<turningDirection>{turn}</turningDirection><timeConstantUp>0.03</timeConstantUp>'
            f'<timeConstantDown>0.05</timeConstantDown><maxRotVelocity>{MAX_W}</maxRotVelocity>'
            f'<motorConstant>{MOTOR_K}</motorConstant><momentConstant>0.016</momentConstant>'
            f'<commandSubTopic>command/motor_speed</commandSubTopic><motorNumber>{n}</motorNumber>'
            '<rotorDragCoefficient>8.06428e-05</rotorDragCoefficient>'
            '<rollingMomentCoefficient>1e-06</rollingMomentCoefficient>'
            '<rotorVelocitySlowdownSim>10</rotorVelocitySlowdownSim><motorType>velocity</motorType></plugin>')
    return (f'<?xml version="1.0"?>\n<sdf version="1.9"><model name="kultiva_uav">\n'
            f'<link name="base_link"><inertial><mass>{MASS - 4 * ROTOR_MASS:.2f}</mass>'
            '<inertia><ixx>0.25</ixx><iyy>0.25</iyy><izz>0.45</izz></inertia></inertial>\n'
            f'{"".join(body)}{collisions}{sensors}{camera}</link>\n'
            + '\n'.join(links + joints + plugins) + '\n</model></sdf>\n')


def static(name, pose, parts):
    return f'<model name="{name}"><static>true</static><pose>{pose}</pose><link name="link">{parts}</link></model>'


def world():
    models = [static('ground', '0 0 0 0 0 0',
                     '<collision name="c"><geometry><plane><normal>0 0 1</normal><size>200 200</size>'
                     '</plane></geometry></collision>'
                     + visual('v', '0 0 0 0 0 0', '<plane><normal>0 0 1</normal><size>200 200</size></plane>',
                              '0.45 0.35 0.22'))]
    models.append(static('field', '25 0 0.005 0 0 0',
                         visual('v', '0 0 0 0 0 0', box(40, 28, .01), '0.18 0.42 0.14')))
    for i, (x, y) in enumerate(PATCHES):
        models.append(static(f'patch_{i}', f'{x} {y} 0.03 0 0 0',
                             visual('v', '0 0 0 0 0 0', cyl(PATCH_R, .02), '0.85 0.08 0.05')))
    # Rover stand-in: a parked box with a landing pad. The real UGV model does not exist yet.
    deck = (f'<collision name="c"><pose>0 0 {PAD_TOP / 2} 0 0 0</pose><geometry>{box(1.2, 1.0, PAD_TOP)}'
            '</geometry></collision>'
            + visual('body', f'0 0 {PAD_TOP / 2} 0 0 0', box(1.2, 1.0, PAD_TOP - .002), '0.9 0.55 0.05')
            + visual('pad', f'0 0 {PAD_TOP - .001} 0 0 0', cyl(.45, .002), '0.95 0.95 0.95'))
    for i, (x, y) in enumerate([(.45, .55), (.45, -.55), (-.45, .55), (-.45, -.55)]):
        deck += visual(f'wheel{i}', f'{x} {y} 0.14 1.5707963 0 0', cyl(.14, .1), '0.05 0.05 0.05')
    models.append(static('rover_dock', '0 0 0 0 0 0', deck))
    models.append(static('overview', '-12 -34 27 0 0.52 0.73',
                         '<sensor name="cam" type="camera"><always_on>1</always_on><update_rate>1</update_rate>'
                         '<topic>/kultiva/overview</topic><camera><horizontal_fov>1.05</horizontal_fov>'
                         '<image><width>960</width><height>600</height><format>R8G8B8</format></image>'
                         '</camera></sensor>'))
    return ('<?xml version="1.0"?>\n<sdf version="1.9"><world name="kultiva_field">\n'
            '<physics type="ode"><max_step_size>0.004</max_step_size><real_time_factor>1.0</real_time_factor>'
            '<real_time_update_rate>250</real_time_update_rate></physics>\n'
            '<gravity>0 0 -9.8</gravity><magnetic_field>6e-06 2.3e-05 -4.2e-05</magnetic_field>'
            '<atmosphere type="adiabatic"/>\n'
            '<scene><ambient>0.5 0.5 0.5 1</ambient><background>0.7 0.8 0.95 1</background></scene>\n'
            '<light name="sun" type="directional"><pose>0 0 500 0 0 0</pose><diffuse>0.8 0.8 0.8 1</diffuse>'
            '<direction>0.1 0.3 -0.9</direction></light>\n'
            '<spherical_coordinates><surface_model>EARTH_WGS84</surface_model>'
            '<world_frame_orientation>ENU</world_frame_orientation><latitude_deg>17.385</latitude_deg>'
            '<longitude_deg>78.4867</longitude_deg><elevation>500</elevation></spherical_coordinates>\n'
            + '\n'.join(models) + '\n</world></sdf>\n')


(HERE / 'models/kultiva_uav/model.sdf').write_text(model())
(HERE / 'models/kultiva_uav/model.config').write_text(
    '<?xml version="1.0"?>\n<model><name>kultiva_uav</name><version>0.1</version>'
    '<sdf version="1.9">model.sdf</sdf></model>\n')
(HERE / 'worlds/kultiva_field.sdf').write_text(world())
