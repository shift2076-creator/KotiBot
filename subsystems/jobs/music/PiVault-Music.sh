#!/usr/bin/env bash
# PiVault Music — curated recordings by consequential artists, no genres. Each round downloads up to NIGHTLY_LIMIT new recordings, and stops early when archive.org throttles.
# Downloads use curl from Bash. Python 3 only reads archive.org metadata.
# MP3s are verified against the published size and MD5, never re-encoded or removed.

BASE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/home/snx/pi-services/music"
MUSIC_DISK="/srv/disk3"
MUSIC_ROOT="$MUSIC_DISK/music"
MUSIC_PERCENT=10        # music may use at most this share of the media drive
DISK_LIMIT_PERCENT=90   # shared ceiling with the cinema job; the rest stays free
NIGHTLY_LIMIT=${NIGHTLY_LIMIT:-25}   # new recordings (albums or tracks) per round
export TZ=America/New_York

log() { printf '[%s] %s\n' "$(date '+%F %T %Z')" "$*"; }
die() { log "ERROR: $*" >&2; return 1; }

host_check() {
    (( EUID != 0 )) || { die 'Run as snx, not with sudo.'; return 1; }
    mountpoint -q -- "$MUSIC_DISK" || { die "$MUSIC_DISK is not mounted."; return 1; }
}

catalogue() {
    printf 'PiVault Music — curated public-domain MP3 recordings\n\n'
    while IFS=$'\t' read -r key artist title year id pick rights reason; do
        printf '%s — %s (%s) | %s\n  %s\n  Archive: https://archive.org/details/%s\n  Rights basis: %s\n' \
            "$artist" "$title" "$year" "$pick" "$reason" "$id" "$rights"
    done < <(queue)
}

valid_file() {
    local file=$1 expected=$2 hash=$3 got
    [[ -f "$file" ]] || return 1
    [[ "$(stat -c %s -- "$file")" == "$expected" ]] || return 1
    got=$(md5sum -- "$file") || return 1
    [[ "${got%% *}" == "$hash" ]]
}

# archive.org throttles with HTTP 429 or 503, or by slowing a transfer below the speed floor (curl exit 28).
throttled() { [[ "$1" == 429 || "$1" == 503 || "$2" == 28 ]]; }

