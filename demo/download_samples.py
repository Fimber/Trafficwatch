"""
Downloads two royalty-free traffic video clips for demo mode.
Run once:  python demo/download_samples.py

The clips are short (~10-30 s) Creative Commons videos from the
Pexels CDN.  Replace with your own footage for real deployments.
"""
import urllib.request
import os

SAMPLES = [
    (
        "sample1.mp4",
        "https://www.pexels.com/download/video/5309283/?fps=25.0&h=720&w=1280",
        "Busy road junction (cam1 demo)",
    ),
    (
        "sample2.mp4",
        "https://www.pexels.com/download/video/6893971/?fps=25.0&h=720&w=1280",
        "Traffic flow (cam2 demo)",
    ),
]

DEMO_DIR = os.path.dirname(__file__)


def download(filename, url, label):
    dest = os.path.join(DEMO_DIR, filename)
    if os.path.exists(dest):
        print(f"  ✓ {filename} already exists, skipping.")
        return
    print(f"  ↓ Downloading {label}…")
    headers = {"User-Agent": "Mozilla/5.0"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as r, open(dest, "wb") as f:
        while chunk := r.read(65536):
            f.write(chunk)
    print(f"  ✓ Saved → {dest}")


if __name__ == "__main__":
    print("TrafficWatch – Demo video downloader")
    print("=====================================")
    print("NOTE: If Pexels downloads fail (they occasionally block scrapers),")
    print("      place any .mp4 traffic video as demo/sample1.mp4 and demo/sample2.mp4")
    print()
    for args in SAMPLES:
        try:
            download(*args)
        except Exception as e:
            print(f"  ✗ Could not download {args[0]}: {e}")
            print(f"    → Manually place a traffic .mp4 at demo/{args[0]}")
    print("\nDone. Start the backend with:  uvicorn main:app --host 0.0.0.0 --port 8000")
