"""One Gemini request per generation. Credentials stay in the environment."""
import os
from google import genai
from google.genai import types
from .cegis import Reply


class Gemini:
    def __init__(self, model, key_env="GEMINI_API_KEY"):
        key = os.getenv(key_env)
        if not key:
            raise ValueError(f"Missing environment variable {key_env}")
        self.model = model
        self.client = genai.Client(api_key=key, vertexai=False, http_options=types.HttpOptions(
            timeout=60000, retry_options=types.HttpRetryOptions(attempts=1)))

    def generate(self, prompt):
        response = self.client.models.generate_content(
            model=self.model, contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.2, max_output_tokens=2048,
                response_mime_type="application/json",
                response_json_schema={"type": "array", "items": {"type": "string"}}))
        if not response.text:
            raise RuntimeError("No model output")
        usage = response.usage_metadata
        return Reply(response.text, usage.total_token_count if usage else None)
