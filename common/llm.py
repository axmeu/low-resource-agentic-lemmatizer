import json
import os
import re
import time
import urllib.error
import urllib.request

from common.cache import ResponseCache


def post_json(url, body, headers=None, timeout=600, retries=2):
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json", **(headers or {})}
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", "replace")[:600]
            if error.code in (429, 500, 502, 503, 529) and attempt < retries:
                time.sleep(2 ** (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {error.code}: {text}")
        except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
            if attempt < retries:
                time.sleep(2 ** (attempt + 1))
                continue
            raise RuntimeError(f"cannot reach {url}: {error}")


class BaseClient:
    provider = "base"

    def __init__(self):
        self.usage = {"input": 0, "output": 0, "reasoning": 0, "calls": 0}
        self.last_usage = {"input": 0, "output": 0, "reasoning": 0}
        self.response_schema = None
        self.structured = os.environ.get("LLM_STRUCTURED", "1") != "0"
        self.stop_reason = None
        self.last_blocks = []

    def params(self):
        return {}

    def record(self, input_tokens, output_tokens, reasoning=0):
        self.last_usage = {"input": input_tokens, "output": output_tokens, "reasoning": reasoning}
        self.usage["input"] += input_tokens
        self.usage["output"] += output_tokens
        self.usage["reasoning"] += reasoning
        self.usage["calls"] += 1


class OpenAIClient(BaseClient):
    provider = "openai"

    def __init__(self, model="gpt-5.1", base_url=None, api_key=None, reasoning_effort=None, max_completion_tokens=8000, temperature=None, extra_body=None, timeout=300):
        super().__init__()
        self.extra_body = extra_body
        self.timeout = timeout
        self.model = model
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        reasoning_model = model.startswith(("gpt-5", "o1", "o3", "o4"))
        self.reasoning_effort = None if reasoning_effort in (None, "", "none") else reasoning_effort
        self.max_completion_tokens = max_completion_tokens
        self.temperature = None if reasoning_model else temperature

    def params(self):
        values = {"reasoning_effort": self.reasoning_effort, "max_completion_tokens": self.max_completion_tokens, "temperature": self.temperature}
        if self.extra_body:
            values["extra_body"] = self.extra_body
        return values

    def chat(self, messages, schema=None):
        schema = schema or self.response_schema
        body = {"model": self.model, "messages": messages, "max_completion_tokens": self.max_completion_tokens}
        if self.extra_body:
            body.update(self.extra_body)
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if schema and self.structured:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "reply", "strict": True, "schema": schema}}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            payload = post_json(f"{self.base_url}/chat/completions", body, headers, timeout=self.timeout)
        except RuntimeError as error:
            if "response_format" in body and "HTTP 400" in str(error):
                print(f"Structured output refused, falling back to free-form JSON: {str(error)[:300]}", flush=True)
                self.structured = False
                del body["response_format"]
                payload = post_json(f"{self.base_url}/chat/completions", body, headers, timeout=self.timeout)
            else:
                raise
        usage = payload.get("usage", {})
        details = usage.get("completion_tokens_details") or {}
        self.record(usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0), details.get("reasoning_tokens", 0))
        choice = payload["choices"][0]
        self.stop_reason = choice.get("finish_reason")
        return choice["message"].get("content") or ""


class OllamaClient(BaseClient):
    provider = "ollama"

    def __init__(self, model="qwen3:8b", host=None, num_ctx=16384, num_predict=4096, temperature=0.0, seed=0, think=None):
        super().__init__()
        self.model = model
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")).rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        self.num_ctx = num_ctx
        self.num_predict = num_predict
        self.temperature = temperature
        self.seed = seed
        self.think = think if think is not None else (False if model.startswith("qwen3") else None)

    def params(self):
        return {"num_ctx": self.num_ctx, "num_predict": self.num_predict, "temperature": self.temperature, "seed": self.seed, "think": self.think}

    def chat(self, messages, schema=None):
        schema = schema or self.response_schema
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "30m",
            "options": {"temperature": self.temperature, "seed": self.seed, "num_ctx": self.num_ctx, "num_predict": self.num_predict},
        }
        if schema and self.structured:
            body["format"] = schema
        if self.think is not None:
            body["think"] = self.think
        try:
            payload = post_json(f"{self.host}/api/chat", body, timeout=3600, retries=2)
        except RuntimeError as error:
            if "think" in body and "HTTP 400" in str(error) and "think" in str(error).lower():
                self.think = None
                del body["think"]
                payload = post_json(f"{self.host}/api/chat", body, timeout=3600, retries=2)
            elif "cannot reach" in str(error):
                raise RuntimeError(f"{error}. Is `ollama serve` running and the model pulled (ollama pull {self.model})?")
            else:
                raise
        self.record(payload.get("prompt_eval_count", 0), payload.get("eval_count", 0))
        self.stop_reason = payload.get("done_reason")
        message = payload.get("message", {})
        self.last_blocks = ["thinking"] if message.get("thinking") else []
        return message.get("content") or ""


