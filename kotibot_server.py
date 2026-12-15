from base64 import b64encode
from pathlib import Path
import socket
import json
import logging
import os
import signal
import secrets
import time
from datetime import datetime, timezone
from threading import RLock, Thread, Event
from queue import Empty, Full
from subsystems.security.security_routes import validate_security_routes

BASE_DIR = Path(__file__).resolve().parent
SUBSYSTEMS_DIR = BASE_DIR / 'subsystems'
AUTOMATIONS_DIR = SUBSYSTEMS_DIR / 'automations'
CLIENT_TAPO_DIR = SUBSYSTEMS_DIR / 'client-tapo'
CLIENT_ANDROID_HOME_DIR = SUBSYSTEMS_DIR / 'client-android-home'
CLIENT_ANDROID_KEY_DIR = SUBSYSTEMS_DIR / 'client-android-key'
NOTIFICATIONS_DIR = SUBSYSTEMS_DIR / 'notifications'
SECURITY_DIR = SUBSYSTEMS_DIR / 'security'
BLUETOOTH_DIR = SUBSYSTEMS_DIR / 'bluetooth'
ENVIRONMENT_DIR = SUBSYSTEMS_DIR / 'environment'
FILE_SERVER_DIR = SUBSYSTEMS_DIR / 'file-server'
DASHBOARD_ICON_DIR = BASE_DIR / 'static' / 'img' / 'dashboard-icons'
DASHBOARD_ICON_CSS_FILE = DASHBOARD_ICON_DIR / 'kotibot-icons.css'
DASHBOARD_THEME_CSS_FILES = {
    'dark': BASE_DIR / 'static' / 'css' / 'theme-dark.css',
    'light': BASE_DIR / 'static' / 'css' / 'theme-light.css',
}
DASHBOARD_STRIPE_IMAGE_FILES = {
    'dark': BASE_DIR / 'static' / 'img' / 'bg_stripe_dark.png',
    'light': BASE_DIR / 'static' / 'img' / 'bg_stripe_light.png',
}

from flask import Flask, Response, request, jsonify, g

from server_core.clients import CLIENT_ROLE_CAM, CLIENT_ROLE_DSS, CLIENT_ROLE_KEY, CLIENT_ROLE_TAPO, CLIENT_ROLE_UNP, build_client_runtime
from server_core.credentials import resolve_credential_file
from server_core.device_credentials import (
    DeviceNotificationCredentialStore,
)
from server_core.integration_credentials import (
    load_integration_credentials,
)
from server_core.io import (
    JsonStateMissingError,
    JsonStateReadError,
    flush_json_writes,
    read_json_object,
    stop_json_writer,
)
from server_core.paths import (
    build_runtime_paths,
    prepare_runtime_directories,
)
from server_core.routes import register_server_routes
from server_core.security_actions import build_security_action_runtime
from server_core.state import build_state_runtime
from server_core.status import build_status_runtime
from server_core.subsystems import build_subsystem_runtime

from subsystems.security.kotibot_security import make_security
from subsystems.notifications.kotibot_push import KotiBotPushQueue

def dashboard_asset_data_uri(path, content_type):
    encoded_data = b64encode(path.read_bytes()).decode('ascii')
    return f'data:{content_type};base64,{encoded_data}'

def load_dashboard_icon_stylesheet():
    stylesheet = DASHBOARD_ICON_CSS_FILE.read_text(encoding='utf-8')

    for svg_path in sorted(DASHBOARD_ICON_DIR.glob('*.svg')):
        stylesheet = stylesheet.replace(
            f'url("./{svg_path.name}")',
            f'url("{dashboard_asset_data_uri(svg_path, "image/svg+xml")}")'
        )

    kotibot_logo_path = DASHBOARD_ICON_DIR.parent / 'KotiBot.svg'
    stylesheet = stylesheet.replace(
        'url("../KotiBot.svg")',
        f'url("{dashboard_asset_data_uri(kotibot_logo_path, "image/svg+xml")}")'
    )

    return stylesheet

def load_dashboard_theme_stylesheets():
    stylesheets = {}

    for theme, stylesheet_path in DASHBOARD_THEME_CSS_FILES.items():
        stripe_path = DASHBOARD_STRIPE_IMAGE_FILES[theme]
        stylesheet = stylesheet_path.read_text(encoding='utf-8')
        stylesheet = stylesheet.replace(
            f'url("/static/img/{stripe_path.name}")',
            f'url("{dashboard_asset_data_uri(stripe_path, "image/png")}")'
        )
        stylesheets[theme] = stylesheet

    return stylesheets

RUNTIME_PATHS = build_runtime_paths(BASE_DIR)
prepare_runtime_directories(RUNTIME_PATHS)

CONTROLLER_APK_DIR = RUNTIME_PATHS.controller_apk_dir
MONITOR_APK_DIR = RUNTIME_PATHS.monitor_apk_dir
TAPO_CONFIG_FILE = RUNTIME_PATHS.tapo_config_file
TAPO_LIGHTING_STATE_FILE = RUNTIME_PATHS.tapo_lighting_state_file

def tapo_config_enabled():
    if str(os.environ.get('KOTIBOT_TAPO_ENABLED', '')).strip().lower() in ('1', 'true', 'yes', 'on'):
        return True

    try:
        data = read_json_object(TAPO_CONFIG_FILE)
    except JsonStateMissingError:
        return False
    except JsonStateReadError:
        return False

    enabled = data.get('enabled')

    if not isinstance(enabled, bool):
        logging.getLogger(__name__).warning(
            'Tapo configuration ignored: enabled must be boolean'
        )
        return False

    return enabled

TAPO_ENABLED = tapo_config_enabled()
TAPO_IMPORT_ERROR = ''
TAPO_ROUTES_LOADED = False

STATE_FILE = RUNTIME_PATHS.server_state_file
SECURITY_ACTIONS_FILE = RUNTIME_PATHS.security_actions_file
ACTIVITY_STATE_FILE = RUNTIME_PATHS.activity_state_file
RSS_STATE_FILE = RUNTIME_PATHS.rss_state_file

