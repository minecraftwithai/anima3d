"""``anima3d-mcp`` through the MCP client (SPEC-008)."""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ImageContent, TextContent

from anima3d.adapters.mcp.paths import PathPolicy
from anima3d.adapters.mcp.server import INSTRUCTIONS, build_server, model_dirs
from anima3d.application import AnimationService
from helpers.models import UPPER, humanoid
from helpers.motions import WALK

pytestmark = pytest.mark.anyio

TOOLS = {
    "get_animation_guide",
    "list_models",
    "describe_model",
    "preview_pose",
    "animate",
    "get_animation_spec",
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def model(tmp_path: Path) -> Path:
    path = tmp_path / "models" / "dummy.bbmodel"
    path.parent.mkdir()
    path.write_text(json.dumps(humanoid()), encoding="utf-8")
    return path


@pytest.fixture
def server(tmp_path: Path, model: Path) -> MCPServer:
    work = tmp_path / "out"
    policy = PathPolicy(workdir=work, allowed=(work, model.parent))
    return build_server(AnimationService(work, [model.parent]), policy)


def text(result: CallToolResult) -> str:
    block = result.content[0]
    assert isinstance(block, TextContent)
    return block.text


def examples(source: str) -> list[dict[str, Any]]:
    return [json.loads(block) for block in re.findall(r"```json\n(.*?)```", source, re.S)]


def instruction_example() -> dict[str, Any]:
    start = INSTRUCTIONS.index('{"model"')
    found: dict[str, Any] = json.JSONDecoder().raw_decode(INSTRUCTIONS[start:])[0]
    return found


GUIDE = examples(AnimationService(Path()).guide())


async def test_every_tool_over_stdio(tmp_path: Path, model: Path) -> None:  # CA1
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from anima3d.adapters.mcp.server import main; main([])"],
        env={
            **os.environ,
            "ANIMA3D_WORKDIR": str(tmp_path / "out"),
            "ANIMA3D_ALLOWED_DIRS": str(tmp_path),
            "ANIMA3D_MODEL_DIRS": str(model.parent),
        },
    )
    async with Client(params) as client:
        tools = await client.list_tools()
        assert {tool.name for tool in tools.tools} == TOOLS
        assert all(tool.description for tool in tools.tools)
        assert client.instructions == INSTRUCTIONS
        assert "Method" in text(await client.call_tool("get_animation_guide", {}))
        listed = json.loads(text(await client.call_tool("list_models", {})))
        path = listed["models"][0]["path"]
        assert path == str(model)
        described = await client.call_tool("describe_model", {"model_path": path})
        assert {bone["name"] for bone in json.loads(text(described))["bones"]} >= {"head", "body"}
        assert isinstance(described.content[1], ImageContent)
        pose = await client.call_tool(
            "preview_pose",
            {"model_path": path, "bones": {"body": {"rotation": [-30, 0, 0]}}, "parents": UPPER},
        )
        assert json.loads(text(pose))["lowest_point"] == 0
        assert isinstance(pose.content[1], ImageContent)
        spec = {"model": path, "parents": UPPER, "animations": [WALK]}
        made = await client.call_tool("animate", {"spec": spec})
        assert not made.is_error, text(made)
        summary = json.loads(text(made))
        assert Path(summary["gifs"]["walk"]).read_bytes().startswith(b"GIF89a")
        assert [type(block) for block in made.content] == [TextContent, TextContent, ImageContent]
        saved = json.loads(text(await client.call_tool("get_animation_spec", {"name": "dummy"})))
        assert saved["parents"] == UPPER


@pytest.mark.parametrize("index", range(len(GUIDE) + 1))
async def test_examples_work(server: MCPServer, model: Path, index: int) -> None:  # CA2
    example = [*GUIDE, instruction_example()][index]
    async with Client(server) as client:
        result = await client.call_tool("animate", {"spec": example | {"model": str(model)}})
    assert not result.is_error, text(result)
    ((_, report),) = json.loads(text(result))["reports"].items()
    serious = [issue for issue in report["issues"] if issue["severity"] == "warning"]
    assert serious == []


def test_guide_has_the_promised_examples() -> None:
    names = {example["animations"][0]["name"] for example in GUIDE}
    assert {"idle", "walk", "attack", "death"} < names


async def test_only_allowed_files(server: MCPServer, model: Path, tmp_path: Path) -> None:  # CA3
    secret = tmp_path / "secret.bbmodel"
    secret.write_text(model.read_text())
    link = model.parent / "link.bbmodel"
    link.symlink_to(secret)
    async with Client(server) as client:
        for path in (secret, link, model.parent / ".." / "secret.bbmodel"):
            for tool, arguments in (
                ("describe_model", {"model_path": str(path)}),
                ("preview_pose", {"model_path": str(path), "bones": {}}),
                ("animate", {"spec": {"model": str(path), "animations": [WALK]}}),
            ):
                result = await client.call_tool(tool, arguments)
                assert result.is_error
                assert "not allowed" in text(result)
        result = await client.call_tool("get_animation_spec", {"name": "../../secret"})
        assert result.is_error
        spec = {"model": str(model), "name": "../x", "animations": [WALK]}
        assert (await client.call_tool("animate", {"spec": spec})).is_error
    assert not (tmp_path / "out").exists()


async def test_errors_say_what_to_do(server: MCPServer, model: Path) -> None:  # CA4
    wrong = WALK | {"poses": [{"time": 0, "bones": {"tail": {"rotation": [1, 0, 0]}}}]}
    async with Client(server) as client:
        result = await client.call_tool(
            "animate", {"spec": {"model": str(model), "animations": [wrong]}}
        )
        assert result.is_error
        assert "use one of" in text(result)
        late = WALK | {"mirror_half": False, "poses": [{"time": 9, "bones": {}}]}
        result = await client.call_tool(
            "animate", {"spec": {"model": str(model), "animations": [late]}}
        )
        assert result.is_error
        assert "use times up to" in text(result)


def test_model_dirs() -> None:
    assert model_dirs({}) == [Path.home() / "texture-gen-out"]
    assert model_dirs({"ANIMA3D_MODEL_DIRS": f"/a{os.pathsep}/b"}) == [Path("/a"), Path("/b")]
