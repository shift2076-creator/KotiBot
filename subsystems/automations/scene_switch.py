"""Automatic Day and Evening scene switching: schedule rules and light commands.

The command builder mirrors the dashboard's own Day/Evening scene logic
(static/js/dashboard-actions.js) so an automatic switch does what tapping the
button does. tests/automations/test_scene_switch_parity.py runs both against
the same home and fails if they drift apart.
"""
import math
import re
from datetime import timedelta

MODES = ('day', 'evening')
SOURCES = ('off', 'time', 'sun')
SUN_EVENTS = {'day': 'sunrise', 'evening': 'sunset'}
DEFAULT_TIMES = {'day': '07:00', 'evening': '18:00'}

# A switch missed by more than this (server off, no sun time yet) is skipped,
# so a restart in the afternoon never replays the morning.
LATE_LIMIT = timedelta(minutes=30)

_TIME = re.compile(r'^([01]\d|2[0-3]):[0-5]\d$')
_PRESET_CHOICES = ('day', 'evening', 'movie', 'nightlight')
_BUILTIN_PRESETS = {
    'day': dict(brightness=90, colorTemperature=3700, whiteSaturation=1),
    'evening': dict(brightness=80, colorTemperature=3200, whiteSaturation=1),
    'movie': dict(brightness=5, colorTemperature=2700, whiteSaturation=5),
    'nightlight': dict(brightness=1, colorTemperature=2700, whiteSaturation=1),
}


def clean_time(value, default=''):
    text = str(value or '').strip()
    return text if _TIME.match(text) else default


def clean_config(value):
    value = value if isinstance(value, dict) else {}
    config = {'overrideNight': value.get('overrideNight') is True}
    last = value.get('lastRun') if isinstance(value.get('lastRun'), dict) else {}

    for mode in MODES:
        item = value.get(mode) if isinstance(value.get(mode), dict) else {}
        source = item.get('source')
        config[mode] = {
            'source': source if source in SOURCES else 'off',
            'time': clean_time(item.get('time'), DEFAULT_TIMES[mode]),
        }

    config['lastRun'] = {mode: str(last[mode]) for mode in MODES if last.get(mode)}
    return config


def scheduled_at(config, mode, now, sun_times):
    """Today's switch moment for mode, or None when off or unknown."""
    item = config[mode]

    if item['source'] == 'time':
        text = item['time']
    elif item['source'] == 'sun':
        text = clean_time((sun_times or {}).get(SUN_EVENTS[mode]))
    else:
        return None

    if not text:
        return None

    return now.replace(hour=int(text[:2]), minute=int(text[3:]), second=0, microsecond=0)


def due_modes(config, now, sun_times):
    """Modes whose time has just arrived and have not been handled today."""
    due = []

    for mode in MODES:
        moment = scheduled_at(config, mode, now, sun_times)

        if moment is None or config['lastRun'].get(mode) == now.date().isoformat():
            continue

        if moment <= now <= moment + LATE_LIMIT:
            due.append((moment, mode))

    return [mode for _, mode in sorted(due)]


def switch_allowed(mode, current_mode, override_night):
    """Away is never changed; Night yields only to a Day switch told to override."""
    current = str(current_mode or '').strip().lower()

    if current == 'away':
        return False

    if current in ('night', 'nightlight'):
        return mode == 'day' and override_night

    return True


# --- Light commands (mirrors the dashboard) -------------------------------

def _first(*values):
    return next((value for value in values if value is not None), None)


def _bool(value):
    if value is True or value is False:
        return value

    clean = str('' if value is None else value).strip().lower()

    if clean in ('true', '1', 'yes', 'on', 'enabled'):
        return True

    if clean in ('false', '0', 'no', 'off', 'disabled'):
        return False

    return None


def _text(value):
    return str('' if value is None else value).strip()


def _is_tapo(client):
    roles = client.get('clientRole')
    roles = roles if isinstance(roles, list) else str(roles or '').split(',')
    return 'TAPO' in [str(role or '').strip().upper() for role in roles]


def _kind(client):
    return str(client.get('tapo_kind') or client.get('tapo_device_type') or '').lower()


def _is_light(client):
    return _is_tapo(client) and bool(
        client.get('tapo_is_bulb') or _kind(client) in ('bulb', 'lightstrip'))


