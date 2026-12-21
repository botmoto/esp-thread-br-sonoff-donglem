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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-dir", required=True, type=Path,
                        help="new candidate build directory (must not contain an effective sdkconfig)")
    parser.add_argument("--project-ver", help="optional official PROJECT_VER override")
    parser.add_argument("--psram", action="store_true",
                        help="use onboard PSRAM on the ESP32-D0WDR2-V3 Dongle-M")
    parser.add_argument("--thread-buffers", type=int, choices=(65, 128), default=65,
                        help="keep 65 buffers or try 128 with --psram")
    parser.add_argument("--fault-injection", action="store_true",
                        help="private validation build; enables test-only RCP fault injection")
    args = parser.parse_args()
    if args.thread_buffers != 65 and not args.psram:
        parser.error("the larger Thread buffer pool requires --psram")

    build_dir = args.build_dir.resolve()
    effective_sdkconfig = build_dir / "sdkconfig.dongle_m"
    if effective_sdkconfig.exists():
        parser.error(
            f"refusing to reuse {effective_sdkconfig}; choose a new candidate directory "
            "so defaults are regenerated"
        )
    build_dir.mkdir(parents=True, exist_ok=True)

    idf_py = shutil.which("idf.py")
    if idf_py:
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
    if args.fault_injection:
        defaults.append(FAULT_DEFAULTS)
    command.extend([
        "-B", str(build_dir),
        "-D", f"SDKCONFIG={effective_sdkconfig}",
        "-D", "SDKCONFIG_DEFAULTS=" + ";".join(map(str, defaults)),
        "-D", "IDF_TARGET=esp32",
    ])
    if args.project_ver:
        command.extend(["-D", f"PROJECT_VER={args.project_ver}"])
    command.append("build")
    subprocess.run(command, cwd=PROJECT, check=True, env=os.environ.copy())
    validator_command = [sys.executable, str(VALIDATOR), str(effective_sdkconfig)]
    if args.psram:
        validator_command.extend(["--psram", "--thread-buffers", str(args.thread_buffers)])
    if args.fault_injection:
        validator_command.append("--fault-injection")
    subprocess.run(validator_command, check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
