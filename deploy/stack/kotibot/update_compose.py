#!/usr/bin/env python3
"""Bring the live compose file's kotibot service up to a KotiBot image tag.

The installer does not carry deploy/stack/docker-compose.yml, so this is the one place the by-hand edits live:
the image tag, the environment entries and the volume mounts the KotiBot features need. It edits the
kotibot service, the published ports its Home cards need and the mounts it shares with other services, adds only what is missing, and can be run again safely.

    python3 update_compose.py /home/snx/pi-services/docker-compose.yml 78bd1c602b79
"""
import os
import re
import sys

# KotiBot's whole folder (state, credentials, chip-tool, certificate, jobs, logs, tunnel token) lives on the SSD.
OLD_HOME = '/srv/pi-server/config/kotibot'
NEW_HOME = '/srv/disk1/kotibot'
# Values already in a live compose file that carry the old product name. The data folders are renamed by KotiBot
# itself at start; the certificate is written under its new name by the installer, so run that first.
RENAMED = (
    ('/opt/pivault-pki/pivault-root.crt', '/opt/kotibot-pki/kotibot-root.crt'),
    (':/opt/pivault-pki:ro', ':/opt/kotibot-pki:ro'),
    ('/data/pivault-admin', '/data/kotibot-admin'),
    ('/data/pivault-clients', '/data/kotibot-clients'),
)

ENVIRONMENT = [
    ('KOTIBOT_PIVAULT_ROOT_CERT', '/opt/kotibot-pki/kotibot-root.crt'),
    ('KOTIBOT_SITE_SETTINGS', '/site/site-settings.json'),
    ('KOTIBOT_PIVAULT_NOTIFICATIONS', '/notifications'),
    ('KOTIBOT_PIVAULT_ADMIN_DIR', '/data/kotibot-admin'),
    ('KOTIBOT_PIVAULT_CLIENTS', '/data/kotibot-clients'),
    # Joining and Add User: the app keys the installer wrote (read-only) and the folder for invitations.
    ('KOTIBOT_PEOPLE_CONFIG', '/people/native.json'),
    ('KOTIBOT_PEOPLE_FOLDER', '/data/kotibot-people'),
    ('KOTIBOT_JOIN_ORIGIN', 'https://192.168.4.90:8449'),
    ('KOTIBOT_MEDIA_DIR', '/media'),
    ('KOTIBOT_JOBS_DIR', '/jobs'),
    ('KOTIBOT_STATUS_STREAM_LIMIT', '8'),
    ('KOTIBOT_LOG_DIR', '/logs'),
    # Soundboard output: the host's PipeWire (PulseAudio protocol) through a socket made for KotiBot.
    ('KOTIBOT_SOUND_OUTPUT', 'pulse'),
    ('PULSE_SERVER', 'unix:/audio/native'),
    # Home page Library card.
    ('KOTIBOT_CALIBRE_URL', 'http://172.18.0.1:8083'),
    # Home page Arcade card.
    ('KOTIBOT_ARCADE_URL', 'http://172.18.0.1:8001'),
    # Home page Jukebox card (Navidrome answers under its base path, /music).
    ('KOTIBOT_JUKEBOX_URL', 'http://172.18.0.1:4533'),
    # Home page Photo Album card.
    ('KOTIBOT_PHOTOS_URL', 'http://172.18.0.1:8002'),
    # Search page Wiki results (Kiwix answers under its base path, /wiki).
    ('KOTIBOT_WIKI_URL', 'http://172.18.0.1:8004'),
    # Videos page: each pair is "folder in KotiBot=the same folder in Jellyfin". New folders go under the second.
    ('KOTIBOT_VIDEO_ROOTS', '/library/videos=/media/videos,/library/folders=/media/folders'),
    # Videos page Sync to folder: Syncthing's web address, on the Compose bridge only. Its API key is the credential syncthing-api-key.
    ('KOTIBOT_SYNCTHING_URL', 'http://172.18.0.1:8384'),
]
# Mounts another service needs for a KotiBot feature.
SHARED = [
    # Folders added on the Videos page. Create the host folder first, owned by uid 1000.
    ('jellyfin', '/srv/disk3/video-folders:/media/folders:ro'),
]
# Ports other services publish on the Compose bridge gateway only, for the KotiBot container on the host network.
PUBLISHED = [
    ('calibre-web', '172.18.0.1:8083:8083'),
    ('arcade', '172.18.0.1:8001:8000'),
    ('navidrome', '172.18.0.1:4533:4533'),
    ('lychee', '172.18.0.1:8002:8000'),
    ('kiwix', '172.18.0.1:8004:8080'),
]
VOLUMES = [
    NEW_HOME + '/pki:/opt/kotibot-pki:ro',
    '/srv/pi-server/config/site:/site',
    '/srv/pi-server/config/notifications:/notifications',
    # The app admin keys, written by the installer (root:snx, mode 640). KotiBot makes people's accounts with them.
    '/srv/pi-server/config/users/native.json:/people/native.json:ro',
    # Per-person Music folders (only used when Navidrome's private root is set). The folder exists on the Pi.
    '/srv/disk3/music-private:/music-private',
    # Recordings go to the data disk, not the SD card. The folder must exist and belong to uid 1000.
    '/srv/disk3/kotibot-recordings:/media',
    # Job status for Settings, Jobs. KotiBot only reads it. Create the folder first, or Docker creates it owned by root.
    NEW_HOME + '/jobs:/jobs:ro',
    # Pause and resume (.state) and scripts waiting for approval (.pending) are the only writable parts of the jobs folder.
    NEW_HOME + '/jobs/.state:/jobs/.state',
    NEW_HOME + '/jobs/.pending:/jobs/.pending',
    # KotiBot's small application log and the audit, activity and notification logs. Create the folder first.
    NEW_HOME + '/logs:/logs',
    # The sound socket pipewire-pulse creates for KotiBot. Create the folder first.
    NEW_HOME + '/audio:/audio:ro',
    # Videos page: uploads and deletes. Jellyfin mounts both read-only.
    '/srv/disk3/videos:/library/videos',
    '/srv/disk3/video-folders:/library/folders',
]
# Docker's own container log lives on the system card, so it is switched off; the application writes /logs itself.
LOGGING = ['    logging:', '      driver: none']


