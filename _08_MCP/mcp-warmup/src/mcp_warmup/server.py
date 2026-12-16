import logging
import os
import sys
from pathlib import Path

import mcp_types
from fastmcp import Context, FastMCP

# stdout carries the MCP protocol over stdio, so log only to stderr and a file.
# Override with MCP_WARMUP_LOG_FILE; default is the current working directory.
LOG_FILE = Path(os.environ.get("MCP_WARMUP_LOG_FILE", "leave_server.log")).resolve()
logging.basicConfig(
    level=logging.INFO,
    format=f"%(asctime)s [pid {os.getpid()}] %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stderr), logging.FileHandler(LOG_FILE, encoding="utf-8")],
)
log = logging.getLogger("leave")

mcp = FastMCP("Leave")

@mcp.tool(description="applying leave using start date")
async def apply_leave(start: str, days: int, ctx: Context) -> str:
    log.info("tool apply_leave start=%s days=%s", start, days)
    await ctx.info(f"Applying {days} days of leave from {start}")  # sent to the client
    if days > 20:
        await ctx.warning(f"{days} days exceeds the 20-day yearly policy")
    return f"Applied for {days} days from {start}"


@mcp.tool(description="apply leave, but ask the user to confirm first (needs a client that supports elicitation)")
async def apply_leave_confirmed(start: str, days: int, ctx: Context) -> str:
    try:
        answer = await ctx.elicit(f"Apply {days} days of leave from {start}?", response_type=bool)
    except Exception as e:  # client didn't announce `elicitation`, or the protocol has no back-channel
        log.warning("elicitation unavailable: %s", e)
        return f"Not applied: this client can't ask for confirmation ({type(e).__name__})"
    if answer.action == "decline":
        return "Not applied: you declined"
    if answer.action == "cancel":
        return "Not applied: cancelled"
    if not answer.data:
        return "Not applied: you answered no"
    log.info("tool apply_leave_confirmed start=%s days=%s", start, days)
    return f"Applied for {days} days from {start}"


@mcp.resource("leave://policy")
def policy() -> str:
    """The company leave policy."""
    log.info("resource leave://policy")
    return "20 days of paid leave per year"

@mcp.resource("leave://balance/{employee_id}")
def balance(employee_id: str) -> str:
    log.info("resource leave://balance/%s", employee_id)
    return f"{employee_id} has 12 days left"

@mcp.prompt
def draft_request(reason: str) -> str:
    """Draft a leave request."""
    log.info("prompt draft_request reason=%s", reason)
    return f"Write a short, polite leave request. Reason: {reason}"

@mcp.tool
def get_leave_policy() -> str:
    """Get the company leave policy. Use this for questions about leave entitlement or rules."""
    log.info("tool get_leave_policy")
    return policy()

REASONS = ["wedding", "medical", "vacation", "family emergency"]


@mcp.completion
def complete(ref, argument, _context):
    """Autocomplete the `reason` argument of the draft_request prompt."""
    if isinstance(ref, mcp_types.PromptReference) and ref.name == "draft_request" and argument.name == "reason":
        log.info("completion draft_request.reason prefix=%r", argument.value)
        return [r for r in REASONS if r.startswith(argument.value.lower())]
    return None


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8000)