# Durable non-secret subsystem state uses the runtime resolver. Protected
# credentials use their dedicated loader as each SEC-004 cutover is verified.
TAPO_DEVICE_STATE_FILE = RUNTIME_PATHS.tapo_device_state_file
TAPO_CAMERA_HLS_DIR = RUNTIME_PATHS.tapo_camera_hls_dir
RECORDING_DIR = RUNTIME_PATHS.recording_dir
VIDEO_TRANSCODE_DIR = RUNTIME_PATHS.video_transcode_dir
MATTER_DEVICE_STATE_FILE = RUNTIME_PATHS.matter_device_state_file
ANDROID_HOME_STATE_FILE = RUNTIME_PATHS.android_home_state_file
ENVIRONMENT_STATE_FILE = RUNTIME_PATHS.environment_state_file
MATTER_CONTROLLER_STATE_FILE = RUNTIME_PATHS.matter_state_file
# PATH-001C.4.4 selects the validated protected Matter storage trees. The
# relocation tool preserves the original worktree trees under protected
# rollback storage before the service is restarted against these paths.
MATTER_CONTROLLER_STORAGE_DIR = RUNTIME_PATHS.matter_controller_storage_dir
MATTER_SUBSCRIPTION_STORAGE_DIR = (
    RUNTIME_PATHS.matter_subscription_storage_dir
)
AUTOMATION_STATE_FILE = RUNTIME_PATHS.automation_state_file
FIREBASE_SERVICE_ACCOUNT_FILE = resolve_credential_file(
    'firebase-service-account.json',
)
NOTIFICATION_QUEUE_FILE = RUNTIME_PATHS.notification_queue_file
LEGACY_NOTIFICATION_QUEUE_FILE = NOTIFICATIONS_DIR / 'notification_queue.jsonl'
SECURITY_STATE_FILE = RUNTIME_PATHS.security_state_file
DEVICE_NOTIFICATION_CREDENTIALS_FILE = (
    RUNTIME_PATHS.device_notification_credentials_file
)
INTEGRATION_CREDENTIALS = load_integration_credentials()
AUTOMATION_TYPE_TAPO_RECHARGE = 'tapo_recharge_android_battery'
AUTOMATION_TYPE_DEVICE_ROUTES = 'device_automations'

# Persistence also takes this lock: both already-locked request handlers and
# event callbacks that save after releasing their mutation lock are supported.
STATE_LOCK = RLock()
CLIENTS = {}
ROUTES = []
ACTIVITY_LOG = None

SYSTEM_ARMED = False
SYSTEM_ARM_STATE = 'day'
SERVER_START_EPOCH = datetime.now(timezone.utc).timestamp()
DEV_STATIC_NO_CACHE = str(
    os.environ.get('KOTIBOT_DEV_STATIC_NO_CACHE', '1')
).strip().lower() in ('1', 'true', 'yes', 'on')

OPEN_ANGLE_THRESHOLD = 15.0
CLOSE_ANGLE_THRESHOLD = 10.0
CALIBRATION_REQUIRED_SAMPLES = 40
SMOOTHING_WINDOW = 24
DOOR_RECALIBRATION_COMMAND_TIMEOUT_SECONDS = 18.0
DOOR_RECALIBRATION_ACTIVE_TIMEOUT_SECONDS = 12.0

STALE_CLIENT_SECONDS = 65.0
MATTER_STALE_CLIENT_SECONDS = 375.0
HEARTBEAT_CHECK_INTERVAL_SECONDS = 30
HEARTBEAT_CHECK_STOP = Event()
PREVIEW_VIEWER_TTL_SECONDS = max(10.0, float(os.environ.get('KOTIBOT_PREVIEW_VIEWER_TTL_SECONDS', '30') or 30))

TAPO_WATCHER_STOP = Event()
MATTER_SYNC_STOP = Event()

def play_wav_file(filename):
    return None

def _schedule_door_sound_repeat(client, filename):
    return None

def _cancel_door_sound_repeat(deviceID):
    return None

def external_ip_check_loop():
    return None

def _cancel_motion_recording_stop(deviceID):
    return None

def fire_door_routes(door_client, output):
    return False

def fire_camera_motion_routes(camera_client, output='motion'):
    return False

def fire_environment_routes(sensor_client, kind, value, previous_value):
    return False

def sync_arming_motion_detection():
    return False

# SSE Broadcasting
SSE_LISTENERS = []

app = Flask(__name__, static_folder='static', template_folder='templates')

app.config.update(
    MAX_CONTENT_LENGTH=64 * 1024 * 1024,
    MAX_FORM_MEMORY_SIZE=2 * 1024 * 1024,
    MAX_FORM_PARTS=32,
)

@app.get('/static/img/dashboard-icons/kotibot-icons.css')
def dashboard_icon_stylesheet():
    return Response(
        load_dashboard_icon_stylesheet(),
        content_type='text/css; charset=utf-8'
    )

@app.get('/static/css/theme-<theme>.css')
def dashboard_theme_stylesheet(theme):
    stylesheet = load_dashboard_theme_stylesheets().get(theme)

    if stylesheet is None:
        return Response(status=404)

    return Response(
        stylesheet,
        content_type='text/css; charset=utf-8'
    )

def _kotibot_should_time_request():
    return (
        request.path == '/' or
        request.path.startswith('/api/') or
        request.path.startswith('/static/') or
        (request.path.startswith('/subsystems/') and '/static/' in request.path)
    )

@app.before_request
def _kotibot_request_timer_start():
    g.kotibot_csp_nonce = secrets.token_urlsafe(18)

    if _kotibot_should_time_request():
        g.kotibot_request_started_at = time.perf_counter()

