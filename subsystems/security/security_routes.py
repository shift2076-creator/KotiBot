from flask import g, jsonify, request


PUBLIC_LOGIN_ASSETS = {
    '/static/css/kotibot-icons.css',
    '/static/css/style.css',
    '/static/css/theme-dark.css',
    '/static/img/KotiBot.svg',
}

PUBLIC_LOGIN_ASSET_PREFIXES = (
    '/static/img/favicons/',
)

JOIN_PUBLIC_ASSETS = {
    '/users/kotibot.css', '/users/account-form.js', '/users/vault.js', '/users/complete.js',
    '/users/vault-repair.js',
}

ENROLLMENT_PATHS = {
    '/handshake',
    '/api/handshake',
    '/client-handshake',
}

DEVICE_SIGNED_PATHS = {
    '/telemetry',
    '/upload_frame',
    '/upload_video',
    '/api/key-notifications',
    '/api/notifications/fcm-token',
}

DEVICE_SIGNED_PREFIXES = (
    '/api/camera-talk/client/',
    '/api/voice/client/',
)

# Contact sync apps have no dashboard session; every route here checks the
# caller's own device password (subsystems/contacts/routes.py).
DAV_PREFIX = '/dav/'
DAV_DISCOVERY_PATHS = {'/dav', '/.well-known/carddav'}

# Settings windows and account administration. Everything else a signed-in
# person can reach stays available to the User role. New routes under these
# prefixes are admin-only by default.
ADMIN_PREFIXES = (
    '/users/vault-proxy/',
    '/api/pivault/',
    '/api/jobs',
    '/api/services/manage',
    '/api/invite',
    '/api/bluetooth/',
    '/api/security/dashboard-users',
    '/api/security/device-key',
    '/api/security/revoke-device-key',
    '/api/security/device-enrollment',
    '/api/restart-server',
    '/api/provision-client',
    '/api/remove-client',
    '/api/re-enroll-client',
)

# Inside an admin prefix but needed by any signed-in person.
USER_PATHS = {
    '/api/pivault/certificate/ca.crt',
}

# KotiBot Smart Home Monitor off: cameras, recordings and talk are refused.
MONITOR_PREFIXES = (
    '/video_feed/',
    '/api/video-file/',
    '/api/videos/recordings',
    '/api/preview-viewer',
    '/api/camera-talk/',
    '/api/voice/',
    '/api/tapo/camera-hls/',
)

# KotiBot Smart Home Controls off: nothing that changes the home is accepted.
CONTROL_PREFIXES = (
    '/api/tapo/',
    '/api/matter/',
    '/api/client-command',
    '/api/client-metadata',
    '/api/system-arm',
    '/api/routes',
    '/api/automation',
    '/api/test-sound',
    '/api/recalibrate',
    '/api/environment/settings',
)

# Posts under those prefixes that only read or refresh what is shown.
CONTROL_READ_PATHS = {
    '/api/tapo/refresh',
    '/api/tapo/energy/refresh',
    '/api/matter/inspect',
    '/api/matter/read',
    '/api/matter/snapshot',
    '/api/matter/sync',
}

UNSAFE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}

LOGIN_BODY_LIMIT = 16 * 1024
JSON_BODY_LIMIT = 1024 * 1024
FRAME_BODY_LIMIT = 8 * 1024 * 1024
VIDEO_BODY_LIMIT = 64 * 1024 * 1024
DAV_BODY_LIMIT = 8 * 1024 * 1024
# Exported contacts carry photos, so one import can be far larger than a request of JSON.
CONTACTS_IMPORT_PATH = '/api/contacts/import'
CONTACTS_IMPORT_BODY_LIMIT = 32 * 1024 * 1024
# A video is uploaded in pieces of at most 8 MiB, under Cloudflare's per-request cap.
VIDEO_CHUNK_PREFIX = '/api/videos/uploads/'
VIDEO_CHUNK_BODY_LIMIT = 8 * 1024 * 1024


def normalized_method(method):
    method = str(method or '').upper()
    return 'GET' if method == 'HEAD' else method


def request_policy(method, path):
    method = normalized_method(method)
    path = str(path or '')

    if method == 'GET' and path == '/':
        # GET / is a server-side dispatcher. It renders either login.html or
        # index.html after checking the dashboard session.
        return 'public'

    if method == 'POST' and path == '/login':
        return 'public'

    # A person who is joining has no KotiBot session yet: they download KotiBot Key and the page
    # asks whether a new Key phone has registered (a count only).
    if method == 'GET' and path in ('/get-key-client-app', '/api/join/key-count'):
        return 'public'

    # Joining with an invitation: the person has no account yet. The code, the email and the plan token are
    # what is checked, and every attempt is rate limited by device.
    if path in ('/join', '/join/plan') and method in ('GET', 'POST'):
        return 'public'

    if method == 'GET' and (path in JOIN_PUBLIC_ASSETS or path.startswith('/users/app-icons/')):
        return 'public'

    # Sign in with Pocket ID: the handlers check the state, nonce and account themselves.
    if method == 'GET' and path in ('/auth/pocket-id/start', '/auth/pocket-id/callback'):
        return 'public'

    # Steam's sign-in answer comes back from another site, so the session cookie (SameSite=Strict) is not sent.
    # The handler needs the state it issued, the short-lived cookie set with it, and Steam's own confirmation.
    if method == 'GET' and path == '/api/steam/return':
        return 'public'

    # The Navidrome and Calibre-Web gate: these only ever answer for the person Pocket ID names.
    if method == 'GET' and path.startswith('/auth/gate/'):
        return 'public'

    if method == 'GET' and (
        path in PUBLIC_LOGIN_ASSETS
        or any(path.startswith(prefix) for prefix in PUBLIC_LOGIN_ASSET_PREFIXES)
    ):
        return 'public'

    if method == 'POST' and path in ENROLLMENT_PATHS:
        return 'enrollment'

    if path.startswith(DAV_PREFIX) or path in DAV_DISCOVERY_PATHS:
        return 'dav'

    if (
        path in DEVICE_SIGNED_PATHS
        or any(path.startswith(prefix) for prefix in DEVICE_SIGNED_PREFIXES)
    ):
        return 'device'

    if path not in USER_PATHS and any(
        path == prefix.rstrip('/') or path.startswith(prefix)
        for prefix in ADMIN_PREFIXES
    ):
        return 'admin'

    # Every route not explicitly identified above is authenticated dashboard
    # traffic. New routes therefore fail closed without another allowlist edit.
    return 'dashboard'


