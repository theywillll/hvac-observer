"""Uno bench estimates only. Fixed upper resistor, NTC to ground, AVcc reference."""
import math

DEFAULT_NTC = dict(series_ohm=10000, r25_ohm=10000, beta_k=3950)


def bench_values(code, dht_c, model):
    """Keep electrical and model failures distinct. Never infer HVAC operation."""
    out = dict(ntc_ohm=None, ntc_c=None, dht_minus_ntc_c=None, ntc_status='absent')
    if code is None:
        return out
    if code <= 2 or code >= 1021:
        out.update(ntc_status='near_ground' if code <= 2 else 'near_5v')
        return out
    series, r25, beta = (model[k] for k in ('series_ohm', 'r25_ohm', 'beta_k'))
    if not all(type(x) in (float, int) and math.isfinite(x) and x > 0 for x in (series, r25, beta)):
        raise ValueError('Invalid thermistor parameters')
    resistance = series * code / (1023 - code)
    out.update(ntc_ohm=round(resistance, 1), ntc_status='outside_model')
    inverse = 1 / 298.15 + math.log(resistance / r25) / beta
    # Conservative bench display limits, not sensor ratings.
    if not 1 / 353.15 <= inverse <= 1 / 253.15:
        return out
    temp = 1 / inverse - 273.15
    out.update(ntc_c=round(temp, 2), ntc_status='estimated')
    if dht_c is not None:
        out['dht_minus_ntc_c'] = round(dht_c - temp, 2)
    return out