transfer() {
    local key=$1 artist=$2 title=$3 year=$4 id=$5 pick=$6 rights=$7
    local metadata="$BASE/state/$key.json" incoming="$MUSIC_ROOT/.pivault-incoming/$key"
    local label folder name path size hash part have remaining=0 music disk used free code rc
    local -a files=()
    if [[ "$year" == - ]]; then label=$title; else label="$title ($year)"; fi
    folder="$MUSIC_ROOT/$artist/$label"
    code=$(curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
        --connect-timeout 15 --max-time 60 --max-filesize 10485760 --write-out '%{http_code}' \
        --output "$metadata" "https://archive.org/metadata/$id"); rc=$?
    if throttled "$code" "$rc"; then log "THROTTLED: archive.org answered $code (curl $rc) for $title."; return 4; fi
    (( rc == 0 )) || { die "Metadata unavailable for $title."; return 1; }
    mapfile -t files < <(python3 "$BASE/music-source.py" select --metadata "$metadata" --pick "$pick") || true
    (( ${#files[@]} > 0 )) || { die "No verifiable MP3 published for $title."; return 1; }
    mkdir -p -- "$incoming" || return 1
    for line in "${files[@]}"; do
        IFS=$'\t' read -r name path size hash <<< "$line"
        part="$incoming/${name##*/}.part"
        have=0
        [[ ! -f "$part" ]] || have=$(stat -c %s -- "$part")
        [[ -f "$folder/${name##*/}" ]] || remaining=$((remaining+size-have))
    done
    music=$(du -sb -- "$MUSIC_ROOT" | awk '{print $1}') || return 1
    read -r disk used free < <(df -B1 --output=size,used,avail -- "$MUSIC_ROOT" | awk 'NR==2') || return 1
    log "Preflight $artist — $label: ${#files[@]} file(s), $(awk -v n="$remaining" 'BEGIN {printf "%.1f MiB",n/1048576}') to fetch."
    if (( (music + remaining) * 100 > disk * MUSIC_PERCENT )); then
        log "CAP: $label would take Music past $MUSIC_PERCENT% of the media drive."
        return 3
    fi
    if (( (used + remaining) * 100 > disk * DISK_LIMIT_PERCENT )); then
        log "CAP: $label would fill the media drive past $DISK_LIMIT_PERCENT%."
        return 3
    fi
    if (( free < remaining + 65536 )); then
        log "SPACE: insufficient free disk space for $label."
        return 3
    fi
    for line in "${files[@]}"; do
        IFS=$'\t' read -r name path size hash <<< "$line"
        part="$incoming/${name##*/}.part"
        if [[ -f "$folder/${name##*/}" ]]; then
            valid_file "$folder/${name##*/}" "$size" "$hash" || { die "Existing file differs; left untouched: $folder/${name##*/}"; return 1; }
            continue
        fi
        have=0
        [[ ! -f "$part" ]] || have=$(stat -c %s -- "$part")
        if (( have > size )); then
            die "Partial file is larger than the published source: $part. It was left untouched."
            return 1
        fi
        if (( have < size )); then
            log "Downloading ${name##*/}."
            code=$(curl --fail --location --show-error --proto '=https' --proto-redir '=https' \
                --connect-timeout 30 --speed-limit 1024 --speed-time 180 \
                --retry 3 --retry-delay 10 --max-filesize "$size" --continue-at - --write-out '%{http_code}' \
                --output "$part" "https://archive.org/download/$id/$path"); rc=$?
            if throttled "$code" "$rc"; then log "THROTTLED: archive.org answered $code (curl $rc) for ${name##*/}; the partial file is kept."; return 4; fi
            (( rc == 0 )) || return 1
        fi
        valid_file "$part" "$size" "$hash" || { die "Verification failed; partial retained for inspection: $part"; return 1; }
    done
    python3 "$BASE/music-source.py" rights --metadata "$metadata" --pick "$pick" --output "$folder/rights" \
        --evidence "$BASE/rights-evidence" --key "$key" --artist "$artist" --title "$title" \
        --year "$year" --archive-id "$id" --rights "$rights" || { die "Cannot preserve rights evidence for $title."; return 1; }
    for line in "${files[@]}"; do
        IFS=$'\t' read -r name path size hash <<< "$line"
        part="$incoming/${name##*/}.part"
        [[ -f "$part" ]] || continue
        mv -n -- "$part" "$folder/${name##*/}" || return 1
        [[ ! -e "$part" ]] || { die "Target appeared during download; left untouched: $folder/${name##*/}"; return 1; }
    done
    rmdir -- "$incoming" 2>/dev/null
    printf '%s\n' "$RUN_DAY" > "$BASE/state/$key.done.tmp" || return 1
    mv -- "$BASE/state/$key.done.tmp" "$BASE/state/$key.done" || return 1
    log "Verified: $artist — $label."
}

run_round() {
    local mode=$1 key artist title year id pick rights reason result
    local failures=0 new=0 pending=0 throttle=0
    host_check || return 1
    mkdir -p -- "$BASE/state" "$MUSIC_ROOT/.pivault-incoming" || return 1
    exec 9>"$BASE/state/run.lock" || return 1
    flock -n 9 || { die 'A music round is already running.'; return 75; }
    RUN_DAY=$(date +%F)
    log "Starting $mode for $RUN_DAY."
    while IFS=$'\t' read -r key artist title year id pick rights reason; do
        [[ ! -f "$BASE/state/$key.done" ]] || continue
        pending=$((pending+1))
        if (( new >= NIGHTLY_LIMIT )); then
            log "Nightly limit of $NIGHTLY_LIMIT reached; the rest wait for the next round."
            break
        fi
        transfer "$key" "$artist" "$title" "$year" "$id" "$pick" "$rights"
        result=$?
        if (( result == 0 )); then
            new=$((new+1))
        elif (( result == 4 )); then
            throttle=1
            log 'Stopping this round: archive.org is throttling. The next round resumes where this one stopped.'
            break
        else
            failures=$((failures+1))
            log "$artist — $title: incomplete; its next attempt will resume the same recording."
        fi
    done < <(queue)
    (( pending > 0 )) || log 'Queue complete: nothing left to download.'
    (( throttle == 0 )) || log 'Round ended early because of throttling.'
    log "Round result: $new new; $failures incomplete."
    (( failures == 0 ))
}

install_music() {
    local service
    host_check || return 1
    mkdir -p -- "$INSTALL_DIR/state" "$INSTALL_DIR/rights-evidence" "$MUSIC_ROOT" || return 1
    if [[ "$BASE/PiVault-Music.sh" != "$INSTALL_DIR/PiVault-Music.sh" ]]; then
        cp -- "${BASH_SOURCE[0]}" "$INSTALL_DIR/PiVault-Music.sh" || return 1
        cp -- "$BASE/music-source.py" "$INSTALL_DIR/music-source.py" || return 1
        cp -a -- "$BASE/rights-evidence/." "$INSTALL_DIR/rights-evidence/" || return 1
    fi
    chmod 700 "$INSTALL_DIR/PiVault-Music.sh" || return 1
    service=$(cat <<'UNIT'
[Unit]
Description=PiVault music downloads
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
User=snx
WorkingDirectory=/home/snx/pi-services/music
Environment=HOME=/home/snx
ExecStart=/usr/bin/bash /home/snx/pi-services/music/PiVault-Music.sh run
TimeoutStartSec=infinity
UNIT
    )
    printf '%s\n' "$service" | sudo tee /etc/systemd/system/pivault-music.service >/dev/null || return 1
    sudo systemctl daemon-reload || return 1
    # Music has no timer of its own: the nightly maintenance job starts pivault-music.service.
    if [[ -f /etc/systemd/system/pivault-music.timer ]]; then
        sudo systemctl disable --now pivault-music.timer || return 1
        sudo rm -f /etc/systemd/system/pivault-music.timer || return 1
        sudo systemctl daemon-reload || return 1
    fi
    log "Installed; Music stops at $MUSIC_PERCENT% of the media drive and the whole media drive at $DISK_LIMIT_PERCENT%. Starting the real first-round test."
    if ! bash "$INSTALL_DIR/PiVault-Music.sh" test; then
        die 'First-round test is incomplete. Music is not added to the nightly job. Fix the reported problem, then rerun install to resume.'
        return 1
    fi
    sudo python3 - <<'PY' || return 1
import json, pathlib
path = pathlib.Path('/srv/pi-server/config/users/maintenance.json')
value = json.loads(path.read_text()) if path.is_file() else {}
value['music_enabled'] = True
path.write_text(json.dumps(value, indent=2) + '\n')
PY
    log 'First-round test passed. Music now runs inside the nightly maintenance job (02:00 America/New_York).'
}

# The fixed, reviewed queue is appended below. No runtime music searches.
# Fields: key, artist, title, year, archive.org identifier, track|album, rights basis, reason.

queue() {
cat <<'PIVAULT_QUEUE'
open-goldberg-variations-2012	Kimiko Ishizaka	The Open Goldberg Variations	2012	The_Open_Goldberg_Variations-11823	album	Performer's CC0 1.0 dedication: http://creativecommons.org/publicdomain/zero/1.0/	Bach's complete Goldberg Variations in a crowd-funded studio recording released to the public domain.
musopen-eroica	Musopen Symphony Orchestra	Beethoven: Symphony No. 3 "Eroica"	-	SymphonyNo.3InEFlatMajorEroicaOp.55	album	Musopen recording commissioned for public-domain release: https://en.wikipedia.org/wiki/Musopen	Beethoven's Eroica, from Musopen's crowd-funded public-domain orchestral recordings.
musopen-beethoven-5-i	Musopen	Beethoven: Symphony No. 5, I. Allegro con brio	-	SymphonyNo.5	track	Musopen performance released to the public domain; archive Public Domain Mark: https://archive.org/details/SymphonyNo.5	The most recognized opening in Western orchestral music.
holiday-wishes-2007	United States Navy Band	Holiday Wishes	2007	HolidayWishes	album	U.S. federal government work (17 U.S.C. 105); archive Public Domain Mark: https://archive.org/details/HolidayWishes	Traditional carols and Bach for the holiday season.
happy-holidays-2002	United States Navy Band	Happy Holidays	2002	HappyHolidays_495	album	U.S. federal government work (17 U.S.C. 105); archive Public Domain Mark: https://archive.org/details/HappyHolidays_495	Christmas and Hanukkah music from the Navy Band.
livery-stable-blues-1917	Original Dixieland Jass Band	Livery Stable Blues	1917	original-dixieland-jass-band-livery-stable-blues-victor-18255-b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	A side of Victor 18255, the first commercially issued jazz record.
crazy-blues-1920	Mamie Smith & Her Jazz Hounds	Crazy Blues	1920	MamieSmithHerJazzHounds	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	The 1920 hit that proved the market for blues records by Black artists; OKeh 4169.
vesti-la-giubba-1907	Enrico Caruso	Vesti la giubba	1907	78_pagliacci-vesti-la-giubba-on-with-the-play_enrico-caruso-ruggiero-leoncavallo_gbia7040707a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Caruso's signature aria from Pagliacci on Victrola 88061.
arkansaw-traveler-1922	Henry C. Gilliland & A. C. (Eck) Robertson	Arkansaw Traveler	1922	Gilliland_and_Robertson-Arkansaw_Traveler	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Twin fiddles from one of the earliest commercial country recordings; Victor 18956.
mabels-dream-1923	King Oliver's Creole Jazz Band	Mabel's Dream	1923	78_mabels-dream_king-olivers-creole-jazz-band-ike-smith-joe-oliver-louis-armstrong-j_gbia0039203a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	New Orleans ensemble jazz with the young Louis Armstrong on second cornet; Paramount 20292.
tiger-rag-1918	Original Dixieland Jazz Band	Tiger Rag	1918	original-dixieland-jazz-band-tiger-rag-victor-18472-b	track	U.S. sound recording published before 1923 (public domain)	An early jazz recording by the Original Dixieland Jazz Band, whose Victor sides helped establish jazz as a commercial form.
swing-low-sweet-chariot-1909	Fisk University Jubilee Quartet	Swing Low, Sweet Chariot	1909	fisk-university-jubilee-quartet-swing-low-sweet-chariot-victor-16453-a	track	U.S. sound recording published before 1923 (public domain)	A spiritual sung by the Fisk Jubilee Singers, whose touring carried Black spirituals to a national audience.
PIVAULT_QUEUE
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    case "${1:-}" in
        install) install_music ;;
        run) run_round nightly ;;
        test) run_round test ;;
        catalogue|list) catalogue ;;
        *)
            printf '%s\n' 'Usage:' \
                '  bash PiVault-Music.sh catalogue      # Read every selection and its rights basis.' \
                '  bash PiVault-Music.sh install        # On pivault: install, test, then schedule.' \
                '  bash ~/pi-services/music/PiVault-Music.sh test  # Resume an incomplete test.'
            ;;
    esac
fi
