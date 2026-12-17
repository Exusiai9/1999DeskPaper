"""Build the local cue index from character_voice.json. No full scripts or audio."""
from pathlib import Path
import hashlib, json, re

index = {}
for row in json.loads(Path("character_voice.json").read_text("utf8")):
    # Profile lines (9–17), team and combat lines (1–7, 18, 27).
    if row["type"] not in {1, 2, 3, 4, 5, 6, 7, 18, 27} and not 9 <= row["type"] <= 17:
        continue
    key = re.sub(r"#[-.0-9]+|[|\s]", "", row["content"])
    if not key:
        continue
    digest = hashlib.sha256(key.encode()).hexdigest()[:24]
    tracks = {}
    for lang in ("zh", "en", "jp", "kr"):
        prefix = "" if lang == "zh" else lang
        body, face = row[prefix+"motion"], row[prefix+"face"]
        if body or face:
            tracks[lang] = [body, face]
    zone = ("head" if row["param"] == "1" else "body") if row["type"] == 12 else ""
    index.setdefault(digest, []).append([row["heroId"], row["skins"], zone, tracks])
Path("voice_cues.json").write_text("{\n"+",\n".join(json.dumps(k)+":"+json.dumps(v,separators=(",",":")) for k,v in sorted(index.items()))+"\n}\n", "utf8")

