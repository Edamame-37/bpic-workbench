"""Render and export PM4Py Petri nets for the F10 visualization workflow."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile
from typing import Final

from pm4py.objects.petri_net.obj import Marking, PetriNet
from pm4py.visualization.petri_net import visualizer


SUPPORTED_IMAGE_FORMATS: Final[frozenset[str]] = frozenset({"svg", "png"})
GRAPHVIZ_INSTALL_HINT: Final = (
    "Graphviz 'dot' tidak ditemukan. Instal Graphviz, tambahkan folder bin ke PATH, "
    "lalu verifikasi dengan perintah 'dot -V'."
)


class PetriNetVisualizationError(RuntimeError):
    """Raised when a Petri net cannot be rendered or exported safely."""


def _validate_model(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
) -> None:
    if not isinstance(net, PetriNet):
        raise PetriNetVisualizationError(
            f"Model harus berupa PetriNet PM4Py, bukan {type(net).__name__}."
        )
    if not isinstance(initial_marking, Marking):
        raise PetriNetVisualizationError(
            "Initial marking harus berupa Marking PM4Py."
        )
    if not isinstance(final_marking, Marking):
        raise PetriNetVisualizationError(
            "Final marking harus berupa Marking PM4Py."
        )
    if not net.places and not net.transitions:
        raise PetriNetVisualizationError(
            "Petri net kosong; tidak ada place atau transition untuk divisualisasikan."
        )


def _graphviz_candidates() -> tuple[Path, ...]:
    candidates: list[Path] = []
    if os.name == "nt":
        for environment_name in ("ProgramFiles", "ProgramFiles(x86)"):
            base = os.environ.get(environment_name)
            if base:
                candidates.append(Path(base) / "Graphviz" / "bin" / "dot.exe")
    return tuple(candidates)


def ensure_graphviz_available() -> Path:
    """Return the Graphviz executable and support its default Windows install path."""

    discovered = shutil.which("dot")
    if discovered:
        return Path(discovered)

    for candidate in _graphviz_candidates():
        if not candidate.is_file():
            continue
        graphviz_bin = str(candidate.parent)
        path_entries = os.environ.get("PATH", "").split(os.pathsep)
        if graphviz_bin not in path_entries:
            os.environ["PATH"] = graphviz_bin + os.pathsep + os.environ.get("PATH", "")
        return candidate

    raise PetriNetVisualizationError(GRAPHVIZ_INSTALL_HINT)


def _render_image_bytes(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
    image_format: str,
) -> bytes:
    _validate_model(net, initial_marking, final_marking)
    normalized_format = image_format.lower().lstrip(".")
    if normalized_format not in SUPPORTED_IMAGE_FORMATS:
        supported = ", ".join(sorted(SUPPORTED_IMAGE_FORMATS))
        raise PetriNetVisualizationError(
            f"Format gambar '{image_format}' tidak didukung. Gunakan: {supported}."
        )
    ensure_graphviz_available()

    try:
        graph = visualizer.apply(
            net,
            initial_marking,
            final_marking,
            parameters={
                "format": normalized_format,
                "set_rankdir": "LR",
                "bgcolor": "white",
                "font_size": "11",
            },
        )
        image_bytes = graph.pipe(format=normalized_format)
    except PetriNetVisualizationError:
        raise
    except Exception as exc:
        detail = str(exc).strip()
        message = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
        raise PetriNetVisualizationError(
            f"Gagal merender Petri net ke {normalized_format.upper()}: {message}"
        ) from exc

    if not image_bytes:
        raise PetriNetVisualizationError(
            f"Renderer menghasilkan berkas {normalized_format.upper()} kosong."
        )
    return image_bytes


def render_petri_net_svg(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
) -> bytes:
    """Render a Petri net and both markings as an SVG document."""

    return _render_image_bytes(net, initial_marking, final_marking, "svg")


def export_petri_net_image(
    net: PetriNet,
    initial_marking: Marking,
    final_marking: Marking,
    destination: str | Path,
) -> Path:
    """Export a complete Petri net image atomically as SVG or PNG."""

    output_path = Path(destination)
    image_format = output_path.suffix.lower().lstrip(".")
    if image_format not in SUPPORTED_IMAGE_FORMATS:
        supported = ", ".join(f".{item}" for item in sorted(SUPPORTED_IMAGE_FORMATS))
        raise PetriNetVisualizationError(
            f"Ekstensi output harus salah satu dari: {supported}."
        )

    image_bytes = _render_image_bytes(
        net,
        initial_marking,
        final_marking,
        image_format,
    )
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
        if isinstance(exc, PetriNetVisualizationError):
            raise
        detail = str(exc).strip()
        message = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
        raise PetriNetVisualizationError(
            f"Gagal menyimpan gambar Petri net: {message}"
        ) from exc

    if not output_path.is_file() or output_path.stat().st_size == 0:
        output_path.unlink(missing_ok=True)
        raise PetriNetVisualizationError("File hasil ekspor kosong atau tidak terbentuk.")
    return output_path
