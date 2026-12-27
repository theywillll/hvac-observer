"""Availability is evaluated before persistence. Unknown inputs cannot clear a test."""
from math import exp

# Required evidence, independent of optional alert context.
REQUIRED = {
    'control_signal_absent': 'R',
    'poor_cooling': 'compressor_a split_c',
    'filter_restriction': 'filter_pa blower_a outdoor_c return_c indoor_rh',
    'freeze_symptoms': 'compressor_a suction_c airflow_proxy',
    'blower_degradation': 'blower_a airflow_proxy',
    'condenser_fan_response': 'compressor_a condenser_fan_a outdoor_unit_c',
    'high_current': 'compressor_a outdoor_c return_c indoor_rh',
    'current_vibration': 'compressor_a vibration_g outdoor_c return_c indoor_rh',
    'no_response': 'compressor_a',
    'blower_absent': 'blower_a',
    'heating_no_response': 'split_c',
    'unexpected_operation': 'compressor_a Y Y2 W W2',
    'short_cycling': 'compressor_a',
    'long_runtime': 'compressor_a',
    'humidity_degradation': 'compressor_a return_c indoor_rh',
    'condensate': 'condensate',
    'heating_rise': 'split_c',
    'verified_overcurrent': 'compressor_a',
    'baseline_anomaly': 'outdoor_c return_c indoor_rh',
}
CALLS = {'no_response': 'Y Y2', 'blower_absent': 'Y Y2 W W2 G',
         'heating_no_response': 'W W2'}
REFERENCES = {'filter_restriction': ['filter_pa'], 'high_current': ['compressor_a'],
              'current_vibration': ['compressor_a', 'vibration_g']}
LIMITS = {'heating_rise': 'verified_heating_rise_c',
          'verified_overcurrent': 'verified_current_limit_a'}
INDEPENDENT = {'condensate', 'control_signal_absent'}
CONTINUOUS = INDEPENDENT | set(CALLS) | {'unexpected_operation','short_cycling','long_runtime'}


def moisture_g_kg(temp, rh, pressure):
    """Approximate humidity ratio for conditioned indoor air, station pressure in kPa."""
    if temp is None or rh is None or not 0 <= temp <= 50:
        return None
    if type(pressure) not in (float, int) or not 60 <= pressure <= 110:
        return None
    vapor = 0.61094 * exp(17.625 * temp / (temp + 243.04)) * rh / 100
    return 621.98 * vapor / (pressure - vapor)


def blockers(key, f, config, bases, steady, mode):
    reasons = [k for k in REQUIRED[key].split() if f.get(k) is None]
    if key == 'control_signal_absent' and config.get('r_input_verified') is not True:
        reasons.append('R input not verified')
    if key not in INDEPENDENT:
        if config.get('observation_only'):
            reasons.append('observation only')
        if config.get('equipment_type') == 'heat_pump' and f['defrost'] is not False:
            reasons.append('defrost active or unknown')
        if f['R'] is False:
            reasons.append('control signal absent')
    if key in CALLS and not any(f[k] is True for k in CALLS[key].split()):
        reasons.append('no confirmed demand')
    if key not in CONTINUOUS or key == 'heating_no_response':
        if not steady:
            reasons.append('no settled mode')
    if key in ('poor_cooling','freeze_symptoms','condenser_fan_response','humidity_degradation'):
        if mode != 'cooling' or f['compressor_a'] is None or f['compressor_a'] <= config.get('compressor_on_a',1):
            reasons.append('no confirmed cooling run')
    if key in ('heating_rise','heating_no_response') and mode != 'heating':
        reasons.append('no heating mode')
    if key in ('filter_restriction','blower_degradation') and (f['blower_a'] or 0) <= config.get('blower_on_a',.25):
        reasons.append('blower not confirmed')
    if key == 'filter_restriction' and f['source'] != 'simulator':
        reasons.append('pressure alone cannot establish filter resistance')
    for field in REFERENCES.get(key, ()):
        if bases.get(field, {}).get('median', 0) <= 0:
            reasons.append('missing positive reference for ' + field)
    if key == 'baseline_anomaly' and not any(f.get(k) is not None for k in bases):
        reasons.append('no matched reference')
    if key in LIMITS and config.get(LIMITS[key]) is None:
        reasons.append(LIMITS[key])
    return reasons
