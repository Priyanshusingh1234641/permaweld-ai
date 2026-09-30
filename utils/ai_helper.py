import anthropic
from config.settings import ANTHROPIC_API_KEY, MODEL_NAME, MAX_TOKENS


def ask_claude(prompt: str, system: str = "") -> str:
    """
    Call the Claude API and return the answer.
    """
    try:
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

        messages = [{"role": "user", "content": prompt}]

        kwargs = {
            "model":      MODEL_NAME,
            "max_tokens": MAX_TOKENS,
            "messages":   messages,
        }
        if system:
            kwargs["system"] = system

        response = client.messages.create(**kwargs)
        return response.content[0].text

    except Exception as e:
        return f"AI Error: {str(e)}"