"""
Permaweld Tally AI Agent
Uses Claude tool_use to dynamically query Tally via MCP server.

Architecture:
  User Query
      ↓
  Claude decides which Tally tool to call
      ↓
  tally_mcp.py executes XML query to Tally port 9000
      ↓
  Raw data returned to Claude
      ↓
  Claude synthesizes clean English answer

This is the agentic architecture — Claude is not just reading
pre-loaded data. It actively decides what to fetch and how to answer.
"""
import sys
sys.path.insert(0, "C:\\Users\\rajpu\\Desktop\\permaweld_ai")

import json
import anthropic
from config.settings import ANTHROPIC_API_KEY, MODEL_NAME
from tally_mcp import TOOLS, execute_tool, is_connected

CLIENT = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """You are a sharp business intelligence assistant for Permaweld Pvt Ltd,
a welding products and services company in Karnataka, India.

You have direct access to Permaweld's live Tally accounting system through tools.
When a user asks a business question, use the appropriate tool to fetch real data,
then provide a clear, specific, actionable answer in English.

Rules:
- Always use tools to get real data before answering
- Give specific numbers — never vague answers
- If a question needs multiple data points, call multiple tools
- Always respond in English only
- Be concise — 2 to 5 sentences max
- If Tally returns no data, say so clearly"""


def ask_tally_agent(query: str, history: list = None,
                    max_iterations: int = 5) -> str:
    """
    Main agent function. Uses Claude tool_use to query Tally dynamically.

    Args:
        query:          User's natural language question
        history:        Previous conversation messages (list of dicts)
        max_iterations: Max tool-call loops (prevents infinite loops)

    Returns:
        Final answer string
    """
    if not is_connected():
        return (
            "Tally is not connected. Please go to Tally Connect page, "
            "enable Tally HTTP server (F12 → Advanced Configuration → "
            "Enable Server → Yes), and click Test Connection."
        )

    messages = []

    # Add recent history (last 4 messages)
    if history:
        for m in history[-4:]:
            messages.append({"role": m["role"], "content": m["content"]})

    # Add current query
    messages.append({"role": "user", "content": query})

    # Agentic loop
    for iteration in range(max_iterations):
        response = CLIENT.messages.create(
            model=MODEL_NAME,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        # If Claude is done (no more tool calls)
        if response.stop_reason == "end_turn":
            for block in response.content:
                if hasattr(block, "text"):
                    return block.text
            return "No response generated."

        # Process tool calls
        if response.stop_reason == "tool_use":
            # Add Claude's response (with tool_use blocks) to messages
            messages.append({"role": "assistant", "content": response.content})

            # Execute each tool call and collect results
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    tool_name   = block.name
                    tool_inputs = block.input
                    tool_id     = block.id

                    # Call the actual Tally MCP tool
                    result_json = execute_tool(tool_name, tool_inputs)

                    tool_results.append({
                        "type":        "tool_result",
                        "tool_use_id": tool_id,
                        "content":     result_json,
                    })

            # Add tool results back to messages
            if tool_results:
                messages.append({"role": "user", "content": tool_results})

        else:
            # Unexpected stop reason
            break

    # Fallback if max iterations reached
    return "I need more data to answer this question accurately. Please try a more specific question."


def ask_tally_agent_simple(query: str) -> tuple:
    """
    Simple version — returns (answer, tools_used).
    Shows which Tally queries were made.
    """
    if not is_connected():
        return ("Tally not connected.", [])

    messages  = [{"role": "user", "content": query}]
    tools_log = []

    for _ in range(5):
        response = CLIENT.messages.create(
            model=MODEL_NAME,
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason == "end_turn":
            for block in response.content:
                if hasattr(block, "text"):
                    return (block.text, tools_log)
            return ("No answer.", tools_log)

        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            tool_results = []

            for block in response.content:
                if block.type == "tool_use":
                    tools_log.append({
                        "tool": block.name,
                        "inputs": block.input
                    })
                    result_json = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result_json,
                    })

            messages.append({"role": "user", "content": tool_results})

    return ("Could not complete the query.", tools_log)


AGENT_QUICK_QUESTIONS = [
    "Which clients have outstanding over 90 days?",
    "What is total revenue this financial year?",
    "Which products are out of stock right now?",
    "Who are top 5 clients by revenue?",
    "What is total outstanding amount?",
    "Which vendors did we purchase most from?",
    "Show me overdue bills above Rs 1 lakh",
    "What is our closing stock value today?",
    "Compare this month sales vs last month",
    "Which items have low stock (less than 5 units)?",
]


if __name__ == "__main__":
    print("=== Tally AI Agent Test ===\n")
    if not is_connected():
        print("Tally not connected. Enable server in Tally F12 settings.")
    else:
        q = "Which clients have bills overdue by more than 60 days?"
        print(f"Q: {q}\n")
        answer, tools = ask_tally_agent_simple(q)
        print(f"Tools used: {[t['tool'] for t in tools]}")
        print(f"\nA: {answer}")
