"""The frame-processing pipeline and its builder.

Pipeline / Chain: each frame flows through
``VideoSource -> Detector -> Tracker -> [Analyzers] -> Renderer -> [Sinks]``.
Components are injected through the constructor (Dependency Inversion), so
tests swap any stage for a fake and the CLI and web server share this code.
"""

import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

from tracker.config import PipelineConfig
from tracker.core.analyzers import AnalyzerFactory
from tracker.core.detectors import DetectorFactory
from tracker.core.device import resolve_device
from tracker.core.domain import Frame, Track, VideoFrame
from tracker.core.events import EventBus
from tracker.core.fps import FpsMeter
from tracker.core.history import TrackHistory
from tracker.core.interfaces import (
    Analyzer,
    Detector,
    EventSink,
    FrameSink,
    LineOverlayProvider,
    RenderContext,
    Renderer,
    Tracker,
    VideoSource,
    Warmable,
    ZoneOverlayProvider,
)
from tracker.core.rendering import OpenCvRenderer
from tracker.core.sources import create_source
from tracker.core.trackers import TrackerFactory
from tracker.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class FrameResult:
    """Output of one pipeline step."""

    annotated: Frame
    detections: int
    tracks: Sequence[Track]
    fps: float
    stats: Mapping[str, int | float] = field(default_factory=dict)
    frame_index: int = 0
    timestamp: float = 0.0
    """Position of the frame in the source (video time for files)."""
    unique_tracks: int = 0


@dataclass(frozen=True, slots=True)
class RunSummary:
    """What happened during one ``Pipeline.run``."""

    frames: int
    detections: int
    unique_tracks: int
    elapsed_seconds: float
    stopped_early: bool
    stats: Mapping[str, int | float] = field(default_factory=dict)
    """Analyzer stats after the last frame, e.g. ``{"line_counter.in": 3}``."""

    @property
    def average_fps(self) -> float:
        """Processed frames per second of wall-clock time."""
        return self.frames / self.elapsed_seconds if self.elapsed_seconds > 0 else 0.0


class Pipeline:
    """Runs every stage for each frame and owns the lifetime of its resources.

    ``tracker=None`` gives a detection-only pipeline (raw boxes, no IDs),
    which is useful for benchmarking the detector on its own.
    """

    def __init__(  # noqa: PLR0913 - one injected collaborator per pipeline stage
        self,
        source: VideoSource,
        detector: Detector,
        renderer: Renderer,
        *,
        tracker: Tracker | None = None,
        analyzers: Sequence[Analyzer] = (),
        sinks: Sequence[FrameSink] = (),
        event_sinks: Sequence[EventSink] = (),
        history: TrackHistory | None = None,
        fps_meter: FpsMeter | None = None,
        listeners: Sequence[Callable[[FrameResult], None]] = (),
        log_every: int = 100,
    ) -> None:
        self._source = source
        self._detector = detector
        self._renderer = renderer
        self._tracker = tracker
        self._analyzers = tuple(analyzers)
        self._sinks = tuple(sinks)
        self._event_sinks = tuple(event_sinks)  # subscribed by the builder; closed here
        self._history = history or TrackHistory(max_points=30, forget_after=30)
        self._fps = fps_meter or FpsMeter()
        self._listeners = tuple(listeners)
        self._log_every = max(1, log_every)
        self._seen_track_ids: set[int] = set()
        self._stop = threading.Event()

    def stop(self) -> None:
        """Ask the run loop to finish after the current frame (thread-safe)."""
        self._stop.set()

    def process_frame(self, frame: VideoFrame) -> FrameResult:
        """Run one frame through every stage."""
        detections = self._detector.detect(frame.image)
        tracks = self._tracker.update(detections, frame.image) if self._tracker else []
        self._history.update(tracks)
        self._seen_track_ids.update(track.track_id for track in tracks)
        stats: dict[str, int | float] = {}
        info = frame.info
        for analyzer in self._analyzers:
            analyzer.process(tracks, info)
            stats.update(
                {f"{analyzer.name}.{key}": value for key, value in analyzer.stats().items()}
            )
        fps = self._fps.tick()
        context = RenderContext(
            fps=fps,
            stats=stats,
            detections=() if self._tracker else detections,
            trails=self._history.trails(),
            lines=[a.line_overlay() for a in self._analyzers if isinstance(a, LineOverlayProvider)],
            zones=[
                zone
                for a in self._analyzers
                if isinstance(a, ZoneOverlayProvider)
                for zone in a.zone_overlays()
            ],
        )
        annotated = self._renderer.render(frame.image, tracks, context)
        for sink in self._sinks:
            sink.write(annotated)
        result = FrameResult(
            annotated=annotated,
            detections=len(detections),
            tracks=tracks,
            fps=fps,
            stats=stats,
            frame_index=frame.index,
            timestamp=frame.timestamp,
            unique_tracks=len(self._seen_track_ids),
        )
        for listener in self._listeners:
            listener(result)
        return result

    def run(self, max_frames: int | None = None) -> RunSummary:
        """Process frames until the source ends, ``stop()`` is called or ``max_frames``.

        The source and every sink are released even if a stage raises or the
        user presses Ctrl+C, so no camera or file handle is left open.
        """
        frames = detections = 0
        stats: Mapping[str, int | float] = {}
        started = time.perf_counter()
        logger.info("pipeline_started", sinks=[type(s).__name__ for s in self._sinks])
        try:
            with self._source as source:
                for frame in source.frames():
                    if self._stop.is_set() or (max_frames is not None and frames >= max_frames):
                        break
                    result = self.process_frame(frame)
                    frames += 1
                    detections += result.detections
                    stats = result.stats
                    if frames % self._log_every == 0:
                        logger.info(
                            "pipeline_progress",
                            frames=frames,
                            fps=round(result.fps, 2),
                            detections_in_frame=result.detections,
                            active_tracks=len(result.tracks),
                        )
        finally:
            self._close_sinks()
        summary = RunSummary(
            frames=frames,
            detections=detections,
            unique_tracks=len(self._seen_track_ids),
            elapsed_seconds=time.perf_counter() - started,
            stopped_early=self._stop.is_set(),
            stats=stats,
        )
        logger.info(
            "pipeline_finished",
            frames=summary.frames,
            detections=summary.detections,
            unique_tracks=summary.unique_tracks,
            average_fps=round(summary.average_fps, 2),
            **summary.stats,
        )
        return summary

    def _close_sinks(self) -> None:
        closeables: list[FrameSink | EventSink] = [*self._sinks, *self._event_sinks]
        for sink in closeables:
            try:
                sink.close()
            except Exception:
                logger.exception("sink_close_failed", sink=type(sink).__name__)


