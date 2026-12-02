import hashlib, json, os, subprocess, threading, time, urllib.parse, urllib.request

UA = "PiVault/1.0 (offline archive)"
ROOT = "/srv/disk3/music"
CAP = 250 * 1024 * 1024
MAX_SCAN = 500
API = "https://commons.wikimedia.org/w/api.php?"
lock = threading.Lock()
state = {"reserved": 0, "done": 0, "failed": 0}

def jget(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())

def digest(path, algo):
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def log(lane, msg):
    with lock:
        print(time.strftime("%H:%M:%S"), lane, msg, flush=True)

def walk_mp3(node, out):
    if isinstance(node, dict):
        if "audio" in str(node.get("mimetype", "")) and str(node.get("url", "")).endswith(".mp3"):
            out.append(node["url"])
        for v in node.values():
            walk_mp3(v, out)
    elif isinstance(node, list):
        for v in node:
            walk_mp3(v, out)

def lane_loc_jukebox():
    rows = json.load(open("/tmp/jukebox-manifest.json"))["rows"]
    for name, _, md5, size, key in rows:
        yield {"dir": "National-Jukebox", "name": name, "url": "https://" + key,
               "algo": "md5", "sum": md5, "size": size}

def lane_ia(collection):
    page = 1
    while True:
        q = urllib.parse.urlencode({"q": "collection:%s AND mediatype:audio" % collection,
                                    "fl[]": "identifier", "rows": 50, "page": page,
                                    "sort[]": "identifier asc", "output": "json"})
        docs = jget("https://archive.org/advancedsearch.php?" + q)["response"]["docs"]
        if not docs:
            return
        for d in docs:
            ident = d["identifier"]
            meta = jget("https://archive.org/metadata/" + urllib.parse.quote(ident))
            mp3 = [f for f in meta.get("files", [])
                   if f.get("name", "").lower().endswith(".mp3") and f.get("md5") and f.get("size")]
            if mp3:
                f = mp3[0]
                yield {"dir": "ia-" + collection, "name": ident + ".mp3",
                       "url": "https://archive.org/download/%s/%s" % (urllib.parse.quote(ident), urllib.parse.quote(f["name"])),
                       "algo": "md5", "sum": f["md5"], "size": int(f["size"])}
        page += 1

def lane_wdl():
    page = 1
    while True:
        res = jget("https://www.loc.gov/audio/?" + urllib.parse.urlencode(
            {"fo": "json", "q": "", "fa": "partof:world digital library", "c": 25, "sp": page}))
        results = res.get("results", [])
        if not results:
            return
        for r in results:
            item_url = str(r.get("url", "")).rstrip("/")
            if not item_url.startswith("https://www.loc.gov/item/"):
                continue
            item = jget(item_url + "/?fo=json")
            found = []
            walk_mp3(item.get("resources", []), found)
            if found:
                ident = item_url.split("/")[-1]
                yield {"dir": "loc-wdl", "name": "wdl-%s.mp3" % ident, "url": found[0],
                       "algo": None, "sum": None, "size": None}
        page += 1

def lane_commons():
    cont = None
    while True:
        params = {"action": "query", "format": "json", "list": "categorymembers",
                  "cmtitle": "Category:Audio files", "cmtype": "file", "cmlimit": 50}
        if cont:
            params["cmcontinue"] = cont
        cm = jget(API + urllib.parse.urlencode(params))
        titles = [m["title"] for m in cm["query"]["categorymembers"]]
        for i in range(0, len(titles), 25):
            info = jget(API + urllib.parse.urlencode({"action": "query", "format": "json",
                        "prop": "imageinfo", "iiprop": "url|size|sha1|extmetadata",
                        "titles": "|".join(titles[i:i + 25])}))
            for p in info.get("query", {}).get("pages", {}).values():
                ii = (p.get("imageinfo") or [{}])[0]
                lic = ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
                title = p.get("title", "")
                if (lic not in ("CC0", "Public domain") or not title.lower().endswith((".ogg", ".flac", ".mp3"))
                        or not ii.get("sha1") or not ii.get("url")):
                    continue
                yield {"dir": "wikimedia-commons", "name": title[5:].replace("/", "_"),
                       "url": ii["url"], "algo": "sha1", "sum": ii["sha1"], "size": int(ii["size"])}
        cont = cm.get("continue", {}).get("cmcontinue")
        if not cont:
            return

def filed():
    # tag.py moves each file to Artist/Album/Title.mp3 and records "lane/name" here; never download those again.
    try:
        return set(json.load(open(os.path.join(ROOT, ".organized.json"))))
    except (OSError, ValueError):
        return set()

FILED = filed()

def process(item):
    d = os.path.join(ROOT, item["dir"])
    path = os.path.join(d, item["name"])
    if os.path.exists(path) or "%s/%s" % (item["dir"], item["name"]) in FILED:
        return 0, "exists"
    os.makedirs(d, exist_ok=True)
    size = item["size"]
    if size is not None:
        with lock:
            if state["reserved"] + size > CAP:
                return 0, "skip-cap"
            state["reserved"] += size
    tmp = path + ".part"
    cmd = ["curl", "-fsSL", "-A", UA, "--retry", "3", "--connect-timeout", "30",
           "--speed-limit", "1024", "--speed-time", "180", "-o", tmp, item["url"]]
    p = subprocess.run(cmd, capture_output=True, text=True)
    ok = p.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0
    if ok and size is not None:
        ok = os.path.getsize(tmp) == size
    if ok and item["algo"]:
        ok = digest(tmp, item["algo"]) == item["sum"]
    if not ok:
        if os.path.exists(tmp):
            os.remove(tmp)
        if size is not None:
            with lock:
                state["reserved"] -= size
        return 0, "FAILED curl=%d %s" % (p.returncode, p.stderr.strip()[:120])
    os.replace(tmp, path)
    actual = os.path.getsize(path)
    if size is None:
        with lock:
            state["reserved"] += actual
    return actual, "ok"

def run_lane(lane, gen):
    scanned = 0
    try:
        for item in gen:
            scanned += 1
            with lock:
                full = state["reserved"] >= CAP
            if full or scanned > MAX_SCAN:
                break
            nbytes, status = process(item)
            if status == "ok":
                with lock:
                    state["done"] += 1
            elif status.startswith("FAILED"):
                with lock:
                    state["failed"] += 1
            if status not in ("exists", "skip-cap"):
                with lock:
                    total = state["reserved"]
                log(lane, "%s %s bytes=%d total=%d" % (status, item["name"], nbytes, total))
    except Exception as e:
        log(lane, "LANE STOPPED %s %s" % (type(e).__name__, str(e)[:200]))
    log(lane, "lane finished, scanned=%d" % scanned)

lanes = [
    ("loc-jukebox", lane_loc_jukebox()),
    ("ia-78rpm", lane_ia("78rpm")),
    ("ia-georgeblood", lane_ia("georgeblood")),
    ("loc-wdl", lane_wdl()),
    ("wikimedia-commons", lane_commons()),
]
threads = [threading.Thread(target=run_lane, args=(n, g)) for n, g in lanes]
for t in threads:
    t.start()
for t in threads:
    t.join()
print("cap bytes:", CAP, "reserved:", state["reserved"], "done:", state["done"], "failed:", state["failed"], flush=True)