def _supports_preset(client):
    return _is_light(client) and client.get('tapo_supports_brightness') is not False


def _room(client):
    name = next((client.get(key) for key in ('zone_name', 'room', 'room_name', 'zone') if client.get(key)), '')
    return str(name).strip() or 'Unassigned'


def _name(client):
    return str(next((client.get(key) for key in ('clientName', 'tapo_alias', 'name', 'deviceID') if client.get(key)), 'Light'))


def _is_power_client(client):
    if not client.get('provisioned') or not _is_tapo(client):
        return False

    kind = _kind(client)
    supports = _bool(_first(client.get('tapo_supports_power'), client.get('supports_power')))

    if client.get('tapo_dashboard_section') == 'camera' or kind in ('camera', 'vacuum'):
        return False

    if kind in ('bulb', 'lightstrip', 'plug', 'outlet', 'outlet_extender'):
        return supports is not False

    return supports is True


def _room_power(client):
    raw = client.get('tapo_room_power')

    if raw is None or raw == '':
        return _is_light(client)

    return _bool(raw) is True


def expand_extenders(clients):
    """Each outlet of an extender is its own scene target, as on the dashboard."""
    expanded = []

    for client in clients:
        children = client.get('tapo_children')

        if not isinstance(children, list):
            children = client.get('children') if isinstance(client.get('children'), list) else []

        is_extender = str(client.get('tapo_kind') or '').lower() == 'outlet_extender' \
            or client.get('tapo_is_outlet_extender') is True

        if not client.get('provisioned') or not is_extender or not children:
            expanded.append(client)
            continue

        for index, child in enumerate(children):
            if not isinstance(child, dict):
                continue

            child_id = _text(_first(
                child.get('id'), child.get('device_id'), child.get('deviceId'), child.get('child_id'),
                child.get('childId'), child.get('position'), child.get('index'), index + 1))

            if not child_id:
                continue

            words = ' '.join(str(child[key]) for key in
                             ('kind', 'type', 'category', 'component', 'alias', 'nickname', 'name')
                             if child.get(key)).lower()
            is_light = bool(re.search(r'night\s*light|nightlight|\blight\b|\bled\b', words))
            raw_power = _first(child.get('tapo_room_power'), child.get('room_power'),
                               child.get('include_in_room_power'))
            zone = _text(_first(
                client.get('zone_name'), client.get('room'), client.get('room_name'), client.get('zone'),
                child.get('zone_name'), child.get('room'), child.get('room_name'), child.get('zone'), ''))
            expanded.append({
                **client,
                'deviceID': f"{client.get('deviceID')}::{child_id}",
                'clientName': _text(_first(child.get('alias'), child.get('nickname'), child.get('name'), child_id)),
                'zone_name': zone,
                'room': zone,
                'room_name': zone,
                'tapo_kind': 'bulb' if is_light else 'plug',
                'tapo_is_bulb': is_light,
                'tapo_parent_device_id': client.get('deviceID') or '',
                'tapo_child_id': child_id,
                'tapo_child_index': _first(child.get('cli_index'), child.get('index'), index),
                'tapo_child_position': _first(child.get('position'), ''),
                'tapo_children': [],
                'children': [],
                'tapo_room_power': is_light if raw_power is None or raw_power == '' else _bool(raw_power) is True,
                'tapo_supports_power': True,
                'tapo_supports_brightness': False,
                'tapo_supports_color_temp': False,
                'tapo_supports_color': False,
            })

    return expanded


def _profile(value):
    if isinstance(value, dict):
        power = _text(value.get('power'))
        power = power if power in ('off', 'on') else ''
        preset = value.get('preset') if value.get('preset') in _PRESET_CHOICES else ''
        return ('off', '') if power == 'off' else (power, preset)

    clean = _text(value)

    if clean in ('off', 'on'):
        return clean, ''

    return ('', clean) if clean in _PRESET_CHOICES else ('', '')


def _stored_choice(lighting_state, mode, key):
    value = ((lighting_state.get('modeConfig') or {}).get(mode) or {}).get(key)
    return value if isinstance(value, dict) else _text(value)


