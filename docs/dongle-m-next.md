# Dongle-M development builds

Use the `botmoto/dongle-m-next` branch for a **SONOFF Dongle-M / Dongle Max** with the classic ESP32 and EFR32MG24. Keep a second unit on known-good firmware. This branch contains source only. The public flasher installs the upstream release.

## Choose what to change

| Choice | What it controls |
| --- | --- |
| No `--next` | Existing ESP-IDF v5.5.6 build path and bundled recovery policy |
| `--next` | [ESP-IDF v5.5.7](https://github.com/espressif/esp-idf/releases/tag/v5.5.7) and [OpenThread cbb66cc](https://github.com/openthread/openthread/commit/cbb66cc04bd31a7f5472cae748a2714cd4e594e8), API 656. The bundled radio remains the default. |
| `--next --radio nerivec-312` | Private MG24 target 3.1.2.0, 460800 baud, no flow control. [SONOFF lists it as a prerelease](https://github.com/SONOFF-Technologies/sonoff-dongle-series-open-source-firmware/blob/87806abddb5c3bc3732163372b337a78820d0d48/firmwares.json#L229-L241). |
| `--next --radio sonoff-245` | Private 2.4.5.0 recovery target, 460800 baud. Requires an exact local recovery file. |
| `--psram` | Enable 2 MiB PSRAM on the [verified ESP32-D0WDR2-V3 package](dongle-m-memory.md). Omit this option on unverified hardware. |

The host runs the Thread stack. The MG24 runs a separate radio application. **Installing a private host build keeps the working radio.** Programming that chip requires a separate explicit request matching the embedded image. Each private build contains one target. A failed probe by itself cannot install it.

## Build from a clean checkout

Use a separate checkout for development because ESP-IDF also writes a project-level component lock. Start in a new shell with Git, Python 3 and the ESP-IDF system prerequisites available. Run these commands at the repository root.

```sh
export IDF_TOOLS_PATH="$PWD/.local/idf-tools-next"
sdk="$PWD/.local/esp-idf-next"
python3 tools/release/dongle_m_next.py --prepare "$sdk"
"$sdk/install.sh" esp32
. "$sdk/export.sh"
python3 tools/release/dongle_m_next.py
```

Preparation requires a new directory. To reuse it, set the same paths, source `export.sh` and repeat the last check. A submodule warning and `v5.5.7-dirty` are expected because the OpenThread revision differs from Espressif's gitlink. The checker rejects other tracked SDK changes and missing submodules.

Place the [matching Nerivec prerelease asset](https://github.com/Nerivec/silabs-firmware-builder/releases/tag/v2026.6.2-pre2) under `.local/firmware/` with the exact filename in the [radio profiles](../tools/release/dongle_m_radios.json). The build checks the file, version, checksum and application-only GBL layout. Keep third-party images and builds containing them private. For the default target use the [bundled image instructions](sonoff-dongle-m-rcp-maintenance.md#2-obtain-the-mg24-firmware).

```sh
build="$PWD/.local/next-312"
python3 tools/release/build_dongle_m.py --next --psram --radio nerivec-312 \
  --build-dir "$build" --project-ver v3.0.0-bm-next-312-q8
python3 tools/release/create_upgrade_image.py "$build" \
  --output "$PWD/.local/next-312-upgrade.bin"
```

Choose a fresh build directory for every change. Save `dongle-m-build.json` next to the image. It records the host and compiler versions, source revisions, dependencies, buffer settings, app hash and private radio target. The upgrade file has its own SHA-256. It writes both app slots and the web partition, so keep a previous image off the device.

## Verify each chip and roll back

1. Record the current host and RCP versions, channel, extended PAN ID, routing state and memory. Make an offline backup and verify the physical unit, partition layout, clean radio transaction and available recovery files. Protect all backups as credentials.
2. Follow the [USB upgrade procedure](usb-web-flasher.md) only on the compatible public layout. The upgrade image starts at `0x20000`. Preserve the settings partitions and keep the radio option off during the host upgrade. Never use this file for stock conversion.
3. Check **Radio → Running firmware** or `GET /br/status` under `radio`. Confirm the running host, OpenThread revision, API, original RCP, test network and routing first. The OpenThread API number is a library revision, separate from the Thread protocol version.
4. For a deliberate radio change, use `rcp.get_status` over USB to compare the target ID with the recorded SHA-256. Send `rcp.request_update` once and close the USB session cleanly, or use the local console command `dongle update-rcp` once. Keep power connected. Check `dongle rcp-status`, the observed version and baud, the completed transaction and the live network after another reboot. If a response is lost, read status before acting.
5. For a host rollback, install the previous compatible upgrade image. A working MG24 stays on its current version. For a radio rollback, build `--next --radio sonoff-245` with its verified file in another directory, install that host, explicitly request the target and verify it before restoring the prior host. A broken bootloader may require physical recovery.

Do not swap profiles mid-transfer. A pending request for a different hash can hold startup. If the record is confirmed stale and programming has stopped, `dongle rcp-clear` discards the saved transaction. Review state before rebooting. Clearing a record cannot restore radio firmware.

## Maintain the branch

- Update one upstream at a time in [host pins](../tools/release/dongle_m_next.json) or [radio profiles](../tools/release/dongle_m_radios.json). Check the vendor board, UART and file digest independently. Never track a moving branch in the build. Keep the previous profile until the new combination has been tested.
- [Development defaults](../examples/basic_thread_border_router/sdkconfig.defaults.sonoff_dongle_m.next) keep random generation for a new dataset, ten children and the prior Spinel buffer sizes. The IPv6 neighbor-discovery queue experiment is one [separate commit](https://github.com/botmoto/esp-thread-br-sonoff-donglem/commit/d1aa58b6e). Revert that commit to retest with three packets. Compare repeated boots, TREL send errors, heap low-water marks and network reachability under the same conditions.
- Keep ESP-IDF, OpenThread and the native radio driver together. A Rust port on this ESP32 would need the [Xtensa Rust toolchain](https://github.com/esp-rs/espup) and interfaces to the existing native libraries. Start any Rust evaluation with an off-device diagnostic client that can be tested independently.
- Rebuild the normal configuration separately. Verify Ethernet, Wi-Fi fallback, Thread persistence, web diagnostics, Home Assistant, LEDs and loaded operation before considering a release. The development checks do not authorize promotion.
