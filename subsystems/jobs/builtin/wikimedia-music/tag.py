"""Write artist, title, album and year tags into the recordings the Wikimedia batch downloads, then file them
under music/<Artist>/<Album>/<Title>.mp3.

The batch saves each file under its archive.org identifier or Jukebox number, with no tags, so Navidrome shows
"Unknown Artist". This reads each untagged file's record at archive.org or the Library of Congress and copies
the tags in (audio is copied, not re-encoded), then moves the file. `.organized.json` in the music folder records
every move, so the batch does not download a moved file again, and it feeds the report: for every file, whether its
year is inside the US public domain for sound recordings (published up to `year - 101`; 1925 in 2026).

  python3 tag.py                  tag up to 300 untagged files, write the report
  python3 tag.py --all            no limit (first backfill)
  python3 tag.py --dry-run        fetch and report, change nothing
"""
import argparse, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

UA = "KotiBot/1.0 (offline archive)"
ROOT = "/srv/disk3/music"
REPORT = "/srv/disk3/music-tagging-report.tsv"
LEDGER = ".organized.json"
LIMIT = 300
PAUSE = 0.3
ALBUMS = {
    "ia-78rpm": "78 RPM Records (Internet Archive)",
    "ia-georgeblood": "George Blood 78 RPM (Internet Archive)",
    "National-Jukebox": "National Jukebox (Library of Congress)",
}
NOT_PERFORMERS = ("composer", "lyricist", "author", "arranger", "librettist")


def cutoff_year(now=None):
    """Last publication year whose sound recordings are US public domain (the 1925 recordings arrived in 2026)."""
    return (now or time.localtime().tm_year) - 101


def year_of(value):
    found = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(value or ""))
    return int(found.group(1)) if found else None


def joined(value, sep="; "):
    if isinstance(value, (list, tuple)):
        return sep.join(str(v).strip() for v in value if str(v).strip())
    return str(value).strip() if value else ""


def words(slug):
    return " ".join(w.capitalize() for w in re.split(r"[-_]+", slug) if w)


def from_identifier(ident):
    """Georgeblood identifiers read 78_<title>_<artist>_gbia0123456a; anything else gives only a title."""
    found = re.match(r"^78_([^_]+)(?:_([^_]+))?_gbia\d+[a-z]?$", ident)
    if found:
        return words(found.group(1)), words(found.group(2) or "")
    return words(re.sub(r"^\d+[-_]?", "", ident)) or ident, ""


def natural_name(name):
    """'Caruso, Enrico' -> 'Enrico Caruso'; groups and anything else stay as they are."""
    parts = [p.strip() for p in name.split(",")]
    if len(parts) == 2 and parts[0] and parts[1] and not re.search(r"\d", name):
        return parts[1] + " " + parts[0]
    return name.strip()


def internet_archive_tags(lane, ident, meta):
    record = (meta or {}).get("metadata", {}) or {}
    slug_title, slug_artist = from_identifier(ident)
    return {
        "title": joined(record.get("title")) or slug_title,
        "artist": joined(record.get("creator"), ", ") or slug_artist,
        "album": ALBUMS[lane],
        "date": str(year_of(record.get("date")) or year_of(record.get("year")) or ""),
    }


def jukebox_tags(item):
    item = (item or {}).get("item", {}) or {}
    artists, composers = [], []
    for entry in item.get("contributor_names", []) or []:
        parts = [p.strip() for p in str(entry).split("--")]
        name, role = natural_name(parts[0]), (parts[1].lower() if len(parts) > 1 else "")
        if role in NOT_PERFORMERS:
            composers.append(name)
        elif role != "conductor":
            artists.append(name)
    if not artists:
        artists = composers[:1]
    return {
        "title": joined(item.get("title")),
        "artist": ", ".join(artists),
        "composer": ", ".join(composers),
        "album": ALBUMS["National-Jukebox"],
        "date": str(year_of(item.get("recording_date")) or year_of(item.get("date")) or ""),
    }


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read(4 * 1024 * 1024))


def read_tags(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=title,artist,album,date,year",
                          "-of", "json", path], capture_output=True, text=True)
    try:
        tags = json.loads(out.stdout).get("format", {}).get("tags", {}) or {}
    except ValueError:
        return {}
    return {k.lower(): v for k, v in tags.items()}


def write_tags(path, tags):
    temp = path[:-4] + ".tagging.mp3"
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", path, "-map", "0", "-map_metadata", "0",
               "-c", "copy", "-id3v2_version", "3"]
    for key, value in tags.items():
        if value:
            command += ["-metadata", "%s=%s" % (key, value)]
    result = subprocess.run(command + [temp], capture_output=True, text=True)
    if result.returncode != 0 or not os.path.exists(temp) or os.path.getsize(temp) == 0:
        if os.path.exists(temp):
            os.remove(temp)
        raise RuntimeError("ffmpeg failed: " + result.stderr.strip()[:200])
    os.replace(temp, path)