@app.after_request
def _kotibot_request_timer_finish(response):
    started_at = getattr(g, 'kotibot_request_started_at', None)

    if started_at is not None:
        elapsed_ms = (time.perf_counter() - started_at) * 1000.0
        elapsed_text = f'{elapsed_ms:.1f}'
        response.headers['X-KotiBot-Route-Ms'] = elapsed_text
        response.headers['Server-Timing'] = f'kotibot;dur={elapsed_text}'

    static_asset_request = (
        request.path.startswith('/static/') or
        (request.path.startswith('/subsystems/') and '/static/' in request.path)
    )
    development_asset_request = (
        static_asset_request and
        request.path.lower().endswith(('.js', '.mjs', '.css'))
    )

    csp_nonce = getattr(g, 'kotibot_csp_nonce', '')

    response.headers['Content-Security-Policy'] = '; '.join((
        "default-src 'self'",
        "base-uri 'none'",
        "object-src 'none'",
        "frame-ancestors 'none'",
        "form-action 'self'",
        f"script-src 'self' 'nonce-{csp_nonce}'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "font-src 'self'",
        "connect-src 'self'",
        "media-src 'self' blob:",
        "manifest-src 'self'",
        "worker-src 'self' blob:",
    ))
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Cross-Origin-Opener-Policy'] = 'same-origin'
    response.headers['Cross-Origin-Resource-Policy'] = 'same-origin'
    response.headers['Permissions-Policy'] = (
        'payment=(), usb=(), serial=()'
    )

    if request.is_secure:
        response.headers['Strict-Transport-Security'] = (
            'max-age=31536000; includeSubDomains'
        )

    # HTML, JSON, streams, enrollment responses, and credential responses
    # are sensitive. Only versioned static assets may be cached publicly.
    if not static_asset_request:
        response.headers['Cache-Control'] = (
            'no-store, no-cache, must-revalidate, max-age=0'
        )
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    elif DEV_STATIC_NO_CACHE and development_asset_request:
        response.headers['Cache-Control'] = (
            'no-store, no-cache, must-revalidate, max-age=0'
        )
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    elif request.args.get('v'):
        response.headers['Cache-Control'] = (
            'public, max-age=31536000, immutable'
        )

    return response

DEVICE_NOTIFICATION_CREDENTIALS = DeviceNotificationCredentialStore(
    DEVICE_NOTIFICATION_CREDENTIALS_FILE
)

SECURITY = make_security(
    SECURITY_STATE_FILE.parent,
    audit_file=RUNTIME_PATHS.security_audit_file,
)
SECURITY.init_app(app)

PUSH_QUEUE = KotiBotPushQueue(
    NOTIFICATIONS_DIR,
    queue_file=NOTIFICATION_QUEUE_FILE,
    legacy_queue_file=LEGACY_NOTIFICATION_QUEUE_FILE,
    service_account_file=FIREBASE_SERVICE_ACCOUNT_FILE,
)

def now_local(): return datetime.now().strftime('%Y-%m-%d %H:%M:%S')
def now_epoch(): return datetime.now(timezone.utc).timestamp()

def age_text(epoch_value):
    try:
        epoch = float(epoch_value or 0)
    except:
        epoch = 0

    if epoch <= 0:
        return '—'

    seconds = max(0, int(now_epoch() - epoch))

    if seconds < 2:
        return 'now'
    if seconds < 60:
        return f'{seconds}s ago'
    if seconds < 3600:
        return f'{seconds // 60}m ago'
    if seconds < 86400:
        return f'{seconds // 3600}h ago'

    return f'{seconds // 86400}d ago'

def duration_text(seconds_value):
    try:
        seconds = max(0, int(float(seconds_value or 0)))
    except Exception:
        seconds = 0

    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60

    if days > 0:
        return f'{days}d {hours}h'
    if hours > 0:
        return f'{hours}h {minutes}m'

    return f'{max(1, minutes)}m'

def current_server_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('8.8.8.8', 80))
            ip = s.getsockname()[0]

            if ip and not ip.startswith('127.'):
                return ip
    except Exception:
        pass

    try:
        ip = socket.gethostbyname(socket.gethostname())

        if ip and not ip.startswith('127.'):
            return ip
    except Exception:
        pass

    return '—'

def safe_float(v):
    try: return float(v)
    except: return None

def safe_int(v):
    try: return int(v)
    except: return None

def safe_bool(v, fallback=False):
    if isinstance(v, bool):
        return v

    if isinstance(v, (int, float)):
        return v != 0

    if isinstance(v, str):
        value = v.strip().lower()
        if value in ('1', 'true', 'yes', 'on', 'moving'):
            return True
        if value in ('0', 'false', 'no', 'off', 'placed', ''):
            return False

    return fallback

def clean_filename_part(value):
    safe = ''.join(ch for ch in str(value or '') if ch.isalnum() or ch in ('-', '_', '.'))
    return safe.strip('._')[:80] or 'unknown'

def clean_zone_name(value):
    return " ".join(str(value or "").replace("\r", " ").replace("\n", " ").split())[:40]

def cancel_automation_route_runtime(route):
    cancel_route = app.config.get(
        'KOTIBOT_CANCEL_AUTOMATION_ROUTE_RUNTIME'
    )

    if callable(cancel_route):
        return cancel_route(route)

    return None

_SECURITY_ACTION_RUNTIME = build_security_action_runtime({
    'clients': CLIENTS,
    'routes': ROUTES,
    'client_has_role': lambda client, role: client_has_role(client, role),
    'client_role_cam': CLIENT_ROLE_CAM,
    'client_role_dss': CLIENT_ROLE_DSS,
    'client_role_key': CLIENT_ROLE_KEY,
    'client_role_tapo': CLIENT_ROLE_TAPO,
    'cancel_door_sound_repeat': lambda deviceID: _cancel_door_sound_repeat(deviceID),
    'cancel_route_runtime': cancel_automation_route_runtime,
    'system_arm_state': lambda: SYSTEM_ARM_STATE,
})

clean_arm_state = _SECURITY_ACTION_RUNTIME['clean_arm_state']
set_routes = _SECURITY_ACTION_RUNTIME['set_routes']
prune_routes_for_client_change = _SECURITY_ACTION_RUNTIME['prune_routes_for_client_change']
prune_invalid_routes_for_clients = _SECURITY_ACTION_RUNTIME['prune_invalid_routes_for_clients']
door_sound_repeat_allowed = _SECURITY_ACTION_RUNTIME['door_sound_repeat_allowed']

