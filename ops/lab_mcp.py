# /// script
# requires-python = ">=3.12"
# dependencies = ["mcp>=1.12,<2"]
# ///
"""Optional local MCP transport. Start the lab server separately."""

from mcp.server.fastmcp import FastMCP
from tools import run

mcp = FastMCP("Grocery performance lab")


@mcp.tool()
def get_cluster_capacity() -> dict:
    """Inspect the available allocation and priority reservation."""
    return run("capacity")


@mcp.tool()
def check_active_work(paths: list[str] | None = None) -> dict:
    """Check intended repository paths or actual local changes against open changes."""
    return run("check", paths=paths)


@mcp.tool()
def inspect_proposal() -> dict:
    """Read the search launch change on release/142."""
    return run("proposal")


@mcp.tool()
def run_benchmark(requests: int = 150, repeats: int = 1, include_stress: bool = False) -> dict:
    """Queue a comparison on available test capacity. Use 50, 150, 250 or 500 requests."""
    return run("start", n=requests, reps=repeats, stress=include_stress)


@mcp.tool()
def pause_comparison() -> dict:
    """Yield after finishing the current trial."""
    return run("pause")


@mcp.tool()
def resume_comparison() -> dict:
    """Resume a paused run if inputs match and the runner is free."""
    return run("resume")


@mcp.tool()
def get_experiment_results() -> dict:
    """Get per-trial measurements, projected bills, gate decisions and event history."""
    return run("report")


if __name__ == "__main__":
    mcp.run()
