import asyncio
import os
import json
from contextlib import AsyncExitStack

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from google import genai
from google.genai import types

load_dotenv()

# Initialize Gemini Client
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    print("❌ Please set GEMINI_API_KEY in your .env file.")
    exit(1)

client = genai.Client(api_key=GEMINI_API_KEY)
MODEL_ID = 'gemini-2.5-flash'

def map_mcp_schema_to_gemini(mcp_schema: dict) -> types.Schema:
    """Recursively map an MCP JSON Schema to Gemini types.Schema."""
    schema_type_str = mcp_schema.get("type", "object").upper()
    
    # Map common JSON schema types to Gemini Types enum strings
    type_mapping = {
        "STRING": "STRING",
        "NUMBER": "NUMBER",
        "INTEGER": "INTEGER",
        "BOOLEAN": "BOOLEAN",
        "ARRAY": "ARRAY",
        "OBJECT": "OBJECT",
    }
    
    gemini_type = type_mapping.get(schema_type_str, "STRING")
    
    kwargs = {"type": gemini_type}
    
    if "description" in mcp_schema:
        kwargs["description"] = mcp_schema["description"]
        
    if gemini_type == "OBJECT" and "properties" in mcp_schema:
        properties = {}
        for k, v in mcp_schema["properties"].items():
            properties[k] = map_mcp_schema_to_gemini(v)
        kwargs["properties"] = properties
        if "required" in mcp_schema:
            kwargs["required"] = mcp_schema["required"]
            
    if gemini_type == "ARRAY" and "items" in mcp_schema:
        kwargs["items"] = map_mcp_schema_to_gemini(mcp_schema["items"])
        
    return types.Schema(**kwargs)

async def chat_loop():
    print("🚀 Starting Gemini MCP Client...")
    
    # Configure the background MCP server
    server_params = StdioServerParameters(
        command="python",
        args=["-m", "bengaluru_ai_job_radar.server"],
        env=dict(os.environ) # Pass through env vars for Tavily
    )

    async with AsyncExitStack() as stack:
        # Connect to the MCP Server
        stdio_transport = await stack.enter_async_context(stdio_client(server_params))
        read, write = stdio_transport
        session = await stack.enter_async_context(ClientSession(read, write))
        
        await session.initialize()
        print("✅ Connected to Bengaluru AI Job Radar MCP Server")

        # Fetch available tools
        mcp_tools_response = await session.list_tools()
        mcp_tools = mcp_tools_response.tools
        
        # Convert to Gemini FunctionDeclarations
        function_declarations = []
        for t in mcp_tools:
            parameters = map_mcp_schema_to_gemini(t.inputSchema)
            fd = types.FunctionDeclaration(
                name=t.name,
                description=t.description,
                parameters=parameters
            )
            function_declarations.append(fd)
            
        gemini_tools = [types.Tool(function_declarations=function_declarations)]
        
        print("\n🤖 Gemini is ready! (Type 'quit' to exit)")
        print("You can ask me to search for jobs, save them to the database, or show the dashboard!")
        print("-" * 50)
        
        # Start a chat session to maintain conversation history
        chat = client.chats.create(model=MODEL_ID, config=types.GenerateContentConfig(
            tools=gemini_tools,
            temperature=0.2
        ))

        while True:
            try:
                user_input = input("\nYou: ").strip()
                if not user_input:
                    continue
                if user_input.lower() in ['quit', 'exit']:
                    break

                # Send message to Gemini
                response = chat.send_message(user_input)
                
                # Process any tool calls Gemini decided to make
                while response.function_calls:
                    for fc in response.function_calls:
                        print(f"\n⚡ Gemini is calling tool: {fc.name}...")
                        
                        # Execute the tool locally via our MCP session
                        tool_args = {}
                        if fc.args:
                            tool_args = {k: v for k, v in fc.args.items()}
                            
                        try:
                            result = await session.call_tool(fc.name, arguments=tool_args)
                            result_text = "\n".join([c.text for c in result.content if hasattr(c, 'text')])
                            print(f"✅ Tool {fc.name} completed.")
                        except Exception as e:
                            print(f"❌ Tool error: {e}")
                            result_text = f"Error: {e}"

                        # Send the result back to Gemini
                        response = chat.send_message(
                            types.Part.from_function_response(
                                name=fc.name,
                                response={"result": result_text}
                            )
                        )
                
                # Print final text response
                if response.text:
                    print(f"\n🤖 Gemini:\n{response.text}")
                    
            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"\n❌ Error during chat: {e}")

if __name__ == "__main__":
    asyncio.run(chat_loop())
