"""Command-line interface: ``python -m tracker run --source samples/demo.mp4``."""

from pathlib import Path
from typing import Annotated, Any

import typer

from tracker.config import (
    AppConfig,
    ConfigError,
    DetectorConfig,
    PipelineConfig,
    SourceConfig,
    load_config,
)
from tracker.core.errors import TrackerError
from tracker.core.pipeline import PipelineBuilder, RunSummary
from tracker.core.sinks import VideoFileSink, WindowSink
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
    return config.model_copy(update={"source": source_cfg, "detector": detector_cfg})


def _default_output_path(config: PipelineConfig) -> Path:
    stem = config.source.path.stem if config.source.path else config.source.kind
    suffix = ".avi" if config.output.codec == "XVID" else ".mp4"
    return config.output.dir / f"{stem}_annotated{suffix}"


def _load(config_path: Path | None) -> AppConfig:
    app_config = load_config(config_path)
    configure_logging(app_config.runtime.log_level, json=app_config.runtime.log_json)
    return app_config


@app.command()
def run(  # noqa: PLR0917 - Typer maps each parameter to a CLI option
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
) -> None:
    """Process a video and save an annotated copy."""
    try:
        app_config = _load(config)
        pipeline_cfg = _apply_overrides(
            app_config.pipeline,
            source=source,
            confidence=confidence,
            classes=classes,
            model=model,
        )
        summary, output_path = _run(
            pipeline_cfg, app_config.runtime.models_dir, output, show, max_frames
        )
    except (ConfigError, TrackerError, ValueError) as exc:
        typer.secho(f"Error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(EXIT_USAGE) from None
    except KeyboardInterrupt:
        typer.secho("Stopped.", err=True)
        raise typer.Exit(EXIT_INTERRUPTED) from None

    typer.secho(
        f"Done: {summary.frames} frames, {summary.unique_tracks} tracked objects, "
        f"{summary.average_fps:.1f} FPS -> {output_path}",
        fg=typer.colors.GREEN,
        err=True,
    )


def _run(
    config: PipelineConfig,
    models_dir: Path,
    output: Path | None,
    show: bool,
    max_frames: int | None,
) -> tuple[RunSummary, Path]:
    output_path = output or _default_output_path(config)
    video_source = create_source(config.source)
    builder = PipelineBuilder.from_config(config, models_dir).with_source(video_source)
    builder.add_sink(VideoFileSink(output_path, fps=video_source.fps, codec=config.output.codec))
    window: WindowSink | None = None
    if show:
        try:
            window = WindowSink()
        except TrackerError:
            video_source.close()
            raise
        builder.add_sink(window)
    pipeline = builder.build()
    if window is not None:
        window.on_quit = pipeline.stop
    return pipeline.run(max_frames=max_frames), output_path
