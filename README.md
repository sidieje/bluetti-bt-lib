# bluetti-bt-lib
Unofficial Library for basic communication to Bluetti powerstations.
Core functions based on https://github.com/warhammerkid/bluetti_mqtt

The current [Roadmap for this project and repositories using this library can be found here](https://github.com/users/Patrick762/projects/4)

Home Assistant Integration [can be found here](https://github.com/sidieje/hassio-bluetti-bt)

## Disclaimer
This library is provided without any warranty or support by Bluetti. I do not take responsibility for any problems it may cause in all cases. Use it at your own risk.

## Projects using this library

- [Home Assistant Integration](https://github.com/sidieje/hassio-bluetti-bt)

## Supported Powerstations and data

Validated

|Device Name|total_battery_percent|dc_input_power|ac_input_power|dc_output_power|ac_output_power|
|-----------|---------------------|--------------|--------------|---------------|---------------|
|AC70       |✅                   |✅            |✅            |✅             |✅             |
|AC180      |✅                   |✅            |✅            |✅             |✅             |
|EB3A       |✅                   |✅            |✅            |✅             |✅             |
|EP600      |✅                   |PV            |Grid          |❌             |AC Phases      |
|Handsfree 1|✅                   |✅            |✅            |✅             |✅             |

Added and mostly validated by contributors (some are moved here from the HA Integration https://github.com/Patrick762/hassio-bluetti-bt):


|Device Name|Contributor                                                                            |total_battery_percent|dc_input_power |ac_input_power |dc_output_power|ac_output_power|
|-----------|---------------------------------------------------------------------------------------|---------------------|---------------|---------------|---------------|---------------|
|AC2A       |[@ruanmed](https://github.com/ruanmed)                                                 |✅                   |✅             |✅             |✅             |✅             |
|AC2P       |register map, not validated here                                                       |✅                   |✅             |✅             |✅             |✅             |
|AC50B      |[@goetzc](https://github.com/goetzc), [@Patrick762](https://github.com/Patrick762)     |✅                   |✅             |✅             |✅             |✅             |
|AC50P      |[@oliren](https://github.com/oliren)                                                   |✅                   |✅             |✅             |✅             |✅             |
|AC60       |[@mzpwr](https://github.com/mzpwr)                                                     |✅                   |✅             |✅             |✅             |✅             |
|AC60P      |[@mzpwr](https://github.com/mzpwr)                                                     |✅                   |✅             |✅             |✅             |✅             |
|AC70P      |[@matthewpucc](https://github.com/matthewpucc)                                         |✅                   |✅             |✅             |✅             |✅             |
|AC180P     |@Patrick762                                                                            |✅                   |✅             |✅             |✅             |✅             |
|AC180T     |register map, not validated here                                                       |✅                   |✅             |✅             |✅             |✅             |
|AC200L     |bluetti-mqtt                                                                           |✅                   |✅             |✅             |✅             |✅             |
|AC200M     |bluetti-mqtt                                                                           |✅                   |✅             |✅             |✅             |✅             |
|AC200PL    |[@0x4E4448](https://github.com/0x4E4448)                                               |✅                   |✅             |✅             |✅             |✅             |
|AC300      |bluetti-mqtt                                                                           |✅                   |✅             |✅             |✅             |✅             |
|AC500      |bluetti-mqtt                                                                           |✅                   |✅             |✅             |✅             |✅             |
|AP300      |[@seaburger](https://github.com/seaburger), [@sidieje](https://github.com/sidieje)     |✅                   |✅             |✅             |✅             |✅             |
|Charger 2  |[@sidieje](https://github.com/sidieje)                                                 |✅                   |✅             |❌             |✅             |❌             |
|EL10       |[sidieje](https://github.com/sidieje)                                                  |✅                   |✅             |✅             |✅             |✅             |
|EL30V2     |[@dgudim](https://github.com/dgudim)                                                   |✅                   |✅             |✅             |✅             |✅             |
|EL100mini  |[@MadPB](https://github.com/MadPB)														|✅                   |✅             |✅             |✅             |✅             |
|EL100V2    |[@seaburger](https://github.com/seaburger), [lesolas20](https://github.com/lesolas20)  |✅                   |✅             |✅             |✅             |✅             |
|EL300      |[@suiciety](https://github.com/suiciety)                                               |✅                   |✅             |✅             |✅             |✅             |
|Elite 200 V2|[@nlimper](https://github.com/nlimper)                                                |✅                   |✅             |✅             |✅             |✅             |
|EP2000     |register map, not validated here                                                       |✅                   |PV             |Grid V         |❌             |AC V             |
|EP500      |bluetti-mqtt                                                                           |✅                   |✅             |✅             |✅             |✅             |
|EP500P     |bluetti-mqtt                                                                           |✅                   |✅             |✅             |✅             |✅             |
|EP760      |[@Apfuntimes](https://github.com/Apfuntimes)                                           |✅                   |PV             |Grid           |❌             |AC Phases      |
|EP800      |[@jhagenk](https://github.com/jhagenk)                                                 |✅                   |❌             |❌             |❌             |❌             |
|FP (FridgePower)|[@rgw3d](https://github.com/rgw3d), [@madsciencetist](https://github.com/madsciencetist)|✅                   |✅             |✅             |✅             |✅             |
|Handsfree 2|[@pablogiaccaglia](https://github.com/pablogiaccaglia)                                 |✅                   |✅             |✅             |✅             |✅             |
|PR30V2     |@gentoo90                                                                              |✅                   |✅             |✅             |✅             |✅             |
|PR100V2    |shares PR30V2 register layout (pending validation)                                     |✅                   |✅             |✅             |✅             |✅             |

The AC2P, AC180T and EP2000 rows come from the library's register maps rather
than from an owner's readings. EP2000 exposes PV power and grid/AC voltages
instead of the dc/ac power these columns ask for. If one of the three has been
validated on hardware, move the row and credit the owner.


## Controls

Writeable controls, by device. The Tested column is the only claim about
hardware: ✅ means an owner confirmed the controls work through this library on
their unit, and – means nobody has reported either way.

| Device | Tested | AC out | DC out | SOC range | UPS mode | Sleep mode | Power off | Power lift | Charge mode | Eco | Eco min W | Eco timer | Display timeout | Grid charge | Time control | Grid stabilise | LED mode |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AC2P | – | ✅ | ✅ |  |  |  |  | ✅ |  |  |  |  |  |  |  |  |  |
| AC50P | – | ✅ | ✅ |  |  |  |  | ✅ |  |  |  |  |  |  |  |  |  |
| AC60 | – | ✅ | ✅ |  |  |  |  | ✅ |  |  |  |  |  |  |  |  |  |
| AC60P | – | ✅ | ✅ |  |  |  |  | ✅ |  |  |  |  |  |  |  |  |  |
| AC70 | – | ✅ | ✅ |  |  |  |  | ✅ | ✅ | ✅ |  | ✅ |  |  |  |  |  |
| AC180 | – | ✅ | ✅ |  |  |  |  | ✅ | ✅ | ✅ |  | ✅ |  |  |  |  |  |
| AC180P | – | ✅ | ✅ | ✅ |  |  |  | ✅ | ✅ |  |  |  |  |  |  |  |  |
| AC200L | ✅ | ✅ | ✅ | ✅ | ✅ |  | ✅ |  |  |  |  |  | ✅ |  |  |  |  |
| AC200M | – | ✅ | ✅ |  |  |  | ✅ |  |  |  |  |  | ✅ |  |  |  |  |
| AC200PL | – | ✅ | ✅ |  |  |  | ✅ |  |  |  |  |  | ✅ |  |  |  |  |
| AC300 | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |  |  |  |  |  | ✅ | ✅ |  |  |
| AC500 | – | ✅ | ✅ | ✅ | ✅ |  |  |  |  |  |  |  | ✅ | ✅ | ✅ |  |  |
| AP300 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |  |
| EB3A | – | ✅ | ✅ |  |  |  | ✅ | ✅ | ✅ | ✅ |  | ✅ |  |  |  |  | ✅ |
| EL10 | ✅ | ✅ | ✅ |  |  |  |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |  |
| EL100mini | – | ✅ | ✅ | ✅ | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |
| EL100V2 | ✅ | ✅ | ✅ | ✅ | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |
| Elite 200 V2 | – | ✅ | ✅ | ✅ | ✅ | ✅ |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |
| EL300 | ✅ | ✅ | ✅ | ✅ | ✅ |  |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |
| EL30V2 | ✅ | ✅ | ✅ | ✅ |  |  |  | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |  |  |  |
| EP500 | – | ✅ | ✅ | ✅ | ✅ |  |  |  |  |  |  |  | ✅ |  |  |  |  |
| EP500P | – | ✅ | ✅ | ✅ | ✅ |  |  |  |  |  |  |  | ✅ |  |  |  |  |
| EP600 | – | ✅ |  | ✅ |  |  |  |  |  |  |  |  |  |  |  |  |  |
| EP760 | – | ✅ |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| EP2000 | – |  |  | ✅ |  |  |  |  |  |  |  |  |  |  |  |  |  |
| FP (FridgePower) | – | ✅ | ✅ |  | ✅ |  |  | ✅ | ✅ | ✅ |  | ✅ |  |  | ✅ | ✅ |  |
| Handsfree 1 | – | ✅ | ✅ |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| Handsfree 2 | ✅ | ✅ | ✅ |  |  |  |  |  |  |  |  |  |  |  |  |  |  |

AC2A, AC50B, AC70P, AC180T, EP800, PR30V2 and PR100V2 have no writeable
controls.

Column names drop the `ctrl_` prefix. SOC range is `soc_range_start` and
`soc_range_end`. Eco, Eco min W and Eco timer are an `_ac` and a `_dc` field,
except on EB3A, which has a single `ctrl_eco` and `ctrl_eco_time_mode`.

Credits for the tested rows: AC300, AP300, EL100V2, EL10 and Charger 2
([@sidieje](https://github.com/sidieje)), AC200L
([@seaburger](https://github.com/seaburger)), EL30V2
([@x3ccd4828](https://github.com/x3ccd4828)), EL300
([@suiciety](https://github.com/suiciety)) and Handsfree 2
([@pablogiaccaglia](https://github.com/pablogiaccaglia)).

### Standby

`ctrl_sleep_mode` is the one control whose state and command are different
words: it reads 174 (0 awake, 8 in standby) and pulses 2 to 2013, which moves
the station either way. The library reads 174 first and sends nothing when the
station already reports the state that was asked for, so a retried call cannot
flip standby the other way.

### Power off

`ctrl_power_off` on register 2013 (AP300, Elite 100 V2, Elite 100 mini) is
one-way: it always reports off, because a station still answering has not been
switched off and one that has is no longer answering. Turning it off from Home
Assistant therefore does nothing, and on the two Elites, which have no standby,
the front panel is the only way back on. The AC200L, AC200M, AC200PL and EB3A
switch off through register 3060, which is an ordinary mirror.

### Eco auto-off thresholds

`ctrl_eco_min_power_dc` and `ctrl_eco_min_power_ac` set the load below which
the station switches itself off. They are writable where the Bluetti app offers
them, and the range differs per model: 5-20 W DC and 10-40 W AC on the AP300,
EL100 mini, EL100 V2, EL30 V2, Elite 200 V2 and EL300, and 5-10 W DC and 15-30
W AC on the EL10.

### FridgePower

Its charge limits (2022, 2023) and eco thresholds (2016, 2019) are read-only:
an owner watched them follow the app, but the ranges the app accepts were never
recorded for this unit, so nothing here writes them.

### Charger 2

| Device | Tested | Switches |
|---|---|---|
| Charger 2 | ✅ | `ctrl_system_on_off`, `ctrl_silent_charging` |

The reverse charging settings are reported but not writable: register 15626
gives `ctrl_reverse_charging` (on/off) and `ctrl_reverse_charging_mode`
(trickle, pulse or top-up), and 15631 the top-up power limit in watts. They
push current into a car's starter battery and the app already offers the
controls, so the write side waits. `charging_voltage` (15603, in tenths of a
volt) and `charging_power` (15620, in W) are read only too: they decide how hard
the station is charged and the app already sets them. They were added without
lengthening the poll: the profile merges its settings registers a little wider
(see `max_poll_gap` on the profile), so the cycle still asks for six blocks.
`charging_voltage` reads the 15603 copy of the pair rather than 15599, because
a read starting at 15599 is answered with nothing on real hardware and would
take the control word at 15600 down with it.

## Installation

```bash
pip install bluetti-bt-lib
```

## Commands for testing

Commands included in this library should only be used for testing.

### Scan for supported devices

```bash
usage: bluetti-scan [-h] [-r REGEX] [-s SCAN_TIME]

Detect bluetti devices by bluetooth name

options:
  -h, --help            show this help message and exit
  -r REGEX, --regex REGEX
                        Custom regex to match device name
  -s SCAN_TIME, --scan-time SCAN_TIME
                        How long to scan for devices (seconds)
```

Example output: `['EB3A', '00:00:00:00:00:00']`

### Detect device type by mac address

```bash
usage: bluetti-detect [-h] [-v] mac

Detect bluetti devices

positional arguments:
  mac         Mac-address of the powerstation

options:
  -h, --help  show this help message and exit
  -v, --verbose
              log each recognition probe and how the station answered it
```

Example:

```bash
bluetti-detect 00:00:00:00:00:00
```

Example output: `Device type is 'EB3A' with iot version 1 and serial 0000000000000. Full name: EB3A0000000000000`

### Read device data for supported devices

```bash
usage: bluetti-read [-h] [-m MAC] [-t TYPE] [-e]

Detect bluetti devices

options:
  -h, --help            show this help message and exit
  -m MAC, --mac MAC     Mac-address of the powerstation
  -t TYPE, --type TYPE  Type of the powerstation (AC70 f.ex.)
  -e, --encryption      Add this if encryption is needed
```

Example:

```bash
bluetti-read -m 00:00:00:00:00:00 -t EB3A
```

Example output:
```bash
FieldName.DEVICE_TYPE: EB3A
FieldName.DEVICE_SN: 2300000000000
FieldName.BATTERY_SOC: 92%
FieldName.DC_INPUT_POWER: 0W
FieldName.AC_INPUT_POWER: 0W
FieldName.AC_OUTPUT_POWER: 0W
FieldName.DC_OUTPUT_POWER: 0W
FieldName.CTRL_AC: False
FieldName.CTRL_DC: True
FieldName.CTRL_LED_MODE: LedMode.OFF
FieldName.CTRL_POWER_OFF: False
FieldName.CTRL_ECO: False
FieldName.CTRL_ECO_TIME_MODE: EcoMode.HOURS1
FieldName.CTRL_CHARGING_MODE: ChargingMode.STANDARD
FieldName.CTRL_POWER_LIFTING: False
```

### Write to supported device

Devices with encryption are supported: pass `-e` and the writer completes the key exchange first, so the command goes out over the encrypted channel. `bluetti-detect` reports whether a station needs it.

```bash
usage: bluetti-write [-h] [-m MAC] [-t TYPE] [--on | --off] [-v VALUE] [-s SELECT] [-e] field

Write to bluetti device

positional arguments:
  field                 Field name (ctrl_dc f.ex.)

options:
  -h, --help            show this help message and exit
  -m MAC, --mac MAC     Mac-address of the powerstation
  -t TYPE, --type TYPE  Type of the powerstation (AC70 f.ex.)
  --on                  Turn the field on (takes no value)
  --off                 Turn the field off (takes no value)
  -v VALUE, --value VALUE
                        Value to write (integer, see enum for value)
  -s SELECT, --select SELECT
                        Value to write to a Select/Enum field
  -e, --encryption      Add this if encryption is needed
```

Example:

```bash
bluetti-write -m 00:00:00:00:00:00 -t EB3A --on ctrl_ac
```

### Probe a station that keeps dropping reads

`tools/link_health_probe.py` is for a station that answers some polls and not
others. It runs the same read cycles Home Assistant runs and, for every cycle
that was cut short, reports which request went unanswered, how many answered
before it, and what the station sent about the request it skipped:

```bash
usage: tools/link_health_probe.py [-h] -m MAC -t TYPE [--enc] [-n ROUNDS]
                                  [--gap GAP] [--packs-every PACKS_EVERY]
                                  [--blocks] [--per-block PER_BLOCK] [-v]
```

The reader sorts a missing answer into one of three kinds, which is the part
that tells the causes apart:

| kind | what happened | usually means |
| --- | --- | --- |
| `silent` | nothing at all came back | the station is busy, or has quietly dropped the link |
| `partial` | it started answering and the rest never arrived | a frame lost on the way up |
| `mismatch` | a whole frame came back that answers a different request | a late answer to a request that was already given up on |

`--blocks` asks for each poll block on its own: a block that answers fine alone
but fails in the middle of a cycle is a timing problem, a block that fails both
ways is that register. It is also how a station is checked before its profile
is allowed to merge blocks wider than the default ten registers, because a
station that refuses an unmapped register answers the whole block with an
exception and costs every field in it. `--packs-every N` walks the pack slots
every Nth round, which is how a device with battery packs is tested with and
without them.

A read that goes unanswered is asked for once more before the cycle is given up
on; writes are never sent twice. A function 03 answer does not say which
register it is for, so a station that was only slow and answers both asks
leaves an answer nobody claimed: the reader waits up to `STRAY_ANSWER_SECONDS`
for it and throws it away before asking anything else, otherwise the next read
of the same size would take it for its own. The summary lines say how much of
the problem the second ask is covering for: requests asked again and answered
the second time, `drained` waits for a second answer, `discarded` stray answers,
and `repeated` frames identical to the one before. Only the key exchange is
known to repeat, so `repeated` beside a high request count is what tells a
repeating station apart from a dropping one.

A frame that arrives with junk in front of it is a different fault. The older
towers slip a byte into the notify stream, which shifts a complete answer
along: the buffer is then one byte longer than the answer, nothing lines up,
and what gets thrown away is a frame that was answered correctly. The reader
drops up to `STRAY_BYTES_TOLERATED` bytes from the front and re-checks what is
left against length, slave address, function code, byte count and CRC. Only a
shift that leaves exactly one answer behind counts, so a buffer holding two
frames is discarded rather than guessed at. The probe counts these as
`shifted`.

A cycle that was cut short is reported once, and a fault of a kind that has
already been reported stays at DEBUG for `ABORT_REPORT_WINDOW_SECONDS` until
the next warning of that kind says how many were held back. A link that has
never answered yet stays quiet, because a station that is still waking misses
its first request.

## Adding fields

To add new fields, you can use the `bluetti-detect` command to first find out which version of iot protocol is used and if it uses encryption.

After you got this information, you can use the `bluetti-readall` command to read every registry and save the data to a json file and a hexdump (10 bytes per line). You should also note all values you see in the app to later compare the data.

Here's how to use the `bluetti-readall` command:

```bash
usage: bluetti-readall [-h] [-m MAC] [-v VERSION] [-e]

Detect bluetti devices

options:
  -h, --help            show this help message and exit
  -m MAC, --mac MAC     Mac-address of the powerstation
  -v VERSION, --version VERSION
                        IoT protocol version
  -e, --encryption      Add this if encryption is needed
```

With the separate tool at [bluetti-bt-raw-reader](https://github.com/Patrick762/bluetti-bt-raw-reader) you can view those values in a more understandable way.

You can also share the output with me using [this form](https://forms.gle/ewp7DYigtaN3ZLc68)


To test added fields with the created json file, use `bluetti-parse`:

```bash
usage: bluetti-parse [-h] file

Parse readall output files

positional arguments:
  file        JSON file of the powerstation readall output

options:
  -h, --help  show this help message and exit
```
