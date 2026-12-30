"""MCP server behind the ``anima3d-mcp`` command (stdio), for Claude Desktop and Claude Code.

Every tool calls ``AnimationService`` only. Domain errors become tool errors whose message the
model reads; tools that draw return the picture.
"""

import argparse
import base64
import json
import os
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, ImageContent, TextContent
from pydantic import Field

from anima3d.adapters.mcp.paths import PathPolicy
from anima3d.application import AnimationService
from anima3d.domain.animation import AnimationSet, BoneGroup, BonePose
from anima3d.domain.report import AnimationResult
from anima3d.errors import Anima3dError

SERVER_NAME = "anima3d"
ENV_MODEL_DIRS = "ANIMA3D_MODEL_DIRS"
"""Environment variable with the folders of the user's models (default: texture-gen's)."""
TEXTURE_GEN_OUT = "texture-gen-out"

INSTRUCTIONS = """\
Animates Minecraft mobs: 3D models in Blockbench's format (.bbmodel), such as the ones the
texture-gen tools make (their 'model_path'). You are the animator: the user describes any movement
in their own words, you write poses over time, the tool computes what is between them and returns a
filmstrip you can see. There is no list of animation types: whatever is described can be animated.

Before the first animation of a conversation, call get_animation_guide (method, directions, timing
and complete examples).

Flow: list_models (if you do not have the path) -> describe_model -> link the parts ('parents') and
add missing pivots ('groups', e.g. one that carries the whole mob, to jump or fall) -> preview_pose
for the key poses -> animate -> LOOK at the filmstrip and compare it with each part of the user's
description -> correct and call animate again, as many times as something is wrong -> tell the user
where the GIF and the animated .bbmodel are.

Rotations are degrees [x, y, z] added to the rest pose; the mob looks to -z and +x is its right:
x+ swings a hanging part (arm, leg) FORWARD and tilts an upright part (head, body) BACKWARD; y+
turns to the mob's left; z+ swings a hanging part to its right and tilts an upright part to its
left. Positions are pixels, y up.

{"model": "/path/mob.bbmodel", "parents": {"head": "body", "right_arm": "body",
"left_arm": "body"}, "animations": [{"name": "greet", "length": 1.2, "loop": "once", "poses": [
{"time": 0, "bones": {"right_arm": {"rotation": [0, 0, 0]}, "head": {"rotation": [0, 0, 0]}}},
{"time": 0.3, "bones": {"right_arm": {"rotation": [0, 0, 150]}, "head": {"rotation": [0, 0, 8]}}},
{"time": 0.5, "bones": {"right_arm": {"rotation": [0, 0, 125]}}},
{"time": 0.7, "bones": {"right_arm": {"rotation": [0, 0, 150]}}},
{"time": 0.9, "bones": {"right_arm": {"rotation": [0, 0, 125]}, "head": {"rotation": [0, 0, 8]}}},
{"time": 1.2, "bones": {"right_arm": {"rotation": [0, 0, 0]}, "head": {"rotation": [0, 0, 0]}}}]}]}

The report informs and never stops anything: a warning is fine when the description asks for it.
Sending an animation again with the same name replaces it; the others are kept. The user may adjust
the result in Blockbench: if animate says the file was changed, ask them before overwriting.
"""

ModelPath = Annotated[str, Field(description="Path of the .bbmodel.")]
Parents = Annotated[
    dict[str, str] | None,
    Field(description="Child part -> parent part. Null: the links saved with this model."),
]
Groups = Annotated[
    dict[str, BoneGroup] | None,
    Field(description="New pivots by name. Null: the ones saved with this model."),
]


@contextmanager
def _tool_errors() -> Iterator[None]:
    """Turn anima3d errors into tool errors, whose message the model can act on."""
    try:
        yield
    except Anima3dError as exc:
        raise ToolError(str(exc)) from exc


def _text(data: dict[str, Any]) -> TextContent:
    return TextContent(type="text", text=json.dumps(data, ensure_ascii=False))


def _image(path: Path) -> ImageContent:
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return ImageContent(type="image", data=data, mime_type="image/png")


def _animated(result: AnimationResult) -> CallToolResult:
    summary = {
        "name": result.name,
        "model_path": str(result.model_path),
        "gifs": {name: str(path) for name, path in result.gifs.items()},
        "animations_in_the_model": list(result.animations),
        "reports": {
            name: report.model_dump(mode="json", exclude_none=True)
            for name, report in result.reports.items()
        },
    }
    content: list[Any] = [_text(summary)]
    for name, paths in result.filmstrips.items():
        for index, path in enumerate(paths, start=1):
            part = f" ({index} of {len(paths)})" if len(paths) > 1 else ""
            caption = (
                f"Filmstrip of {name!r}{part}: time goes right, then down; SIDE view (the front "
                "points right) above FRONT view; yellow labels are your poses."
            )
            content += [TextContent(type="text", text=caption), _image(path)]
    return CallToolResult(content=content)


