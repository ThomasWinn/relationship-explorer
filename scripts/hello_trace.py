#!/usr/bin/env python3
"""Send one short prompt to Claude and trace it in Langfuse.

Usage:
    uv run python scripts/hello_trace.py

Reads ANTHROPIC_API_KEY, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and
LANGFUSE_BASE_URL from .env.

The trace is a "hello-trace" span with one child generation,
"anthropic.messages.create". The Anthropic SDK emits that child span itself
through OpenTelemetry, which Langfuse collects: it carries the model, token
counts (including reasoning and cache tokens) and latency, and Langfuse prices
it into a cost. The script prints the same numbers and a link to the trace.
"""

from __future__ import annotations

import sys
import time

import anthropic
from dotenv import load_dotenv
from langfuse import get_client

MODEL = "claude-opus-5-5"
MAX_TOKENS = 1024
EFFORT = "low"
# List price in USD per million tokens, used only for the printed cost.
# Langfuse prices the generation from its own model table.
PRICE_PER_MTOK = {"input": 4.00, "output": 20.00}
PROMPT = "In one sentence, what is a dating deal-breaker?"


def main() -> None:
    load_dotenv()
    # Registers the tracer provider the Anthropic SDK reports its spans to.
    langfuse = get_client()
    if not langfuse.auth_check():
        sys.exit(
            "Langfuse rejected the keys. Check LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL in .env."
        )

    client = anthropic.Anthropic()

    with langfuse.start_as_current_observation(
        name="hello-trace", input=PROMPT
    ) as span:
        start = time.perf_counter()
        response = client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            output_config={"effort": EFFORT},
            messages=[{"role": "user", "content": PROMPT}],
        )
        latency = time.perf_counter() - start
        text = "".join(block.text for block in response.content if block.type == "text")
        span.update(output=text)
        trace_url = langfuse.get_trace_url()

    langfuse.flush()

    tokens_in, tokens_out = response.usage.input_tokens, response.usage.output_tokens
    cost = (
        tokens_in * PRICE_PER_MTOK["input"] + tokens_out * PRICE_PER_MTOK["output"]
    ) / 1_000_000
    print(f"answer:  {text}")
    print(f"model:   {response.model}")
    print(f"tokens:  {tokens_in} in, {tokens_out} out")
    print(f"cost:    ${cost:.6f}")
    print(f"latency: {latency:.2f} s")
    print(f"trace:   {trace_url}")


if __name__ == "__main__":
    main()
