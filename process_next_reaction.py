"""Automated public Google Drive (REACTION) -> Polish + Small Logo + Voice CTA Outro -> YouTube (@surajthoughts) + Facebook (SurajSuman)."""
import base64
import datetime
import html as html_lib
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "SUMANKSURAJ1997/suraj")
GH_USER = "SUMANKSURAJ1997"
DRIVE_FOLDER_ID = "1JkB4eXAqUFeA7uynH211UdWsKBVGwFyw"
WEBHOOK_URL = "https://hooks.zapier.com/hooks/catch/29868400/zr8QnecRbpI2gIxD/"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _resolve_asset(name: str) -> str:
    p1 = os.path.join(BASE_DIR, "shared_assets", name)
    p2 = os.path.join(BASE_DIR, name)
    return p1 if os.path.exists(p1) else p2


LOGO2_PATH = _resolve_asset("logo2.png")
LOGO_PATH = _resolve_asset("logo.png")
CTA_AUDIO_PATH = _resolve_asset("cta_outro.mp3")


def with_retry(fn, label: str, attempts: int = 3, base_delay: float = 4.0):
    """Retry transient network/API calls with exponential backoff."""
    last_exc = None
    for idx in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if idx == attempts:
                break
            wait = base_delay * (2 ** (idx - 1))
            print(f"[Retry {idx}/{attempts - 1}] {label} failed ({exc}); waiting {wait:.0f}s...")
            time.sleep(wait)
    raise last_exc


_JUNK_HASHTAG_RE = re.compile(
    r"#(?:sorts|shorts|vairalvideo|viralvideos?|viral|trending|kichen|kitchen|reels|"
    r"fyp|foryou|foryoupage|explore|yt|ytshorts|motivation|mindset|reaction)\b",
    flags=re.I,
)
_VIEW_PREFIX_RE = re.compile(
    r"^\s*[\d.,]+\s*[KMB]?\s+(?:views?|reactions?|likes?|comments?)"
    r"(?:\s*[·•|\-–—:]\s*[\d.,]+\s*[KMB]?\s+(?:views?|reactions?|likes?|comments?))*"
    r"\s*[·•|\-–—:]?\s*",
    flags=re.I,
)


def clean_reaction_title(filename: str) -> str:
    """Sanitize a Drive video filename into a clean YouTube Shorts title."""
    title = html_lib.unescape(str(filename or ""))
    title = re.sub(r"\.(mp4|mov|mkv|webm)$", "", title, flags=re.I)
    title = _VIEW_PREFIX_RE.sub("", title)
    title = re.sub(r"\brecode\s*mind\b", " ", title, flags=re.I)
    title = _JUNK_HASHTAG_RE.sub(" ", title)
    # Strip trailing generic/glued hashtag clusters while keeping genuine title text intact.
    title = re.sub(r"(?:^|\s+)(?:#[A-Za-z0-9_]+)+\s*$", "", title)
    title = re.sub(r"_+", " ", title)
    title = re.sub(r"\s+", " ", title).strip(" \t\r\n-|·•,:;._#")

    if len(re.sub(r"[^A-Za-z0-9\u0900-\u097F]+", "", title)) < 4:
        title = "Daily Mindset & Discipline Truth"

    suffix = " #shorts"
    max_base = 100 - len(suffix)
    if len(title) > max_base:
        trimmed = title[: max_base - 3]
        if " " in trimmed:
            trimmed = trimmed.rsplit(" ", 1)[0]
        title = trimmed.rstrip(" -|·•,:;._") + "..."
    return f"{title}{suffix}"


def gh_env() -> dict[str, str]:
    env = os.environ.copy()
    tok = (env.get("GH_TOKEN") or env.get("GITHUB_TOKEN") or "").strip()
    if not tok:
        tok = subprocess.check_output(["gh", "auth", "token", "--user", GH_USER], text=True).strip()
    env["GH_TOKEN"] = tok
    return env


def gh_put(path: str, content_bytes: bytes, msg: str, env: dict[str, str]) -> None:
    def _do():
        b64 = base64.b64encode(content_bytes).decode()
        chk = subprocess.run(
            ["gh", "api", f"repos/{REPO}/contents/{path}", "--jq", ".sha"],
            text=True,
            capture_output=True,
            env=env,
        )
        body = {"message": msg, "content": b64}
        if chk.returncode == 0 and chk.stdout.strip():
            body["sha"] = chk.stdout.strip()
        subprocess.run(
            ["gh", "api", "-X", "PUT", f"repos/{REPO}/contents/{path}", "--input", "-"],
            input=json.dumps(body),
            text=True,
            check=True,
            env=env,
        )

    with_retry(_do, f"gh_put({path})")


def list_drive_videos() -> list[tuple[str, str]]:
    def _do():
        url = f"https://drive.google.com/embeddedfolderview?id={DRIVE_FOLDER_ID}#list"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        page = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", errors="replace")
        items = re.findall(r'id="entry-([A-Za-z0-9_-]{20,})".*?flip-entry-title">([^<]+)<', page, re.S)
        return [(fid, html_lib.unescape(name).strip()) for fid, name in items if name.lower().endswith(".mp4")]

    return with_retry(_do, "list_drive_videos")


