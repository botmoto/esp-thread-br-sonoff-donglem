#!/usr/bin/env python3
"""Create a Dongle-M build from defaults without reusing a source-tree sdkconfig."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "examples" / "basic_thread_border_router"
DEFAULTS = PROJECT / "sdkconfig.defaults.sonoff_dongle_m"
PSRAM_DEFAULTS = PROJECT / "sdkconfig.defaults.sonoff_dongle_m.psram"
FAULT_DEFAULTS = PROJECT / "sdkconfig.defaults.sonoff_dongle_m.fault_injection"
VALIDATOR = ROOT / "tools" / "release" / "validate_dongle_m_sdkconfig.py"


def power_defaults(wifi_power, led_brightness):
    return (f"CONFIG_ESP_BR_DONGLE_M_WIFI_LOW_LATENCY={'y' if wifi_power == 'latency' else 'n'}\n"
            f"CONFIG_ESP_BR_DONGLE_M_LED_BRIGHTNESS={led_brightness}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", required=True, type=Path,
                        help="new candidate build directory (must not contain an effective sdkconfig)")
    parser.add_argument("--project-ver", help="optional official PROJECT_VER override")
    parser.add_argument("--next", action="store_true",
                        help="use the isolated pinned Dongle-M development stack")
    parser.add_argument("--wifi-power", choices=("latency", "balanced"),
                        help="--next station default without a saved setting (default: latency)")
    parser.add_argument("--led-brightness", type=int, metavar="PERCENT",
                        help="--next steady LED duty, 1 to 100 (default: 100)")
    parser.add_argument("--radio", default="bundled",
                        help="private --next target from dongle_m_radios.json, default: bundled")
    parser.add_argument("--psram", action="store_true",
                        help="use onboard PSRAM on the ESP32-D0WDR2-V3 Dongle-M")
    parser.add_argument("--thread-buffers", type=int, choices=(65, 128), default=65,
                        help="keep 65 buffers or try 128 with --psram")
    parser.add_argument("--fault-injection", action="store_true",
                        help="private validation build; enables test-only RCP fault injection")
    args = parser.parse_args()
    if not args.next and (args.wifi_power is not None or args.led_brightness is not None):
        parser.error("power overrides require --next")
    if args.led_brightness is not None and not 1 <= args.led_brightness <= 100:
        parser.error("--led-brightness must be between 1 and 100")
    if args.thread_buffers != 65 and not args.psram:
        parser.error("the larger Thread buffer pool requires --psram")

    if args.radio != "bundled":
        from dongle_m_radio import RADIOS, read_radio
        if not args.next or args.radio not in RADIOS:
            parser.error("private radio requires --next and one of: " + ", ".join(RADIOS))
        read_radio(args.radio)
    build_dir = args.build_dir.resolve()
    if args.next:
        import dongle_m_next
        if not os.environ.get("IDF_PATH") or args.fault_injection:
            parser.error("--next requires an active ESP-IDF and excludes fault injection")
        if build_dir.exists() and any(build_dir.iterdir()):
            parser.error("--next requires an empty build directory")
        try:
            dongle_m_next.check_sdk(Path(os.environ["IDF_PATH"]))
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            parser.error(str(exc))
    effective_sdkconfig = build_dir / "sdkconfig.dongle_m"
    if effective_sdkconfig.exists():
        parser.error(
            f"refusing to reuse {effective_sdkconfig}; choose a new candidate directory "
            "so defaults are regenerated"
        )
    build_dir.mkdir(parents=True, exist_ok=True)

    idf_py = shutil.which("idf.py")
    if args.next:
        command = [sys.executable, str(Path(os.environ["IDF_PATH"]) / "tools/idf.py")]
    elif idf_py:
        command = [idf_py]
    else:
        idf_path = os.environ.get("IDF_PATH")
        if not idf_path:
            parser.error("idf.py is not on PATH and IDF_PATH is not set")
        command = [sys.executable, str(Path(idf_path) / "tools" / "idf.py")]

    defaults = [DEFAULTS]
    if args.psram:
        defaults.append(PSRAM_DEFAULTS)
        if args.thread_buffers != 65:
            override = build_dir / "sdkconfig.thread-buffers"
            override.write_text(f"CONFIG_OPENTHREAD_NUM_MESSAGE_BUFFERS={args.thread_buffers}\n", encoding="utf-8")
            defaults.append(override)
    if args.next:
        defaults.append(PROJECT / "sdkconfig.defaults.sonoff_dongle_m.next")
        wifi_power = args.wifi_power or "latency"
        led_brightness = args.led_brightness or 100
        override = build_dir / "sdkconfig.power"
        override.write_text(power_defaults(wifi_power, led_brightness), encoding="ascii")
        defaults.append(override)
    if args.fault_injection:
        defaults.append(FAULT_DEFAULTS)
    command.extend([
        "-B", str(build_dir),
        "-D", f"SDKCONFIG={effective_sdkconfig}",
        "-D", "SDKCONFIG_DEFAULTS=" + ";".join(map(str, defaults)),
        "-D", "IDF_TARGET=esp32",
    ])
    if args.radio != "bundled":
        command.extend(["-D", "DONGLE_M_PRIVATE_RADIO=" + args.radio])
    if args.project_ver:
        command.extend(["-D", f"PROJECT_VER={args.project_ver}"])
    command.append("build")
    env = os.environ.copy()
    if args.next:
        env["IDF_COMPONENT_CONSTRAINTS"] = dongle_m_next.component_constraints()
    subprocess.run(command, cwd=PROJECT, check=True, env=env)
    validator_command = [sys.executable, str(VALIDATOR), str(effective_sdkconfig)]
    if args.psram:
        validator_command.extend(["--psram", "--thread-buffers", str(args.thread_buffers)])
    if args.fault_injection:
        validator_command.append("--fault-injection")
    subprocess.run(validator_command, check=True)
    if args.next:
        dongle_m_next.verify(build_dir, PROJECT, args.radio, wifi_power, led_brightness)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
