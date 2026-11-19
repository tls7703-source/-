#!/usr/bin/env python3
"""Rough-cut pipeline: ElevenLabs narration -> English SRT -> footage matching -> ffmpeg rough cut.

Only needs Python 3.9+ (standard library) and ffmpeg/ffprobe on PATH.

Project folder layout (--project):
  footage/   your vlog clips
  bgm/       music files downloaded from the YouTube Audio Library
  work/      intermediate files (created)
  output/    results (created)
"""
import argparse, base64, json, os, re, shutil, subprocess, sys, urllib.error, urllib.request
from pathlib import Path

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".m4v", ".avi", ".webm"}
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
GAP = 0.6          # seconds of silence after each section
MAX_SHOT = 6.0     # longest single shot, seconds
W, H, FPS = 1920, 1080, 30
CUE_MAX = 84       # max characters per subtitle cue (2 lines x 42)


# ---------- helpers ----------
def run(cmd, cwd=None, check=True):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=cwd)
    if check and r.returncode:
        sys.exit("command failed: " + " ".join(map(str, cmd[:6])) + "\n" + r.stderr[-1500:])
    return r


def probe_duration(p):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", p])
    return float(r.stdout.strip())


class Project:
    def __init__(self, root, script):
        self.root = Path(root).expanduser().resolve()
        self.footage, self.bgm = self.root / "footage", self.root / "bgm"
        self.work, self.out = self.root / "work", self.root / "output"
        for d in (self.footage, self.bgm, self.work / "narration", self.work / "frames",
                  self.work / "shots", self.out):
            d.mkdir(parents=True, exist_ok=True)
        self.script = json.loads(Path(script).read_text(encoding="utf-8"))

    def clips(self):
        return sorted(p for p in self.footage.iterdir() if p.suffix.lower() in VIDEO_EXT)

    def music(self):
        return sorted(p for p in self.bgm.iterdir() if p.suffix.lower() in AUDIO_EXT)


def srt_time(t):
    t = max(t, 0)
    ms = int(round(t * 1000))
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


# ---------- check ----------
def cmd_check(p, a):
    ok = True
    for tool in ("ffmpeg", "ffprobe"):
        found = shutil.which(tool)
        print(f"[{'OK' if found else 'MISSING'}] {tool}")
        ok &= bool(found)
    if shutil.which("ffmpeg"):
        filt = run(["ffmpeg", "-hide_banner", "-filters"]).stdout
        print(f"[{'OK' if ' subtitles ' in filt else 'WARN'}] subtitle burn-in (libass)")
    print(f"[INFO] footage clips: {len(p.clips())} in {p.footage}")
    print(f"[INFO] bgm files:     {len(p.music())} in {p.bgm}")
    print(f"[{'OK' if os.environ.get('ELEVENLABS_API_KEY') else 'TODO'}] ELEVENLABS_API_KEY env var")
    print(f"[{'OK' if p.script.get('voice_id') else 'TODO'}] voice_id in script json")
    if not ok:
        sys.exit("install ffmpeg first (see README)")


# ---------- frames (for visual tagging) ----------
def cmd_frames(p, a):
    manifest = []
    for clip in p.clips():
        dur = probe_duration(clip)
        step = max(dur / 8, 0.5)
        sheet = p.work / "frames" / f"{clip.stem}.jpg"
        run(["ffmpeg", "-y", "-i", clip, "-vf", f"fps=1/{step:.3f},scale=320:-2,tile=4x2",
             "-frames:v", "1", "-q:v", "4", sheet])
        manifest.append({"file": clip.name, "duration": round(dur, 2), "sheet": str(sheet)})
        print(f"contact sheet: {sheet.name} ({dur:.1f}s)")
    (p.work / "footage_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("\nNext: view the sheets and write work/footage_tags.json, e.g.\n"
          '  {"clip1.mp4": {"moods": ["calm","lonely"], "note": "walking at dusk"}}')


# ---------- narration ----------
def tts(text, voice_id, model_id, key):
    url = (f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps"
           "?output_format=mp3_44100_128")
    body = json.dumps({"text": text, "model_id": model_id,
                       "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}).encode()
    req = urllib.request.Request(url, body, {"xi-api-key": key, "Content-Type": "application/json"})
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=180))
    except urllib.error.HTTPError as e:
        sys.exit(f"ElevenLabs error {e.code}: {e.read().decode()[:500]}")
    return base64.b64decode(resp["audio_base64"]), resp.get("alignment")


