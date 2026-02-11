import asyncio
from mcp.client.http import HTTPClient

async def call_tool_async(tool_name: str, question: str):
    client = HTTPClient("http://127.0.0.1:8000/mcp")
    await client.connect()

    result = await client.call_tool(
        tool_name,
        {"question": question}
    )
    await client.close()
    return result

def call_mcp_tool(tool_name: str, question: str):
    return asyncio.run(call_tool_async(tool_name, question))
