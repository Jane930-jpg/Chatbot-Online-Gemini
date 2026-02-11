from typing import Any, Dict

from mcp.server.fastmcp import FastMCP

from . import core_chatbot
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn
from mcp_tool_client import call_mcp_tool
from .ai_insights import make_output_user_friendly 


# Nama server bebas, tapi sebaiknya jelas
mcp = FastMCP("CartaDatatek Sales Analytics MCP", json_response=True)


# =====================================================
#  FEATURE TOOL (SQL, DATA MINING, AUTO)
# =====================================================

@mcp.tool()
def ask_auto(question: str) -> Dict[str, Any]:
    result = core_chatbot.run_auto_mode(question)
    result["answer"] = make_output_user_friendly(result.get("answer", ""))
    return result


@mcp.tool()
def ask_sql_only(question: str) -> Dict[str, Any]:
    result = core_chatbot.run_sql_mode(question)
    result["answer"] = make_output_user_friendly(result.get("answer", ""))
    return result


@mcp.tool()
def ask_data_mining(question: str) -> Dict[str, Any]:
    result = core_chatbot.run_data_mining_mode(question)
    result["answer"] = make_output_user_friendly(result.get("analysis", ""))
    return result


# =====================================================
#  HTTP WRAPPER FOR UI
# =====================================================

http_app = FastAPI()

class ToolCall(BaseModel):
    question: str


@http_app.post("/api/tool/{tool_name}")
async def call_tool_http(tool_name: str, payload: ToolCall):
    question = payload.question
    result = call_mcp_tool(tool_name, question)

    # Pastikan output user-friendly
    if "result" in result and "answer" in result["result"]:
        result["result"]["answer"] = make_output_user_friendly(
            result["result"]["answer"]
        )

    return {
        "ok": True,
        "result": result
    }


# =====================================================
#  RUN SERVER
# =====================================================

if __name__ == "__main__":
    import threading

    # Jalankan MCP server (streamable-http)
    def run_mcp():
        mcp.run(transport="streamable-http")

    t = threading.Thread(target=run_mcp, daemon=True)
    t.start()

    # Jalankan HTTP API untuk UI
    uvicorn.run(http_app, host="127.0.0.1", port=9000)
