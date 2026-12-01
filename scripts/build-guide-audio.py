"""Generate public cultural guide audio only; no itinerary or personal data."""
import json, pathlib, re, subprocess, tempfile
root = pathlib.Path(__file__).resolve().parents[1]
html = (root / "index.html").read_text(encoding="utf-8")
match = re.search(r"const culturalGuideTopics=(\[[^\n]*\]);", html)
if not match:
    raise RuntimeError("Cultural guide data not found")
topics = json.loads(match.group(1))
out = root / "guide-audio"
out.mkdir(exist_ok=True)
def render(text, name):
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError(name)
    # eSpeak's English voice reads transliterations more consistently than mixed scripts.
    text = re.sub(r"[\u3000-\u30ff\u3400-\u9fff]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise ValueError("Empty narration " + name)
    dest = out / (name + ".mp3")
    with tempfile.TemporaryDirectory() as td:
        wav = pathlib.Path(td) / "speech.wav"
        subprocess.run(["espeak-ng", "-v", "en-gb", "-s", "150", "-w", str(wav), "--stdin"], input=text, text=True, check=True)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(wav), "-ac", "1", "-ar", "22050", "-b:a", "40k", str(dest)], check=True)
    if dest.stat().st_size < 1000:
        raise RuntimeError("Invalid generated audio " + name)
render("Welcome to your Japan travel guide. Your audio player is working.", "test")
manifest = {}
for t in topics:
    sections = [["History and background", t.get("history")], ["What to notice", t.get("look")], ["Trivia and traditions", t.get("trivia")]] + t.get("deep", [])
    sections = [(h, v) for h, v in sections if v]
    key = t["key"]
    files = []
    for i, (h, v) in enumerate(sections):
        name = f"{key}-{i}"
        render((t["title"] + ". " if i == 0 else "") + h + ". " + v, name)
        files.append(name + ".mp3")
    manifest[key] = files
(out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(f"Generated {sum(map(len,manifest.values()))} guide chapters across {len(manifest)} topics.")
