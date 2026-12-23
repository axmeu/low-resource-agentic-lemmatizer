import subprocess
import sys
import tempfile
import time

from task2_tools.tool_client import HttpClient, McpStdioClient


def main():
    work = tempfile.mkdtemp()
    server = subprocess.Popen([sys.executable, "-m", "task2_tools.tool_server", "--language", "wolof", "--port", "8791", "--workdir", work + "/http"])
    try:
        time.sleep(4)
        client = HttpClient("http://127.0.0.1:8791")
        print("http tools:", [t["name"] for t in client.tools()])
        print("http attested:", client.call("attested", {"text": "bëggoon"}))
        print("http validate:", client.call("validate_rules", {"code": "def lemmatize(form):\n    return form\n"}))
    finally:
        server.terminate()
    mcp = McpStdioClient.for_language("wolof", work + "/mcp")
    try:
        print("mcp tools:", [t["name"] for t in mcp.tools()])
        print("mcp stem_candidates:", mcp.call("stem_candidates", {"text": "bëggoon"}))
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