def set_system_arm_state(armed, arm_state):
    global SYSTEM_ARMED, SYSTEM_ARM_STATE

    SYSTEM_ARMED = bool(armed)
    SYSTEM_ARM_STATE = clean_arm_state(arm_state)
    return SYSTEM_ARMED, SYSTEM_ARM_STATE

_CLIENT_RUNTIME = build_client_runtime({
    'clients': CLIENTS,
    'request_json': lambda: request.get_json(silent=True) or {},
    'request_ip': SECURITY.client_ip,
    'request_header': lambda name: request.headers.get(name, ''),
    'now_epoch': now_epoch,
    'client_role_cam': CLIENT_ROLE_CAM,
    'client_role_dss': CLIENT_ROLE_DSS,
    'client_role_key': CLIENT_ROLE_KEY,
    'client_role_tapo': CLIENT_ROLE_TAPO,
    'client_role_unp': CLIENT_ROLE_UNP,
    'door_recalibration_command_timeout_seconds': DOOR_RECALIBRATION_COMMAND_TIMEOUT_SECONDS,
    'cancel_door_sound_repeat': lambda deviceID: _cancel_door_sound_repeat(deviceID),
    'prune_routes_for_client_change': prune_routes_for_client_change,
    'clean_zone_name': clean_zone_name,
    'system_armed': lambda: SYSTEM_ARMED,
    'android_home_apply_seen_client': lambda: app.config.get('KOTIBOT_ANDROID_HOME_APPLY_SEEN_CLIENT'),
})

client_has_role = _CLIENT_RUNTIME['client_has_role']
normalize_client_roles = _CLIENT_RUNTIME['normalize_client_roles']
android_client_profile = _CLIENT_RUNTIME['android_client_profile']
apply_enabled_roles = _CLIENT_RUNTIME['apply_enabled_roles']
init_client = _CLIENT_RUNTIME['init_client']
get_unprovisioned_client = _CLIENT_RUNTIME['get_unprovisioned_client']
get_clients_for_device = _CLIENT_RUNTIME['get_clients_for_device']
door_recalibration_command_keys = _CLIENT_RUNTIME['door_recalibration_command_keys']
queue_door_recalibration = _CLIENT_RUNTIME['queue_door_recalibration']
register_seen_client = _CLIENT_RUNTIME['register_seen_client']
used_room_names = _CLIENT_RUNTIME['used_room_names']

def client_allows_device_key_handoff(client):
    if (
        not isinstance(client, dict)
        or not client.get('provisioned')
    ):
        return False

    source = str(
        client.get('source')
        or ''
    ).strip().lower()

    if source in {'tapo', 'matter'}:
        return False

    if client_has_role(client, CLIENT_ROLE_TAPO):
        return False

    return any(
        client_has_role(client, role)
        for role in (
            CLIENT_ROLE_CAM,
            CLIENT_ROLE_DSS,
            CLIENT_ROLE_KEY,
        )
    )

@app.post('/api/security/device-key/handoff-stage')
def stage_first_party_device_key_handoffs():
    data = request.get_json(silent=True) or {}
    scope = str(data.get('scope') or '').strip().lower()

    if scope != 'first-party':
        return jsonify({
            'ok': False,
            'error': 'first_party_scope_required',
        }), 400

    with STATE_LOCK:
        device_ids = sorted({
            str(
                client.get('deviceID')
                or deviceID
                or ''
            ).strip()
            for deviceID, client in CLIENTS.items()
            if client_allows_device_key_handoff(client)
            and str(
                client.get('deviceID')
                or deviceID
                or ''
            ).strip()
        })

    result = SECURITY.stage_device_key_handoffs(
        device_ids
    )

    SECURITY.audit(
        'device_key_handoff_staged',
        status=200,
        requested=result['requested'],
        staged=result['staged'],
        already_staged=result['already_staged'],
        skipped_no_active_key=(
            result['skipped_no_active_key']
        ),
        skipped_previous_grace=(
            result['skipped_previous_grace']
        ),
        skipped_ambiguous_pending=(
            result['skipped_ambiguous_pending']
        ),
    )

    # The dashboard receives counts only. Replacement key material is
    # delivered solely through a successfully authenticated device response.
    return jsonify({
        'ok': True,
        'scope': 'first-party',
        'requested': result['requested'],
        'staged': result['staged'],
        'alreadyStaged': result['already_staged'],
        'skippedNoActiveKey': (
            result['skipped_no_active_key']
        ),
        'skippedPreviousGrace': (
            result['skipped_previous_grace']
        ),
        'skippedAmbiguousPending': (
            result['skipped_ambiguous_pending']
        ),
        'skippedInvalid': result['skipped_invalid'],
    })

