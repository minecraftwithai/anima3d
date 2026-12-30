"""The single entry point of the use cases (SPEC-007)."""

import re
from collections.abc import Iterator, Mapping, Sequence
from importlib import resources
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from anima3d.core.bbmodel.link import describe, link_bones
from anima3d.core.bbmodel.read import parse_bbmodel
from anima3d.core.bbmodel.write import write_animations
from anima3d.core.geometry import apply, bone_corners, rest_matrices
from anima3d.core.motion.motion import Motion
from anima3d.core.motion.tracks import pose_matrices
from anima3d.core.render.frame import Pose3D
from anima3d.core.render.sheet import GIF_FPS, filmstrip, gif_frames, pose_sheet
from anima3d.core.validation import check
from anima3d.domain.animation import AnimationSet, BoneGroup, BonePose, Pose
from anima3d.domain.base import RGBAImage
from anima3d.domain.model import Model
from anima3d.domain.report import (
    AnimationResult,
    DescribeResult,
    ModelFile,
    PoseResult,
    Report,
)
from anima3d.errors import ConflictError, ModelError, SpecError
from anima3d.infra.files import (
    SUFFIX,
    ModelStore,
    digest,
    find_projects,
    gif_bytes,
    png_bytes,
    project_bytes,
    read_project,
)

ANIMATED = "_animated"
SPEC_SUFFIX = ".anim.json"
MAX_LISTED = 50


class AnimationService:
    """Describe models, try poses and make animations."""

    def __init__(self, workdir: Path, model_dirs: Sequence[Path] = ()) -> None:
        """Create the service.

        Args:
            workdir: Where results are written, one folder per model.
            model_dirs: Other folders where the user's models are looked for.
        """
        self.workdir = workdir
        self.model_dirs = tuple(model_dirs)

    # ----------------------------------------------------------------------- queries

    def guide(self) -> str:
        """The animation guide for the AI (SPEC-008)."""
        folder = resources.files("anima3d.application")
        return folder.joinpath("animation_guide.md").read_text(encoding="utf-8")

    def models(self) -> list[ModelFile]:
        """The newest models in the work dir and in ``model_dirs``."""
        paths = find_projects((self.workdir, *self.model_dirs), MAX_LISTED)
        return [ModelFile(path=path, animated=path.stem.endswith(ANIMATED)) for path in paths]

    def describe(self, model: Path) -> DescribeResult:
        """The parts of a model, with a picture of it at rest."""
        _, found, image = _load(model)
        name, saved = self._find(model)
        path = self._draw(name, "rest", found, image, rest_matrices(found))
        return DescribeResult(
            info=describe(found), preview_path=path, saved_as=name if saved else None
        )

    def preview_pose(
        self,
        model: Path,
        bones: Mapping[str, BonePose],
        parents: Mapping[str, str] | None = None,
        groups: Mapping[str, BoneGroup] | None = None,
    ) -> PoseResult:
        """Draw one still pose; nothing is animated or saved.

        Args:
            model: The ``.bbmodel``.
            bones: The pose.
            parents: Links between parts; ``None``: the ones saved with this model, if any.
            groups: New pivots; ``None``: the ones saved with this model, if any.
        """
        _, found, image = _load(model)
        name, saved = self._find(model)
        if parents is None:
            parents = saved.parents if saved else {}
        if groups is None:
            groups = saved.groups if saved else {}
        linked = link_bones(found, parents, groups)
        matrices = pose_matrices(linked, Pose(time=0, bones=dict(bones)))
        heights = [
            float(apply(matrices[bone.name], bone_corners(bone))[:, 1].min())
            for bone in linked.bones
            if bone.cubes
        ]
        path = self._draw(name, "pose", linked, image, matrices)
        return PoseResult(preview_path=path, lowest_point=round(min(heights), 2) + 0.0)

    def load_spec(self, name: str) -> AnimationSet:
        """The spec saved with the result ``name``, to go on with it.

        Raises:
            SpecError: There is no such result.
        """
        saved = self._saved(name)
        if saved is None:
            known = sorted(path.parent.name for path in self.workdir.glob(f"*/*{SPEC_SUFFIX}"))
            listed = ", ".join(known) or "none yet"
            msg = f"there are no animations saved as {name!r}; saved ones: {listed}"
            raise SpecError(msg)
        return saved

    # ----------------------------------------------------------------------- animate

    def animate(self, spec: AnimationSet, *, overwrite: bool = False) -> AnimationResult:
        """Make or replace animations of a model; the others saved with it are kept.

        Args:
            spec: The model, its links and the animations that change. ``parents`` and
                ``groups`` left out keep what was saved.
            overwrite: Discard changes made by hand in the animated project.

        Returns:
            The files, and the report of each animation that was drawn.

        Raises:
            ModelError: The model cannot be used.
            SpecError: The spec does not fit the model.
            ConflictError: The animated project was changed outside anima3d.
        """
        source_path = spec.model.expanduser().resolve()
        source, found, image = _load(source_path)
        name, saved = self._target(spec, source_path, overwrite=overwrite)
        merged = _merge(spec, saved, source_path, name)
        linked = link_bones(found, merged.parents, merged.groups)
        motions = [Motion(linked, animation) for animation in merged.animations]
        project = project_bytes(write_animations(source, linked, motions))

        store = ModelStore(self.workdir / name)
        project_name = f"{name}{ANIMATED}{SUFFIX}"
        if not overwrite:
            store.check_project(project_name)
        fingerprint = digest(project_bytes(source))
        same_model = (
            saved is not None
            and (saved.parents, saved.groups) == (merged.parents, merged.groups)
            and store.source() == fingerprint
        )
        changed = {animation.name for animation in spec.animations}
        files: dict[str, bytes] = {
            project_name: project,
            f"{name}{SPEC_SUFFIX}": merged.model_dump_json(indent=1, exclude_none=True).encode(),
        }
        strips: dict[str, tuple[Path, ...]] = {}
        gifs: dict[str, Path] = {}
        reports: dict[str, Report] = {}
        for motion in motions:
            key = motion.spec.name
            if same_model and key not in changed:
                continue
            made, reports[key] = _render(f"{name}_{key}", motion, image)
            files |= made
            strips[key] = tuple(store.folder / item for item in made if "_strip" in item)
            gifs[key] = store.folder / f"{name}_{key}.gif"
        store.write(files, project=project_name, source=fingerprint)
        for key, paths in strips.items():
            store.remove(f"{name}_{key}_strip*.png", keep=[path.name for path in paths])
        written = [item["name"] for item in _animations(source)] + [
            animation.name for animation in merged.animations
        ]
        return AnimationResult(
            name=name,
            model_path=store.folder / project_name,
            spec_path=store.folder / f"{name}{SPEC_SUFFIX}",
            filmstrips=strips,
            gifs=gifs,
            reports=reports,
            animations=tuple(dict.fromkeys(written)),
        )

    # ----------------------------------------------------------------------- names and files

    def _saved(self, name: str) -> AnimationSet | None:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
            return None
        text = ModelStore(self.workdir / name).read_text(f"{name}{SPEC_SUFFIX}")
        if text is None:
            return None
        try:
            return AnimationSet.model_validate_json(text)
        except ValidationError as exc:
            msg = f"the saved spec of {name!r} is damaged: {exc}"
            raise SpecError(msg) from exc

    def _project(self, name: str) -> Path:
        return (self.workdir / name / f"{name}{ANIMATED}{SUFFIX}").resolve()

    def _find(self, model: Path) -> tuple[str, AnimationSet | None]:
        """The result name for a model: the one it already has, or the first free one."""
        source = model.expanduser().resolve()
        for name in _names(source):
            if self._project(name) == source:
                continue  # building on an animated project: never write over it
            saved = self._saved(name)
            if saved is None or saved.model == source:
                return name, saved
        raise AssertionError  # _names never ends

    def _target(
        self, spec: AnimationSet, source: Path, *, overwrite: bool
    ) -> tuple[str, AnimationSet | None]:
        if spec.name is None:
            return self._find(source)
        if self._project(spec.name) == source:
            msg = f"the result {spec.name!r} would replace the model itself: choose another 'name'"
            raise SpecError(msg)
        saved = self._saved(spec.name)
        if saved is not None and saved.model != source:
            if not overwrite:
                msg = (
                    f"{spec.name!r} already has the animations of {saved.model}: choose another "
                    "'name', or repeat with overwrite=true to replace them"
                )
                raise ConflictError(msg)
            saved = None
        return spec.name, saved

    def _draw(self, name: str, kind: str, model: Model, image: RGBAImage, matrices: Pose3D) -> Path:
        store = ModelStore(self.workdir / name)
        file = f"{name}_{kind}.png"
        store.write({file: png_bytes(pose_sheet(model, image, matrices))})
        return store.folder / file