def home_area(method, path):
    """The KotiBot page a signed-in request belongs to, or None."""
    path = str(path or '')

    if path.startswith(MONITOR_PREFIXES):
        return 'monitor'

    if path == '/api/contacts' or path.startswith('/api/contacts/'):
        return 'contacts'

    if (
        normalized_method(method) in UNSAFE_METHODS
        and path not in CONTROL_READ_PATHS
        and path.startswith(CONTROL_PREFIXES)
    ):
        return 'controls'

    return None


def request_body_limit(path):
    if path == '/login':
        return LOGIN_BODY_LIMIT

    if path == '/upload_frame':
        return FRAME_BODY_LIMIT

    if path == '/upload_video':
        return VIDEO_BODY_LIMIT

    if path.startswith(DAV_PREFIX):
        return DAV_BODY_LIMIT

    if path == CONTACTS_IMPORT_PATH:
        return CONTACTS_IMPORT_BODY_LIMIT

    if path.startswith(VIDEO_CHUNK_PREFIX):
        return VIDEO_CHUNK_BODY_LIMIT

    if request.is_json:
        return JSON_BODY_LIMIT

    return 0


def validate_security_routes(app):
    seen = set()

    for rule in app.url_map.iter_rules():
        for method in rule.methods - {'HEAD', 'OPTIONS'}:
            key = (rule.rule, method)

            if key in seen:
                raise RuntimeError(
                    f'Duplicate Flask route registration: {method} {rule.rule}'
                )

            seen.add(key)

    if ('/', 'POST') in seen:
        raise RuntimeError(
            'POST / must not be a device-handshake alias'
        )

    required = {
        ('/', 'GET'),
        ('/login', 'POST'),
        ('/api/status', 'GET'),
        ('/api/status/stream', 'GET'),
        ('/upload_video', 'POST'),
        ('/api/automation-routes', 'GET'),
        ('/api/notifications/fcm-token', 'POST'),
    }

    missing = required - seen
    if missing:
        formatted = ', '.join(
            f'{method} {path}' for path, method in sorted(missing)
        )
        raise RuntimeError(f'Missing expected security-audited routes: {formatted}')

    app.config['KOTIBOT_ROUTE_SECURITY_POLICY'] = {
        f'{method} {path}': request_policy(method, path)
        for path, method in sorted(seen)
    }


def register_security_routes(app, context):
    security = context['security']

    @app.before_request
    def security_gate():
        limit = request_body_limit(request.path)

        if limit:
            # Flask 3.1 enforces this while the handler reads the stream,
            # including requests without a trustworthy Content-Length.
            request.max_content_length = limit

        content_length = request.content_length

        if (
            limit
            and content_length is not None
            and content_length > limit
        ):
            return jsonify({
                'ok': False,
                'error': 'request_too_large',
            }), 413

        policy = request_policy(request.method, request.path)

        if policy == 'public':
            if request.method in UNSAFE_METHODS:
                return security.require_same_origin()

            return None

        if policy == 'enrollment':
            return None

        if policy == 'dav':
            # Password-checked by the route; requests carrying an Origin are refused there.
            return None

        if policy == 'device':
            deviceID = str(
                request.headers.get('X-Device-ID') or ''
            ).strip()

            if not deviceID:
                return jsonify({
                    'ok': False,
                    'error': 'missing_deviceID',
                }), 400

            if request.is_json:
                data = request.get_json(silent=True) or {}
                body_deviceID = str(
                    data.get('deviceID')
                    or data.get('deviceId')
                    or ''
                ).strip()

                if body_deviceID and body_deviceID != deviceID:
                    return jsonify({
                        'ok': False,
                        'error': 'device_identity_mismatch',
                    }), 403

            blocked = security.require_device_signature(deviceID)
            if blocked:
                return blocked

            # Signed handlers can consume the identity established by the
            # security boundary rather than trusting another body field.
            g.kotibot_device_id = deviceID
            return None

        if policy == 'admin':
            blocked = security.require_admin()
        else:
            blocked = security.require_dashboard()
            area = home_area(request.method, request.path)

            if not blocked and area:
                blocked = security.require_home_area(area)

        if blocked:
            return blocked

        if request.method in UNSAFE_METHODS:
            return security.require_same_origin()

        return None

    return {
        'security_gate': security_gate,
    }
