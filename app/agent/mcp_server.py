from mcp.server import MCPServer


mcp = MCPServer("NexusFlow Accounting")


@mcp.tool()
def difference_cents(
    expected_cents: int,
    paid_cents: int
) -> dict:

    """计算应付金额与实付金额的差额，单位为分。"""

    difference = expected_cents - paid_cents

    return {
        "expected_cents": expected_cents,
        "paid_cents": paid_cents,
        "difference_cents": difference,
        "matched": difference == 0
    }


if __name__ == "__main__":

    mcp.run(
        transport="stdio"
    )