def cmd_narrate(p, a):
    key = os.environ.get("ELEVENLABS_API_KEY")
    voice = p.script.get("voice_id")
    model = p.script.get("model_id", "eleven_multilingual_v2")
    if not a.dry_run and not (key and voice):
        sys.exit("set ELEVENLABS_API_KEY and put voice_id in the script json (or use --dry-run)")
    for s in p.script["sections"]:
        mp3 = p.work / "narration" / f"{s['id']}.mp3"
        al = p.work / "narration" / f"{s['id']}.align.json"
        if mp3.exists() and not a.force:
            print(f"skip {s['id']} (exists)")
            continue
        if a.dry_run:   # silent placeholder, ~15 chars/second
            run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                 "-t", f"{len(s['text'])/15:.2f}", mp3])
            al.unlink(missing_ok=True)
        else:
            audio, alignment = tts(s["text"], voice, model, key)
            mp3.write_bytes(audio)
            if alignment:
                al.write_text(json.dumps(alignment), encoding="utf-8")
        print(f"narrated {s['id']}: {probe_duration(mp3):.1f}s")


# ---------- subtitles + timeline ----------
def split_cue(s, e, text):
    seg = text[s:e].rstrip()
    if len(seg) <= CUE_MAX:
        return [(s, s + len(seg))]
    mid = len(seg) // 2
    cut = min((i for i, c in enumerate(seg) if c in ", "), key=lambda i: abs(i - mid)) + 1
    return split_cue(s, s + cut, text) + split_cue(s + cut, e, text)


def wrap2(text, width=42):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    return "\n".join(lines)


