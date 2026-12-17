"""Phase 0 command-line interface for Kaatlo's video clipping pipeline."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from kaatlo_pipeline.analysis import analyze_transcript
from kaatlo_pipeline.config import PipelineSettings
from kaatlo_pipeline.media import extract_audio, probe_video, resolve_ffmpeg_binaries
from kaatlo_pipeline.models import CaptionStyle, ClipCandidate, PipelineRunReport
from kaatlo_pipeline.providers import (
    AIAnalysisNotConfiguredError,
    AIAnalysisValidationError,
    get_analysis_provider,
)
from kaatlo_pipeline.render import render_clip_mp4
from kaatlo_pipeline.segments import (
    select_first_complete_clip_range,
    snap_range_to_sentence_boundaries,
)
from kaatlo_pipeline.transcribe import transcribe_audio

app = typer.Typer(
    name="kaatlo-cli",
    help="Kaatlo Phase 0 CLI — Impact-first AI video clipping pipeline.",
    no_args_is_help=True,
)
console = Console()


@app.callback()
def main() -> None:
    """Kaatlo Phase 0 CLI."""


def _parse_range(range_str: str) -> tuple[float, float]:
    if ":" not in range_str:
        raise typer.BadParameter("Expected START:END in seconds (e.g. 0:25).")
    s_raw, e_raw = range_str.split(":", 1)
    start, end = float(s_raw), float(e_raw)
    if end <= start or start < 0:
        raise typer.BadParameter("Range must satisfy 0 <= START < END.")
    return start, end


@app.command()
def process(
    video: Path = typer.Argument(..., help="Path to input MP4 or MOV video."),
    output: Path = typer.Option(
        Path("pipeline_output"),
        "--output",
        "-o",
        help="Output directory for transcript, report, and exported clip(s).",
    ),
    language: str = typer.Option(
        "auto",
        "--language",
        "-l",
        help="Spoken language code (auto, en, ur, hi, ar, ...).",
    ),
    whisper_model: Optional[str] = typer.Option(
        None,
        "--whisper-model",
        help="Override WHISPER_MODEL (tiny, base, small, medium, large-v3).",
    ),
    export_top: int = typer.Option(
        1,
        "--export-top",
        min=0,
        max=10,
        help="Number of top AI-ranked clips to render as 9:16 captioned MP4s.",
    ),
    export_manual_range: Optional[str] = typer.Option(
        None,
        "--export-manual-range",
        help=(
            "Explicit START:END seconds to snap to sentence boundaries and render "
            "(labelled 'manual_range' — useful for testing captions/export without an LLM key)."
        ),
    ),
    export_first_sentence_clip: bool = typer.Option(
        False,
        "--export-first-sentence-clip",
        help=(
            "If AI analysis is not configured, render the first complete sentence-aligned span "
            "clearly labelled 'manual_range' (unranked) to test 9:16 framing and captions."
        ),
    ),
    end_card: Optional[str] = typer.Option(
        None,
        "--end-card",
        help="Optional end-card text, e.g. 'Watch the full video on YouTube'.",
    ),
    watermark: bool = typer.Option(
        False,
        "--watermark",
        help="Burn in the Free-tier watermark on exported MP4s.",
    ),
) -> None:
    """Run the full Phase 0 Kaatlo pipeline on a local video file."""
    settings = PipelineSettings()
    if whisper_model:
        settings.whisper_model = whisper_model

    out_dir = output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    console.print(Panel.fit("[bold]Kaatlo Phase 0 Pipeline[/bold]\nClips that keep the full meaning."))

    # 1. Resolve binaries & validate media via ffprobe
    bins = resolve_ffmpeg_binaries(settings)
    console.print(f"[cyan]1/5 Probing media:[/cyan] {video}")
    media_info = probe_video(video, binaries=bins, require_audio=True)
    console.print(
        f"    Verified {media_info.width}x{media_info.height} @ {media_info.fps}fps, "
        f"duration {media_info.duration_seconds:.1f}s, "
        f"video={media_info.video_codec}, audio={media_info.audio_codec}"
    )

    # 2. Extract audio
    audio_path = out_dir / "extracted_audio.wav"
    console.print("[cyan]2/5 Extracting 16 kHz mono WAV audio...[/cyan]")
    extract_audio(video, audio_path, binaries=bins)

    # 3. Transcribe with word-level timestamps
    console.print(
        f"[cyan]3/5 Transcribing with faster-whisper ({settings.whisper_model}, language={language})...[/cyan]"
    )
    transcript = transcribe_audio(audio_path, language=language, settings=settings)
    transcript_path = out_dir / "transcript.json"
    transcript_path.write_text(transcript.model_dump_json(indent=2), encoding="utf-8")

    console.print(
        f"    Detected language: [bold]{transcript.language}[/bold] "
        f"(confidence {transcript.language_probability:.0%}), "
        f"{len(transcript.words)} words, {len(transcript.sentences)} sentence units "
        f"in {transcript.transcription_seconds:.1f}s."
    )
    if transcript.low_confidence_warning:
        console.print(f"    [yellow]Warning:[/yellow] {transcript.low_confidence_warning}")

    # 4. AI Value Ranking & Context-Safety Check
    console.print("[cyan]4/5 Running Value Score ranking & context-safety check...[/cyan]")
    analysis_status = "not_configured"
    analysis_message = ""
    provider_name: str | None = None
    model_name: str | None = None
    llm_calls = 0
    clips: list[ClipCandidate] = []

    try:
        provider = get_analysis_provider(settings)
        analysis = analyze_transcript(transcript, provider=provider, settings=settings)
        analysis_status = "completed"
        analysis_message = f"Ranked {len(analysis.clips)} sentence-aligned clips via {analysis.provider} ({analysis.model})."
        provider_name = analysis.provider
        model_name = analysis.model
        llm_calls = analysis.llm_calls
        clips = analysis.clips

        table = Table(title="Ranked Clips (Value Score — Never Virality)")
        table.add_column("ID")
        table.add_column("Window")
        table.add_column("Value")
        table.add_column("Context Safety")
        table.add_column("Title & Reason")
        for c in clips:
            badge = c.context_safety.badge_label if c.context_safety else "Unchecked"
            table.add_row(
                c.id,
                f"{c.start:.1f}s–{c.end:.1f}s ({c.duration:.1f}s)",
                f"{c.value_score:.1f}" if c.value_score is not None else "N/A",
                badge,
                f"{c.title}\n[dim]{c.selection_reason}[/dim]",
            )
        console.print(table)

    except AIAnalysisNotConfiguredError as exc:
        analysis_status = "not_configured"
        analysis_message = str(exc)
        console.print(
            Panel(
                exc.setup_instructions.strip(),
                title="[yellow]AI analysis is not configured[/yellow]",
                border_style="yellow",
            )
        )
    except AIAnalysisValidationError as exc:
        analysis_status = "failed"
        analysis_message = str(exc)
        console.print(f"[red]AI analysis failed schema validation:[/red] {exc}")

    # 5. Render 9:16 captioned MP4s
    clips_to_export: list[ClipCandidate] = []
    if analysis_status == "completed" and export_top > 0:
        clips_to_export = clips[:export_top]
    elif export_manual_range and transcript.sentences:
        req_s, req_e = _parse_range(export_manual_range)
        s_idx, e_idx, start_sec, end_sec = snap_range_to_sentence_boundaries(
            transcript.sentences, req_s, req_e
        )
        excerpt = " ".join(s.text for s in transcript.sentences[s_idx : e_idx + 1])
        manual_clip = ClipCandidate(
            id="manual-clip-01",
            title="Manual Sentence-Aligned Clip (Unranked)",
            start=start_sec,
            end=end_sec,
            sentence_start_idx=s_idx,
            sentence_end_idx=e_idx,
            source_mode="manual_range",
            scores=None,
            value_score=None,
            selection_reason=(
                "Manual range snapped to complete sentence boundaries for rendering verification "
                "(AI analysis not used)."
            ),
            transcript_excerpt=excerpt,
        )
        clips_to_export = [manual_clip]
    elif export_first_sentence_clip and transcript.sentences:
        s_idx, e_idx, start_sec, end_sec = select_first_complete_clip_range(
            transcript.sentences,
            min_duration=min(12.0, media_info.duration_seconds * 0.6),
            max_duration=45.0,
        )
        excerpt = " ".join(s.text for s in transcript.sentences[s_idx : e_idx + 1])
        manual_clip = ClipCandidate(
            id="manual-clip-01",
            title="First Complete Thought Span (Unranked — AI Not Configured)",
            start=start_sec,
            end=end_sec,
            sentence_start_idx=s_idx,
            sentence_end_idx=e_idx,
            source_mode="manual_range",
            scores=None,
            value_score=None,
            selection_reason=(
                "Selected deterministically from first complete sentence span for Phase 0 rendering test "
                "(AI analysis not configured; not AI-ranked)."
            ),
            transcript_excerpt=excerpt,
        )
        clips_to_export = [manual_clip]

    exported = []
    style = CaptionStyle(end_card_text=end_card)
    if clips_to_export:
        console.print(f"[cyan]5/5 Rendering {len(clips_to_export)} 9:16 captioned MP4(s)...[/cyan]")
        for clip in clips_to_export:
            artifact = render_clip_mp4(
                source_video=video,
                clip=clip,
                transcript=transcript,
                output_dir=out_dir / "exports",
                style=style,
                watermark=watermark,
                binaries=bins,
            )
            exported.append(artifact)
            console.print(
                f"    Exported [green]{artifact.mp4_path}[/green] "
                f"({artifact.verified_media.width}x{artifact.verified_media.height}, "
                f"{artifact.verified_media.duration_seconds:.1f}s, "
                f"crop={artifact.crop_strategy}, font={artifact.font_used}, rtl={artifact.is_rtl}, "
                f"contrast={artifact.contrast_ratio}:1)"
            )
            if artifact.contrast_warning:
                console.print(f"    [yellow]Contrast Warning:[/yellow] {artifact.contrast_warning}")
    else:
        console.print(
            "[dim]5/5 Skipped MP4 export (no AI-ranked clips and no --export-manual-range / --export-first-sentence-clip specified).[/dim]"
        )

    report = PipelineRunReport(
        input_media=media_info,
        transcript_language=transcript.language,
        transcript_language_probability=transcript.language_probability,
        transcript_low_confidence_warning=transcript.low_confidence_warning,
        sentence_count=len(transcript.sentences),
        word_count=len(transcript.words),
        transcription_seconds=transcript.transcription_seconds,
        analysis_status=analysis_status,
        analysis_message=analysis_message,
        provider=provider_name,
        model=model_name,
        llm_calls=llm_calls,
        clips=clips,
        exported_clips=exported,
    )
    report_path = out_dir / "report.json"
    report_path.write_text(
        json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    console.print(f"\n[bold green]Done.[/bold green] Full report written to: {report_path}")


if __name__ == "__main__":
    app()
