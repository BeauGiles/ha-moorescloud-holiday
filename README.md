# MooresCloud Holiday for Home Assistant

Control a [MooresCloud Holiday](https://github.com/moorescloud/holideck), the string of 50 individually addressable RGB globes, from Home Assistant. Everything runs on your local network, so it keeps working without MooresCloud.

## Features

| Feature | Notes |
|---|---|
| On, off, colour and brightness | Applied to the whole string, with optional transitions |
| 13 effects | Including Rainbow, Candle, Twinkle, Fire and Christmas, with adjustable speed |
| Team colours | The AFL and NRL teams from the Holiday's own apps, plus the Dolphins |
| Set pattern action | Gives each of the 50 globes its own colour |
| Discovery | Finds a Holiday on your network, and follows it if its IP address changes |
| Developer Mode switch | Turns the Holiday's SSH access on or off. Disabled by default |
| Restart button | Reboots the Holiday over SSH. Disabled by default |

## Requirements

- Home Assistant 2025.10 or later
- Home Assistant must be able to reach the Holiday on TCP port 80, and on UDP port 9988 for animated effects and transitions
- The Restart button also uses TCP port 22

## Installation

### Marketplace (recommended)

The [Marketplace](https://www.home-assistant.io/integrations/marketplace/) is part of Home Assistant 2026.11 and later. It replaced HACS.

1. Go to **Settings → Marketplace** and select **Add from link**
2. Enter `https://github.com/BeauGiles/ha-moorescloud-holiday` and select **Add**. If you're asked to connect GitHub, do that first
3. Open **MooresCloud Holiday** in the list and select **Install**

### HACS

For Home Assistant 2025.10 to 2026.10:

1. Open HACS → ⋮ → *Custom repositories*
2. Add `https://github.com/BeauGiles/ha-moorescloud-holiday` with the type **Integration**
3. Search for "MooresCloud Holiday" and download it
4. Restart Home Assistant

### Manual

1. Copy `custom_components/moorescloud_holiday/` into your `<config>/custom_components/` folder
2. Restart Home Assistant

## Configuration

A Holiday on the same network should appear under **Settings → Devices & services** as discovered. Select **Add** to set it up.

If it doesn't appear, select **Add integration**, search for **MooresCloud Holiday** and enter:

- **Host**: the hostname or IP address, such as `holiday-ab1c2d` or `192.168.1.42`
- **Port**: `80`, unless you changed it

To change the address later, open the integration's ⋮ menu and select **Reconfigure**.

### Names

A new Holiday gets the name shown at the bottom of its own web page, such as `holiday-ab1c2d`. Its entities are named after it:

| Entity | Example |
|---|---|
| Light | `light.holiday_ab1c2d` |
| Team colours | `select.holiday_ab1c2d_team_colours` |
| Effect speed | `number.holiday_ab1c2d_effect_speed` |
| Developer Mode | `switch.holiday_ab1c2d_developer_mode` |
| Restart | `button.holiday_ab1c2d_restart` |

You can rename the device in Home Assistant at any time. The examples below use `light.holiday`.

## Usage

### Light

```yaml
# Fade to red at 50% brightness over 3 seconds
action: light.turn_on
target:
  entity_id: light.holiday
data:
  rgb_color: [255, 0, 0]
  brightness_pct: 50
  transition: 3
```

```yaml
action: light.turn_on
target:
  entity_id: light.holiday
data:
  effect: Rainbow
```

| Effect | What it does | Uses your colour |
|---|---|---|
| `Rainbow` | The Holiday's built-in rainbow | No |
| `Candle` | Warm flicker | No |
| `Snowfall` | Pale flakes travel along a twinkling background | Yes |
| `Shimmer` | Each globe's brightness drifts gently | Yes |
| `Blinky` | Random dim colours on every globe | No |
| `Chase` | Red, green, blue and white move along the string | No |
| `Comet` | A fading gap travels along your colour | Yes |
| `Twinkle` | Globes light up at random, then fade to a dim glow | Yes |
| `Fire` | Flames flare up and die down along the string | No |
| `Colour Wave` | A soft rainbow glides along the string | No |
| `Christmas` | Red, green and warm white globes slowly change places | No |
| `Gradient Warm` | Still orange to yellow gradient | No |
| `Gradient Cool` | Still blue to cyan gradient | No |

- Every effect except `Rainbow` follows the brightness setting.
- Brightness and transitions follow what your eyes see, so 50% looks about half as bright as 100%.
- Choosing a colour ends an effect that doesn't use it. To end any effect, choose the effect `off`.
- **Effect speed** changes the animated effects from 25% to 200% of their normal speed. It doesn't affect `Rainbow`, which runs on the Holiday itself.
- Transitions apply to colours, patterns, gradients and turning off, but not to animated effects.

### Set pattern

```yaml
action: moorescloud_holiday.set_pattern
target:
  entity_id: light.holiday
data:
  lights:
    - "#ff0000" # Globe 1: red
    - "#00ff00" # Globe 2: green
    - "#0000ff" # Globe 3: blue
```

Give up to 50 hex colours. Any globes left over are turned off. The colours are shown exactly as given, and you can dim the pattern afterwards with the light's brightness.

There are more examples in [examples/automations.yaml](examples/automations.yaml).

### Team colours

```yaml
action: select.select_option
target:
  entity_id: select.holiday_team_colours
data:
  option: "AFL: Sydney Swans"
```

Choosing a team turns the light on. You can dim it with the light's brightness. To go back to a single colour, choose **None** or pick a colour or effect on the light.

### Developer Mode and Restart

Both entities are disabled by default. To use them, enable them from the device's page.

Developer Mode allows SSH logins to the Holiday with a password that is publicly known, so leave it off when you don't need it. The Holiday turns it off by itself each time it restarts.

The Restart button only works while Developer Mode is on. If you changed the password of the Holiday's `holiday` user, which is a good idea, open the integration's ⋮ menu, select **Reconfigure** and enter it there.

## How it works

The integration uses both of the Holiday's local interfaces:

| Interface | Used for |
|---|---|
| IoTAS REST API (HTTP, port 80) | Colours, patterns, gradients, the rainbow and Developer Mode. The Holiday confirms each request |
| [Secret API](https://github.com/moorescloud/secretapi) (UDP, port 9988) | Animated effects and transitions. It is much faster, but the Holiday does not confirm anything |

It checks once a minute that the Holiday is reachable, and reads Developer Mode every 10 minutes.

## Looking after an old Holiday

MooresCloud has closed, but some of the people who made and used the Holiday have shared what they know:

- **Clear the logs now and then.** If you use the Holiday a lot, [its owners recommend](https://github.com/cheshrkat/moorescloud-holiday#readme) logging in over SSH occasionally and clearing `/var/log`.
- **The Wi-Fi adapter is the part most likely to fail.** The Holiday's hardware engineer has a [guide to replacing it](https://kean.com.au/oshw/Holiday/wifi.html). Read its warning about static electricity first, because a discharge can ruin the whole string.

## Updating the Holiday

Don't use **Perform update** on the Holiday's web page. It upgrades the whole Linux system, and [one of its makers warns](https://kean.com.au/oshw/Holiday/linux.html) that newer packages severely break it. "No updates at this time" on that page can also mean that the check failed. This integration doesn't offer updates for that reason.

## Known limitations

- The Holiday can run more than one rainbow at a time, but its API only stops the last one that was started. If the lights flicker between a rainbow and your colour, a rainbow was started with the Holiday's own button, or started twice. Press the button until it shows the rainbow, then press it once more, which stops all of them. Restarting the Holiday works too.
- The Holiday can't report what its globes show. Changes made from its web page or another app don't appear in Home Assistant.
- If the Holiday loses power or drops off the network while the light is on, Home Assistant shows the last colour or effect again once it is back, usually within a minute.
- Animated effects run in Home Assistant, so they freeze while it restarts and then carry on.
- The Holiday's API has no serial number. Home Assistant recognises it by its MAC address once it has seen the Holiday join the network, and by its hostname until then. If you rename the Holiday before that, it may be discovered as a new device.

## Troubleshooting

**It can't be found during setup**
- Open the Holiday's web page. It can take over 30 seconds to load, which is normal and doesn't affect Home Assistant
- Try the IP address instead of the hostname

**Colours work, but animated effects don't**
- Check that your firewall allows UDP port 9988 from Home Assistant to the Holiday, especially if they are on different VLANs

**It keeps going offline**
- Move the controller closer to your Wi-Fi access point, and away from metal objects
- If that doesn't help, the Wi-Fi adapter may be failing. See [Looking after an old Holiday](#looking-after-an-old-holiday)

**Something else**
- Look for `moorescloud_holiday` in **Settings → System → Logs**
- [Open an issue](https://github.com/BeauGiles/ha-moorescloud-holiday/issues), and attach the diagnostics from the integration's ⋮ menu

## Removal

1. Go to **Settings → Devices & services → MooresCloud Holiday**
2. Open the ⋮ menu and select **Delete**
3. Uninstall it from the Marketplace or HACS, or delete the `moorescloud_holiday` folder if you installed it manually
4. Restart Home Assistant

## Licence

MIT
