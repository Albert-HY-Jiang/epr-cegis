"""One Gemini request per generation. Credentials stay in the environment."""
import os
from google import genai
from google.genai import types
from .cegis import Reply


class Gemini:
    def __init__(self, model, key_env="GEMINI_API_KEY", *, thinking=None, max_tokens=2048):
        key = os.getenv(key_env)
        if not key:
            raise ValueError(f"Missing environment variable {key_env}")
        self.model = model
        self.thinking = thinking
        self.max_tokens = max_tokens
        self.client = genai.Client(api_key=key, vertexai=False, http_options=types.HttpOptions(
            timeout=240000 if max_tokens > 4096 else 60000, retry_options=types.HttpRetryOptions(attempts=1)))

    def generate(self, prompt):
        response = self.client.models.generate_content(
            model=self.model, contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.2, max_output_tokens=self.max_tokens,
                thinking_config=(types.ThinkingConfig(thinking_level=self.thinking.upper())
                                 if self.thinking else None),
                response_mime_type="application/json",
                response_json_schema={"type": "array", "items": {"type": "string"}}))
        self.last_response = response
        usage = response.usage_metadata
        return Reply(response.text or '', usage.total_token_count if usage else None)
