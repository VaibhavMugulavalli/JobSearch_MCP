import asyncio
import os
import json
from contextlib import AsyncExitStack

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from google import genai
from google.genai import types

load_dotenv()

app = FastAPI()

# Mount static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/")
async def root():
    return FileResponse(os.path.join(static_dir, "index.html"))

# -------------------------------------------------------------------
# Global State
# -------------------------------------------------------------------
state = {
    "client": None,
    "chat": None,
    "mcp_session": None,
    "exit_stack": None,
    "gemini_tools": []
}

def map_mcp_schema_to_gemini(mcp_schema: dict) -> types.Schema:
    schema_type_str = mcp_schema.get("type", "object").upper()
    type_mapping = {
        "STRING": "STRING", "NUMBER": "NUMBER", "INTEGER": "INTEGER",
        "BOOLEAN": "BOOLEAN", "ARRAY": "ARRAY", "OBJECT": "OBJECT",
    }
    gemini_type = type_mapping.get(schema_type_str, "STRING")
    kwargs = {"type": gemini_type}
    if "description" in mcp_schema: kwargs["description"] = mcp_schema["description"]
    if gemini_type == "OBJECT" and "properties" in mcp_schema:
        kwargs["properties"] = {k: map_mcp_schema_to_gemini(v) for k, v in mcp_schema["properties"].items()}
        if "required" in mcp_schema: kwargs["required"] = mcp_schema["required"]
    if gemini_type == "ARRAY" and "items" in mcp_schema:
        kwargs["items"] = map_mcp_schema_to_gemini(mcp_schema["items"])
    return types.Schema(**kwargs)

@app.on_event("startup")
async def startup():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY not set in .env")
    
    state["client"] = genai.Client(api_key=api_key)
    
    # Start MCP Server
    server_params = StdioServerParameters(
        command="python",
        args=["-m", "bengaluru_ai_job_radar.server"],
        env=dict(os.environ)
    )
    
    state["exit_stack"] = AsyncExitStack()
    stdio_transport = await state["exit_stack"].enter_async_context(stdio_client(server_params))
    read, write = stdio_transport
    state["mcp_session"] = await state["exit_stack"].enter_async_context(ClientSession(read, write))
    await state["mcp_session"].initialize()
    
    # Fetch tools
    mcp_tools = (await state["mcp_session"].list_tools()).tools
    function_declarations = []
    for t in mcp_tools:
        function_declarations.append(types.FunctionDeclaration(
            name=t.name,
            description=t.description,
            parameters=map_mcp_schema_to_gemini(t.inputSchema)
        ))
    state["gemini_tools"] = [types.Tool(function_declarations=function_declarations)]
    
    # Initialize Chat
    state["chat"] = state["client"].chats.create(
        model='gemini-2.5-flash', 
        config=types.GenerateContentConfig(tools=state["gemini_tools"], temperature=0.2)
    )

@app.on_event("shutdown")
async def shutdown():
    if state["exit_stack"]:
        await state["exit_stack"].aclose()

# -------------------------------------------------------------------
# Chat Endpoint (Server-Sent Events)
# -------------------------------------------------------------------
class ChatRequest(BaseModel):
    message: str

@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest):
    async def event_generator():
        try:
            # Yield initial acknowledgment
            yield f"data: {json.dumps({'type': 'status', 'content': 'Thinking...'})}\n\n"
            
            # Send message to Gemini
            # In a real async environment we might use asyncio.to_thread if the client is blocking
            response = state["chat"].send_message(req.message)
            
            while response.function_calls:
                for fc in response.function_calls:
                    yield f"data: {json.dumps({'type': 'tool_start', 'tool': fc.name})}\n\n"
                    
                    tool_args = {k: v for k, v in fc.args.items()} if fc.args else {}
                    
                    try:
                        result = await state["mcp_session"].call_tool(fc.name, arguments=tool_args)
                        result_text = "\n".join([c.text for c in result.content if hasattr(c, 'text')])
                        yield f"data: {json.dumps({'type': 'tool_end', 'tool': fc.name, 'success': True})}\n\n"
                    except Exception as e:
                        result_text = f"Error: {e}"
                        yield f"data: {json.dumps({'type': 'tool_end', 'tool': fc.name, 'success': False})}\n\n"
                        
                    response = state["chat"].send_message(
                        types.Part.from_function_response(name=fc.name, response={"result": result_text})
                    )
            
            # Final text response
            if response.text:
                yield f"data: {json.dumps({'type': 'message', 'content': response.text})}\n\n"
                
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"
            
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

if __name__ == "__main__":
    uvicorn.run("bengaluru_ai_job_radar.gui.api:app", host="127.0.0.1", port=8000, reload=True)
