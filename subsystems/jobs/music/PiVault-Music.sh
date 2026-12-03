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
    printf '%s\n' "$service" | sudo tee /etc/systemd/system/kotibot-music.service >/dev/null || return 1
    sudo systemctl daemon-reload || return 1
    # Music has no timer of its own: the nightly maintenance job starts kotibot-music.service.
    if [[ -f /etc/systemd/system/kotibot-music.timer ]]; then
        sudo systemctl disable --now kotibot-music.timer || return 1
        sudo rm -f /etc/systemd/system/kotibot-music.timer || return 1
        sudo systemctl daemon-reload || return 1
    fi
    log "Installed; Music stops at $MUSIC_PERCENT% of the media drive and the whole media drive at $DISK_LIMIT_PERCENT%. Starting the real first-round test."
    if ! bash "$INSTALL_DIR/PiVault-Music.sh" test; then
        die 'First-round test is incomplete. The nightly job will still try it. Fix the reported problem, then rerun install to resume.'
        return 1
    fi
    log 'First-round test passed. The nightly maintenance job starts this service (02:00 America/New_York).'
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
yellow-dog-blues-1925	Bessie Smith	Yellow Dog Blues	1925	78_yellow-dog-blues_bessie-smith-hendersons-hot-six_gbia0464774a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Bessie Smith.
those-dogs-of-mine-1924	Ma Rainey	Those Dogs of Mine	1924	78_those-dogs-of-mine-famous-cornfield-blues_ma-rainey-lovie-austin-and-her-blues_gbia0377247a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Ma Rainey.
counting-blues-1925	Ma Rainey	Counting Blues	1925	78_counting-blues-gertrude-ma-rainey-with-her-georgia-band-louis-armstrong-bust	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Ma Rainey.
mamamita-1924	Jelly Roll Morton	Mamamita	1924	Mamamita	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Jelly Roll Morton.
35th-street-blues-1924	Jelly Roll Morton	35th Street Blues	1924	35th-street-blues	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Jelly Roll Morton.
jazzin-babies-blues-1922	Ethel Waters	Jazzin Babies Blues	1922	78_jazzin-babies-blues_ethel-waters-and-joe-smiths-jazz-masters-richard-jones_gbia0363130a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Ethel Waters.
kind-lovin-blues-1922	Ethel Waters	Kind Lovin Blues	1922	78_kind-lovin-blues_ethel-waters-and-joe-smiths-jazz-masters-waters-mitchell-henders_gbia0363130b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Ethel Waters.
new-york-glide-1921	Ethel Waters	The New York Glide	1921	78_the-new-york-glide_ethel-waters-alburys-blue-and-jazz-seven-tom-delaney_gbia0275389b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Ethel Waters.
dicty-blues-1923	Fletcher Henderson	Dicty Blues	1923	78_dicty-blues_fletcher-henderson-and-his-orchestra-henderson-lyons_gbia0399956a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Fletcher Henderson.
do-doodle-oom-1923	Fletcher Henderson	Do Doodle Oom	1923	78_do-doodle-oom_fletcher-henderson-and-his-orchestra-grainger-henderson_gbia0399956b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Fletcher Henderson.
meanest-kind-of-blues-1924	Fletcher Henderson	The Meanest Kind of Blues	1924	78_the-meanest-kind-oblues_fletcher-henderson-and-his-orchestra-jackson_gbia0039170b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Fletcher Henderson.
whispering-1920	Paul Whiteman	Whispering	1920	78_whispering_paul-whiteman-and-his-ambassador-orchestra-schonberger_gbia0120433a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Paul Whiteman.
three-oclock-in-the-morning-1923	Paul Whiteman	Three O'Clock in the Morning	1923	78_three-oclock-in-the-morning_paul-whiteman-and-his-orchestra-j-robledo_gbia3033387a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Paul Whiteman.
oh-baby-1924	Wolverine Orchestra	Oh Baby	1924	78_oh-baby_wolverine-orchestra-de-sylva-donaldson_gbia0009180a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Wolverine Orchestra.
copenhagen-1924	Wolverine Orchestra	Copenhagen	1924	78_copenhagen_wolverine-orchestra-davis_gbia0009180b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Wolverine Orchestra.
riverboat-shuffle-1924	Wolverine Orchestra	Riverboat Shuffle	1924	78_riverbeat-shuffle_wolverine-orchestra-carmichael_gbia0009181a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Wolverine Orchestra.
susie-1924	Wolverine Orchestra	Susie	1924	78_susie_wolverine-orchestra-naset-kahn_gbia0009181b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Wolverine Orchestra.
dixie-division-1924	Fiddlin' John Carson	Dixie Division	1924	78_dixie-division_fiddlin-john-carson-and-his-virginia-reelers_gbia0470734a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Fiddlin' John Carson.
keep-my-skillet-good-and-greasy-1924	Uncle Dave Macon	Keep My Skillet Good and Greasy	1924	78_keep-my-skillet-good-and-greasy_uncle-dave-macon-macon_gbia0237943a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Uncle Dave Macon.
papas-billie-goat-1924	Uncle Dave Macon	Papa's Billie Goat	1924	78_papas-billie-goat_uncle-dave-macon-macon_gbia0237943b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Uncle Dave Macon.
wreck-of-the-old-97-1924	Vernon Dalhart	The Wreck of the Southern Old 97	1924	78_the-wreck-of-the-southern-old-97_vernon-dalhart-whitter_gbia0472776b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Vernon Dalhart.
prisoners-song-1925	Vernon Dalhart	The Prisoner's Song	1925	78_prisoners-song_vernon-dalhart-massey_gbia0166170a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Vernon Dalhart.
humours-of-ennistymon-1922	Michael Coleman	The Humours of Ennistymon	1922	78_humorous-of-ennistymon_michael-coleman-j-muller_gbia0369264b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Michael Coleman.
prelude-c-sharp-minor-1921	Sergei Rachmaninoff	Prelude in C-sharp Minor	1921	78_prelude-in-c-sharp-minor_sergei-rachmaninoff_gbia0284165a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Sergei Rachmaninoff.
golliwoggs-cake-walk-1921	Sergei Rachmaninoff	Golliwogg's Cake Walk	1921	78_golliwoggs-cake-walk_sergei-rachmaninoff-claude-a-debussy_gbia0480080a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Sergei Rachmaninoff.
lilacs-1923	Sergei Rachmaninoff	Lilacs	1923	78_lilacs_sergei-rachmaninoff-rachmaninoff_gbia0567843a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Sergei Rachmaninoff.
hungarian-dance-no-1-1920	Jascha Heifetz	Brahms Hungarian Dance No. 1	1920	78_hungarian-dance-no-1_jascha-heifetz-sam-chotzinoff-brahms_gbia0478756a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Jascha Heifetz.
on-wings-of-song-1924	Jascha Heifetz	On Wings of Song	1924	78_on-wings-of-song_jascha-heifetz-mendelssohn_gbia7002933b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Jascha Heifetz.
heifetz-ave-maria-1924	Jascha Heifetz	Ave Maria	1924	78_ave-maria_jascha-heifetz-schubert-wilhelm_gbia7042706a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Jascha Heifetz.
liebeslied-1916	Fritz Kreisler	Liebeslied	1916	78_liebeslied-loves-sorrow_fritz-kreisler-kreisler_gbia7040683b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Fritz Kreisler.
love-nest-1920	Fritz Kreisler	Love Nest	1920	78_love-nest_fritz-kreisler-louis-a-hirsch_gbia0097368a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Fritz Kreisler.
kreisler-brahms-waltz-1921	Fritz Kreisler	Brahms Waltz	1921	78_waltz_fritz-kreisler-brahms-carl-lamson_gbia0010527a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Fritz Kreisler.
hungarian-dance-no-5-1917	Philadelphia Orchestra & Leopold Stokowski	Brahms Hungarian Dance No. 5	1917	78_hungarian-dance-no-5_philadelphia-symphony-orchestra-brahms-leopold-stokowski_gbia0183029a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Philadelphia Orchestra & Leopold Stokowski.
dance-of-the-spirits-1917	Philadelphia Orchestra & Leopold Stokowski	Orpheus - Dance of the Spirits	1917	78_orpheus-ballet-dance-of-the-spirits_philadelphia-symphony-orchestra-leopold-stoko_gbia0520128b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Philadelphia Orchestra & Leopold Stokowski.
marche-slave-1925	Philadelphia Orchestra & Leopold Stokowski	Marche Slave	1925	78_marche-slave_philadelphia-symphony-orchestra-tschaikowsky-leopold-stokowski_gbia0177183a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Philadelphia Orchestra & Leopold Stokowski.
paderewski-etude-g-sharp-minor-1923	Ignace Jan Paderewski	Chopin Etude in G-sharp Minor	1923	78_etude-in-g-sharp-minor_ignace-jan-paderewski-chopin_gbia0178089b	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Ignace Jan Paderewski.
paderewski-spinning-song-1923	Ignace Jan Paderewski	Mendelssohn Spinning Song	1923	78_spinning-song-song-without-words-no-34_ignace-jan-paderewski-mendelssohn_gbia0208451a	track	U.S. sound recording published before 1926: https://www.copyright.gov/music-modernization/pre1972-soundrecordings/	Owner-approved addition (2026-12-03): Ignace Jan Paderewski.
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
