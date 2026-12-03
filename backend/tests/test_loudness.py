"""A video this app made leaves at the platforms' loudness; an upload does not."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.engines import render_engine
from app.schemas.project import MusicConfig


@pytest.fixture
def captured(monkeypatch):
    seen: list[list[str]] = []

    async def run(args, ffmpeg_binary):
        seen.append(args)

    monkeypatch.setattr(render_engine, "_run_ffmpeg", run)
    return seen


def _graph(args: list[str]) -> tuple[str, str]:
    graph = args[args.index("-filter_complex") + 1]
    maps = [args[i + 1] for i, a in enumerate(args) if a == "-map"]
    return graph, maps[-1]


@pytest.mark.parametrize("with_music", [False, True])
async def test_a_made_video_is_normalised_with_or_without_music(tmp_path, captured, with_music):
    track = tmp_path / "m.mp3"
    track.write_bytes(b"")
    music = MusicConfig(enabled=with_music, track_path=str(track) if with_music else None)
    await render_engine.finalize_render(
        Path("v.mp4"), Path("s.ass"), music, tmp_path / "o.mp4",
        render_engine.RenderTarget(720, 1280, 30), normalize_loudness=True,
    )
    graph, audio = _graph(captured[0])
    assert audio == "[anorm]"
    assert f"loudnorm=I={render_engine.LOUDNESS_TARGET}" in graph
    assert ("[aout]loudnorm" in graph) is with_music
    assert ("[0:a]loudnorm" in graph) is not with_music


async def test_an_upload_keeps_its_own_level(tmp_path, captured):
    await render_engine.finalize_render(
        Path("v.mp4"), Path("s.ass"), MusicConfig(enabled=False), tmp_path / "o.mp4",
        render_engine.RenderTarget(720, 1280, 30),
    )
    graph, audio = _graph(captured[0])
    assert "loudnorm" not in graph and audio == "0:a?"
