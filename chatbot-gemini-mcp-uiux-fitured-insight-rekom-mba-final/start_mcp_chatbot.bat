@echo off
echo Starting MCP Server...
start cmd /k "cd /d D:\Pekerjaan\CartaDatatek\Chatbot\chatbot-gemini-mcp-uiux-fitured && python -m src.mcp_server"

echo Starting MCP Inspector...
timeout /t 2 >nul
start "" cmd /k "npx @modelcontextprotocol/inspector gui"
