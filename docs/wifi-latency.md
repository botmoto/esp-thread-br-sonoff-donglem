# Wi-Fi latency on the Dongle-M

This branch tests whether keeping the ESP32's Wi-Fi radio awake reduces ping
spikes. A sleeping station may have to wait for a beacon to receive traffic.
Keeping it awake uses more power. The effect on a particular access point
needs a hardware test.

The starting point is [Scoobler v3.0.0](https://github.com/Scoobler/esp-thread-br-sonoff-donglem/tree/2a8dade6437ae009fce48753094d61685e45f2db).
The fork keeps `main` clean and carries this experiment in one commit on
`botmoto/wifi-latency`.

## Change one line

In the [Dongle-M build defaults](../examples/basic_thread_border_router/sdkconfig.defaults.sonoff_dongle_m),
set `CONFIG_ESP_BR_DONGLE_M_WIFI_LOW_LATENCY` to one of these values.

| Value | What happens at startup |
| --- | --- |
| `y` (this branch) | The station requests `WIFI_PS_NONE` and checks that the driver accepted it. A warning still allows the connection to proceed. |
| `n` | The station leaves the driver's power saving alone, just as in v3.0.0. |

This is a build setting. Use this branch's checkout and follow the
[build guide](sonoff-dongle-m-rcp-maintenance.md#2-obtain-the-mg24-firmware)
with ESP-IDF v5.5.6 and the verified SONOFF radio file. Use a fresh build
directory for each setting so an old configuration cannot override the change.

## Check the result

Run the station test with Python 3 and a C compiler from the repository root.
It exercises both settings, failed driver calls and failed connections.

```sh
python3 examples/common/thread_border_router/tests/test_dongle_m_wifi_latency.py
```

For a hardware comparison, use the same dongle, access point, location and
ping source for both builds. Confirm the log says `Selected Wi-Fi backbone`.
With `y`, look for `Wi-Fi modem sleep disabled`. Compare loss, median and
slowest replies across 100 pings to the dongle's LAN address per build.
Test a Thread accessory separately. A faster LAN ping alone does not establish
an improvement on the mesh.

In automatic mode, also check that Ethernet wins on a wired boot and Wi-Fi
still works as a fallback. The change only runs at Wi-Fi station startup.
It leaves the provisioning access point, Thread radio and saved settings alone.

## Revert or carry the change forward

On the feature branch, find and review the commit that added this guide.

```sh
change=$(git log -1 --format=%H --diff-filter=A -- docs/wifi-latency.md)
git show --stat "$change"
```

To remove the experiment, run `git revert "$change"` with a clean working
tree. This also removes the test and this guide. A deployed dongle keeps
running its installed firmware until you rebuild and install an update.

To try a newer upstream version, start a fresh branch from the updated
`main` in the same shell and run `git cherry-pick "$change"`. Use
`git cherry-pick --abort` if a rewrite causes conflicts. Even if the patch
applies cleanly, check whether the driver already handles power saving and
verify the startup order.

The only call to [`wifi_configure_power_save()`](../examples/common/thread_border_router/src/dongle_m_network.c)
belongs after the station driver starts and before it connects. Keep the
[build option](../examples/common/thread_border_router/Kconfig.projbuild)
scoped to the Dongle-M. Adapt the station test to the new startup path and
repeat the checks above.
