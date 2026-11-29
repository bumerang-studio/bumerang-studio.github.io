"""Lip sync: lipsync/<ad>/job.json -> fal.ai Kling LipSync -> lipsync/<ad>/<out>.mp4

job.json nümunəsi:
{"segments": [{"video": "v1.mp4", "audio": "a1.mp3", "out": "r1.mp4"}]}
Video: 2-10 san., 720p/1080p. Audio: 2-60 san., <=5MB.
"""
import json, os, subprocess, sys, time, urllib.request, urllib.error

ENDPOINT = "fal-ai/kling-video/lipsync/audio-to-video"
KEY = os.environ.get("FAL_KEY", "")
REPO = os.environ["REPO"]
SHA = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def http(method, url, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers={
        "Authorization": f"Key {KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def job_folders():
    manual = os.environ.get("MANUAL_FOLDER")
    if manual:
        return [manual.rstrip("/")]
    out = subprocess.check_output(["git", "diff", "--name-only", "HEAD~1", "HEAD"], text=True)
    return sorted({os.path.dirname(p) for p in out.split() if p.startswith("lipsync/") and p.endswith("/job.json")})


def raw(path):
    return f"https://raw.githubusercontent.com/{REPO}/{SHA}/{path}"


def run_segment(folder, seg):
    sub = http("POST", f"https://queue.fal.run/{ENDPOINT}", {
        "video_url": raw(f"{folder}/{seg['video']}"),
        "audio_url": raw(f"{folder}/{seg['audio']}"),
    })
    status_url, response_url = sub["status_url"], sub["response_url"]
    t0 = time.time()
    while True:
        time.sleep(15)
        st = http("GET", status_url)
        s = st.get("status")
        print(f"  {seg['out']}: {s} ({int(time.time() - t0)} san.)", flush=True)
        if s == "COMPLETED":
            break
        if time.time() - t0 > 50 * 60:
            raise RuntimeError("timeout")
    res = http("GET", response_url)
    url = res["video"]["url"]
    urllib.request.urlretrieve(url, f"{folder}/{seg['out']}")
    return url


def main():
    if not KEY:
        sys.exit("FAL_KEY secret yoxdur")
    for folder in job_folders():
        job = json.load(open(f"{folder}/job.json"))
        result = {"segments": []}
        for seg in job["segments"]:
            print(f"{folder}: {seg}", flush=True)
            try:
                url = run_segment(folder, seg)
                result["segments"].append({"out": seg["out"], "ok": True, "url": url})
            except urllib.error.HTTPError as e:
                result["segments"].append({"out": seg["out"], "ok": False,
                                           "error": f"HTTP {e.code}: {e.read().decode()[:500]}"})
            except Exception as e:
                result["segments"].append({"out": seg["out"], "ok": False, "error": str(e)[:500]})
        json.dump(result, open(f"{folder}/result.json", "w"), ensure_ascii=False, indent=2)
        print(json.dumps(result, ensure_ascii=False, indent=2))


main()
