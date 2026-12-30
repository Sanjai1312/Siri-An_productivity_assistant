from mcp.server.fastmcp import FastMCP

from integrations import status
from store import Store, settings

server = FastMCP("NOVA")


@server.tool()
def system_status() -> str:
    """Read CPU, memory and disk utilization."""
    c = settings()
    s = Store(c)
    if "status" in c["disabled"] or "status" in c["confirm"]:
        s.audit("DENIED", "MCP status")
        raise PermissionError("Interactive approval unavailable")
    s.audit("MCP", "status")
    return status()


if __name__ == "__main__":
    server.run()