@app.route('/handshake', methods=['POST'])
@app.route('/api/handshake', methods=['POST'])
@app.route('/client-handshake', methods=['POST'])
def handshake():
    data = request.get_json(silent=True) or {}
    deviceID = SECURITY.normalize_device_id(
        data.get('deviceID')
        or request.headers.get('X-Device-ID')
    )

    if not deviceID:
        return jsonify({
            'ok': False,
            'error': 'invalid_deviceID',
        }), 400

    retry_after = SECURITY.enrollment_rate_limit(deviceID)

    if retry_after:
        response = jsonify({
            'ok': False,
            'error': 'enrollment_rate_limited',
        })
        response.status_code = 429
        response.headers['Retry-After'] = str(retry_after)
        return response

    enrollment_token = str(
        data.get('enrollmentToken')
        or request.headers.get('X-Koti-Enrollment')
        or ''
    )

    with STATE_LOCK:
        existing = CLIENTS.get(deviceID)

        if existing and existing.get('provisioned'):
            issued = None
            handoff = None

            if SECURITY.device_has_key(deviceID):
                request_key_id = str(
                    request.headers.get('X-Koti-Key-ID')
                    or ''
                ).strip()
                signed_with_current = (
                    SECURITY.device_key_is_current(
                        deviceID,
                        request_key_id,
                    )
                )

                blocked = SECURITY.require_device_signature(deviceID)
                if blocked:
                    return blocked

                if signed_with_current:
                    handoff = (
                        SECURITY.device_key_handoff_payload(
                            deviceID
                        )
                    )
            else:
                if not SECURITY.consume_device_enrollment(
                    deviceID,
                    enrollment_token,
                ):
                    return SECURITY.error(
                        'device_enrollment_required',
                        401,
                    )

                # A consumed enrollment token is the explicit credential
                # recovery boundary. Force a replacement even when a revoked
                # current-key record remains in protected security state.
                issued = SECURITY.issue_device_key(
                    deviceID,
                    rotate=True,
                )

            register_seen_client(existing, data, request.path)

            res = snapshot_client(existing)
            res['ok'] = True
            res['serverPort'] = 5000
            res['armed'] = 1 if SYSTEM_ARMED else 0
            res['systemArmed'] = 1 if SYSTEM_ARMED else 0

            if issued:
                res['kotiKeyID'] = issued['keyID']
                res['kotiKeySecret'] = issued['secret']
            elif handoff:
                res.update(handoff)

            pending = dict(existing.get('pending_command', {}))

            if pending:
                if not client_has_role(existing, CLIENT_ROLE_DSS):
                    for key in door_recalibration_command_keys():
                        pending.pop(key, None)

                if pending:
                    res.update(pending)

                    for key in pending:
                        existing.get(
                            'pending_command',
                            {},
                        ).pop(key, None)

                    save_state()

            return jsonify(res)

        c = get_unprovisioned_client(deviceID)
        register_seen_client(c, data, request.path)

        c['clientRole'] = CLIENT_ROLE_UNP
        c['provisioned'] = False
        c['hasDSSHW'] = data.get(
            'hasDSSHW',
            c.get('hasDSSHW'),
        )

        enrollment = SECURITY.begin_device_enrollment(deviceID)

        # A phone that presents the code of an open invitation is approved by that invitation, so nobody
        # has to approve it by hand. It is still a KotiBot Key and still proves its one-time token next.
        invited = SECURITY.claim_invite_phone(data.get('inviteCode')) if data.get('inviteCode') else None

        if invited:
            c['clientRole'] = normalize_client_roles(CLIENT_ROLE_KEY)
            c['zone_name'] = ''
            c['provisioned'] = True
            c['invitedEmail'] = invited
            c.setdefault('pending_command', {})
            SECURITY.audit('device_approved_by_invitation', status=200, deviceID=deviceID)

        save_state()

        # Public enrollment returns only the minimum pairing contract.
        # Home state, client IP, battery, and dashboard metadata stay private.
        res = {
            'ok': True,
            'deviceID': deviceID,
            'clientRole': CLIENT_ROLE_UNP,
            'provisioned': False,
            **enrollment,
        }

        SECURITY.audit(
            'device_enrollment_started',
            status=200,
            deviceID=deviceID,
        )

        return jsonify(res)
@app.route('/provision', methods=['POST'])
@app.route('/api/provision-client', methods=['POST'])
def provision():
    d = request.get_json() or {}
    deviceID = d.get('deviceID')
    if not deviceID: return jsonify({'error': 'Missing deviceID'}), 400

    # Tapo devices are found by the server itself, so no phone ever opens an
    # enrollment for them; only the server's own discovery sets source=tapo.
    with STATE_LOCK:
        existing = CLIENTS.get(deviceID)
        server_detected_tapo = bool(
            isinstance(existing, dict)
            and str(existing.get('source') or '').strip().lower() == 'tapo'
            and not existing.get('provisioned')
        )

    if not server_detected_tapo and not SECURITY.device_enrollment_pending(deviceID):
        return jsonify({
            'ok': False,
            'error': 'device_enrollment_not_pending',
        }), 409
    
    with STATE_LOCK:
        c = get_unprovisioned_client(deviceID)
        c['clientName'] = clean_zone_name(d.get('clientName', c['clientName']))

        roles = normalize_client_roles(d.get('clientRole'))
        if not roles:
            return jsonify({'error': 'Invalid clientRole'}), 400

        client_profile = android_client_profile(c)
        if client_profile['clientClass'] in ('control', 'monitor'):
            roles = list(client_profile['capabilities'])

        zone_name = clean_zone_name(d.get('zoneName', d.get('zone_name', '')))

        if CLIENT_ROLE_KEY not in roles and not zone_name:
            return jsonify({'error': 'Choose a room / zone / area for this client'}), 400

        c['clientRole'] = roles
        c['zone_name'] = '' if CLIENT_ROLE_KEY in roles else zone_name
        c['provisioned'] = True

        pending = c.setdefault('pending_command', {})

        if CLIENT_ROLE_CAM in roles:
            c['motion_detection_enabled'] = False
            pending['motionDetectionEnabled'] = 0
            pending['motion_detection_enabled'] = 0

        # The client must prove possession of its one-time enrollment token
        # before the next handshake releases its first HMAC credential.
        save_state()

    return jsonify({'ok': True})