def _scheme_preset(lighting_state, key, mode):
    for scheme in (lighting_state.get('schemes') or {}).get(key) or []:
        if isinstance(scheme, dict) and scheme.get('mode') == mode:
            return scheme.get('preset') or None

    return None


def _round(value):
    return math.floor(value + .5)


def _white_hue(kelvin):
    clamped = max(2500, min(6500, float(kelvin or 4000)))
    return _round(42 + (210 - 42) * ((clamped - 2500) / 4000))


def _white_saturation(value):
    try:
        parsed = float(1 if value is None else value)
    except (TypeError, ValueError):
        parsed = 1.0

    return max(1, min(10, _round(parsed if math.isfinite(parsed) else 1.0)))


def _preset_commands(client, preset, mode):
    device_id = client.get('deviceID')
    commands = []

    def add(action, value):
        commands.append(dict(deviceID=device_id, action=action, value=value, lightingMode=mode))

    if preset.get('brightness') is not None and client.get('tapo_supports_brightness') is not False:
        add('brightness_no_power', preset['brightness'])

    kelvin = preset.get('colorTemperature')

    if preset.get('hue') is not None and client.get('tapo_supports_color') is not False:
        add('color_no_power', dict(hue=preset['hue'], saturation=preset.get('saturation')))
    elif kelvin is not None and client.get('tapo_supports_color') is not False:
        saturation = _white_saturation(preset.get('whiteSaturation'))
        add('color_no_power', dict(hue=_white_hue(kelvin), saturation=saturation,
                                   colorTemperature=kelvin, whiteSaturation=saturation))
    elif kelvin is not None and client.get('tapo_supports_color_temp') is not False:
        add('color_temperature_no_power', kelvin)

    return commands


def _choice_commands(lighting_state, client, choice, room_preset=None):
    power, preset_name = _profile(choice)

    if power == 'off':
        return [dict(deviceID=client.get('deviceID'), action='off')]

    commands = [dict(deviceID=client.get('deviceID'), action='on')] if power == 'on' else []

    if preset_name and _supports_preset(client):
        preset = (_scheme_preset(lighting_state, f"device:{_text(client.get('deviceID'))}", preset_name)
                  or room_preset or _BUILTIN_PRESETS[preset_name])
        commands.extend(_preset_commands(client, preset, preset_name))

    return commands


def _to_parent(command, client):
    parent = _text(client.get('tapo_parent_device_id'))

    if not parent:
        return command

    child_id = _text(client.get('tapo_child_id'))
    resolved = {**command, 'deviceID': parent}

    if child_id:
        value = command.get('value')
        resolved['action'] = {'on': 'child_on', 'off': 'child_off'}.get(command['action'], command['action'])
        resolved['value'] = {
            **(value if isinstance(value, dict) else {}),
            'child_id': child_id,
            'position': _first(client.get('tapo_child_position'), ''),
            'child_index': _first(client.get('tapo_child_index'), ''),
        }

    return resolved


def scene_commands(client_snapshots, lighting_state, mode):
    """Every command the Day or Evening scene button would send."""
    clients = sorted(
        (c for c in expand_extenders(client_snapshots) if _is_power_client(c) and c.get('deviceID')),
        key=lambda c: (_room(c).casefold(), _name(c).casefold()))
    rooms, singles = {}, []

    for client in clients:
        if _room_power(client):
            rooms.setdefault(_room(client), []).append(client)
        else:
            singles.append(client)

    pairs = []

    for room, members in rooms.items():
        default = mode if any(_supports_preset(c) for c in members) else 'ignore'
        choice = _stored_choice(lighting_state, mode, f'room:{room}') or default
        preset_name = _profile(choice)[1]
        room_preset = None

        if preset_name:
            ids = sorted(_text(c.get('deviceID')) for c in members)
            room_preset = _scheme_preset(lighting_state, f"room:{','.join(ids)}", preset_name)

        for client in members:
            pairs.extend((client, command) for command in
                         _choice_commands(lighting_state, client, choice, room_preset))

    for client in singles:
        default = mode if _supports_preset(client) else 'ignore'
        choice = _stored_choice(lighting_state, mode, f"device:{_text(client.get('deviceID'))}") or default
        pairs.extend((client, command) for command in _choice_commands(lighting_state, client, choice))

    return [_to_parent(command, client) for client, command in pairs]
