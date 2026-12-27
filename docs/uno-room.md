# One DHT11 and an ELEGOO Uno R3

**Goal** — record a real room temperature and humidity time series, with missing
readings marked explicitly. This is a useful first instrument on its own. No connection
to the heat pumps or thermostat is involved.

## Wire once

Disconnect USB and any other supply before wiring. These connections are for the
three-pin **module** with labeled contacts. Use the labels on your board.
Pin order varies. Stop if the labels are missing or you have a bare four-pin sensor.

| DHT11 module | Uno R3 | Purpose |
|---|---|---|
| VCC or + | 5V | Module power |
| GND or − | GND | Common voltage reference |
| DATA, OUT or S | Digital 2 | One digital wire carries both readings |

Use three short female-to-male jumper leads. Place the module in free room air away
from the board's regulator, direct sun, your breath and laptop exhaust.
[Manufacturer wiring guide](https://wiki.elegoo.com/en/oshw-getting-started-%26-kits/dht11-uno)

## Record

1. Plug the Uno into the laptop by USB. Open [UnoRoom.ino](../firmware/UnoRoom/UnoRoom.ino)
   in Arduino IDE. Select Arduino Uno and its port. Remember the port number.
2. Upload once. This replaces the current sketch. The new sketch needs no DHT library.
   Close Serial Monitor and Serial Plotter so Windows can give the logger the port.
3. Double-click **Start-UNO.cmd** in the project root. Type the port, for example
   COM11, and press Enter. The browser opens the loopback dashboard. Keep the terminal open.
   Alternatively run `python -m scripts.uno_room --port COM11` from the project root.
4. When finished, press Ctrl+C in the terminal. Each start creates a new CSV in
   `field-data/bench` and a new session in `field-data/bench/room.sqlite3`. Subsequent
   sessions use step 3 only while this firmware is installed. Keep these files local.

## Interpret the dashboard

The Uno requests a reading about every 2.5 seconds, checks the sensor's response timing
and checksum and sends a line like `DHT11,17,24.0,42.0` at 9600 baud. This example means
frame 17, 24 °C, 42% relative humidity. Display digits don't establish accuracy. The
module can take several samples to respond. A flat line over a short period is plausible.

The PC timestamps receipt in UTC. The first five CSV columns are received_utc, sequence,
temperature_c, rh_percent and status. A DHT11 read failure produces `DHT11,18,ERROR`
and blank values in the CSV. The dashboard hides invalid readings. A silent port times
out after ten seconds. If stopped, check the displayed error and relaunch the logger.
A board reset needs a new session to avoid mixing sequence numbers.

The same Python application and SQLite store used by HVAC Observer ingest bench_c
and bench_rh. No return, supply, current, thermostat call, fault or baseline is inferred.
One probe cannot determine delivered cooling. The next useful HVAC measurement is
simultaneous return and supply temperatures during a known cycle on one professionally
cleared unit. Keep the second system's history separate. See [field guide](field.md).

For a second temperature channel, see [UnoPair and the A0 thermistor](uno-pair.md).
