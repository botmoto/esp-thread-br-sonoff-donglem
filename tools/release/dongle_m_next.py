"""Prepare and check a separate ESP-IDF checkout for the Dongle-M test build."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from validate_no_fault_injection import validate as check_production

PINS = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
OT = Path("components/openthread/openthread")
EXPECTED = {
    "OPENTHREAD_AUTO_START_DATASET_RANDOM": True,
    "OPENTHREAD_AUTO_START_DATASET_FIELDS": False,
    "OPENTHREAD_AUTO_START_DATASET_TLVS": False,
    "OPENTHREAD_MLE_MAX_CHILDREN": 10,
    "OPENTHREAD_SPINEL_RX_FRAME_BUFFER_SIZE": 2048,
    "OPENTHREAD_SPINEL_UART_DRIVER_BUFFER_SIZE": 1024,
    "LWIP_IPV6_MEMP_NUM_ND6_QUEUE": 8,
}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).rstrip()


def prepare(dest):
    # Never repoint an existing IDF or its submodules.
    dest.mkdir(parents=True, exist_ok=False)
    subprocess.run(["git", "clone", "--depth=1", "--branch", PINS["idf_tag"],
                    "https://github.com/espressif/esp-idf.git", str(dest)], check=True)
    if git(dest, "rev-parse", "HEAD") != PINS["idf"]:
        raise ValueError("ESP-IDF tag no longer matches the pinned commit")
    git(dest, "submodule", "update", "--init", "--recursive", "--depth=1", "--jobs=4")
    checkout = dest / OT
    git(checkout, "fetch", "--depth=1", "https://github.com/openthread/openthread.git",
        PINS["openthread"])
    git(checkout, "checkout", "--detach", PINS["openthread"])
    git(checkout, "submodule", "update", "--init", "--recursive", "--depth=1")
    check_sdk(dest)


def check_sdk(root):
    for folder, name in [(root, "idf"), (root / OT, "openthread")]:
        if git(folder, "rev-parse", "HEAD") != PINS[name]:
            raise ValueError(f"wrong {name} revision, expected {PINS[name]}")
        # Only the intentional OpenThread gitlink may differ from Espressif.
        status = git(folder, "status", "--porcelain", "--ignore-submodules=none")
        allowed = ["", f" M {OT.as_posix()}"] if name == "idf" else [""]
        if status not in allowed:
            raise ValueError(f"unexpected changes in {name}, use a fresh checkout")
    for line in git(root, "submodule", "status", "--recursive").splitlines():
        if line.startswith(" "):
            continue
        if line.split()[:2] != ["+" + PINS["openthread"], OT.as_posix()]:
            raise ValueError(f"unexpected or missing IDF submodule: {line}")
    print(f"Verified {PINS['idf_tag']} and OpenThread {PINS['openthread'][:12]}")


def component_constraints():
    # Scope the exact versions to this idf.py process. The stable manifests
    # keep their own ranges and the lock check below still verifies hashes.
    return ";".join(f"{name}=={pin['version']}" for name, pin in PINS["components"].items())


def check_components(lock):
    import yaml  # installed with the ESP-IDF environment
    deps = yaml.safe_load(lock.read_text(encoding="utf-8"))["dependencies"]
    resolved = {name: {"version": info["version"], "sha256": info["component_hash"]}
                for name, info in deps.items() if info["source"]["type"] == "service"}
    if resolved != PINS["components"]:
        raise ValueError("managed component versions or hashes changed, review dependencies.lock")


def check_image(data):
    versions = re.findall(rb"openthread-esp32/([a-f0-9]{7,40})-([a-f0-9]{7,40});", data)
    if not versions or any(not PINS["idf"].startswith(idf.decode()) or
                           not PINS["openthread"].startswith(ot.decode()) for idf, ot in versions):
        raise ValueError("application does not identify the selected IDF and OpenThread commits")


def check_compiler(sdk, compiler):
    tools = json.loads((sdk / "tools/tools.json").read_text(encoding="utf-8"))["tools"]
    recommended = [v["name"] for tool in tools if tool["name"] == "xtensa-esp-elf"
                   for v in tool["versions"] if v["status"] == "recommended"]
    banner = subprocess.check_output([compiler, "--version"], text=True).splitlines()[0]
    if len(recommended) != 1 or f"(crosstool-NG {recommended[0]})" not in banner:
        raise ValueError("use the Xtensa compiler installed by the pinned ESP-IDF")
    return recommended[0]


def check_power(settings, wifi_power, led_brightness):
    if wifi_power not in ("latency", "balanced") or not 1 <= led_brightness <= 100:
        raise ValueError("invalid power defaults")
    if settings.get("ESP_BR_DONGLE_M_WIFI_LOW_LATENCY") is not (wifi_power == "latency"):
        raise ValueError("Wi-Fi power default mismatch")
    if settings.get("ESP_BR_DONGLE_M_LED_BRIGHTNESS") != led_brightness:
        raise ValueError("LED brightness mismatch")


def verify(build_dir, project, radio="bundled", wifi_power="latency", led_brightness=100):
    description = json.loads((build_dir / "project_description.json").read_text(encoding="utf-8"))
    sdk = Path(os.environ["IDF_PATH"]).resolve()
    if Path(description["idf_path"]).resolve() != sdk or description["target"] != "esp32":
        raise ValueError("the configured SDK or target differs from the selected Dongle-M build")
    compiler = check_compiler(sdk, description["c_compiler"])
    check_components(project / "dependencies.lock")
    config_path = build_dir / "config/sdkconfig.json"
    check_production(config_path)
    settings = json.loads(config_path.read_text(encoding="utf-8"))
    check_power(settings, wifi_power, led_brightness)
    for symbol, expected in EXPECTED.items():
        if settings.get(symbol) != expected:
            raise ValueError(f"expected CONFIG_{symbol}={expected}")
    image = (build_dir / "esp_ot_br.bin").read_bytes()
    check_image(image)
    record = {**PINS, "radio": radio, "app_sha256": hashlib.sha256(image).hexdigest(),
              "wifi_power_default": wifi_power, "led_brightness": led_brightness,
              "host_version": description["project_version"], "xtensa": compiler,
              "nd6_queue": settings["LWIP_IPV6_MEMP_NUM_ND6_QUEUE"],
              "board": "sonoff-dongle-m", "psram": settings.get("SPIRAM", False),
              "thread_buffers": settings["OPENTHREAD_NUM_MESSAGE_BUFFERS"]}
    if radio != "bundled":
        from dongle_m_radio import read_radio
        profile, _, gbl = read_radio(radio)
        if image.count(gbl) != 1 or profile["sha256"].encode() not in image:
            raise ValueError("compiled application does not contain the chosen private radio")
        record["radio_sha256"] = profile["sha256"]
        record["radio_target"] = profile["spinel"]
    (build_dir / "dongle-m-build.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print("Verified Dongle-M application, settings and component lock.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prepare", type=Path, help="new SDK directory, never an existing SDK")
    args = cli.parse_args()
    if args.prepare:
        prepare(args.prepare.resolve())
    elif os.environ.get("IDF_PATH"):
        check_sdk(Path(os.environ["IDF_PATH"]))
    else:
        cli.error("activate ESP-IDF or pass --prepare NEW_DIRECTORY")
