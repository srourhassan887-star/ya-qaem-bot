"""Test only: word-level Whisper transcript (with confidence) of each slide_*.wav in a folder."""
import glob, json, os, sys
from faster_whisper import WhisperModel

d = sys.argv[1]
m = WhisperModel("large-v3", device="cpu", compute_type="int8")
out = {}
for f in sorted(glob.glob(os.path.join(d, "slide_*.wav"))):
    segs, _ = m.transcribe(f, language="ar", beam_size=5, word_timestamps=True)
    words = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2), "p": round(w.probability, 2)}
             for s in segs for w in s.words]
    out[os.path.basename(f)] = words
    print(os.path.basename(f))
    for w in words:
        print(f"  {w['s']:6.2f}-{w['e']:6.2f}  p={w['p']:.2f}  {w['w']}" + ("   <-- low" if w["p"] < 0.6 else ""))
json.dump(out, open(os.path.join(d, "words.json"), "w"), ensure_ascii=False, indent=1)
