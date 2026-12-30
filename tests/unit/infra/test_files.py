"""Pictures and safe writes."""

import io
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from anima3d.infra.files import ModelStore, gif_bytes


def frames(colors: int) -> list[np.ndarray]:
    rng = np.random.default_rng(1)
    table = rng.integers(0, 256, (colors, 3), dtype=np.uint8)
    out = []
    for _ in range(3):
        image = np.full((20, 30, 4), 255, dtype=np.uint8)
        image[:, :, :3] = table[rng.integers(0, colors, (20, 30))]
        out.append(image)
    return out


@pytest.mark.parametrize(("colors", "error"), [(1, 0), (200, 0), (600, 60)])
def test_gif_keeps_the_colors(colors: int, error: int) -> None:
    images = frames(colors)
    with Image.open(io.BytesIO(gif_bytes(images, 10))) as gif:
        for index, image in enumerate(images[: gif.n_frames]):  # type: ignore[attr-defined]
            gif.seek(index)
            read = np.asarray(gif.convert("RGB")).astype(int)
            assert np.abs(read - image[:, :, :3]).max() <= error
        assert gif.info["duration"] in (100, 300)
        assert gif.info["loop"] == 0


def test_a_failed_write_leaves_the_folder_as_it_was(tmp_path: Path) -> None:
    store = ModelStore(tmp_path / "a")
    store.write({"x.txt": b"old"})
    with pytest.raises(TypeError):
        store.write({"x.txt": b"new", "y.txt": None})  # type: ignore[dict-item]
    assert [p.name for p in store.folder.iterdir()] == ["x.txt"]
    assert (store.folder / "x.txt").read_bytes() == b"old"


def test_gif_keeps_the_background_exact() -> None:
    """A color that covers half of the image is not mixed with thousands of rare shades."""
    sky = (188, 198, 208)
    image = np.full((80, 100, 4), 255, dtype=np.uint8)
    image[:, :, :3] = sky
    image[40:, :, :3] = np.random.default_rng(3).integers(0, 256, (40, 100, 3))
    with Image.open(io.BytesIO(gif_bytes([image, image[::-1]], 10))) as gif:
        for index, row in enumerate((5, 75)):
            gif.seek(index)
            assert gif.convert("RGB").getpixel((50, row)) == sky
