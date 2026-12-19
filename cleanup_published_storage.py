"""Auto-clean temporary uploaded videos older than 3 hours while preserving published_drive_history.json and logo_badge.png."""
import argparse
import datetime
import json
import subprocess


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="SUMANKSURAJ1997/suraj")
    ap.add_argument("--max-age-hours", type=float, default=3.0)
    args = ap.parse_args()
    res = subprocess.run(["gh", "api", f"repos/{args.repo}/contents/temp_uploads"], text=True, capture_output=True)
    if res.returncode != 0:
        print("No temp_uploads folder to clean.")
        return
    items = json.loads(res.stdout)
    now = datetime.datetime.now(datetime.timezone.utc)
    for it in items:
        path, sha = it["path"], it["sha"]
        c = subprocess.check_output(
            ["gh", "api", f"repos/{args.repo}/commits?path={path}&per_page=1", "--jq", ".[0].commit.committer.date"],
            text=True,
        ).strip()
        age_h = (now - datetime.datetime.fromisoformat(c.replace("Z", "+00:00"))).total_seconds() / 3600.0
        if age_h >= args.max_age_hours:
            body = json.dumps({"message": f"Auto-clean {path} after 3h retention", "sha": sha})
            subprocess.run(["gh", "api", "-X", "DELETE", f"repos/{args.repo}/contents/{path}", "--input", "-"], input=body, text=True, check=True)
            print(f"Deleted {path} (age={age_h:.2f}h)")


if __name__ == "__main__":
    main()
