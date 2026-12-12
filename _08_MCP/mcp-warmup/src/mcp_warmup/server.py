from fastmcp import FastMCP

mcp = FastMCP("Leave")

@mcp.tool(description="applying leave using start date")
def apply_leave (start: str, days: int) -> str:
    return f"Applied for {days} days from {start}"


@mcp.resource("leave://policy")
def policy() -> str:
    """The company leave policy."""
    return "20 days of paid leave per year"

@mcp.resource("leave://balance/{employee_id}")
def balance(employee_id: str) -> str:
    return f"{employee_id} has 12 days left"

@mcp.prompt
def draft_request(reason: str) -> str:
    """Draft a leave request."""
    return f"Write a short, polite leave request. Reason: {reason}"

@mcp.tool
def get_leave_policy() -> str:
    """Get the company leave policy. Use this for questions about leave entitlement or rules."""
    return policy()

if __name__ == "__main__":
    mcp.run()