"""Automated public Google Drive (REACTION) -> Polish + Small Logo -> YouTube (@surajthoughts) + Facebook (SurajSuman)."""
import base64
import datetime
import html as html_lib
import json
import os
import re
import subprocess
import tempfile
import urllib.request

REPO = "SUMANKSURAJ1997/suraj"
GH_USER = "SUMANKSURAJ1997"
DRIVE_FOLDER_ID = "1JkB4eXAqUFeA7uynH211UdWsKBVGwFyw"
WEBHOOK_URL = "https://hooks.zapier.com/hooks/catch/29868400/zr8QnecRbpI2gIxD/"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(BASE_DIR, "logo_badge.png")


def gh_env() -> dict[str, str]:
    env = os.environ.copy()
    tok = subprocess.check_output(["gh", "auth", "token", "--user", GH_USER], text=True).strip()
    env["GH_TOKEN"] = tok
    return env


def gh_put(path: str, content_bytes: bytes, msg: str, env: dict[str, str]) -> None:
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


def list_drive_videos() -> list[tuple[str, str]]:
    url = f"https://drive.google.com/embeddedfolderview?id={DRIVE_FOLDER_ID}#list"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    page = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", errors="replace")
    items = re.findall(r'id="entry-([A-Za-z0-9_-]{20,})".*?flip-entry-title">([^<]+)<', page, re.S)
    return [(fid, html_lib.unescape(name).strip()) for fid, name in items if name.lower().endswith(".mp4")]


def download_drive_video(fid: str, dest: str) -> None:
    url = f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(dest, "wb") as out:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            out.write(chunk)


def main() -> None:
    env = gh_env()
    hist_raw = subprocess.check_output(
        ["gh", "api", f"repos/{REPO}/contents/published_drive_history.json", "--jq", ".content"],
        text=True,
        env=env,
    ).strip()
    hist = json.loads(base64.b64decode(hist_raw).decode("utf-8"))
    done_ids = {x["drive_file_id"] for x in hist.get("uploaded_ids", []) if isinstance(x, dict)}

    candidates = list_drive_videos()
    next_item = next(((fid, name) for fid, name in candidates if fid not in done_ids), None)
    if not next_item:
        print("No new unposted videos in REACTION folder.")
        return

    fid, name = next_item
    clean_title = re.sub(r"\.mp4$", "", name, flags=re.I).strip() or "Daily Motivation"
    if len(clean_title) > 85:
        clean_title = clean_title[:82].rstrip() + "..."
    if "#shorts" not in clean_title.lower():
        clean_title = f"{clean_title} #shorts"

    with tempfile.TemporaryDirectory() as tmp:
        raw_mp4 = os.path.join(tmp, "raw.mp4")
        polished_mp4 = os.path.join(tmp, "polished.mp4")
        download_drive_video(fid, raw_mp4)
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", raw_mp4, "-i", LOGO_PATH,
                "-filter_complex", "[0:v]eq=contrast=1.06:saturation=1.12,unsharp=5:5:0.4[v];[1:v][v]scale2ref=w=iw*0.12:h=ow[logo][base];[base][logo]overlay=W-w-24:H-h-24[outv]",
                "-map", "[outv]", "-map", "0:a?",
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                polished_mp4,
            ],
            check=True,
        )
        remote_path = f"temp_uploads/{fid}.mp4"
        gh_put(remote_path, open(polished_mp4, "rb").read(), f"Upload polished {fid}.mp4", env)

    video_url = f"https://raw.githubusercontent.com/{REPO}/master/{remote_path}"
    payload = json.dumps({
        "videoUrl": video_url,
        "title": clean_title,
        "description": f"{clean_title}\n\nSubscribe to @surajthoughts and follow @SurajSuman! #motivation #mindset #shorts",
        "tags": ["motivation", "mindset", "shorts", "surajthoughts"],
    }).encode("utf-8")
    req = urllib.request.Request(WEBHOOK_URL, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        print("Webhook status:", resp.status, resp.read().decode())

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