@app.post('/api/re-enroll-client')
def re_enroll_client():
    data = request.get_json(silent=True) or {}
    deviceID = SECURITY.normalize_device_id(
        data.get('deviceID')
        or data.get('deviceId')
    )

    if not deviceID:
        return jsonify({
            'ok': False,
            'error': 'invalid_deviceID',
        }), 400

    with STATE_LOCK:
        client = CLIENTS.get(deviceID)

        if not client:
            return jsonify({
                'ok': False,
                'error': 'client_not_found',
            }), 404

        if not client.get('provisioned'):
            return jsonify({
                'ok': False,
                'error': 'client_already_unprovisioned',
            }), 409

        client_profile = android_client_profile(client)

        if (
            not client_allows_device_key_handoff(client)
            or client_profile['clientClass'] not in (
                'control',
                'monitor',
            )
        ):
            return jsonify({
                'ok': False,
                'error': 'client_not_reenrollable',
            }), 409

        try:
            has_key = SECURITY.device_has_key(deviceID)
        except Exception:
            SECURITY.audit(
                'device_reenrollment_blocked',
                status=503,
                reason='security_state_unavailable',
            )
            return jsonify({
                'ok': False,
                'error': 'security_state_unavailable',
            }), 503

        if has_key:
            return jsonify({
                'ok': False,
                'error': 'device_key_present',
            }), 409

        # Preserve the client record and its metadata while returning only the
        # authentication state to the explicit one-time enrollment boundary.
        # Cancelling here also lets an authenticated dashboard operator safely
        # restart a stalled pending enrollment: the old one-time token becomes
        # invalid before the app can request and prove a fresh replacement.
        client['detectedRole'] = ','.join(
            client_profile['capabilities']
        )
        client['clientRole'] = CLIENT_ROLE_UNP
        client['provisioned'] = False
        SECURITY.cancel_device_enrollment(deviceID)
        save_state()

    SECURITY.audit(
        'device_reenrollment_prepared',
        status=200,
        client_class=client_profile['clientClass'],
    )

    return jsonify({
        'ok': True,
        'state': 'awaiting_device_handshake',
    })

@app.route('/api/remove-client', methods=['POST'])
def remove_client():
    d = request.get_json(silent=True) or {}
    deviceID = d.get('deviceID')

    if not deviceID:
        return jsonify({'ok': False, 'error': 'Missing deviceID'}), 400

    with STATE_LOCK:
        if deviceID not in CLIENTS:
            return jsonify({'ok': False, 'error': 'Client not found'}), 404

        remove_recharge_automations = app.config.get(
            'KOTIBOT_REMOVE_RECHARGE_AUTOMATIONS_FOR_DEVICE'
        )
        removed_automations = 0

        if callable(remove_recharge_automations):
            removed_automations = remove_recharge_automations(
                deviceID
            )

        SECURITY.revoke_device_key(deviceID)
        SECURITY.cancel_device_enrollment(deviceID)
        DEVICE_NOTIFICATION_CREDENTIALS.remove(deviceID)
        
        CLIENTS.pop(deviceID, None)
        prune_routes_for_client_change(deviceID, remove_all=True)

        save_state()

    return jsonify({
        'ok': True,
        'removedAutomations': removed_automations,
    })

def voice_talk_active_for_target(deviceID):
    active_for_target = app.config.get('KOTIBOT_VOICE_TALK_ACTIVE_FOR_TARGET')

    if not callable(active_for_target):
        return False

    return bool(active_for_target(deviceID))

def broadcast_state():
    """Notifies all SSE listeners that the state has changed."""
    listeners = list(SSE_LISTENERS)

    if not listeners:
        return

    with STATE_LOCK:
        payload = json.dumps(current_status_payload())

    for q in listeners:
        try:
            q.put_nowait(payload)
        except Full:
            try:
                q.get_nowait()
            except Empty:
                pass

            try:
                q.put_nowait(payload)
            except Full:
                pass

_STATE_RUNTIME = build_state_runtime({
    'state_lock': STATE_LOCK,
    'clients': CLIENTS,
    'routes': ROUTES,
    'state_file': STATE_FILE,
    'security_actions_file': SECURITY_ACTIONS_FILE,
    'tapo_device_state_file': TAPO_DEVICE_STATE_FILE,
    'matter_device_state_file': MATTER_DEVICE_STATE_FILE,
    'android_home_state_file': ANDROID_HOME_STATE_FILE,
    'automation_state_file': AUTOMATION_STATE_FILE,
    'automation_type_tapo_recharge': AUTOMATION_TYPE_TAPO_RECHARGE,
    'automation_type_device_routes': AUTOMATION_TYPE_DEVICE_ROUTES,
    'client_role_cam': CLIENT_ROLE_CAM,
    'client_role_dss': CLIENT_ROLE_DSS,
    'client_role_key': CLIENT_ROLE_KEY,
    'client_role_tapo': CLIENT_ROLE_TAPO,
    'open_angle_threshold': OPEN_ANGLE_THRESHOLD,
    'close_angle_threshold': CLOSE_ANGLE_THRESHOLD,
    'broadcast_state': broadcast_state,
    'device_notification_credential': (
        DEVICE_NOTIFICATION_CREDENTIALS.credential
    ),
    'clean_arm_state': clean_arm_state,
    'clean_zone_name': clean_zone_name,
    'client_has_role': client_has_role,
    'init_client': init_client,
    'prune_invalid_routes_for_clients': prune_invalid_routes_for_clients,
    'set_routes': set_routes,
    'set_system_arm_state': set_system_arm_state,
    'system_armed': lambda: SYSTEM_ARMED,
    'system_arm_state': lambda: SYSTEM_ARM_STATE,
})

save_state = _STATE_RUNTIME['save_state']
load_state = _STATE_RUNTIME['load_state']

def _dashboard_security_status_payload():
    try:
        status_rule = next(
            (
                rule for rule in app.url_map.iter_rules()
                if rule.rule == '/api/security/status' and 'GET' in rule.methods
            ),
            None
        )

        if status_rule is not None:
            view = app.view_functions.get(status_rule.endpoint)

            if callable(view):
                result = app.ensure_sync(view)()
                response = result[0] if isinstance(result, tuple) else result

                if isinstance(response, dict):
                    payload = dict(response)
                    payload.setdefault('ok', True)
                    payload['dashboard_authenticated'] = bool(payload.get('dashboard_authenticated'))
                    return payload

                if hasattr(response, 'get_json'):
                    payload = response.get_json(silent=True) or {}

                    if isinstance(payload, dict):
                        payload.setdefault('ok', True)
                        payload['dashboard_authenticated'] = bool(payload.get('dashboard_authenticated'))
                        return payload

        for attr in (
            'dashboard_status',
            'dashboard_session_status',
            'get_dashboard_status',
        ):
            status_fn = getattr(SECURITY, attr, None)

            if callable(status_fn):
                payload = status_fn()

                if isinstance(payload, dict):
                    payload = dict(payload)
                    payload.setdefault('ok', True)
                    payload['dashboard_authenticated'] = bool(payload.get('dashboard_authenticated'))
                    return payload

        for attr in (
            'dashboard_authenticated',
            'is_dashboard_authenticated',
            'is_dashboard_session_authenticated',
            'check_dashboard_session',
        ):
            auth_fn = getattr(SECURITY, attr, None)

            if callable(auth_fn):
                return {
                    'ok': True,
                    'dashboard_authenticated': bool(auth_fn()),
                }
    except Exception:
        app.logger.exception('Dashboard bootstrap authentication failed')

    return {'ok': False, 'dashboard_authenticated': False}

