"""Prepare one Bilibili part or a time window for Codex Video Understanding."""
import argparse
from http.client import HTTPSConnection
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
sys.path.insert(0, str(HOME / "tools" / "bilibili-video-understanding"))
import imageio_ffmpeg
import yt_dlp


def resolve(source):
    if re.fullmatch(r"BV[0-9A-Za-z]{10}", source):
        source = f"https://www.bilibili.com/video/{source}"
    url = urlsplit(source)
    if url.scheme in ("http", "https") and url.netloc.lower() == "b23.tv":
        if not re.fullmatch(r"/[a-zA-Z0-9_-]+/?", url.path):
            raise ValueError("Invalid b23.tv share link")
        conn = HTTPSConnection("b23.tv", timeout=15)
        try:
            conn.request("GET", url.path, headers={"User-Agent": "Mozilla/5.0"})
            response = conn.getresponse()
            if response.status not in (301, 302, 303, 307, 308):
                raise ValueError("Cannot resolve share link. Use a full Bilibili URL.")
            url = urlsplit(response.getheader("Location") or "")
        finally:
            conn.close()
    if url.scheme not in ("http", "https") or url.netloc.lower() not in (
        "www.bilibili.com", "bilibili.com", "m.bilibili.com"
    ):
        raise ValueError("Expected a BV identifier or a bilibili.com/video/ URL")
    match = re.fullmatch(r"/video/(BV[0-9A-Za-z]{10}|av[0-9]+)/?", url.path)
    parts = parse_qs(url.query, keep_blank_values=True).get("p", ["1"])
    if not match or len(parts) != 1 or not re.fullmatch("[1-9][0-9]*", parts[0]):
        raise ValueError("Invalid video ID or part number")
    video, part = match[1], int(parts[0])
    if part > 1:
        # Some player responses fall back to P1 for a nonexistent part.
        query = f"bvid={video}" if video.startswith("BV") else f"aid={video[2:]}"
        req = Request("https://api.bilibili.com/x/player/pagelist?" + query,
                      headers={"Referer": "https://www.bilibili.com/", "User-Agent": "Mozilla/5.0"})
        with urlopen(req, timeout=15) as response:
            pages = json.load(response)
        if pages.get("code") != 0 or not pages.get("data"):
            raise ValueError("Cannot verify available parts")
        if not any(item["page"] == part for item in pages["data"]):
            raise ValueError(f"No P{part} in this video")
    return f"https://www.bilibili.com/video/{video}/?p={part}"


def format_selector(height):
    # Apply the cap to every fallback, including single-stream and silent videos.
    cap = f"[height<={height}][ext=mp4]"
    return (f"bv{cap}[vcodec^=avc1]+ba[ext=m4a]/bv{cap}+ba[ext=m4a]/"
            f"b{cap}/bv{cap}")


def download(url, folder, ffmpeg, height):
    options = {
        "noplaylist": True, "quiet": True, "noprogress": True, "cachedir": False,
        "socket_timeout": 25, "retries": 3, "ffmpeg_location": ffmpeg,
        "format": format_selector(height),
        "merge_output_format": "mp4", "outtmpl": str(folder / "source.%(ext)s"),
        "windowsfilenames": True, "updatetime": False,
        "match_filter": lambda info, *, incomplete: (
            "Interactive or playlist videos are not supported"
            if info.get("_type") in ("playlist", "multi_video") else None),
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
    media = folder / "source.mp4"
    if not media.is_file() or not media.stat().st_size or not info or info.get("entries"):
        raise RuntimeError("Could not prepare a single MP4 for the selected part")
    return media, {key: info.get(key) for key in ("id", "title", "duration", "width", "height", "fps")}


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Bilibili URL, BV ID, or local MP4 for clipping")
    parser.add_argument("--output", type=Path, help="Keep MP4 here. Existing files are never overwritten.")
    parser.add_argument("--start", type=float, default=0, help="Start in seconds")
    parser.add_argument("--end", type=float, help="Exclusive end in seconds")
    parser.add_argument("--max-height", type=int, default=720, help="Download height limit (default 720)")
    args = parser.parse_args()
    if args.max_height <= 0:
        parser.error("Expected a positive height")
    if not math.isfinite(args.start) or args.start < 0 or (args.end is not None and
            (not math.isfinite(args.end) or args.end <= args.start)):
        parser.error("Expected 0 <= start < end")
    return args


def main():
    args = parse_args()
    clip = bool(args.start or args.end is not None)
    local = args.source.lower().endswith(".mp4") and "://" not in args.source
    if local and (not clip or not Path(args.source).is_file()):
        raise ValueError("Local input requires an existing MP4 and a time window")
    url = None if local else resolve(args.source)
    target = (args.output or Path("work") / f"bili-{uuid4().hex}.mp4").absolute()
    if target.suffix.lower() != ".mp4" or os.path.lexists(target):
        raise ValueError("Output must be a new .mp4 path")
    target.parent.mkdir(exist_ok=True, parents=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".bili-") as tmp:
        folder = Path(tmp)
        if local:
            source, info = Path(args.source).resolve(), {}
        else:
            source, info = download(url, folder, ffmpeg, args.max_height)
        result = source
        if clip:
            result = folder / "clip.mp4"
            limit = ["-t", str(args.end - args.start)] if args.end is not None else []
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-abort_on", "empty_output",
                            "-ss", str(args.start), "-i", str(source), *limit,
                            "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-c:a", "aac",
                            "-movflags", "+faststart", str(result)], check=True)
        if os.name == "nt":
            result.rename(target)  # Windows refuses replacement.
        else:
            os.link(result, target)
    print(json.dumps({"path": str(target), "temporary": args.output is None,
                      "offset_seconds": args.start, "url": url, "original": info}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, yt_dlp.utils.DownloadError,
            subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
