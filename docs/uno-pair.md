# Add a second temperature channel

Use the three-pin DHT11 module and a two-lead NTC thermistor on a **USB-only bench**.
Stop the logger with Ctrl+C, unplug USB and remove any other power. Keep the circuit
away from both heat pumps. Use A–E on one side of a standard solderless breadboard.

![Connection map](uno-pair.svg)

| Connection | First end | Second end |
|---|---|---|
| 5V | Uno 5V | A10 |
| Ground | Uno GND | A20 |
| Analog signal | Uno A0 | A15 |
| Fixed 10 kΩ resistor | C10 | C15 |
| NTC | D15 | D20 |
| DHT11 + | VCC | B10 |
| DHT11 − | GND | B20 or keep on Uno GND |
| DHT11 data | S | Uno digital 2 |

Rows 10, 15 and 20 must remain separate. The two components meet on row 15.
Neither component has polarity. Use the printed module labels. If you cannot identify
the two-lead NTC, leave the circuit unplugged until identified.

With the wiring complete, reconnect USB, open [UnoPair.ino](../firmware/UnoPair/UnoPair.ino)
and upload as Arduino Uno. Close Serial Monitor and run the same room launcher from
the complete project. The original UnoRoom sketch still works with one sensor. No
extra libraries are needed. Old sessions stay separate.

The fixed resistor goes to 5V. The NTC goes to GND. With the default Uno reference,
R = 10000 × A0 / (1023 − A0). Warming the NTC lowers its resistance and the A0 reading.
The firmware averages 16 conversions. A0 near a rail is flagged and the estimate
is withheld. An entirely floating A0 may produce plausible readings. Keep both legs wired.

Temperature assumes R25 = 10 kΩ and beta = 3950 K. Verify the actual part before
using it for measurements that require accuracy. Session configuration stores these
assumptions. Counts are retained for recalculation. The bench difference is DHT11
minus NTC. It is independent of the HVAC engine's supply-minus-return convention.

Keep both sensors close together in free air before separating them. Their difference
in the same air includes sensor offsets and response times. A steady offset does
not establish which sensor is accurate. Avoid direct sun, board heat and laptop exhaust.

CSV keeps its original five columns (status refers to the DHT11) and adds a0_count,
ntc_ohm, ntc_estimate_c, dht_minus_ntc_c and ntc_status. An invalid sensor leaves
the other channel visible. Both must be valid to calculate a difference.
