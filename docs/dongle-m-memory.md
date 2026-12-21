# Using the Dongle-M's onboard PSRAM

[Issue 42](https://github.com/Scoobler/esp-thread-br-sonoff-donglem/issues/42)
describes a working Thread network that sometimes lost its management page.
One unit had only 7,680 bytes in its largest free internal block. A large
status response can fail even when the sum of the free blocks looks healthy.
The report does not establish a memory leak.

## Choose the build

Use `--psram` only for the **ESP32-D0WDR2-V3** listed in
[SONOFF's Dongle-M specification](https://dongle.sonoff.tech/guide/dongle-m/hardware-specification-dongle-m/).
The [ESP-IDF v5.5.6 driver](https://github.com/espressif/esp-idf/blob/v5.5.6/components/esp_psram/esp32/esp_psram_impl_quad.c#L893-L905)
uses GPIO6 and GPIO16 for that package. A generic D0WD can use GPIO17 for
the PSRAM clock, which the Dongle-M uses for the radio UART. If the package
is uncertain, omit the flag. The standard build does not probe for PSRAM.

Start in this branch with ESP-IDF v5.5.6 active and the
[verified SONOFF radio file](sonoff-dongle-m-rcp-maintenance.md#2-obtain-the-mg24-firmware)
in place. Use a fresh directory for each build.

```sh
python3 tools/release/build_dongle_m.py --psram \
  --build-dir examples/basic_thread_border_router/build-sonoff-dongle-m-psram
```

The [PSRAM settings](../examples/basic_thread_border_router/sdkconfig.defaults.sonoff_dongle_m.psram)
target revision 3 or later and run a memory test at 40 MHz. OpenThread
prefers external memory for dynamic allocations and its message pool.
The web server places cJSON data there too. Ordinary malloc stays internal.
The topology collector checks internal headroom before accepting more data.

The profile keeps **65 Thread message buffers**. Without that explicit limit,
ESP-IDF v5.5.6 selects 1,024 when PSRAM is requested. If the driver reports
no PSRAM at boot, OpenThread and cJSON can use internal RAM. This fallback
does not cover incompatible wiring or a failed memory test.

## Compare on hardware

Keep one border router unchanged. On the test unit, record the following
before the change and after 5 minutes, 2 hours, 24 hours and 48 hours.

```text
ot uptime
ot heapdiag print
ot bufferinfo
```

The original Radio page's free heap figures combine memory regions.
Compare internal free bytes, the largest free block and the low-water mark
separately from PSRAM. Check for unexpected restarts. Alternate quiet periods
and manual Radio refreshes on the same network. Verify Thread reachability,
TREL and the radio connection throughout. A high buffer peak alone does
not establish packet loss. Avoid sharing a full status dump with device IDs.

To return to the original memory policy, rebuild in a new directory without
`--psram`. Changing source does not change firmware already on a device.

## Optional second test with 128 message buffers

Start with 65. If the pool repeatedly reaches capacity and messages are
being dropped, compare a second build with only the pool size changed.

```sh
python3 tools/release/build_dongle_m.py --psram --thread-buffers 128 \
  --build-dir examples/basic_thread_border_router/build-sonoff-dongle-m-128
```

Use **Radio → Refresh memory only** or [`GET /br/memory`](br-settings.md#status)
to check PSRAM and the number of free, total and peak-used message buffers.
If PSRAM is missing, [ESP-IDF v5.5.6 limits the pool to 65](https://github.com/espressif/esp-idf/blob/v5.5.6/components/openthread/src/port/esp_openthread_messagepool.c#L28-L44).
The page accounts for that fallback. The serial `bufferinfo` total can still
show the configured pool size. Check this assumption when updating ESP-IDF.

Omit `--thread-buffers 128` to keep PSRAM with the original pool size.
Omit both options for the standard memory policy.
