"""Files on disk: projects, specs, pictures. Writes are all or nothing (SPEC-006, SPEC-007)."""

import hashlib
import io
import json
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from anima3d.domain.base import RGBAImage
from anima3d.errors import ConflictError, ModelError

SUFFIX = ".bbmodel"
STATE = ".anima3d.json"
"""Remembers the project anima3d wrote, to notice when someone else changed it."""
_GIF_COLORS = 255
_GIF_EXACT = 16
_PACK = np.array([1 << 16, 1 << 8, 1], dtype=np.uint32)


def read_project(path: Path) -> dict[str, Any]:
    """The JSON of a ``.bbmodel``.

    Raises:
        ModelError: The file does not exist, is not a ``.bbmodel`` or is not valid JSON.
    """
    if path.suffix.lower() != SUFFIX:
        msg = f"{path} is not a {SUFFIX} file"
        raise ModelError(msg)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        msg = f"there is no model at {path}: check the path (texture-gen returns it as model_path)"
        raise ModelError(msg) from exc
    except (OSError, ValueError) as exc:
        msg = f"{path} cannot be read as a Blockbench project: {exc}"
        raise ModelError(msg) from exc
    if not isinstance(data, dict):
        msg = f"{path} is not a Blockbench project"
        raise ModelError(msg)
    return data


def project_bytes(data: Mapping[str, Any]) -> bytes:
    """A project as stable bytes."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()


def png_bytes(image: RGBAImage) -> bytes:
    """An image as PNG."""
    buffer = io.BytesIO()
    Image.fromarray(image).save(buffer, "PNG")
    return buffer.getvalue()


def gif_bytes(frames: Sequence[RGBAImage], fps: int) -> bytes:
    """Opaque frames as an animated GIF with one palette.

    It always repeats, also for animations that play once, so the user does not miss it.
    ``1000 / fps`` must be a multiple of 10 ms, the unit of the format.
    """
    # Every color of the animation goes to the palette once; frames only look it up.
    packed = [frame[:, :, :3].astype(np.uint32) @ _PACK for frame in frames]
    seen = np.zeros(1 << 24, dtype=np.bool_)
    for frame in packed:
        seen[frame] = True
    codes = np.flatnonzero(seen)
    colors = np.stack([codes >> 16, codes >> 8 & 255, codes & 255], axis=1).astype(np.uint8)
    chart = Image.fromarray(colors[None]).quantize(
        _GIF_COLORS - _GIF_EXACT, dither=Image.Dither.NONE
    )
    lookup = np.zeros(1 << 24, dtype=np.uint8)
    lookup[codes] = np.asarray(chart)[0] + _GIF_EXACT
    # The quantizer sees each color once, so the sky would weigh as much as a rare shade: the
    # colors that cover the most pixels keep their exact value.
    some = np.concatenate([packed[index].ravel() for index in {0, len(packed) // 2}])
    values, counts = np.unique(some, return_counts=True)
    common = values[np.argsort(-counts, kind="stable")[:_GIF_EXACT]]
    lookup[common] = np.arange(len(common))
    exact = np.zeros((_GIF_EXACT, 3), dtype=np.uint8)
    exact[: len(common)] = np.stack([common >> 16, common >> 8 & 255, common & 255], axis=1)
    palette = [*exact.ravel().tolist(), *(chart.getpalette() or [])]
    indexed = [Image.fromarray(lookup[frame]) for frame in packed]
    for image in indexed:
        image.putpalette(palette)
    buffer = io.BytesIO()
    indexed[0].save(
        buffer,
        "GIF",
        save_all=True,
        append_images=indexed[1:],
        duration=1000 // fps,
        loop=0,
        disposal=1,
    )
    return buffer.getvalue()


class ModelStore:
    """The folder of one animated model."""

    def __init__(self, folder: Path) -> None:
        """Use ``folder``; it is created on the first write."""
        self.folder = folder

    def check_project(self, name: str) -> None:
        """Refuse to replace a project that was changed outside anima3d.

        Raises:
            ConflictError: The file on disk is not the one anima3d wrote.
        """
        path = self.folder / name
        if not path.exists():
            return
        if self._state().get(name) != digest(path.read_bytes()):
            msg = (
                f"{path} was changed outside anima3d (probably in Blockbench), and writing would "
                "lose those changes. Ask the user, then: use that file as 'model' to build on "
                "it, or set another 'name', or repeat with overwrite=true to discard the changes"
            )
            raise ConflictError(msg)

    def source(self) -> str | None:
        """Fingerprint of the model the results were made from."""
        return self._state().get("source")

    def write(
        self, files: Mapping[str, bytes], *, project: str | None = None, source: str = ""
    ) -> None:
        """Write every file or none.

        Args:
            files: File name -> content.
            project: The name whose content is remembered for ``check_project``.
            source: Fingerprint of the original model, remembered with it.
        """
        self.folder.mkdir(parents=True, exist_ok=True)
        content = dict(files)
        if project is not None:
            state = {project: digest(files[project]), "source": source}
            content[STATE] = json.dumps(state, indent=1, sort_keys=True).encode()
        with tempfile.TemporaryDirectory(dir=self.folder, prefix=".tmp-") as staging:
            for name, payload in content.items():
                (Path(staging) / name).write_bytes(payload)
            for name in content:
                (Path(staging) / name).replace(self.folder / name)

    def remove(self, pattern: str, keep: Sequence[str]) -> None:
        """Delete old generated files that match ``pattern`` and are not in ``keep``."""
        for path in self.folder.glob(pattern):
            if path.name not in keep:
                path.unlink()

    def read_text(self, name: str) -> str | None:
        """A text file of the folder, or ``None`` when it does not exist."""
        path = self.folder / name
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def _state(self) -> dict[str, str]:
        text = self.read_text(STATE)
        try:
            found = json.loads(text) if text else {}
        except ValueError:
            return {}
        return found if isinstance(found, dict) else {}


def digest(content: bytes) -> str:
    """Fingerprint of a file."""
    return hashlib.sha256(content).hexdigest()


def find_projects(folders: Sequence[Path], limit: int) -> list[Path]:
    """The newest ``.bbmodel`` files in ``folders`` and up to two levels below."""
    found: dict[Path, float] = {}
    for folder in folders:
        for pattern in ("*", "*/*", "*/*/*"):
            for path in folder.glob(pattern + SUFFIX):
                if path.is_file():
                    found[path.resolve()] = path.stat().st_mtime
    return sorted(found, key=lambda path: (-found[path], str(path)))[:limit]