class CachedClient:
    def __init__(self, client, cache_path, offline=False):
        self.client = client
        self.cache = ResponseCache(cache_path)
        self.offline = offline
        self.model = client.model
        self.provider = client.provider
        self.usage = {"input": 0, "output": 0, "reasoning": 0, "calls": 0, "cache_hits": 0}
        self.session = {"input": 0, "output": 0, "reasoning": 0, "calls": 0}
        self.response_schema = None
        self.stop_reason = None
        self.last_blocks = []

    def reset_session(self):
        self.session = {"input": 0, "output": 0, "reasoning": 0, "calls": 0}

    def add_session(self, usage):
        for name in ("input", "output", "reasoning"):
            self.session[name] += usage.get(name, 0)
        self.session["calls"] += 1

    def chat(self, messages, schema=None):
        schema = schema or self.response_schema
        key = ResponseCache.key_for(
            {"provider": self.client.provider, "model": self.client.model, "params": self.client.params(), "messages": messages, "schema": schema}
        )
        hit = self.cache.get(key)
        if hit:
            self.usage["cache_hits"] += 1
            self.add_session(hit["usage"])
            return hit["reply"]
        if self.offline:
            raise RuntimeError("offline mode: this request is not in the cache, no API call was made")
        reply = self.client.chat(messages, schema=schema)
        delta = self.client.last_usage
        self.cache.put(key, reply, delta)
        self.add_session(delta)
        for name in ("input", "output", "reasoning"):
            self.usage[name] += delta[name]
        self.usage["calls"] += 1
        self.stop_reason = self.client.stop_reason
        return reply


class ScriptedClient:
    provider = "mock"

    def __init__(self, replies):
        self.replies = list(replies)
        self.model = "scripted-mock"
        self.usage = {"input": 0, "output": 0, "reasoning": 0, "calls": 0}
        self.response_schema = None
        self.stop_reason = None
        self.last_blocks = []

    def chat(self, messages, schema=None):
        self.usage["calls"] += 1
        return self.replies.pop(0)


def make_client(provider, model=None, **options):
    if provider == "openai":
        return OpenAIClient(model=model or "gpt-5.1", **{k: v for k, v in options.items() if k in ("base_url", "api_key", "reasoning_effort", "max_completion_tokens", "extra_body", "timeout")})
    if provider == "ollama":
        return OllamaClient(model=model or "qwen3:8b", **{k: v for k, v in options.items() if k in ("host", "num_ctx", "num_predict", "temperature", "seed", "think")})
    raise ValueError(f"unknown provider {provider}")


def extract_json(text):
    decoder = json.JSONDecoder(strict=False)
    position = text.find("{")
    while position != -1:
        try:
            value, _ = decoder.raw_decode(text[position:])
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            pass
        position = text.find("{", position + 1)
    return None


def extract_code(text):
    blocks = re.findall(r"```(?:python|py)?\n(.*?)```", text, re.DOTALL)
    return blocks[-1] if blocks else None


def extract_invoke(text):
    match = re.search(r'<invoke name="([^"]+)">(.*?)</invoke>', text, re.DOTALL)
    if not match:
        return None
    args = {}
    for name, value in re.findall(r'<parameter name="([^"]+)">(.*?)</parameter>', match.group(2), re.DOTALL):
        value = value.strip("\n")
        if name == "k":
            try:
                value = int(value)
            except ValueError:
                pass
        args[name] = value
    thought = text[: match.start()].strip()
    return {"thought": thought, "action": match.group(1), "args": args}