_STATUS_RUNTIME = build_status_runtime({
    'clients': CLIENTS,
    'state_lock': STATE_LOCK,
    'client_role_cam': CLIENT_ROLE_CAM,
    'client_role_dss': CLIENT_ROLE_DSS,
    'client_role_key': CLIENT_ROLE_KEY,
    'client_role_tapo': CLIENT_ROLE_TAPO,
    'client_role_unp': CLIENT_ROLE_UNP,
    'android_client_profile': android_client_profile,
    'device_has_key': SECURITY.device_has_key,
    'preview_viewer_ttl_seconds': PREVIEW_VIEWER_TTL_SECONDS,
    'stale_client_seconds': STALE_CLIENT_SECONDS,
    'matter_stale_client_seconds': MATTER_STALE_CLIENT_SECONDS,
    'server_start_epoch': SERVER_START_EPOCH,
    'age_text': age_text,
    'clean_filename_part': clean_filename_part,
    'clean_zone_name': clean_zone_name,
    'client_has_role': client_has_role,
    'current_server_ip': current_server_ip,
    'duration_text': duration_text,
    'now_epoch': now_epoch,
    'now_local': now_local,
    'voice_talk_active_for_target': voice_talk_active_for_target,
    'system_armed': lambda: SYSTEM_ARMED,
    'system_arm_state': lambda: SYSTEM_ARM_STATE,
    'environment_snapshot': lambda: app.config.get('KOTIBOT_ENVIRONMENT_SNAPSHOT'),
    'tapo_lighting_state_snapshot': lambda: (
        app.config['KOTIBOT_TAPO_LIGHTING_STATE_SNAPSHOT']()
        if callable(app.config.get('KOTIBOT_TAPO_LIGHTING_STATE_SNAPSHOT'))
        else None
    ),
    'matter_settings_snapshot': lambda: (
        app.config['KOTIBOT_MATTER_SETTINGS_SNAPSHOT']()
        if callable(app.config.get('KOTIBOT_MATTER_SETTINGS_SNAPSHOT'))
        else None
    ),
    'dashboard_auth_status': _dashboard_security_status_payload,
})

preview_requested_for_client = _STATUS_RUNTIME['preview_requested_for_client']
_is_client_stale = _STATUS_RUNTIME['is_client_stale']
snapshot_client = _STATUS_RUNTIME['snapshot_client']
client_status_sort_key = _STATUS_RUNTIME['client_status_sort_key']
current_status_payload = _STATUS_RUNTIME['current_status_payload']
build_dashboard_bootstrap = _STATUS_RUNTIME['build_dashboard_bootstrap']

register_server_routes(app, {
    'base_dir': BASE_DIR,
    'security': SECURITY,
    'subsystems_dir': SUBSYSTEMS_DIR,
    'state_lock': STATE_LOCK,
    'sse_listeners': SSE_LISTENERS,
    'current_status_payload': current_status_payload,
    'build_dashboard_bootstrap': build_dashboard_bootstrap,
    'used_room_names': used_room_names,
    'clean_filename_part': clean_filename_part,
    'clean_zone_name': clean_zone_name,
    'tapo_enabled': TAPO_ENABLED,
    'static_version': int(SERVER_START_EPOCH),
    'flush_json_writes': flush_json_writes,
    'clients': CLIENTS,
    'client_has_role': client_has_role,
    'client_role_dss': CLIENT_ROLE_DSS,
    'client_role_tapo': CLIENT_ROLE_TAPO,
    'clean_arm_state': clean_arm_state,
    'set_system_arm_state': set_system_arm_state,
    'cancel_door_sound_repeat': lambda deviceID: _cancel_door_sound_repeat(deviceID),
    'queue_door_recalibration': queue_door_recalibration,
    'save_state': save_state,
    'broadcast_state': broadcast_state,
    'sync_arming_motion_detection': lambda: sync_arming_motion_detection(),
})

def health_check_loop():
    while not HEARTBEAT_CHECK_STOP.wait(HEARTBEAT_CHECK_INTERVAL_SECONDS):
        changed = False
        with STATE_LOCK:
            for c in CLIENTS.values():
                if client_has_role(c, CLIENT_ROLE_TAPO):
                    continue

                if c.get('provisioned') and _is_client_stale(c) and not c.get('needs_heartbeat'):
                    c['needs_heartbeat'] = True; changed = True
        if changed: broadcast_state()