def model_dirs(environ: dict[str, str]) -> list[Path]:
    """Where the user's models are: ``ANIMA3D_MODEL_DIRS``, or texture-gen's output folder."""
    listed = [item for item in environ.get(ENV_MODEL_DIRS, "").split(os.pathsep) if item]
    return [Path(item).expanduser() for item in listed] or [Path.home() / TEXTURE_GEN_OUT]


def build_server(
    service: AnimationService | None = None, policy: PathPolicy | None = None
) -> MCPServer:
    """Create the MCP server with its tools.

    Args:
        service: The facade to call; by default one writing to ``policy.workdir``.
        policy: Allowed paths; by default read from the environment.

    Returns:
        The server, ready to ``run()``.
    """
    environ = dict(os.environ)
    policy = policy or PathPolicy.from_env(environ)
    service = service or AnimationService(policy.workdir, model_dirs(environ))
    server = MCPServer(SERVER_NAME, instructions=INSTRUCTIONS)

    @server.tool()
    def get_animation_guide() -> str:
        """How to animate well: method, directions, timing and complete examples.

        Read it before the first animation of a conversation.
        """
        return service.guide()

    @server.tool()
    def list_models() -> dict[str, Any]:
        """The user's .bbmodel files, newest first (texture-gen's and the animated ones)."""
        return {"models": [item.model_dump(mode="json") for item in service.models()]}

    @server.tool(structured_output=False)
    def describe_model(model_path: ModelPath) -> CallToolResult:
        """The parts of a model (names, pivots, sizes, contacts) and a picture of it at rest.

        'saved_as' is set when this model already has animations: read them with
        get_animation_spec.
        """
        with _tool_errors():
            result = service.describe(policy.check(Path(model_path)))
            summary = result.info.model_dump(mode="json") | {"saved_as": result.saved_as}
            return CallToolResult(content=[_text(summary), _image(result.preview_path)])

    @server.tool(structured_output=False)
    def preview_pose(
        model_path: ModelPath,
        bones: Annotated[
            dict[str, BonePose], Field(description="Part or group name -> what it does.")
        ],
        parents: Parents = None,
        groups: Groups = None,
    ) -> CallToolResult:
        """Draw one still pose from four sides, to get it right before animating.

        Nothing is animated or saved. 'lowest_point' is the height of the lowest corner (0 is the
        ground).
        """
        with _tool_errors():
            path = policy.check(Path(model_path))
            result = service.preview_pose(path, bones, parents, groups)
            summary = {"lowest_point": result.lowest_point}
            return CallToolResult(content=[_text(summary), _image(result.preview_path)])

    @server.tool(structured_output=False)
    def animate(
        spec: AnimationSet,
        overwrite: Annotated[
            bool,
            Field(
                description="Discard changes made by hand in the animated project. Only after "
                "asking the user."
            ),
        ] = False,
    ) -> CallToolResult:
        """Make or replace animations of a model.

        Returns the report, the paths (GIF for the user, animated .bbmodel) and a filmstrip of
        each animation. Animations already made for the model and not in 'spec' are kept, and so
        are 'parents' and 'groups' when they are left out.
        """
        with _tool_errors():
            checked = spec.model_copy(update={"model": policy.check(spec.model)})
            return _animated(service.animate(checked, overwrite=overwrite))

    @server.tool()
    def get_animation_spec(
        name: Annotated[str, Field(description="'name' of the result, or 'saved_as'.")],
    ) -> dict[str, Any]:
        """The saved spec of an animated model (links, groups, animations), to go on with it."""
        with _tool_errors():
            spec = service.load_spec(name)
        data: dict[str, Any] = spec.model_dump(mode="json", exclude_none=True)
        return data

    return server


def main(argv: Sequence[str] | None = None) -> None:
    """Run the ``anima3d-mcp`` server over stdio (console-script entry point).

    Args:
        argv: Command-line arguments; defaults to ``sys.argv[1:]``.
    """
    parser = argparse.ArgumentParser(
        prog="anima3d-mcp",
        description=(
            "anima3d MCP server (stdio), for Claude Desktop or Claude Code. Environment: "
            "ANIMA3D_WORKDIR (output folder, default ~/anima3d-out), ANIMA3D_MODEL_DIRS (where "
            "the models are, default ~/texture-gen-out) and ANIMA3D_ALLOWED_DIRS (readable "
            "folders, default home); lists are separated by ':' or ';' on Windows."
        ),
    )
    parser.parse_args(argv)
    build_server().run()