class PipelineBuilder:
    """Builder: wires a ``Pipeline`` from configuration.

    Any component can be supplied explicitly (tests, the web layer); the
    rest are created from config through the factories.
    """

    def __init__(self, config: PipelineConfig, models_dir: Path) -> None:
        self._config = config
        self._models_dir = models_dir
        self._source: VideoSource | None = None
        self._detector: Detector | None = None
        self._tracker: Tracker | None = None
        self._renderer: Renderer | None = None
        self._sinks: list[FrameSink] = []
        self._event_sinks: list[EventSink] = []
        self._listeners: list[Callable[[FrameResult], None]] = []
        self._bus = EventBus()

    @property
    def event_bus(self) -> EventBus:
        """The bus analyzers publish to; subscribe extra handlers here."""
        return self._bus

    @classmethod
    def from_config(cls, config: PipelineConfig, models_dir: Path) -> Self:
        """Start a builder for ``config``."""
        return cls(config, models_dir)

    def with_source(self, source: VideoSource) -> Self:
        """Use an already-open source instead of the configured one."""
        self._source = source
        return self

    def with_detector(self, detector: Detector) -> Self:
        """Use a given detector instead of creating one from config."""
        self._detector = detector
        return self

    def with_tracker(self, tracker: Tracker) -> Self:
        """Use a given tracker instead of creating one from config."""
        self._tracker = tracker
        return self

    def with_renderer(self, renderer: Renderer) -> Self:
        """Use a given renderer instead of the default OpenCV one."""
        self._renderer = renderer
        return self

    def add_sink(self, sink: FrameSink) -> Self:
        """Send annotated frames to ``sink`` as well."""
        self._sinks.append(sink)
        return self

    def with_event_bus(self, bus: EventBus) -> Self:
        """Publish events on an existing bus (the web layer shares one per session)."""
        self._bus = bus
        return self

    def add_result_listener(self, listener: Callable[[FrameResult], None]) -> Self:
        """Call ``listener`` after every frame (live stats in web mode)."""
        self._listeners.append(listener)
        return self

    def add_event_sink(self, sink: EventSink) -> Self:
        """Subscribe ``sink`` to every event; the pipeline closes it when done."""
        self._event_sinks.append(sink)
        return self

    def build(self) -> Pipeline:
        """Create missing components and return a ready pipeline."""
        cfg = self._config
        source = self._source or create_source(cfg.source)
        try:
            detector = self._detector or DetectorFactory.create(cfg.detector, self._models_dir)
            if cfg.detector.warmup and isinstance(detector, Warmable):
                detector.warmup()
            tracker = self._tracker or TrackerFactory.create(
                cfg.tracker, resolve_device(cfg.detector.device)
            )
        except BaseException:
            source.close()  # do not leak the capture if a model fails to load
            raise
        forget_after = cfg.tracker.max_age
        for sink in self._event_sinks:
            self._bus.subscribe(sink.handle)
        return Pipeline(
            source,
            detector,
            self._renderer or OpenCvRenderer(cfg.rendering),
            tracker=tracker,
            analyzers=AnalyzerFactory.create_all(cfg.analyzers, self._bus, forget_after),
            sinks=self._sinks,
            event_sinks=self._event_sinks,
            listeners=self._listeners,
            history=TrackHistory(
                max_points=cfg.rendering.trail_length,
                forget_after=forget_after,
            ),
            fps_meter=FpsMeter(window=cfg.rendering.fps_window),
        )
