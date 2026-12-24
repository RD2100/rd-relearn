"""Run from an isolated environment with mcp installed."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import bridge
from memory import Memory


async def test():
    with tempfile.TemporaryDirectory(prefix="验证 MCP ") as tmp:
        env = {"LOCALAPPDATA": tmp, "HOME": tmp}
        with patch.dict(os.environ, env):
            path = bridge.notebook()
        cmd = StdioServerParameters(command=sys.executable, args=[
            "-E", "-s", "-B", "-X", "utf8", str(bridge.ROOT / "bridge.py"), "serve"],
            env=env, cwd=Path(tmp))
        async with stdio_client(cmd) as streams, ClientSession(*streams) as client:
            await client.initialize()
            assert {t.name for t in (await client.list_tools()).tools} == {"rd_recall", "rd_suggest"}

            async def invoke(tool, **kwargs):
                reply = await client.call_tool("rd_" + tool, {"scene": "演示", **kwargs})
                assert not reply.isError
                return json.loads(reply.content[0].text)

            assert (await invoke("suggest", action="样例"))["status"] == "pending"
            assert (await invoke("recall"))["status"] == "none"
            book = Memory(path)
            try:
                book.change("Agent", 1, "approve")
                assert (await invoke("recall"))["action"] == "样例"
                await invoke("suggest", action="截图")
                book.change("Agent", 2, "approve", 1)
                assert (await invoke("recall"))["action"] == "截图"
                book.change("Agent", 2, "stop")
                assert (await invoke("recall"))["status"] == "none"
            finally:
                book.db.close()
    print("MCP lifecycle OK")


if __name__ == "__main__":
    asyncio.run(test())
