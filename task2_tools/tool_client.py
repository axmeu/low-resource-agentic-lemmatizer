import json
import subprocess
import sys
import urllib.request


class LocalClient:
    def __init__(self, toolbox):
        self.toolbox = toolbox

    def call(self, name, args):
        return self.toolbox.call(name, args)


class HttpClient:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")

    def tools(self):
        with urllib.request.urlopen(f"{self.base_url}/tools", timeout=30) as response:
            return json.load(response)["tools"]

    def call(self, name, args):
        request = urllib.request.Request(
            f"{self.base_url}/call", data=json.dumps({"tool": name, "args": args}).encode("utf-8"), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.load(response)["result"]


class McpStdioClient:
    def __init__(self, command):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.counter = 0
        self.request("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "spelll-agent", "version": "1.0"}})

    def request(self, method, params=None):
        self.counter += 1
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.counter, "method": method, "params": params or {}}) + "\n")
        self.process.stdin.flush()
        response = json.loads(self.process.stdout.readline())
        if "error" in response:
            raise RuntimeError(response["error"]["message"])
        return response["result"]

    def tools(self):
        return self.request("tools/list")["tools"]

    def call(self, name, args):
        result = self.request("tools/call", {"name": name, "arguments": args})
        return "".join(block.get("text", "") for block in result["content"])

    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=10)

    @classmethod
    def for_language(cls, language, workdir, raw="all"):
        return cls([sys.executable, "-m", "task2_tools.mcp_server", "--language", language, "--raw", raw, "--workdir", str(workdir)])