def cmd_subs(p, a):
    t, timeline, cues = 0.0, [], []
    for s in p.script["sections"]:
        mp3 = p.work / "narration" / f"{s['id']}.mp3"
        if not mp3.exists():
            sys.exit(f"missing narration for '{s['id']}' - run narrate first")
        dur = probe_duration(mp3)
        timeline.append({"id": s["id"], "start": round(t, 3), "dur": round(dur, 3),
                         "total": round(dur + GAP, 3), "mood": s.get("mood", "")})
        text = s["text"]
        alp = p.work / "narration" / f"{s['id']}.align.json"
        al = json.loads(alp.read_text(encoding="utf-8")) if alp.exists() else None
        for m in re.finditer(r"[^.!?]+[.!?]*['\"]?\s*", text):
            for (b, e) in split_cue(m.start(), m.end(), text):
                while b < e and text[b].isspace():
                    b += 1
                if b >= e:
                    continue
                if al and len(al["character_start_times_seconds"]) >= e:
                    c0 = al["character_start_times_seconds"][b]
                    c1 = al["character_end_times_seconds"][e - 1]
                else:
                    c0, c1 = dur * b / len(text), dur * e / len(text)
                cues.append((t + c0, t + c1, wrap2(text[b:e])))
        t += dur + GAP
    lines = []
    for i, (c0, c1, txt) in enumerate(cues, 1):
        lines.append(f"{i}\n{srt_time(c0)} --> {srt_time(c1)}\n{txt}\n")
    (p.out / "subtitles_en.srt").write_text("\n".join(lines), encoding="utf-8")
    (p.work / "timeline.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    print(f"subtitles: {len(cues)} cues, total {t:.1f}s -> {p.out/'subtitles_en.srt'}")


# ---------- assemble ----------
def pick_shots(p, timeline):
    clips = p.clips()
    if not clips:
        sys.exit(f"no video files in {p.footage}")
    tags_path = p.work / "footage_tags.json"
    tags = json.loads(tags_path.read_text(encoding="utf-8")) if tags_path.exists() else {}
    dur = {c.name: probe_duration(c) for c in clips}
    used, cursor, shots = {c.name: 0 for c in clips}, {c.name: 0.0 for c in clips}, []
    for sec in timeline:
        need = sec["total"]
        pool = [c for c in clips if sec["mood"] in tags.get(c.name, {}).get("moods", [])] or clips
        while need > 0.05:
            c = min(pool, key=lambda x: (used[x.name], x.name))
            used[c.name] += 1
            seg = min(MAX_SHOT, need, dur[c.name])
            if need - seg < 0.8:            # avoid a tiny last shot
                seg = min(need, dur[c.name])
            start = cursor[c.name] if cursor[c.name] + seg <= dur[c.name] else 0.0
            cursor[c.name] = start + seg
            shots.append({"section": sec["id"], "clip": c, "start": start, "len": seg})
            need -= seg
    return shots


def cmd_assemble(p, a):
    if not (p.work / "timeline.json").exists():
        cmd_subs(p, a)
    timeline = json.loads((p.work / "timeline.json").read_text(encoding="utf-8"))
    total = sum(s["total"] for s in timeline)
    shots = pick_shots(p, timeline)

    vf = (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"boxblur=30[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
          f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},setsar=1,format=yuv420p")
    parts = []
    for i, sh in enumerate(shots):
        part = p.work / "shots" / f"shot_{i:03}.mp4"
        run(["ffmpeg", "-y", "-ss", f"{sh['start']:.3f}", "-t", f"{sh['len']:.3f}", "-i", sh["clip"],
             "-an", "-filter_complex", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", part])
        parts.append(part)
    lst = p.work / "shots.txt"
    lst.write_text("".join("file '{}'\n".format(x.as_posix().replace("'", "'\\''")) for x in parts),
                   encoding="utf-8")
    video = p.work / "video_only.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", video])

    # narration track: each section followed by GAP seconds of silence
    inputs, fc = [], []
    for i, s in enumerate(timeline):
        inputs += ["-i", p.work / "narration" / f"{s['id']}.mp3"]
        fc.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={GAP}[n{i}]")
    fc.append("".join(f"[n{i}]" for i in range(len(timeline))) + f"concat=n={len(timeline)}:v=0:a=1[out]")
    narr = p.out / "narration.mp3"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[out]",
         "-b:a", "192k", narr])

    music = [Path(a.bgm)] if a.bgm else p.music()
    final = p.out / "rough_cut.mp4"
    if music:
        fade = f"afade=t=out:st={max(total-3,0):.2f}:d=3"
        af = (f"[1:a]asplit=2[n1][n2];[2:a]volume={a.bgm_volume},afade=t=in:d=3[b0];"
              f"[b0][n1]sidechaincompress=threshold=0.03:ratio=10:attack=30:release=600[bd];"
              f"[n2][bd]amix=inputs=2:duration=first:normalize=0,{fade}[a]")
        run(["ffmpeg", "-y", "-i", video, "-i", narr, "-stream_loop", "-1", "-i", music[0],
             "-filter_complex", af, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.2f}", final])
        print(f"bgm: {music[0].name}")
    else:
        run(["ffmpeg", "-y", "-i", video, "-i", narr, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
             "-c:a", "aac", "-t", f"{total:.2f}", final])
        print("no bgm found in bgm/ - narration only")

    rows = ["section,clip,start,length"] + [
        f"{s['section']},{s['clip'].name},{s['start']:.2f},{s['len']:.2f}" for s in shots]
    (p.out / "shot_list.csv").write_text("\n".join(rows), encoding="utf-8")

    burned = run(["ffmpeg", "-y", "-i", "rough_cut.mp4", "-vf",
                  "subtitles=subtitles_en.srt:force_style='FontSize=14,Outline=2,MarginV=40'",
                  "-c:a", "copy", "rough_cut_subtitled.mp4"], cwd=p.out, check=False)
    print("burned-in subtitles: " + ("ok" if burned.returncode == 0 else "skipped (no libass)"))
    print(f"\nDone ({total:.0f}s). Files in {p.out}:\n"
          "  rough_cut.mp4 / rough_cut_subtitled.mp4 / narration.mp3 / subtitles_en.srt / shot_list.csv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("command", choices=["check", "frames", "narrate", "subs", "assemble"])
    ap.add_argument("--project", required=True, help="folder with footage/ and bgm/")
    ap.add_argument("--script", default=str(Path(__file__).with_name("script_en.json")))
    ap.add_argument("--dry-run", action="store_true", help="narrate: silent placeholders, no API call")
    ap.add_argument("--force", action="store_true", help="narrate: regenerate existing audio")
    ap.add_argument("--bgm", help="assemble: specific music file")
    ap.add_argument("--bgm-volume", type=float, default=0.22)
    a = ap.parse_args()
    p = Project(a.project, a.script)
    {"check": cmd_check, "frames": cmd_frames, "narrate": cmd_narrate,
     "subs": cmd_subs, "assemble": cmd_assemble}[a.command](p, a)


if __name__ == "__main__":
    main()
