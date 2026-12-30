"""AnimationService on disk (SPEC-006, SPEC-007)."""

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from anima3d.application import AnimationService
from anima3d.domain.animation import AnimationSet, BonePose
from anima3d.errors import ConflictError, ModelError, SpecError
from helpers.models import UPPER, humanoid
from helpers.motions import WALK

NOD: dict[str, Any] = {
    "name": "nod",
    "length": 0.5,
    "poses": [{"time": 0.25, "bones": {"head": {"rotation": [-20, 0, 0]}}}],
}


@pytest.fixture
def model(tmp_path: Path) -> Path:
    path = tmp_path / "models" / "Dummy Mob.bbmodel"
    path.parent.mkdir()
    path.write_text(json.dumps(humanoid()), encoding="utf-8")
    return path


@pytest.fixture
def service(tmp_path: Path) -> AnimationService:
    return AnimationService(tmp_path / "out", [tmp_path / "models"])


def request(model: Path, *animations: dict[str, Any], **extra: Any) -> AnimationSet:
    return AnimationSet.model_validate({"model": model, "animations": animations} | extra)


def snapshot(folder: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_writes_every_file(service: AnimationService, model: Path) -> None:  # CA1
    before = model.read_bytes()
    result = service.animate(request(model, WALK, NOD, parents=UPPER))
    assert result.name == "dummy_mob"
    assert result.model_path.name == "dummy_mob_animated.bbmodel"
    assert set(result.reports) == set(result.gifs) == {"walk", "nod"}
    for path in (result.model_path, result.spec_path, *result.gifs.values()):
        assert path.is_file()
    with Image.open(result.gifs["walk"]) as gif:
        total = 0
        for index in range(gif.n_frames):  # type: ignore[attr-defined]
            gif.seek(index)
            total += gif.info["duration"]
        assert total == 1000
    data = json.loads(result.model_path.read_text())
    assert [a["name"] for a in data["animations"]] == ["walk", "nod"]
    assert model.read_bytes() == before  # SPEC-006 CA5
    leftovers = [p for p in result.model_path.parent.iterdir() if p.name.startswith(".tmp")]
    assert leftovers == []


def test_other_animations_are_kept(service: AnimationService, model: Path) -> None:  # CA2
    first = service.animate(request(model, WALK, parents=UPPER))
    strip = first.filmstrips["walk"][0].stat().st_mtime_ns
    second = service.animate(request(model, NOD))
    assert second.animations == ("walk", "nod")
    assert set(second.reports) == {"nod"}  # walk did not change: not drawn again
    assert first.filmstrips["walk"][0].stat().st_mtime_ns == strip
    assert service.load_spec("dummy_mob").parents == UPPER


def test_new_links_redraw_everything(service: AnimationService, model: Path) -> None:
    service.animate(request(model, WALK, NOD))
    again = service.animate(request(model, NOD, parents=UPPER))
    assert set(again.reports) == {"walk", "nod"}


def test_changed_model_redraws_everything(service: AnimationService, model: Path) -> None:
    service.animate(request(model, WALK, NOD))
    model.write_text(json.dumps(humanoid() | {"extra": 1}), encoding="utf-8")
    assert set(service.animate(request(model, NOD)).reports) == {"walk", "nod"}


def test_an_error_changes_nothing(service: AnimationService, model: Path) -> None:  # CA3
    service.animate(request(model, WALK))
    before = snapshot(service.workdir)
    broken = NOD | {"name": "wag", "poses": [{"time": 0, "bones": {"tail": {}}}]}
    with pytest.raises(SpecError, match=r"'wag'.*tail"):
        service.animate(request(model, NOD, broken))
    assert snapshot(service.workdir) == before


def test_same_spec_same_bytes(service: AnimationService, model: Path) -> None:  # CA4
    result = service.animate(request(model, WALK, NOD, parents=UPPER))
    before = snapshot(service.workdir)
    service.animate(service.load_spec(result.name))
    assert snapshot(service.workdir) == before


def test_preview_pose_saves_no_animation(service: AnimationService, model: Path) -> None:  # CA5
    service.animate(request(model, WALK, parents=UPPER))
    before = snapshot(service.workdir)
    result = service.preview_pose(model, {"right_leg": BonePose(rotation=(60, 0, 0))})
    after = snapshot(service.workdir)
    assert after.keys() - before.keys() == {result.preview_path.name}
    assert all(after[name] == content for name, content in before.items())
    with pytest.raises(SpecError, match="no part 'tail'"):
        service.preview_pose(model, {"tail": BonePose()})


def test_manual_changes_are_protected(service: AnimationService, model: Path) -> None:
    result = service.animate(request(model, WALK))  # SPEC-006 CA4
    data = json.loads(result.model_path.read_text())
    data["animations"][0]["length"] = 2
    data["animations"].append({"name": "by_hand", "length": 1})
    result.model_path.write_text(json.dumps(data))
    edited = result.model_path.read_bytes()
    with pytest.raises(ConflictError, match="changed outside anima3d"):
        service.animate(request(model, NOD))
    assert result.model_path.read_bytes() == edited
    # Building on the adjusted file keeps it, and what was made by hand.
    built = service.animate(request(result.model_path, NOD))
    assert built.name == "dummy_mob_v2"
    assert built.animations == ("walk", "by_hand", "nod")
    assert result.model_path.read_bytes() == edited
    assert service.animate(request(result.model_path, NOD)).name == "dummy_mob_v2"
    # Discarding is possible, but only on request.
    service.animate(request(model, NOD), overwrite=True)
    assert "by_hand" not in result.model_path.read_text()


def test_two_models_with_the_same_name(service: AnimationService, model: Path) -> None:
    other = model.parent / "copy" / model.name
    other.parent.mkdir()
    other.write_text(json.dumps(humanoid("other")))
    assert service.animate(request(model, WALK)).name == "dummy_mob"
    assert service.animate(request(other, NOD)).name == "dummy_mob_v2"
    with pytest.raises(ConflictError, match="already has the animations of"):
        service.animate(request(other, NOD, name="dummy_mob"))


def test_result_never_replaces_its_model(service: AnimationService, model: Path) -> None:
    result = service.animate(request(model, WALK))
    with pytest.raises(SpecError, match="replace the model itself"):
        service.animate(request(result.model_path, NOD, name="dummy_mob"))


def test_old_strips_are_removed(service: AnimationService, model: Path) -> None:
    long = NOD | {"poses": [{"time": i / 40, "bones": {}} for i in range(20)]}
    assert len(service.animate(request(model, long)).filmstrips["nod"]) == 2
    result = service.animate(request(model, NOD))
    strips = sorted(p.name for p in result.model_path.parent.glob("*strip*"))
    assert strips == ["dummy_mob_nod_strip.png"]


def test_describe_and_list(service: AnimationService, model: Path) -> None:
    first = service.describe(model)
    assert first.saved_as is None
    assert first.preview_path.is_file()
    service.animate(request(model, WALK))
    assert service.describe(model).saved_as == "dummy_mob"
    found = {item.path.name: item.animated for item in service.models()}
    assert found == {"Dummy Mob.bbmodel": False, "dummy_mob_animated.bbmodel": True}


def test_missing_things_say_what_to_do(service: AnimationService, tmp_path: Path) -> None:
    with pytest.raises(SpecError, match="none yet"):
        service.load_spec("ghost")
    with pytest.raises(SpecError):
        service.load_spec("../ghost")
    with pytest.raises(ModelError, match="no model at"):
        service.describe(tmp_path / "ghost.bbmodel")
    with pytest.raises(ModelError, match=r"not a \.bbmodel"):
        service.describe(tmp_path / "ghost.json")
    for text in ("{", "[]", '{"meta": {"format_version": "5.0"}, "textures": 3}'):
        bad = tmp_path / "bad.bbmodel"
        bad.write_text(text)
        with pytest.raises(ModelError):
            service.describe(bad)