def clean(text, fallback):
    text = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", str(text or "")).strip(" .")
    return text[:120].strip(" .") or fallback


def destination(root, tags, taken=os.path.exists):
    artist = re.split(r"\s*;\s*", str(tags.get("artist") or ""))[0]
    folder = os.path.join(root, clean(artist, "Unknown Artist"), clean(tags.get("album"), "Unknown Album"))
    name = clean(tags.get("title"), "Untitled")
    path, number = os.path.join(folder, name + ".mp3"), 1
    while taken(path):
        number += 1
        path = os.path.join(folder, "%s (%d).mp3" % (name, number))
    return path


def load_ledger(root):
    try:
        with open(os.path.join(root, LEDGER)) as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_ledger(root, ledger):
    path = os.path.join(root, LEDGER)
    with open(path + ".tmp", "w") as handle:
        json.dump(ledger, handle, indent=0, sort_keys=True)
    os.replace(path + ".tmp", path)


def status_of(year, now=None):
    if year is None:
        return "undated"
    return "public-domain" if year <= cutoff_year(now) else "after-%d" % cutoff_year(now)


def lookup(lane, name, get):
    """Tags for one downloaded file, or None when this lane's names are not understood."""
    if lane in ("ia-78rpm", "ia-georgeblood") and name.lower().endswith(".mp3"):
        ident = name[:-4]
        return internet_archive_tags(lane, ident, get("https://archive.org/metadata/" + urllib.parse.quote(ident)))
    found = re.match(r"^(jukebox-\d+)_\d+\.mp3$", name)
    if lane == "National-Jukebox" and found:
        return jukebox_tags(get("https://www.loc.gov/item/%s/?fo=json" % found.group(1)))
    return None


def files(root):
    for lane in ALBUMS:
        folder = os.path.join(root, lane)
        if os.path.isdir(folder):
            for name in sorted(os.listdir(folder)):
                if name.lower().endswith(".mp3") and ".tagging." not in name:
                    yield lane, name, os.path.join(folder, name)


def main(root=ROOT, report=REPORT, limit=LIMIT, dry_run=False, get=fetch, pause=PAUSE, log=print):
    ledger = load_ledger(root)
    written, moved, unknown, errors, misses = 0, 0, 0, 0, 0
    for lane, name, path in list(files(root)):
        have = read_tags(path)
        if have.get("title") and have.get("artist"):
            album = have.get("album") or ""
            if not album or album.strip().lower() == have["title"].strip().lower():
                album = ALBUMS[lane]  # a single record: group each artist's records in one album folder
            tags = {"title": have["title"], "artist": have["artist"], "album": album,
                    "date": str(year_of(have.get("date") or have.get("year")) or "")}
        else:
            if limit is not None and written >= limit:
                continue
            try:
                tags = lookup(lane, name, get)
            except Exception as error:
                errors += 1
                misses += 1
                log("%s %s: lookup failed: %s" % (lane, name, str(error)[:120]))
                if misses >= 5:
                    log("Five lookups failed in a row; stopping for tonight.")
                    break
                continue
            misses = 0
            if tags is None:
                unknown += 1
                continue
            if not dry_run:
                try:
                    write_tags(path, tags)
                except Exception as error:
                    errors += 1
                    log("%s %s: %s" % (lane, name, error))
                    continue
            written += 1
            time.sleep(pause)
        year = year_of(tags.get("date"))
        target = destination(root, tags)
        log("%s %s -> %s%s" % (lane, name, os.path.relpath(target, root), " (dry run)" if dry_run else ""))
        if not dry_run:
            try:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                os.replace(path, target)
            except OSError as error:
                errors += 1
                log("%s %s: could not move: %s" % (lane, name, error))
                continue
            ledger["%s/%s" % (lane, name)] = {"path": os.path.relpath(target, root), "artist": tags["artist"],
                                              "title": tags["title"], "year": year, "status": status_of(year)}
            save_ledger(root, ledger)
            moved += 1
    if not dry_run:
        with open(report, "w") as handle:
            handle.write("file\tartist\ttitle\tyear\tstatus\n")
            for key in sorted(ledger):
                row = ledger[key]
                handle.write("\t".join(str(row[k] if row[k] is not None else "") for k in
                                       ("path", "artist", "title", "year", "status")) + "\n")
    counts = {}
    for row in ledger.values():
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    log("tagged %d, moved %d, not handled %d, errors %d; all filed files by rights status: %s"
        % (written, moved, unknown, errors, counts))
    return 1 if errors and not (written or moved) else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=ROOT)
    parser.add_argument("--report", default=REPORT)
    parser.add_argument("--all", action="store_true", help="no limit on files tagged this run")
    parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args()
    sys.exit(main(options.root, options.report, None if options.all else LIMIT, options.dry_run))
