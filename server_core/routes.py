import json
import os
import subprocess
import sys
from copy import deepcopy
from queue import Queue, Empty
from threading import Timer

from flask import Response, g, jsonify, render_template, request, send_from_directory
from server_core.restart import restart_service
from server_core.state import StateSaveError
from server_core.streaming import StatusStreamSlots
from server_core.themes import load_dashboard_themes

def register_server_routes(app, ctx):
    state_lock = ctx['state_lock']
    sse_listeners = ctx['sse_listeners']
    # Resolve the metadata cleaner while routes are registered. A missing
    # production dependency must stop startup instead of leaving a live Save
    # button that reaches /api/client-metadata and fails later with an HTML 500.
    clean_zone_name = ctx['clean_zone_name']
    status_stream_slots = StatusStreamSlots()
    dashboard_themes = load_dashboard_themes()

    @app.errorhandler(StateSaveError)
    def state_save_failed(_error):
        return jsonify({'ok': False, 'error': 'State could not be saved. Retry the change.'}), 503

    @app.post('/api/client-metadata')
    def api_client_metadata():
        data = request.get_json(silent=True) or {}
        raw_device_ids = data.get(
            'deviceIDs',
            data.get('device_ids', data.get('deviceID', [])),
        )

        if isinstance(raw_device_ids, str):
            raw_device_ids = [raw_device_ids]

        if not isinstance(raw_device_ids, list):
            return jsonify({
                'ok': False,
                'error': 'deviceIDs must be a list',
            }), 400

        # Preserve request order for a deterministic response while removing
        # duplicates. A grouped Matter card submits every endpoint belonging
        # to the physical device through this one server-owned transaction.
        device_ids = list(dict.fromkeys(
            str(device_id or '').strip()
            for device_id in raw_device_ids
            if str(device_id or '').strip()
        ))
        client_name = clean_zone_name(
            data.get('clientName', data.get('newName', ''))
        )
        zone_supplied = 'zoneName' in data or 'zone_name' in data
        zone_name = clean_zone_name(
            data.get('zoneName', data.get('zone_name', ''))
        )

        if not device_ids:
            return jsonify({'ok': False, 'error': 'Missing deviceIDs'}), 400

        if not client_name:
            return jsonify({'ok': False, 'error': 'Missing clientName'}), 400

        with state_lock:
            missing_ids = [
                device_id
                for device_id in device_ids
                if device_id not in ctx['clients']
            ]

            # Validate the complete group before changing anything. Otherwise
            # a disappearing Matter endpoint could leave one physical device
            # with two dashboard names persisted across its endpoint records.
            if missing_ids:
                return jsonify({
                    'ok': False,
                    'error': 'Client not found',
                    'missingDeviceIDs': missing_ids,
                }), 404

            previous_metadata = {}
            for device_id in device_ids:
                client = ctx['clients'][device_id]
                previous_metadata[device_id] = {
                    key: deepcopy(client[key])
                    for key in ('clientName', 'zone_name', 'pending_command')
                    if key in client
                }
                client['clientName'] = client_name

                if zone_supplied:
                    client['zone_name'] = zone_name

                source = str(client.get('source') or '').strip().lower()
                is_android = (
                    source not in {'matter', 'tapo'}
                    and not ctx['client_has_role'](
                        client,
                        ctx['client_role_tapo'],
                    )
                )

                if is_android:
                    # Dashboard identity is durable server state, but Android
                    # also needs the accepted values queued so its local UI can
                    # converge without owning or overwriting that identity.
                    pending = client.setdefault('pending_command', {})
                    pending['clientName'] = client_name

                    if zone_supplied:
                        pending['zoneName'] = zone_name
                        pending['zone_name'] = zone_name

            try:
                ctx['save_state']()
            except StateSaveError:
                for device_id, previous in previous_metadata.items():
                    client = ctx['clients'][device_id]
                    for key in ('clientName', 'zone_name', 'pending_command'):
                        if key in previous:
                            client[key] = previous[key]
                        else:
                            client.pop(key, None)
                raise
            status_payload = ctx['current_status_payload']()

        # save_state owns best-effort publication after accepting persistence.
        status_payload['ok'] = True
        status_payload['updatedDeviceIDs'] = device_ids
        return jsonify(status_payload)

    @app.get('/client-rooms')
    def client_rooms():
        with state_lock:
            return jsonify({
                'ok': True,
                'rooms': ctx['used_room_names']()
            })

    @app.get('/subsystems/<subsystem_name>/static/<path:filename>')
    def subsystem_static(subsystem_name, filename):
        root = ctx['subsystems_dir'] / ctx['clean_filename_part'](subsystem_name) / 'static'
        return send_from_directory(root, filename)

    @app.route('/api/status/stream')
    def status_stream():
        security = ctx['security']
        session_token = request.cookies.get(
            "kotibot_session",
            "",
        )

        def authorized():
            return security.dashboard_token_authorized(
                session_token
            )

        if not authorized():
            return jsonify({'ok': False, 'error': 'Dashboard authorization required'}), 401

        release_slot = status_stream_slots.acquire()
        if release_slot is None:
            response = jsonify({'ok': False, 'error': 'Status stream capacity reached'})
            response.status_code = 503
            response.headers['Retry-After'] = '15'
            response.headers['Cache-Control'] = 'no-store'
            return response

        def stream():
            q = Queue(maxsize=1)
            sse_listeners.append(q)

            try:
                if not authorized():
                    return

                with state_lock:
                    initial_payload = json.dumps(
                        ctx['current_status_payload']()
                    )

                if authorized():
                    yield f"data: {initial_payload}\n\n"

                while authorized():
                    try:
                        data = q.get(timeout=15)

                        # Password changes and logout revoke an already-open
                        # stream before another state payload is released.
                        if not authorized():
                            break

                        yield f"data: {data}\n\n"
                    except Empty:
                        if not authorized():
                            break

                        yield "event: heartbeat\ndata: {}\n\n"
            finally:
                if q in sse_listeners:
                    sse_listeners.remove(q)
                release_slot()

        try:
            response = Response(stream(), mimetype="text/event-stream")
            # Also release when WSGI closes a response before first iteration.
            response.call_on_close(release_slot)
        except BaseException:
            release_slot()
            raise
        response.headers["Cache-Control"] = "no-cache, no-transform"
        response.headers["X-Accel-Buffering"] = "no"
        return response

    @app.route('/api/status')
    def status():
        with state_lock:
            response = jsonify(ctx['current_status_payload']())

        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    @app.route('/api/system-arm', methods=['POST'])
    def api_system_arm():
        d = request.get_json(silent=True) or {}
        requested_state = d.get('armState', d.get('arm_state', d.get('state', d.get('mode'))))

        if requested_state is None:
            armed = bool(int(d.get('armed', 0) or 0))
            arm_state = 'night' if armed else 'day'
        else:
            arm_state = ctx['clean_arm_state'](requested_state)
            armed = arm_state in ('night', 'away')

        with state_lock:
            ctx['set_system_arm_state'](armed, arm_state)

            for c in ctx['clients'].values():
                if not c.get('provisioned') or ctx['client_has_role'](c, ctx['client_role_tapo']):
                    continue

                c['armed'] = 1 if armed else 0
                c['arm_state'] = arm_state
                c['armState'] = arm_state
                pending = c.setdefault('pending_command', {})
                pending['armed'] = 1 if armed else 0
                pending['systemArmed'] = 1 if armed else 0
                pending['armState'] = arm_state
                pending['arm_state'] = arm_state

            ctx['sync_arming_motion_detection']()
            ctx['save_state']()
            status_payload = ctx['current_status_payload']()

        activity_log = app.config.get('KOTIBOT_ACTIVITY_LOG')

        if activity_log is not None and hasattr(activity_log, 'record_state_change'):
            try:
                activity_log.record_state_change(
                    deviceID='dashboard:security',
                    name='Security',
                    kind='system_arm',
                    state=arm_state,
                    status=f'{arm_state.title()} mode',
                    icon='security',
                    accent='purple',
                    source='dashboard',
                    category='users',
                    record_initial=True,
                )
            except Exception:
                app.logger.exception('Dashboard security activity recording failed')

        return jsonify(status_payload)

    @app.get('/')
    def dashboard():
        security = ctx['security']

        if not security.dashboard_authorized():
            errors = {
                'bad': 'Email or password was not accepted.',
                'rate': 'Too many login attempts. Please wait and try again.',
                'setup': 'No dashboard login is configured.',
                'sso': 'Pocket ID sign-in did not work. Use email and password.',
            }
            pocket_id = app.extensions.get('kotibot_pocket_id')

            return render_template(
                'login.html',
                static_version=ctx['static_version'],
                login_configured=security.dashboard_login_configured(),
                pocket_id_login=bool(pocket_id and pocket_id.client()),
                login_error=errors.get(
                    str(request.args.get('login_error') or ''),
                    '',
                ),
            )

        dashboard_bootstrap = {
            'ok': False,
            'dashboard_authenticated': True,
        }
        build_dashboard_bootstrap = ctx.get(
            'build_dashboard_bootstrap'
        )

        if callable(build_dashboard_bootstrap):
            try:
                dashboard_bootstrap = build_dashboard_bootstrap()
            except Exception:
                app.logger.exception(
                    'Dashboard bootstrap failed'
                )

        # The News card's first page rides in the HTML, from the feed cache only.
        news_bootstrap = {'ready': False}
        build_news_bootstrap = app.extensions.get(
            'kotibot_rss_bootstrap'
        )

        if callable(build_news_bootstrap):
            try:
                news_bootstrap = build_news_bootstrap()
            except Exception:
                app.logger.exception(
                    'News bootstrap failed'
                )

        # The Documents card's first page: this user's own, from cache only.
        docs_bootstrap = {'ready': True, 'available': False}
        build_docs_bootstrap = app.extensions.get(
            'kotibot_paperless_bootstrap'
        )

        if callable(build_docs_bootstrap):
            try:
                docs_bootstrap = build_docs_bootstrap()
            except Exception:
                app.logger.exception(
                    'Documents bootstrap failed'
                )

        # The Library card: this user's own, from cache only.
        library_bootstrap = {'ready': True, 'available': False}
        build_library_bootstrap = app.extensions.get(
            'kotibot_calibre_bootstrap'
        )

        if callable(build_library_bootstrap):
            try:
                library_bootstrap = build_library_bootstrap()
            except Exception:
                app.logger.exception(
                    'Library bootstrap failed'
                )

        # The Arcade card: this user's own, from cache only.
        arcade_bootstrap = {'ready': True, 'available': False}
        build_arcade_bootstrap = app.extensions.get(
            'kotibot_arcade_bootstrap'
        )

        if callable(build_arcade_bootstrap):
            try:
                arcade_bootstrap = build_arcade_bootstrap()
            except Exception:
                app.logger.exception(
                    'Arcade bootstrap failed'
                )

        # The Jukebox card: this user's own, from cache only.
        jukebox_bootstrap = {'ready': True, 'available': False}
        build_jukebox_bootstrap = app.extensions.get(
            'kotibot_jukebox_bootstrap'
        )

        if callable(build_jukebox_bootstrap):
            try:
                jukebox_bootstrap = build_jukebox_bootstrap()
            except Exception:
                app.logger.exception(
                    'Jukebox bootstrap failed'
                )

        # The Photo Album card: this user's own, from cache only.
        photos_bootstrap = {'ready': True, 'available': False}
        build_photos_bootstrap = app.extensions.get(
            'kotibot_photos_bootstrap'
        )

        if callable(build_photos_bootstrap):
            try:
                photos_bootstrap = build_photos_bootstrap()
            except Exception:
                app.logger.exception(
                    'Photo Album bootstrap failed'
                )

        home_access = getattr(security, 'dashboard_session_home_access', None)
        smart_home_view = getattr(security, 'dashboard_session_smart_home_view', None)

        home_prefs = getattr(security, 'dashboard_session_home_prefs', None)
        layouts = getattr(security, 'dashboard_session_layouts', None)
        session_role = getattr(security, 'dashboard_session_role', None)

        return render_template(
            'index.html',
            is_admin=bool(session_role) and session_role() == 'admin',
            home_access=home_access() if home_access else {'controls': True, 'monitor': True},
            smart_home_view=smart_home_view() if smart_home_view else 'separate',
            home_prefs=home_prefs() if home_prefs else None,
            dashboard_layouts=layouts() if layouts else None,
            tapo_enabled=ctx['tapo_enabled'],
            static_version=ctx['static_version'],
            dashboard_themes=dashboard_themes,
            dashboard_bootstrap=dashboard_bootstrap,
            news_bootstrap=news_bootstrap,
            docs_bootstrap=docs_bootstrap,
            library_bootstrap=library_bootstrap,
            arcade_bootstrap=arcade_bootstrap,
            jukebox_bootstrap=jukebox_bootstrap,
            photos_bootstrap=photos_bootstrap,
            csp_nonce=g.kotibot_csp_nonce,
        )

    @app.route('/api/restart-server', methods=['POST'])
    def api_restart_server():
        def _restart():
            try:
                restart_service(ctx['base_dir'], ctx['flush_json_writes'])

            except Exception:
                app.logger.exception('Server restart failed')

        Timer(0.5, _restart).start()

        return jsonify({'ok': True, 'message': 'Restarting KotiBot service'})
