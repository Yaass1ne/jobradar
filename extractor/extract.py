"""Ask a model on Groq for a post's requirements, and trace the call in Langfuse.

Load the .env file before importing this module: Langfuse reads its keys on import.
"""

import os

from langfuse import get_client
from langfuse.openai import OpenAI  # same client as openai.OpenAI, plus tracing

from extractor.prompt import PROMPT_VERSION, SYSTEM_PROMPT, Post
from extractor.schema import JobRequirements

GROQ_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"


def groq_client() -> OpenAI:
    # The free tier allows 8,000 tokens per minute. The client waits as long as Groq asks, then
    # retries, so a long run slows down instead of failing.
    return OpenAI(base_url=GROQ_URL, api_key=os.environ["GROQ_API_KEY"], max_retries=6, timeout=90)


def extract(client: OpenAI, post: Post, model: str = DEFAULT_MODEL) -> JobRequirements:
    # One trace per post: the outer step holds the checked result, the inner one the raw LLM call.
    with get_client().start_as_current_observation(
        as_type="span",
        name="extract-requirements",
        input=post.as_prompt(),
        metadata={"posting_key": post.posting_key, "prompt_version": PROMPT_VERSION},
    ) as step:
        completion = client.chat.completions.create(
            name="generate-requirements",
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": post.as_prompt()},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "job_requirements",
                    "strict": True,
                    "schema": JobRequirements.model_json_schema(),
                },
            },
            temperature=0,
            reasoning_effort="low",
            max_completion_tokens=2000,
        )
        message = completion.choices[0].message
        # Groq returns the model's reasoning in an extra field that the integration leaves out.
        step.update(metadata={"reasoning": getattr(message, "reasoning", None)})
        result = JobRequirements.model_validate_json(message.content or "")
        step.update(output=result.model_dump())
        return result
