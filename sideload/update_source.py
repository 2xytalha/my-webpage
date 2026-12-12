"""Build a shared AltStore Classic / SideStore catalog from registered GitHub releases."""
import hashlib
import json
import pathlib
import plistlib
import re
import subprocess
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
CONFIG = json.loads((ROOT / "apps.json").read_text())
CACHE = ROOT / "asset-cache.json"
previous = json.loads(CACHE.read_text()) if CACHE.exists() else {}
current = {}
source = dict(CONFIG["source"], apps=[], news=[])

def version_key(v):
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        raise ValueError("Unsupported version: " + v)
    return tuple(map(int, v.split(".")))

def fetch_releases(repo):
    data = subprocess.check_output(["gh", "api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"], text=True)
    return [release for page in json.loads(data) for release in page]

def inspect_asset(asset, app, tag):
    key = str(asset["id"])
    fingerprint = [asset["browser_download_url"], asset["size"], asset["updated_at"], asset.get("digest")]
    cached = previous.get(key)
    if cached and cached["fingerprint"] == fingerprint:
        record = cached
    else:
        with tempfile.TemporaryDirectory() as temp:
            path = pathlib.Path(temp) / "app.ipa"
            subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error", "--retry", "3", "--max-time", "180", "--output", str(path), asset["browser_download_url"]], check=True)
            if path.stat().st_size != asset["size"]:
                raise ValueError("Asset size mismatch: " + tag)
            digest = hashlib.file_digest(path.open("rb"), "sha256").hexdigest()
            if asset.get("digest") and asset["digest"] != "sha256:" + digest:
                raise ValueError("Asset digest mismatch: " + tag)
            with zipfile.ZipFile(path) as ipa:
                matches = [p for p in ipa.namelist() if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", p)]
                if len(matches) != 1:
                    raise ValueError("Expected one main app in " + tag)
                info = plistlib.loads(ipa.read(matches[0]))
                if any(p.endswith("/embedded.mobileprovision") for p in ipa.namelist()):
                    raise ValueError("Expected unsigned IPA: " + tag)
                if any(re.search(r"/PlugIns/[^/]+\.appex/Info\.plist$", p) for p in ipa.namelist()):
                    raise ValueError("Extension permissions must be reviewed before publishing: " + tag)
                privacy = {k: v for k, v in info.items() if k.startswith("NS") and k.endswith("UsageDescription") and isinstance(v, str)}
                record = dict(fingerprint=fingerprint, bundle=info["CFBundleIdentifier"], version=info["CFBundleShortVersionString"], build=str(info["CFBundleVersion"]), minimum=info["MinimumOSVersion"], privacy=privacy, sha256=digest)
    if record["bundle"] != app["bundleIdentifier"] or record["version"] != tag.removeprefix("v"):
        raise ValueError("Bundle identifier or version mismatch: " + app["name"] + " " + tag)
    current[key] = record
    return record

seen = set()
for app in CONFIG["apps"]:
    if app["bundleIdentifier"] in seen:
        raise ValueError("Duplicate app bundle identifier")
    seen.add(app["bundleIdentifier"])
    entry = {k: v for k, v in app.items() if k not in ("repository", "minVersion", "includePrereleases", "entitlements", "allowPendingRelease")}
    entry["versions"] = []
    privacy = {}
    releases = fetch_releases(app["repository"])
    eligible = []
    for release in releases:
        tag = release["tag_name"]
        if release["draft"] or (release["prerelease"] and not app["includePrereleases"]):
            continue
        if not re.fullmatch(r"v?\d+\.\d+\.\d+", tag) or version_key(tag.removeprefix("v")) < version_key(app["minVersion"]):
            continue
        eligible.append(release)
    eligible.sort(key=lambda r: version_key(r["tag_name"].removeprefix("v")), reverse=True)
    for release in eligible:
        tag = release["tag_name"]
        candidates = [a for a in release["assets"] if a["name"].lower().endswith(".ipa") and "unsigned" in a["name"].lower() and a["state"] == "uploaded"]
        if not candidates:
            print("Skipping release without an unsigned IPA:", app["name"], tag, flush=True)
            continue
        if len(candidates) != 1:
            raise ValueError("Ambiguous IPA assets for " + app["name"] + " " + tag)
        asset = candidates[0]
        record = inspect_asset(asset, app, tag)
        for k, v in record["privacy"].items():
            privacy.setdefault(k, v)
        notes = release.get("body") or ""
        # A short English summary is sufficient; the full notes are on the release page.
        lines = [line.strip().lstrip("- ").strip() for line in notes.splitlines() if line.startswith("- ")]
        description = " ".join(lines[:3])[:700] or f"{app['name']} {record['version']} — see the GitHub release for details."
        entry["versions"].append(dict(version=record["version"], buildVersion=record["build"], date=release["published_at"], localizedDescription=description, downloadURL=asset["browser_download_url"], size=asset["size"], minOSVersion=record["minimum"]))
        print("Verified:", app["name"], tag, record["bundle"], record["build"], asset["size"], flush=True)
    if not entry["versions"]:
        if app.get("allowPendingRelease", False):
            print("Pending first verified IPA; not published:", app["name"], flush=True)
            continue
        raise ValueError("No verified IPA releases for " + app["name"])
    entry["appPermissions"] = dict(entitlements=app["entitlements"], privacy=privacy)
    source["apps"].append(entry)
    print("Catalog:", app["name"], len(entry["versions"]), "versions; latest", entry["versions"][0]["version"], flush=True)

def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
write_json(ROOT / "source.json", source)
write_json(CACHE, current)
print("Verified source:", len(source["apps"]), "apps", flush=True)
