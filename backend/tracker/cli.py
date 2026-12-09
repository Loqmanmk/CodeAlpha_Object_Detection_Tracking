"""Command-line interface: ``python -m tracker run --source samples/demo.mp4``."""

from collections.abc import Mapping
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated, Any

import typer

from tracker.config import (
    AppConfig,
    ConfigError,
    DetectorConfig,
    PipelineConfig,
    SourceConfig,
    TrackerConfig,
    load_config,
)
from tracker.core.errors import TrackerError
from tracker.core.pipeline import PipelineBuilder, RunSummary
from tracker.core.sinks import CsvEventLogger, VideoFileSink, WindowSink
from tracker.core.sources import create_source
from tracker.logging_setup import configure_logging, get_logger

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Detect, track and count objects in a video.",
)
logger = get_logger(__name__)

EXIT_USAGE = 2
EXIT_INTERRUPTED = 130


@app.callback()
def main() -> None:
    """Detect, track and count objects in a video."""


def _apply_overrides(
    config: PipelineConfig,
    *,
    source: Path | None,
    confidence: float | None,
    classes: str | None,
    model: str | None,
    tracker: str | None = None,
) -> PipelineConfig:
    """Return a re-validated copy of ``config`` with CLI flags applied."""
    source_cfg = config.source
    if source is not None:
        source_cfg = SourceConfig.model_validate(
            {**config.source.model_dump(), "kind": "file", "path": source}
        )
    detector_updates: dict[str, Any] = {}
    if confidence is not None:
        detector_updates["confidence"] = confidence
    if classes is not None:
        detector_updates["classes"] = [c.strip() for c in classes.split(",") if c.strip()]
    if model is not None:
        detector_updates["model"] = model
    detector_cfg = DetectorConfig.model_validate(
        {**config.detector.model_dump(), **detector_updates}
    )
    tracker_cfg = config.tracker
    if tracker is not None:
        tracker_cfg = TrackerConfig.model_validate({**config.tracker.model_dump(), "name": tracker})
    return config.model_copy(
        update={"source": source_cfg, "detector": detector_cfg, "tracker": tracker_cfg}
    )


def _default_output_path(config: PipelineConfig) -> Path:
    stem = config.source.path.stem if config.source.path else config.source.kind
    suffix = ".avi" if config.output.codec == "XVID" else ".mp4"
    return config.output.dir / f"{stem}_annotated{suffix}"


def _load(config_path: Path | None) -> AppConfig:
    app_config = load_config(config_path)
    configure_logging(app_config.runtime.log_level, json=app_config.runtime.log_json)
    return app_config


@app.command()
def run(  # noqa: PLR0913, PLR0917 - Typer maps each parameter to a CLI option
    source: Annotated[
        Path | None, typer.Option("--source", "-s", help="Video file to process.")
    ] = None,
    config: Annotated[
        Path | None, typer.Option("--config", "-c", help="Pipeline YAML file.")
    ] = None,
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Where to save the annotated video.")
    ] = None,
    show: Annotated[
        bool, typer.Option("--show", help="Also show a live window (not available in Docker).")
    ] = False,
    max_frames: Annotated[
        int | None, typer.Option("--max-frames", min=1, help="Stop after this many frames.")
    ] = None,
    confidence: Annotated[
        float | None, typer.Option("--conf", min=0.0, max=1.0, help="Confidence threshold.")
    ] = None,
    classes: Annotated[
        str | None, typer.Option("--classes", help="Comma-separated classes, e.g. person,car.")
    ] = None,
    model: Annotated[
        str | None, typer.Option("--model", help="Model weights, e.g. yolo11n.pt.")
    ] = None,
    events: Annotated[
        Path | None,
        typer.Option("--events", help="Where to save the events CSV (default: next to video)."),
    ] = None,
    tracker: Annotated[
        str | None, typer.Option("--tracker", help="deepsort, sort or bytetrack.")
    ] = None,
) -> None:
    """Process a video, save an annotated copy and a CSV of crossings and zone visits."""
    try:
        app_config = _load(config)
        pipeline_cfg = _apply_overrides(
            app_config.pipeline,
            source=source,
            confidence=confidence,
            classes=classes,
            model=model,
            tracker=tracker,
        )
        output_path = output or _default_output_path(pipeline_cfg)
        events_path = events or output_path.with_name(
            output_path.stem.removesuffix("_annotated") + "_events.csv"
        )
        summary = _run(
            pipeline_cfg,
            app_config.runtime.models_dir,
            output_path=output_path,
            events_path=events_path,
            show=show,
            max_frames=max_frames,
        )
    except (ConfigError, TrackerError, ValueError) as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(EXIT_USAGE) from None
    except KeyboardInterrupt:
        typer.secho("Stopped.", err=True)
        raise typer.Exit(EXIT_INTERRUPTED) from None

    counts = ""
    if "line_counter.in" in summary.stats:
        counts = (
            f", IN {summary.stats['line_counter.in']} / OUT {summary.stats['line_counter.out']}"
        )
    typer.secho(
        f"Done: {summary.frames} frames, {summary.unique_tracks} tracked objects{counts}, "
        f"{summary.average_fps:.1f} FPS with {pipeline_cfg.tracker.name} -> {output_path} "
        f"(events: {events_path})",
        fg=typer.colors.GREEN,
        err=True,
    )
    for line in _zone_summary(summary.stats):
        typer.secho(line, err=True)


def _zone_summary(stats: Mapping[str, int | float]) -> list[str]:
    """One readable line per zone, e.g. ``Zone parking: 3 visits, average 4.2 s``."""
    zones = sorted({key.split(".")[1] for key in stats if key.startswith("zone_dwell.")})
    lines = []
    for zone in zones:
        key = f"zone_dwell.{zone}"
        lines.append(
            f"Zone {zone}: {stats.get(f'{key}.visits', 0)} visits, "
            f"average {stats.get(f'{key}.avg_dwell_s', 0)} s, "
            f"longest {stats.get(f'{key}.max_dwell_s', 0)} s, "
            f"{stats.get(f'{key}.inside', 0)} still inside"
        )
    return lines


def _run(
    config: PipelineConfig,
    models_dir: Path,
    *,
    output_path: Path,
    events_path: Path,
    show: bool,
    max_frames: int | None,
) -> RunSummary:
    # Open the window first: it is the only optional piece that can refuse to start.
    window = WindowSink() if show else None
    with ExitStack() as cleanup:
        # Until the pipeline exists, release anything opened here if a later step fails.
        video_source = create_source(config.source)
        cleanup.callback(video_source.close)
        csv_logger = CsvEventLogger(events_path)
        cleanup.callback(csv_logger.close)
        builder = (
            PipelineBuilder.from_config(config, models_dir)
            .with_source(video_source)
            .add_sink(VideoFileSink(output_path, fps=video_source.fps, codec=config.output.codec))
            .add_event_sink(csv_logger)
        )
        if window is not None:
            builder.add_sink(window)
        pipeline = builder.build()
        cleanup.pop_all()  # the pipeline now owns (and will close) these resources
    if window is not None:
        window.on_quit = pipeline.stop
    return pipeline.run(max_frames=max_frames)
