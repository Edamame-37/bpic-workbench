"""Compatibility facade for validated Petri-net rendering and image export."""

from __future__ import annotations

from pathlib import Path
import tempfile
from typing import Final

from pm4py.objects.petri_net.obj import Marking, PetriNet

from src.core.petri_layout.config import DEFAULT_CONFIG, LayoutConfig
from src.core.petri_layout.graphviz_engine import GraphvizLayoutError, find_graphviz, run_graphviz
from src.core.petri_layout.model import PetriNetSemanticError
from src.core.petri_layout.pipeline import (
    PetriNetLayoutError,
    PetriNetRenderResult,
    render_petri_net as _render_validated,
)

SUPPORTED_IMAGE_FORMATS: Final[frozenset[str]] = frozenset({"svg", "png"})


class PetriNetVisualizationError(RuntimeError):
    """Raised when a Petri net cannot be rendered or exported safely."""


def ensure_graphviz_available() -> Path:
    try:
        return find_graphviz()
    except GraphvizLayoutError as exc:
        raise PetriNetVisualizationError(str(exc)) from exc


def render_petri_net(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
    *,
    config: LayoutConfig = DEFAULT_CONFIG,
    force: bool = False,
) -> PetriNetRenderResult:
    try:
        return _render_validated(
            net,
            initial_marking,
            final_marking,
            config=config,
            force=force,
        )
    except (PetriNetSemanticError, PetriNetLayoutError, GraphvizLayoutError) as exc:
        raise PetriNetVisualizationError(str(exc)) from exc
    except Exception as exc:
        detail = str(exc).strip()
        message = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
        raise PetriNetVisualizationError(f"Gagal merender Petri net: {message}") from exc


def render_petri_net_svg(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
) -> bytes:
    """Preserve the original public API while using the validated pipeline."""

    return render_petri_net(net, initial_marking, final_marking).svg_bytes


def _render_image_bytes(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
    image_format: str,
) -> bytes:
    normalized = image_format.lower().lstrip(".")
    if normalized not in SUPPORTED_IMAGE_FORMATS:
        raise PetriNetVisualizationError(
            f"Format gambar '{image_format}' tidak didukung. Gunakan: png, svg."
        )
    result = render_petri_net(net, initial_marking, final_marking)
    if normalized == "svg":
        return result.svg_bytes
    try:
        return run_graphviz(result.dot_source, normalized, DEFAULT_CONFIG.dot_timeout_seconds)
    except GraphvizLayoutError as exc:
        raise PetriNetVisualizationError(str(exc)) from exc


def _write_atomic(image_bytes: bytes, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=output_path.suffix,
            prefix=f".{output_path.stem}-",
            dir=output_path.parent,
            delete=False,
        ) as temporary_file:
            temporary_file.write(image_bytes)
            temporary_path = Path(temporary_file.name)
        temporary_path.replace(output_path)
    except Exception as exc:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        detail = str(exc).strip()
        message = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
        raise PetriNetVisualizationError(f"Gagal menyimpan gambar Petri net: {message}") from exc
    if not output_path.is_file() or output_path.stat().st_size == 0:
        output_path.unlink(missing_ok=True)
        raise PetriNetVisualizationError("File hasil ekspor kosong atau tidak terbentuk.")
    return output_path


def export_render_result(result: PetriNetRenderResult, destination: str | Path) -> Path:
    output_path = Path(destination)
    image_format = output_path.suffix.lower().lstrip(".")
    if image_format not in SUPPORTED_IMAGE_FORMATS:
        raise PetriNetVisualizationError("Ekstensi output harus salah satu dari: .png, .svg.")
    if image_format == "svg":
        image_bytes = result.svg_bytes
    else:
        try:
            image_bytes = run_graphviz(
                result.dot_source,
                image_format,
                DEFAULT_CONFIG.dot_timeout_seconds,
            )
        except GraphvizLayoutError as exc:
            raise PetriNetVisualizationError(str(exc)) from exc
    return _write_atomic(image_bytes, output_path)


def export_petri_net_image(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
    destination: str | Path,
) -> Path:
    return export_render_result(
        render_petri_net(net, initial_marking, final_marking),
        destination,
    )