def service_range(lines):
    start = next((i for i, line in enumerate(lines) if line.rstrip() == '  kotibot:'), None)
    if start is None:
        raise SystemExit('No kotibot service found in the compose file.')
    end = next((i for i in range(start + 1, len(lines)) if re.match(r'  \S', lines[i])), len(lines))
    return start, end


def section_end(lines, start, end, name):
    """Index just after the last entry of a service key such as 'environment:' (4-space indent)."""
    head = next((i for i in range(start, end) if lines[i].rstrip() == '    ' + name + ':'), None)
    if head is None:
        raise SystemExit('The kotibot service has no ' + name + ' section.')
    index = head + 1
    while index < end and (lines[index].startswith('      ') or lines[index].startswith('    - ')):
        index += 1
    return head, index


def publish(lines, service, port):
    """Add one published port to another service, if the file has that service."""
    start = next((i for i, line in enumerate(lines) if line.rstrip() == '  ' + service + ':'), None)
    if start is None:
        return
    end = next((i for i in range(start + 1, len(lines)) if re.match(r'  \S', lines[i])), len(lines))
    if any(line.strip() == '- ' + port for line in lines[start:end]):
        return
    if any(line.rstrip() == '    ports:' for line in lines[start:end]):
        _, stop = section_end(lines, start, end, 'ports')
        lines.insert(stop, '    - ' + port)
    else:
        lines[start + 1:start + 1] = ['    ports:', '    - ' + port]


def mount_into(lines, service, mount):
    """Add one volume to another service, if the file has that service with a volumes list."""
    start = next((i for i, line in enumerate(lines) if line.rstrip() == '  ' + service + ':'), None)
    if start is None:
        return
    end = next((i for i in range(start + 1, len(lines)) if re.match(r'  \S', lines[i])), len(lines))
    if any(line.strip() == '- ' + mount for line in lines[start:end]):
        return
    if any(line.rstrip() == '    volumes:' for line in lines[start:end]):
        _, stop = section_end(lines, start, end, 'volumes')
        lines.insert(stop, '    - ' + mount)


def update(text, tag):
    if not re.fullmatch('[0-9a-f]{12}', tag):
        raise SystemExit('The image tag must be 12 hex characters.')
    # Anything still pointing at the old folder (data, credentials, chip-tool, tunnel token) moves to the SSD copy.
    text = text.replace(OLD_HOME + '/', NEW_HOME + '/')
    for old, new in RENAMED:
        text = text.replace(old, new)
    lines = text.split('\n')
    for service, port in PUBLISHED:
        publish(lines, service, port)
    for service, mount in SHARED:
        mount_into(lines, service, mount)
    start, end = service_range(lines)
    image = next(i for i in range(start, end) if re.match(r'    image: (pivault-)?kotibot:', lines[i]))
    lines[image] = '    image: kotibot:' + tag
    for key, value in ENVIRONMENT:
        start, end = service_range(lines)
        head, stop = section_end(lines, start, end, 'environment')
        if not any(re.match(r'\s+' + key + ':', line) for line in lines[head:stop]):
            lines.insert(stop, '      ' + key + ': ' + value)
    for mount in VOLUMES:
        start, end = service_range(lines)
        head, stop = section_end(lines, start, end, 'volumes')
        if not any(line.strip() == '- ' + mount for line in lines[head:stop]):
            lines.insert(stop, '    - ' + mount)
    start, end = service_range(lines)
    if not any(line.rstrip() == '    logging:' for line in lines[start:end]):
        stop = end
        while stop > start + 1 and not lines[stop - 1].strip():
            stop -= 1
        lines[stop:stop] = LOGGING
    return '\n'.join(lines)


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    path, tag = argv[1], argv[2]
    with open(path) as stream:
        original = stream.read()
    if OLD_HOME + '/' in original and not os.path.isdir(NEW_HOME + '/data'):
        raise SystemExit(NEW_HOME + '/data does not exist: copy ' + OLD_HOME + ' there first (claude/todo.md).')
    changed = update(original, tag)
    if changed != original:
        with open(path, 'w') as stream:
            stream.write(changed)
    print('compose: image ' + tag + ('' if changed != original else ' (already current)'))


if __name__ == '__main__':
    main(sys.argv)
