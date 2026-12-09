from collections.abc import Sequence
from pathlib import Path

import pytest

from tests.fakes import FakeDetector, FakeSource, FakeTracker, ListSink, RecordingAnalyzer
from tracker.config import DeepSortConfig, PipelineConfig, RenderingConfig
from tracker.core.domain import Frame, Track
from tracker.core.history import TrackHistory
from tracker.core.interfaces import RenderContext
from tracker.core.pipeline import Pipeline, PipelineBuilder
from tracker.core.rendering import OpenCvRenderer
from tracker.core.sinks import CsvEventLogger
from tracker.core.trackers import DeepSortTracker, MobileNetEmbedder


def _pipeline(source: FakeSource, sink: ListSink, detector: FakeDetector | None = None) -> Pipeline:
    return Pipeline(
        source,
        detector or FakeDetector(),
        OpenCvRenderer(RenderingConfig()),
        sinks=[sink],
    )


def test_every_frame_flows_through_every_stage() -> None:
    source, sink, detector = FakeSource(count=3), ListSink(), FakeDetector()

    summary = _pipeline(source, sink, detector).run()

    assert summary.frames == 3
    assert summary.detections == 3
    assert detector.calls == 3
    assert len(sink.frames) == 3
    assert all(frame.any() for frame in sink.frames), "boxes should be drawn"
    assert source.closed
    assert sink.closed
    assert not summary.stopped_early


def test_max_frames_limits_processing() -> None:
    sink = ListSink()

    summary = _pipeline(FakeSource(count=5), sink).run(max_frames=2)

    assert summary.frames == 2
    assert len(sink.frames) == 2


def test_stop_ends_the_run_and_releases_resources() -> None:
    source = FakeSource(count=5)

    class StopAfterFirst(ListSink):
        def write(self, frame: Frame) -> None:
            super().write(frame)
            pipeline.stop()

    sink = StopAfterFirst()
    pipeline = _pipeline(source, sink)
    summary = pipeline.run()

    assert summary.frames == 1
    assert summary.stopped_early
    assert source.closed
    assert sink.closed


def test_resources_are_released_when_a_stage_fails() -> None:
    class Boom(FakeDetector):
        def detect(self, frame: Frame) -> list:  # type: ignore[type-arg]
            raise RuntimeError("model crashed")

    source, sink = FakeSource(), ListSink()

    with pytest.raises(RuntimeError, match="model crashed"):
        _pipeline(source, sink, Boom()).run()

    assert source.closed
    assert sink.closed


def test_builder_wires_injected_components_and_warms_up(tmp_path: Path) -> None:
    detector, sink = FakeDetector(), ListSink()

    pipeline = (
        PipelineBuilder.from_config(PipelineConfig(), tmp_path)
        .with_source(FakeSource(count=2))
        .with_detector(detector)
        .add_sink(sink)
        .build()
    )
    pipeline.run()

    assert detector.warmed_up
    assert len(sink.frames) == 2


def test_builder_closes_source_if_detector_creation_fails(tmp_path: Path) -> None:
    class BrokenWarmup(FakeDetector):
        def warmup(self) -> None:
            raise RuntimeError("no weights")

    source = FakeSource()

    with pytest.raises(RuntimeError, match="no weights"):
        (
            PipelineBuilder.from_config(PipelineConfig(), tmp_path)
            .with_source(source)
            .with_detector(BrokenWarmup())
            .build()
        )

    assert source.closed


def test_ids_persist_across_frames_with_a_real_tracker() -> None:
    """Spec test: FakeSource (3 frames) + FakeDetector + real Deep SORT."""
    tracker = DeepSortTracker(
        DeepSortConfig(n_init=1), MobileNetEmbedder(device="cpu", batch_size=4)
    )
    recorder, sink = RecordingAnalyzer(), ListSink()
    pipeline = Pipeline(
        FakeSource(count=3),
        FakeDetector(),
        OpenCvRenderer(RenderingConfig()),
        tracker=tracker,
        analyzers=[recorder],
        sinks=[sink],
    )

    summary = pipeline.run()

    ids_per_frame = [[t.track_id for t in tracks] for tracks in recorder.frames]
    confirmed = [ids for ids in ids_per_frame if ids]
    assert len(confirmed) >= 2, ids_per_frame
    assert all(ids == confirmed[0] for ids in confirmed), ids_per_frame
    assert summary.unique_tracks == 1
    assert len(sink.frames) == 3


def test_trails_and_stats_reach_the_renderer() -> None:
    contexts: list[RenderContext] = []

    class SpyRenderer:
        def render(self, frame: Frame, tracks: Sequence[Track], context: RenderContext) -> Frame:
            contexts.append(context)
            return frame

    pipeline = Pipeline(
        FakeSource(count=3),
        FakeDetector(),
        SpyRenderer(),
        tracker=FakeTracker(),
        analyzers=[RecordingAnalyzer()],
        history=TrackHistory(max_points=10, forget_after=5),
    )

    pipeline.run()

    assert len(contexts[-1].trails[1]) == 3
    assert contexts[-1].stats == {"recorder.frames": 3}
    assert contexts[-1].detections == (), "raw boxes are hidden once a tracker runs"
    assert contexts[-1].fps > 0


def test_line_crossings_flow_to_stats_events_and_csv(tmp_path: Path) -> None:
    """FakeDetector moves a box right; a vertical line in the middle counts it."""
    config = PipelineConfig.model_validate(
        {"analyzers": {"line_counter": {"id": "middle", "start": [0.5, 0.0], "end": [0.5, 1.0]}}}
    )
    csv_logger = CsvEventLogger(tmp_path / "events.csv")
    received: list[object] = []
    builder = (
        PipelineBuilder.from_config(config, tmp_path)
        .with_source(FakeSource(count=20))
        .with_detector(FakeDetector())
        .with_tracker(FakeTracker())
        .add_event_sink(csv_logger)
    )
    builder.event_bus.subscribe(received.append)

    summary = builder.build().run()

    # Walking down the vertical line, the right-hand side is screen-left,
    # so moving right is "out".
    assert summary.stats["line_counter.out"] == 1
    assert summary.stats["line_counter.in"] == 0
    assert len(received) == 1
    rows = (tmp_path / "events.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 2
    assert ",line_crossed,1,person,out,middle," in rows[1]


def test_disabled_line_counter_is_not_built(tmp_path: Path) -> None:
    config = PipelineConfig.model_validate({"analyzers": {"line_counter": {"enabled": False}}})

    summary = (
        PipelineBuilder.from_config(config, tmp_path)
        .with_source(FakeSource(count=2))
        .with_detector(FakeDetector())
        .with_tracker(FakeTracker())
        .build()
        .run()
    )

    assert summary.stats == {}