def _load(path: Path) -> tuple[dict[str, Any], Model, RGBAImage]:
    source = read_project(path.expanduser())
    try:
        model, image = parse_bbmodel(source)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        msg = f"{path} is damaged or not a Blockbench project ({type(exc).__name__}: {exc})"
        raise ModelError(msg) from exc
    return source, model, image


def _animations(source: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [item for item in source.get("animations") or [] if item.get("name")]


def _names(source: Path) -> Iterator[str]:
    """Result names for a model: its file name, then ``_v2``, ``_v3``..."""
    base = re.sub(r"[^a-z0-9]+", "_", source.stem.removesuffix(ANIMATED).lower()).strip("_")
    if not base or not base[0].isalpha():
        base = f"model_{base}".rstrip("_")
    yield base
    number = 2
    while True:
        yield f"{base}_v{number}"
        number += 1


def _merge(spec: AnimationSet, saved: AnimationSet | None, source: Path, name: str) -> AnimationSet:
    given = spec.model_fields_set
    parents, groups = spec.parents, spec.groups
    animations = {animation.name: animation for animation in saved.animations} if saved else {}
    if saved is not None:
        parents = parents if "parents" in given else saved.parents
        groups = groups if "groups" in given else saved.groups
    animations |= {animation.name: animation for animation in spec.animations}
    return AnimationSet(
        model=source,
        name=name,
        parents=parents,
        groups=groups,
        animations=tuple(animations.values()),
    )


def _render(prefix: str, motion: Motion, image: RGBAImage) -> tuple[dict[str, bytes], Report]:
    files = {}
    for index, strip in enumerate(filmstrip(motion, image), start=1):
        suffix = "" if index == 1 else f"_{index}"
        files[f"{prefix}_strip{suffix}.png"] = png_bytes(strip)
    files[f"{prefix}.gif"] = gif_bytes(gif_frames(motion, image), GIF_FPS)
    report = check(motion)
    files[f"{prefix}.report.json"] = report.model_dump_json(indent=1).encode()
    return files, report
