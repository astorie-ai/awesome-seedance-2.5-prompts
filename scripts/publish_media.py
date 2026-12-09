"""Upload cleared MP4s to Astorie S3 and update the public media manifest."""
import argparse
import base64
import csv
import hashlib
import json
import re
import subprocess
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BUCKET = "mqg-assets-prod"
REGION = "us-west-2"
PREFIX = "seedance-2.5/"
MEDIA_BASE = "https://s3.astorie.ai/" + PREFIX


def aws(profile, *args, check=True):
    return subprocess.run(
        ["aws", "--profile", profile, "--region", REGION, "--no-cli-pager", "s3api", *args],
        text=True, capture_output=True, check=check,
    )


def checksum(file):
    result = hashlib.sha256()
    with file.open("rb") as content:
        for chunk in iter(lambda: content.read(1024 * 1024), b""):
            result.update(chunk)
    return base64.b64encode(result.digest()).decode("ascii")


def verified_assets(file, known):
    with file.open(encoding="utf-8-sig", newline="") as catalog:
        rows = list(csv.DictReader(catalog))
    current = set()
    for row in rows:
        identifier = row["case_id"].strip()
        if identifier not in known or not re.fullmatch(r"(?:youmind|x):[0-9]+", identifier):
            raise ValueError(f"Unknown case ID: {identifier}")
        number = int(row.get("clip_number") or 1)
        if number < 1:
            raise ValueError(f"Clip number must be positive for {identifier}")
        identity = (identifier, number)
        if identity in current:
            raise ValueError(f"Duplicate case and clip number: {identifier} / {number}")
        current.add(identity)
        if not row["rights_reference"].strip():
            raise ValueError(f"Missing rights reference for {identifier}")
        filename = (file.parent / row["file"]).resolve(strict=True)
        if not filename.is_file() or filename.suffix.lower() != ".mp4":
            raise ValueError(f"Expected an MP4 file for {identifier}")
        info = json.loads(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "json", str(filename)]
        ))
        if not any(stream.get("codec_type") == "video" and stream.get("codec_name") == "h264"
                   for stream in info["streams"]):
            raise ValueError(f"Expected H.264 video for {identifier}")
        yield identifier, number, filename


def publish(profile, filename, key):
    digest = checksum(filename)
    object_key = PREFIX + key
    result = aws(
        profile, "put-object", "--bucket", BUCKET, "--key", object_key,
        "--body", str(filename), "--content-type", "video/mp4",
        "--cache-control", "public, max-age=86400, immutable",
        "--checksum-sha256", digest, "--if-none-match", "*", check=False,
    )
    if result.returncode:
        if "PreconditionFailed" not in result.stderr:
            raise RuntimeError(result.stderr.strip())
        head = aws(profile, "head-object", "--bucket", BUCKET, "--key", object_key,
                   "--checksum-mode", "ENABLED", "--output", "json")
        if json.loads(head.stdout).get("ChecksumSHA256") != digest:
            raise ValueError(f"An object with different bytes already exists at {object_key}")
    request = Request(MEDIA_BASE + key, headers={"Range": "bytes=0-31"})
    try:
        with urlopen(request, timeout=12) as response:
            if response.status != 206 or response.headers.get_content_type() != "video/mp4":
                raise ValueError(f"Unexpected playback response for {key}")
    except URLError as error:
        raise RuntimeError(f"CDN playback check failed for {key}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, help="CSV with case_id, file and rights_reference columns")
    parser.add_argument("--profile", default="astorie")
    args = parser.parse_args()
    data = json.loads((ROOT / "catalog.json").read_text())
    known = {row["id"] for row in data["cases"] + data["historical_references"]}
    clips = list(verified_assets(args.inventory.resolve(), known))
    if not clips:
        raise ValueError("The inventory contains no video rows")
    path = ROOT / "media.json"
    manifest = json.loads(path.read_text())
    if manifest["baseUrl"] != MEDIA_BASE:
        raise ValueError("The manifest points to an unexpected media origin")
    for identifier, number, filename in clips:
        key = f"videos/{identifier.replace(':', '-')}-{number:02}.mp4"
        publish(args.profile, filename, key)
        previous = manifest["cases"].get(identifier)
        existing = previous.get("clips", [previous]) if previous else []
        assets = {clip["key"]: clip for clip in existing}
        assets.setdefault(key, {"key": key})
        manifest["cases"][identifier] = {"clips": [assets[name] for name in sorted(assets)]}
        print(f"Verified {identifier} clip {number}", flush=True)
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    staged.replace(path)


if __name__ == "__main__":
    main()