_SUBSYSTEM_RUNTIME = build_subsystem_runtime({
    'app': app,
    'base_dir': BASE_DIR,
    'activity_state_file': ACTIVITY_STATE_FILE,
    'rss_state_file': RSS_STATE_FILE,
    'contacts_database': RUNTIME_PATHS.contacts_database,
    'controller_apk_dir': CONTROLLER_APK_DIR,
    'monitor_apk_dir': MONITOR_APK_DIR,
    'file_server_dir': FILE_SERVER_DIR,
    'environment_dir': ENVIRONMENT_DIR,
    'environment_state_file': ENVIRONMENT_STATE_FILE,
    'matter_controller_state_file': MATTER_CONTROLLER_STATE_FILE,
    'matter_controller_storage_dir': MATTER_CONTROLLER_STORAGE_DIR,
    'matter_subscription_storage_dir': MATTER_SUBSCRIPTION_STORAGE_DIR,
    'client_tapo_dir': CLIENT_TAPO_DIR,
    'client_android_home_dir': CLIENT_ANDROID_HOME_DIR,
    'client_android_key_dir': CLIENT_ANDROID_KEY_DIR,
    'tapo_config_file': TAPO_CONFIG_FILE,
    'tapo_camera_hls_dir': TAPO_CAMERA_HLS_DIR,
    'recording_dir': RECORDING_DIR,
    'video_transcode_dir': VIDEO_TRANSCODE_DIR,
    'automation_state_file': AUTOMATION_STATE_FILE,
    'tapo_lighting_state_file': TAPO_LIGHTING_STATE_FILE,
    'state_lock': STATE_LOCK,
    'clients': CLIENTS,
    'routes': ROUTES,
    'security': SECURITY,
    'push_queue': PUSH_QUEUE,
    'integration_credentials': INTEGRATION_CREDENTIALS,
    'set_device_notification_token': (
        DEVICE_NOTIFICATION_CREDENTIALS.set_token
    ),
    'client_role_cam': CLIENT_ROLE_CAM,
    'client_role_dss': CLIENT_ROLE_DSS,
    'client_role_key': CLIENT_ROLE_KEY,
    'client_role_tapo': CLIENT_ROLE_TAPO,
    'tapo_enabled': lambda: TAPO_ENABLED,
    'tapo_watcher_stop': TAPO_WATCHER_STOP,
    'matter_sync_stop': MATTER_SYNC_STOP,
    'set_routes': set_routes,
    'client_has_role': client_has_role,
    'normalize_client_roles': normalize_client_roles,
    'apply_enabled_roles': apply_enabled_roles,
    'init_client': init_client,
    'get_unprovisioned_client': get_unprovisioned_client,
    'get_clients_for_device': get_clients_for_device,
    'register_seen_client': register_seen_client,
    'queue_door_recalibration': queue_door_recalibration,
    'prune_routes_for_client_change': prune_routes_for_client_change,
    'prune_invalid_routes_for_clients': prune_invalid_routes_for_clients,
    'snapshot_client': snapshot_client,
    'preview_requested_for_client': preview_requested_for_client,
    'is_client_stale': _is_client_stale,
    'door_sound_repeat_allowed': door_sound_repeat_allowed,
    'save_state': save_state,
    'broadcast_state': broadcast_state,
    'clean_zone_name': clean_zone_name,
    'safe_bool': safe_bool,
    'safe_float': safe_float,
    'safe_int': safe_int,
    'request_json': lambda: request.get_json(silent=True) or {},
    'json_dumps': lambda payload: json.dumps(payload),
    'now_epoch': now_epoch,
    'now_local': now_local,
    'system_armed': lambda: SYSTEM_ARMED,
    'system_arm_state': lambda: SYSTEM_ARM_STATE,
    'door_recalibration_command_timeout_seconds': DOOR_RECALIBRATION_COMMAND_TIMEOUT_SECONDS,
    'door_recalibration_active_timeout_seconds': DOOR_RECALIBRATION_ACTIVE_TIMEOUT_SECONDS,
    'play_wav_file': play_wav_file,
    'schedule_door_sound_repeat': _schedule_door_sound_repeat,
    'cancel_door_sound_repeat': _cancel_door_sound_repeat,
    'cancel_motion_recording_stop': _cancel_motion_recording_stop,
    'external_ip_check_loop': external_ip_check_loop,
    'fire_door_routes': fire_door_routes,
    'fire_camera_motion_routes': fire_camera_motion_routes,
    'fire_environment_routes': fire_environment_routes,
    'sync_arming_motion_detection': sync_arming_motion_detection,
    'age_text': age_text,
})

def apply_subsystem_runtime_updates():
    global play_wav_file, _schedule_door_sound_repeat, _cancel_door_sound_repeat, _cancel_motion_recording_stop, external_ip_check_loop, fire_door_routes, fire_camera_motion_routes, fire_environment_routes, sync_arming_motion_detection, ACTIVITY_LOG, TAPO_IMPORT_ERROR, TAPO_ROUTES_LOADED

    runtime = _SUBSYSTEM_RUNTIME['runtime']
    play_wav_file = runtime['play_wav_file']
    _schedule_door_sound_repeat = runtime['schedule_door_sound_repeat']
    _cancel_door_sound_repeat = runtime['cancel_door_sound_repeat']
    _cancel_motion_recording_stop = runtime['cancel_motion_recording_stop']
    external_ip_check_loop = runtime['external_ip_check_loop']
    fire_door_routes = runtime['fire_door_routes']
    fire_camera_motion_routes = runtime['fire_camera_motion_routes']
    fire_environment_routes = runtime['fire_environment_routes']
    sync_arming_motion_detection = runtime['sync_arming_motion_detection']
    ACTIVITY_LOG = runtime['activity_log']
    TAPO_IMPORT_ERROR = runtime['tapo_import_error']
    TAPO_ROUTES_LOADED = runtime['tapo_routes_loaded']

_SUBSYSTEM_RUNTIME['register_core_subsystems']()
apply_subsystem_runtime_updates()
_SUBSYSTEM_RUNTIME['register_enabled_subsystems']()
apply_subsystem_runtime_updates()

# Fail startup on duplicate or structurally invalid route registration.
validate_security_routes(app)

if not load_state():
    raise RuntimeError('KotiBot startup stopped: authoritative server state could not be loaded')
_SUBSYSTEM_RUNTIME['normalize_after_state_load']()

# Remove persisted routes whose source or target no longer exists. This runs
# after all persistent clients have been restored and Tapo clients normalized.
with STATE_LOCK:
    if prune_invalid_routes_for_clients():
        save_state()

sync_arming_motion_detection()

_SUBSYSTEM_RUNTIME['start_registered_subsystem_loops']()
Thread(target=health_check_loop, daemon=True).start()
_SUBSYSTEM_RUNTIME['start_external_ip_loop']()

def _handle_exit_signal(signum, _frame):
    stop_json_writer()
    raise SystemExit(128 + signum)

for _exit_signal in (signal.SIGINT, signal.SIGTERM):
    try:
        signal.signal(_exit_signal, _handle_exit_signal)
    except ValueError:
        pass

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, threaded=True)