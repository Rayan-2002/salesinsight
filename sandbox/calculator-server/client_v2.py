import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI
from dotenv import load_dotenv

# Only the host chooses which discovered tools the model can use.
ALLOWED_TOOLS = frozenset({"add"})
MAX_TOOL_CALLS = 5
MAX_MODEL_ROUNDS = 6


# Start server.py with the same Python environment as this client
server_params = StdioServerParameters(
    command=sys.executable,
    args=[str(Path(__file__).resolve().with_name("server.py"))],
)


def required_env(name):
    """Read a required environment variable."""
    value = os.getenv(name)

    if not value or not value.strip():
        raise ValueError(f"Missing environment variable: {name}")

    return value.strip()


def convert_to_llm_tool(tool):
    """Convert an MCP tool to the Chat Completions tool format."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": {**tool.inputSchema, "additionalProperties": False},
        },
    }


class ToolLimitReached(Exception):
    """The host must stop this question, even if the model asks to retry."""


class QuestionTools:
    """Create one instance per question and reuse it across all model rounds."""

    def __init__(self, session, discovered_tools):
        self.session = session
        # Protection 1. Discovery tells us what exists. The allowlist grants access.
        self.approved = {
            tool.name: tool for tool in discovered_tools if tool.name in ALLOWED_TOOLS
        }
        self.remaining = MAX_TOOL_CALLS

    async def call(self, name, raw_arguments):
        # Protection 3. Count every attempt, including denied and invalid calls.
        if self.remaining == 0:
            raise ToolLimitReached(f"Limit of {MAX_TOOL_CALLS} tool attempts reached.")
        self.remaining -= 1

        # Check again at execution. The model can request an unadvertised tool.
        if name not in self.approved:
            raise PermissionError("This question can only use the approved add tool.")

        try:
            arguments = json.loads(raw_arguments)
        except (ValueError, TypeError, RecursionError):
            raise ValueError("Invalid JSON arguments.") from None
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object.")

        # Protection 2 continues on the server, even for calls from other clients.
        return await self.session.call_tool(name, arguments=arguments)


async def offline_session(tools, demo):
    """You or the demo play the role of the model. The MCP connection is real."""
    examples = iter([
        'add {"a": 2, "b": 20}',
        'multiply {"a": 2, "b": 20}',
        'add {"a": "2", "b": 20}',
        'add {"a": 1000001, "b": 0}',
        'add {"a": 5, "b": 3}',
        'add {"a": 1, "b": 1}',
    ])
    print(f"\nOFFLINE    One question, {MAX_TOOL_CALLS} attempts, no OpenAI calls")
    if not demo:
        print('Type a request like add {"a": 2, "b": 20} or press Enter to exit.')

    while True:
        if demo:
            line = next(examples, "")
            if line:
                print(f"\n> {line}")
        else:
            try:
                line = await asyncio.to_thread(input, f"[{tools.remaining} left] > ")
            except EOFError:
                return
        if not line.strip():
            return
        name, _, raw = line.strip().partition(" ")
        try:
            result = await tools.call(name, raw)
        except (PermissionError, ValueError) as error:
            print("   HOST BLOCKED   ", error)
        except ToolLimitReached as error:
            print("   HOST STOPPED   ", error)
            break
        else:
            label = "SERVER REJECTED" if result.isError else "RESULT"
            print(f"   {label:<15}", result.content[0].text)


async def call_llm(client, model, messages, llm_tools):
    """Send the conversation and available tools to the model."""
    options = {}

    if llm_tools:
        options["tools"] = llm_tools

    return await client.chat.completions.create(
        model=model,
        messages=messages,
        max_completion_tokens=1000,
        **options,
    )


async def run(demo=False, practice=False):
    offline = demo or practice
    if not offline:
        load_dotenv(Path(__file__).resolve().with_name(".env"))
        api_key = required_env("OPENAI_API_KEY")
        model = required_env("OPENAI_MODEL")

    # Launch the MCP server and open communication
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # List available prompts
            print("\nLISTING PROMPTS")
            prompts = await session.list_prompts()

            for prompt in prompts.prompts:
                print("Prompt:", prompt.name)

            # Preview a prompt without executing its instructions
            if any(p.name == "explain_addition" for p in prompts.prompts):
                prompt_result = await session.get_prompt(
                    "explain_addition",
                    arguments={"a": "5", "b": "3"},
                )

                print("\nPROMPT PREVIEW")

                for message in prompt_result.messages:
                    if isinstance(message.content, types.TextContent):
                        print(message.content.text)

            # List resources with fixed URIs
            print("\nLISTING RESOURCES")
            resources = await session.list_resources()

            for resource in resources.resources:
                print("Resource:", resource.name)
                print("URI:", resource.uri)

            # List resource templates
            print("\nLISTING RESOURCE TEMPLATES")
            templates = await session.list_resource_templates()

            for template in templates.resourceTemplates:
                print("Template:", template.name)
                print("URI template:", template.uriTemplate)

            # Read the greeting resource if available
            if any(
                template.uriTemplate == "greeting://{name}"
                for template in templates.resourceTemplates
            ):
                print("\nREADING RESOURCE")
                greeting = await session.read_resource("greeting://Rayan")

                for item in greeting.contents:
                    if isinstance(item, types.TextResourceContents):
                        print(item.text)

            # Discover tools and convert their definitions
            print("\nLISTING TOOLS")
            tools_result = await session.list_tools()

            tools = QuestionTools(session, tools_result.tools)

            llm_tools = [
                convert_to_llm_tool(tool)
                for tool in tools.approved.values()
            ]

            for tool in tools.approved.values():
                print("Tool:", tool.name)
                print("Description:", tool.description)
                print("Inputs:", tool.inputSchema.get("properties", {}))

            if not llm_tools:
                print("Stopped. The approved add tool is unavailable.")
                return

            if offline:
                await offline_session(tools, demo)
                return

            # Ask the user a question
            question = await asyncio.to_thread(
                input,
                "\nYour question (Enter for 'Add 2 to 20'): ",
            )
            question = question.strip() or "Add 2 to 20"

            messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a calculator assistant. "
                        "Accept arithmetic requests written as expressions or in natural language. "
                        "Use the available tools to perform calculations. "
                        "If an operation has no suitable tool, explain that it is not supported yet. "
                        "If information is missing, ask for clarification. "
                        "For unrelated requests, explain that you only handle arithmetic. "
                        "Never invent tool results. Keep answers brief."
                    ),
                },
                {
                    "role": "user",
                    "content": question,
                },
            ]

            # Connect directly to OpenAI
            async with AsyncOpenAI(
                api_key=api_key,
                base_url="https://api.openai.com/v1",
            ) as llm_client:

                # Allow several tool rounds, with a fixed limit
                for _ in range(MAX_MODEL_ROUNDS):
                    print("\nCALLING LLM")

                    response = await call_llm(
                        llm_client,
                        model,
                        messages,
                        llm_tools,
                    )

                    message = response.choices[0].message

                    # No tool calls: display the model's answer
                    if not message.tool_calls:
                        print(
                            "\nASSISTANT:",
                            message.content or "(No text returned.)",
                        )
                        return

                    # Keep the assistant's tool requests in the history
                    messages.append(
                        {
                            "role": "assistant",
                            "content": message.content,
                            "tool_calls": [
                                {
                                    "id": call.id,
                                    "type": "function",
                                    "function": {
                                        "name": call.function.name,
                                        "arguments": call.function.arguments,
                                    },
                                }
                                for call in message.tool_calls
                            ],
                        }
                    )

                    # Execute the requested tools through MCP
                    for call in message.tool_calls:
                        name = call.function.name

                        try:
                            result = await tools.call(name, call.function.arguments)
                        except ToolLimitReached as error:
                            print("STOPPED:", error)
                            return
                        except (PermissionError, ValueError) as error:
                            tool_output = json.dumps(
                                {
                                    "isError": True,
                                    "error": str(error),
                                }
                            )
                            print("INVALID TOOL REQUEST:", error)

                        else:
                            tool_output = result.model_dump_json(
                                exclude_none=True
                            )

                            print(
                                "TOOL ERROR:"
                                if result.isError
                                else "TOOL RESULT:"
                            )

                            for item in result.content:
                                if isinstance(item, types.TextContent):
                                    print(item.text)

                        # Match each result to its original tool call
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call.id,
                                "content": tool_output,
                            }
                        )

                print(
                    "\nStopped: maximum number of model calls reached."
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="MCP addition calculator")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="Run six offline examples")
    mode.add_argument("--practice", action="store_true", help="Type your own tool calls offline")
    args = parser.parse_args()
    try:
        asyncio.run(run(demo=args.demo, practice=args.practice))
    except ValueError as error:
        parser.error(f"{error}. For offline practice use --demo or --practice.")