def download_drive_video(fid: str, dest: str) -> None:
    def _do():
        url = f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        if os.path.getsize(dest) < 1024:
            raise RuntimeError("Downloaded file too small or invalid")

    with_retry(_do, f"download_drive_video({fid})")


def probe_video_size(path: str) -> tuple[int, int]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", path],
        text=True,
    ).strip()
    w, h = out.split("x")
    return int(w), int(h)


def render_with_logo_and_cta(raw_mp4: str, polished_mp4: str) -> None:
    w, h = probe_video_size(raw_mp4)
    logo_px = max(48, int(w * 0.24))
    font_sz = max(18, int(w * 0.045))
    fc = (
        f"[0:v]eq=contrast=1.06:saturation=1.12,unsharp=5:5:0.4,setsar=1[v0];"
        f"[1:v][v0]scale2ref=w=iw*0.12:h=ow[logo2_sm][v1];"
        f"[2:v][v1]scale2ref=w=iw*0.12:h=ow[logo_sm][base];"
        f"[base][logo2_sm]overlay=24:24[with_top];"
        f"[with_top][logo_sm]overlay=W-w-24:H-h-24[main_v];"
        f"[0:a]loudnorm=I=-16:TP=-1.5:LRA=11,aformat=sample_rates=44100:channel_layouts=stereo[main_a];"
        f"color=c=#0f172a:s={w}x{h}:d=3.6:r=30,format=yuv420p[bg];"
        f"[2:v]scale={logo_px}:{logo_px}[logo_lg];"
        f"[bg][logo_lg]overlay=(W-w)/2:(H-h)/2-{int(h*0.08)},"
        f"drawtext=text='LIKE  •  SHARE  •  FOLLOW  •  SUBSCRIBE':fontcolor=white:fontsize={font_sz}:x=(w-text_w)/2:y=(h/2)+{int(logo_px*0.55)}[outro_v];"
        f"[3:a]apad=whole_dur=3.6,aformat=sample_rates=44100:channel_layouts=stereo[outro_a];"
        f"[main_v][main_a][outro_v][outro_a]concat=n=2:v=1:a=1[outv][outa]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", raw_mp4,
            "-i", LOGO2_PATH,
            "-i", LOGO_PATH,
            "-i", CTA_AUDIO_PATH,
            "-filter_complex", fc,
            "-map", "[outv]", "-map", "[outa]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            polished_mp4,
        ],
        check=True,
    )


def post_webhook(payload: bytes) -> None:
    def _do():
        req = urllib.request.Request(WEBHOOK_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            print("Webhook status:", resp.status, resp.read().decode())

    with_retry(_do, "post_webhook")


def main() -> None:
    env = gh_env()
    hist_raw = with_retry(
        lambda: subprocess.check_output(
            ["gh", "api", f"repos/{REPO}/contents/published_drive_history.json", "--jq", ".content"],
            text=True,
            env=env,
        ).strip(),
        "fetch_history",
    )
    hist = json.loads(base64.b64decode(hist_raw).decode("utf-8"))
    done_ids = {x["drive_file_id"] for x in hist.get("uploaded_ids", []) if isinstance(x, dict)}

    candidates = list_drive_videos()
    next_item = next(((fid, name) for fid, name in candidates if fid not in done_ids), None)
    if not next_item:
        print("No new unposted videos in REACTION folder.")
        return

    fid, name = next_item
    clean_title = clean_reaction_title(name)

    with tempfile.TemporaryDirectory() as tmp:
        raw_mp4 = os.path.join(tmp, "raw.mp4")
        polished_mp4 = os.path.join(tmp, "polished.mp4")
        download_drive_video(fid, raw_mp4)
        render_with_logo_and_cta(raw_mp4, polished_mp4)
        remote_path = f"temp_uploads/{fid}.mp4"
        gh_put(remote_path, open(polished_mp4, "rb").read(), f"Upload polished {fid}.mp4", env)

    video_url = f"https://raw.githubusercontent.com/{REPO}/master/{remote_path}"
    payload = json.dumps({
        "videoUrl": video_url,
        "title": clean_title,
        "description": f"{clean_title}\n\nSubscribe to @surajthoughts and follow @SurajSuman! #motivation #mindset #shorts",
        "tags": ["motivation", "mindset", "shorts", "surajthoughts"],
    }).encode("utf-8")
    post_webhook(payload)

    hist.setdefault("uploaded_ids", []).append({
        "drive_file_id": fid,
        "drive_name": name,
        "temp_github_path": remote_path,
        "published_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    gh_put("published_drive_history.json", json.dumps(hist, indent=2).encode("utf-8"), f"Record {fid} in no-repeat history", env)
    print(f"Done: {name} ({fid})")


if __name__ == "__main__":
    main()
