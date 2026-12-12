# Skill Guide 04: Local Programmatic Video & Visual Explainer Generation

**Verified Installed Stack:**
- `Pillow 12.2.0` (`PIL.Image`, `ImageDraw`, `ImageFont`) — 1280×720 HD slide & vector diagram rendering
- `matplotlib 3.11.0` — Quantitative plots, waveforms, thermodynamic curves, flow diagrams
- `edge-tts 7.3.1` + `piper-tts` — Neural / offline TTS voiceover narration
- `moviepy 1.0.3` + `imageio_ffmpeg 0.6.0` (`ffmpeg-win-x86_64-v7.1.exe`) — Audio/video composition & H.264 `.mp4` encoding

*(Key Environment Finding: `ffmpeg` is not on Windows `PATH`, but `imageio_ffmpeg.get_ffmpeg_exe()` resolves a bundled Win64 FFmpeg binary directly and `moviepy 1.0.3` uses it automatically.)*

---

## 1. Zero-Cost Offline Architecture (`NOVA` Video Pipeline)

NOVA turns any topic into a narrated `.mp4` explainer video cleanly without paid video APIs:

```text
Topic / Prompt + Target Length
       │
       ▼
1. Storyboard Planner (Ollama qwen3:4b or structured fallback)
   ──► Produces JSON list of 3–6 slides:
       { title, bullets[], equation?, diagram_hint?, narration_text }
       │
       ▼
2. Parallel/Sequential Per-Slide Synthesis
   ├─ Audio: edge-tts -> slide_i.mp3 (or silent WAV fallback if offline)
   │         Measure exact clip duration (d_i seconds)
   └─ Visual: PIL/Matplotlib -> 1280×720 Dark Slate Cyber Canvas PNG
              Clean typography, numbered progress pill, accent bar, equation box, or chart
       │
       ▼
3. Frame Composition & Export (MoviePy + bundled FFmpeg)
   ├─ ImageClip(slide_i.png).set_duration(d_i) (+ optional fadein/fadeout)
   ├─ Attach AudioFileClip(slide_i.mp3)
   ├─ concatenate_videoclips(..., method="compose")
   └─ write_videofile(..., fps=24, codec="libx264", audio_codec="aac",
                      ffmpeg_params=["-pix_fmt", "yuv420p"])
       │
       ▼
Output: data/media/videos/explainer_<slug>_<ts>.mp4
```

---

## 2. Engineering Pitfalls Solved Up Front

1. **Missing System Fonts:** Never hard-code Linux font paths. Locate Windows TrueType fonts safely (`C:\Windows\Fonts\segoeui.ttf`, `consola.ttf`, `arial.ttf`) with `ImageFont.load_default()` fallback so rendering never throws `OSError`.
2. **Offline / CI Environments Without Internet for Edge-TTS:** While `edge-tts` works online, unit tests and offline flights may have no internet. Implement deterministic fallback chain:
   - Try `edge-tts` MP3 synthesis
   - If unreachable, try local `piper-tts` if voice model present in `data/voices/`
   - If neither produces audio, synthesize a clean `numpy` silent/soft chime WAV matching estimated word duration (`len(words) / 2.4` sec, minimum `3.0s`) so `.mp4` export **always succeeds reliably**.
3. **MoviePy Temporary File Cleanup & Locking on Windows:** Always wrap `ImageClip`, `AudioFileClip`, and `CompositeVideoClip` inside explicit `.close()` `try/finally` blocks so Windows does not hold open file handles on temp audio/MP4 files.
4. **H.264 Pixel Format Compatibility:** Explicitly pass `ffmpeg_params=["-pix_fmt", "yuv420p"]` so generated `.mp4` files play natively inside Windows Media Player, Chrome, Telegram, and Android/iOS without black frames.
5. **Memory Budget:** Render at `1280×720` (`720p`) at `24 fps` (or `12–15 fps` for static slides) — crisp text, tiny RAM footprint (`<120 MB`), zero VRAM usage (`0 MB` GPU contention).
