# Wi-Fi latency on the Dongle-M

This branch tests whether keeping the ESP32's Wi-Fi radio awake reduces ping
spikes. A sleeping station may have to wait for a beacon to receive traffic.
Keeping it awake uses more power. The effect on a particular access point
needs a hardware test.

## Choose a station policy

In Settings, select **Wi-Fi power** and restart the dongle. The saved choice
takes precedence over the firmware default. Reset the setting and restart
to use the build default. The current value reports the driver's mode.

| Saved choice | Build default if the setting is reset | Station request |
| --- | --- | --- |
| `latency` | `CONFIG_ESP_BR_DONGLE_M_WIFI_LOW_LATENCY=y` | `WIFI_PS_NONE` |
| `balanced` | `CONFIG_ESP_BR_DONGLE_M_WIFI_LOW_LATENCY=n` | `WIFI_PS_MIN_MODEM` |

A failed power request produces a warning and connection setup continues.
The [Dongle-M build defaults](../examples/basic_thread_border_router/sdkconfig.defaults.sonoff_dongle_m)
select latency. With `--next`, use `--wifi-power latency` or
`--wifi-power balanced`. The independent `--led-brightness` option sets the
steady LED duty from 1 to 100 percent. The build defaults to 100 percent.
Use a fresh build directory for each profile.

## Check the result

Run the station test with Python 3 and a C compiler from the repository root.
It exercises both settings, failed driver calls and failed connections.

```sh
python3 examples/common/thread_border_router/tests/test_dongle_m_wifi_latency.py
```

For a hardware comparison, use the same dongle, access point, location and
ping source for both settings. Confirm the log says `Selected Wi-Fi backbone`.
With `latency`, look for `Wi-Fi modem sleep disabled`. Compare loss, median and
slowest replies across 100 pings to the dongle's LAN address per setting.
Test a Thread accessory separately. A faster LAN ping alone does not establish
an improvement on the mesh.

In automatic mode, also check that Ethernet wins on a wired boot and Wi-Fi
still works as a fallback. The change only runs at Wi-Fi station startup.
It leaves the provisioning access point, Thread radio and saved settings alone.

The only call to [`wifi_configure_power_save()`](../examples/common/thread_border_router/src/dongle_m_network.c)
belongs after the station driver starts and before it connects. Keep the
[build option](../examples/common/thread_border_router/Kconfig.projbuild)
scoped to the Dongle-M. Adapt the station test to the new startup path and
repeat the checks above.
