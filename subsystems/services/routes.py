"""The Services page: what is running for everyone, changes for an Admin at home.

KotiBot only writes a request; ``services_host.py`` on the Pi checks it again and does the work.
"""
import json
import os
from pathlib import Path
import secrets
import time

from flask import jsonify, request

from subsystems.services import services_host as host

# A request nobody picked up is dropped after this long, so the page cannot stay busy for good.
STALE_SECONDS = 900


def register_services_routes(app, security):
    def folder():
        return Path(os.environ.get('KOTIBOT_JOBS_DIR') or '/nonexistent')

    def published():
        return host.load(folder() / host.STATUS)

    def waiting():
        try:
            return time.time() - (folder() / host.REQUEST).stat().st_mtime < STALE_SECONDS
        except OSError:
            return False

    def at_home():
        # The public address only reads; changing what runs on the Pi is done from the home network.
        return not request.host.split(':')[0].lower().endswith('.app')

    def refused(error, status):
        return jsonify({'ok': False, 'error': error}), status

    def listing():
        status = published()
        running = status.get('services') or {}
        rows = []
        for key, service in host.SERVICES.items():
            seen = running.get(key) or {}
            rows.append({'key': key, 'name': service['name'], 'editable': service['editable'],
                         'sub': seen.get('name') or service['sub'], 'port': seen.get('port') or service['port'],
                         'state': seen.get('state') or ''})
        admin = security.dashboard_session_role() == 'admin'
        ready = bool(running)
        return jsonify({
            'ok': True, 'admin': admin, 'ready': ready, 'home': at_home(),
            'manage': admin and ready and at_home(),
            'busy': waiting() or bool(status.get('busy')),
            'last': {'id': status.get('done') or '', 'ok': bool(status.get('ok')), 'error': status.get('error') or ''},
            'services': rows,
        })

    def ask(operation, key=None, **extra):
        path = folder() / host.REQUEST
        if not published().get('services'):
            return refused('not_set_up', 503)
        if waiting():
            return refused('busy', 409)
        number = secrets.token_hex(8)
        try:
            path.unlink(missing_ok=True)
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            with os.fdopen(handle, 'w') as stream:
                json.dump({'id': number, 'op': operation, 'service': key, **extra}, stream)
        except OSError:
            return refused('not_set_up', 503)
        return jsonify({'ok': True, 'id': number}), 202

    @app.get('/api/services')
    def services_list():
        return listing()

    @app.post('/api/services/manage')
    def services_refresh():
        return ask('status') if at_home() else refused('home_only', 403)

    @app.post('/api/services/manage/<key>')
    def services_change(key):
        if not at_home():
            return refused('home_only', 403)
        if key not in host.SERVICES:
            return refused('unknown_service', 404)
        data = request.get_json(silent=True) or {}
        operation = data.get('op')
        if operation in ('on', 'off'):
            extra = {}
        elif operation == 'edit':
            chosen = {other: {'name': row.get('name'), 'port': row.get('port')}
                      for other, row in (published().get('services') or {}).items()}
            try:
                name, port = host.validate_edit(chosen, key, data.get('name'), data.get('port'))
            except host.Refused as problem:
                return refused(str(problem), 400)
            extra = {'name': name, 'port': port}
        else:
            return refused('unknown_request', 400)
        security.audit('service_change_asked', status=202, email=security.dashboard_session_email(),
                       service=key, operation=operation)
        return ask(operation, key, **extra)
