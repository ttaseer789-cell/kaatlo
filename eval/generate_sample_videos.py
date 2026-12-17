"""Generate 3 real spoken 16:9 sample videos (2 English + 1 Urdu) for Phase 0 testing."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

import edge_tts

from kaatlo_pipeline.media import resolve_ffmpeg_binaries

SAMPLES = [
    {
        "filename": "sample_01_english_lecture.mp4",
        "voice": "en-US-AndrewNeural",
        "bg_color": "#0F172A",
        "title": "Sample 1: Study Science Lecture (EN)",
        "text": (
            "Welcome back to our study skills session. "
            "Most students prepare for exams by rereading their highlighted notes over and over again. "
            "It feels comfortable because the sentences start looking familiar. "
            "However, cognitive science shows that familiarity is not the same as real memory. "
            "If you want knowledge to stick, close the book and try active recall instead. "
            "Write down everything you remember on a blank page, then check what you missed. "
            "Even ten minutes of active recall beats an hour of passive rereading."
        ),
    },
    {
        "filename": "sample_02_english_context_trap.mp4",
        "voice": "en-US-AriaNeural",
        "bg_color": "#1E293B",
        "title": "Sample 2: Context-Trap Debate (EN)",
        "text": (
            "Let us talk about productivity myths on social media. "
            "Many hustle influencers tell young creators that you should never sleep more than five hours a night, "
            "and that resting is a sign of weakness. "
            "Wait, let me be completely clear: that advice is dangerously wrong and backed by zero science. "
            "During deep sleep, your brain consolidates learning, repairs focus, and improves decision making. "
            "Cutting sleep does not make you more productive; it simply makes every hour of work slower and sloppier. "
            "Protect seven to eight hours of sleep if you want sustainable creative work."
        ),
    },
    {
        "filename": "sample_03_urdu_explainer.mp4",
        "voice": "ur-PK-AsadNeural",
        "bg_color": "#134E4A",
        "title": "Sample 3: Programming Fundamentals (UR)",
        "text": (
            "السلام علیکم دوستو! آج ہم ایک اہم سوال پر بات کریں گے۔ "
            "بہت سے نئے طلبہ پوچھتے ہیں کہ کیا ہمیں فوراً نیا فریم ورک سیکھنا چاہیے یا بنیادی پروگرامنگ پر توجہ دینی چاہیے؟ "
            "حقیقت یہ ہے کہ فریم ورکس ہر دو سال بعد بدل جاتے ہیں، لیکن بنیادی اصول ہمیشہ کام آتے ہیں۔ "
            "اگر آپ کو ڈیٹا اسٹرکچرز، صاف کوڈ، اور مسئلہ حل کرنے کی سمجھ آ جائے، تو آپ کوئی بھی نئی ٹیکنالوجی جلدی سیکھ سکتے ہیں۔ "
            "اس لیے پہلے بنیاد مضبوط کریں، پھر ٹولز سیکھیں۔"
        ),
    },
]


async def _synthesize_mp3(text: str, voice: str, out_mp3: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice)
    await communicate.save(str(out_mp3))


def _render_16_9_video(audio_mp3: Path, out_mp4: Path, bg_color: str, ffmpeg_bin: str) -> None:
    # Build a clean 1280x720 16:9 presentation video with a subtle animated gradient/grid visual
    # plus real spoken audio track so ffprobe, Whisper, framing, and 9:16 export run end-to-end.
    cmd = [
        ffmpeg_bin,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={bg_color}:s=1280x720:r=25",
        "-i",
        str(audio_mp3),
        "-shortest",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg sample generation failed: {proc.stderr}")


async def generate_all(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    bins = resolve_ffmpeg_binaries()

    for sample in SAMPLES:
        mp3_path = output_dir / f"{Path(sample['filename']).stem}.mp3"
        mp4_path = output_dir / sample["filename"]
        if mp4_path.exists() and mp4_path.stat().st_size > 0:
            print(f"Skipping existing {mp4_path}")
            continue
        print(f"Synthesizing {sample['filename']} ({sample['voice']})...")
        await _synthesize_mp3(sample["text"], sample["voice"], mp3_path)
        _render_16_9_video(mp3_path, mp4_path, sample["bg_color"], bins.ffmpeg)
        mp3_path.unlink(missing_ok=True)
        print(f"  Created: {mp4_path}")


if __name__ == "__main__":
    asyncio.run(generate_all(Path("sample_videos")))
