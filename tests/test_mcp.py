import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mentalist import core  # noqa: E402
from mentalist.mcp import McpServer, PROTOCOL_VERSION  # noqa: E402
from mentalist.server import ServerConfig, ServerContext  # noqa: E402


def fake_scanner(username, sites, category, verify, control):
    return {
        "username": username,
        "scan_id": 3,
        "site_count": 1,
        "elapsed": 0.1,
        "summary": {"FOUND": 1, "NOT_FOUND": 0, "UNKNOWN": 0,
                    "ERROR": 0, "SKIPPED": 0},
        "results": [{
            "site": "GitHub", "category": "coding", "status": core.FOUND,
            "url": f"https://github.com/{username}", "http_status": 200,
            "confidence": "high", "evidence": "HTTP 200",
            "elapsed_ms": 5, "cached": False,
        }],
        "diff": None,
    }


class McpTests(unittest.TestCase):
    def setUp(self):
        cfg = ServerConfig(no_cache=True, no_history=True)
        self.ctx = ServerContext(cfg, scanner=fake_scanner)
        self.server = McpServer(self.ctx)

    def tearDown(self):
        self.ctx.close()

    def test_initialize_and_tools(self):
        init = self.server.handle({
            "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["protocolVersion"], PROTOCOL_VERSION)
        self.assertEqual(init["result"]["serverInfo"]["name"], "mentalist")

        tools = self.server.handle({"jsonrpc": "2.0", "id": 2,
                                    "method": "tools/list"})
        names = [t["name"] for t in tools["result"]["tools"]]
        self.assertIn("scan_username", names)
        self.assertIn("list_sites", names)

    def test_scan_and_sites_tools(self):
        sites = self.server.handle({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "list_sites",
                       "arguments": {"category": "security"}}})
        text = sites["result"]["content"][0]["text"]
        self.assertIn("TryHackMe", text)
        self.assertFalse(sites["result"]["isError"])

        scan = self.server.handle({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "scan_username",
                       "arguments": {"username": "tester",
                                     "sites": ["github"], "all": True}}})
        result = scan["result"]
        self.assertFalse(result["isError"])
        self.assertIn("tester", result["content"][0]["text"])
        self.assertIn("GitHub", result["content"][0]["text"])
        self.assertEqual(result["structuredContent"]["summary"]["FOUND"], 1)

    def test_health_and_unknown_method(self):
        health = self.server.handle({"jsonrpc": "2.0", "id": 5,
                                     "method": "tools/call",
                                     "params": {"name": "health",
                                                "arguments": {}}})
        self.assertIn("mentalist", health["result"]["content"][0]["text"])
        bad = self.server.handle({"jsonrpc": "2.0", "id": 6,
                                  "method": "nope"})
        self.assertEqual(bad["error"]["code"], -32601)

    def test_serve_framing(self):
        inp = io.StringIO(
            '{"jsonrpc":"2.0","id":1,"method":"ping"}\n'
            'not json\n'
            '{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        out = io.StringIO()
        self.server.serve(inp, out)
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["result"], {})
        self.assertEqual(lines[1]["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
