#!/usr/bin/env bash
# Headless end-to-end run: Gazebo + PX4 SITL + DDS agent + ROS nodes + demo mission.
# Needs: PX4_DIR (built with `make px4_sitl_default`), MicroXRCEAgent on PATH or XRCE_AGENT,
# and a sourced ROS workspace containing px4_msgs and the terratwin packages.
set -u
SIM="$(cd "$(dirname "$0")/.." && pwd)"
: "${PX4_DIR:?set PX4_DIR to a built PX4-Autopilot checkout}"
OUT="${1:-$PWD/sim_out}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
B="$PX4_DIR/build/px4_sitl_default"
export GZ_SIM_RESOURCE_PATH="$SIM/models:$SIM/worlds"
export GZ_SIM_SERVER_CONFIG_PATH="$SIM/px4/server.config"
export GZ_IP=127.0.0.1
pids=()
start() { local log="$1"; shift; setsid "$@" >"$OUT/$log" 2>&1 & pids+=($!); }
cleanup() { for p in "${pids[@]}"; do kill -TERM -- "-$p" 2>/dev/null; done; sleep 2
            for p in "${pids[@]}"; do kill -KILL -- "-$p" 2>/dev/null; done; }
trap cleanup EXIT

start gz.log gz sim -s -r --headless-rendering -v2 "$SIM/worlds/kultiva_field.sdf"
sleep 8
start agent.log "${XRCE_AGENT:-MicroXRCEAgent}" udp4 -p 8888
# shellcheck disable=SC1091
source "$SIM/px4/kultiva_uav.env"
rm -rf "$OUT/px4" && mkdir -p "$OUT/px4"
start px4.log env PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_kultiva_uav PX4_GZ_WORLD=kultiva_field \
    PX4_GZ_STANDALONE=1 PX4_GZ_MODELS="$SIM/models" PX4_GZ_MODEL_POSE="0,0,0.80" \
    "$B/bin/px4" -d "$B/etc" -w "$OUT/px4"
sleep 8
"$B/bin/px4-param" set NAV_DLL_ACT 0 >>"$OUT/px4.log" 2>&1   # SIMULATOR ONLY: no ground station
start ros.log ros2 launch terratwin_uav uav_sim.launch.py params:="${PARAMS:-demo.yaml}"
sleep 8
timeout "${MISSION_TIMEOUT:-420}" ros2 run terratwin_uav demo_client \
    --ros-args -p log_path:="$OUT/flight_log.csv" | tee "$OUT/mission.log"
exit "${PIPESTATUS[0]}"
