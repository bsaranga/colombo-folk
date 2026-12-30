"""A small client for OpenRouter: conversations with tools, and painting from pictures.

The key comes from OPENROUTER_API_KEY, or from a line OPENROUTER_API_KEY=... in the file
.env in the project's root folder, which git ignores. It is only ever sent to openrouter.ai.
"""
import base64
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

API = "https://openrouter.ai/api/v1"
ENV = Path(__file__).resolve().parent.parent / ".env"


def setting(name, default=""):
    """From the environment, or else from .env."""
    if value := os.environ.get(name, "").strip():
        return value
    for line in ENV.read_text().splitlines() if ENV.exists() else []:
        found, _, value = line.partition("=")
        if found.strip().removeprefix("export ").strip() == name:
            value = value.strip()
            value = value[1:].partition(value[0])[0] if value[:1] in ("'", '"') else value.partition(" #")[0].strip()
            if value:
                return value
    return default


def key():
    return setting("OPENROUTER_API_KEY") or sys.exit(
        "The agent needs an OpenRouter key: put OPENROUTER_API_KEY=... in the file .env in the project's root folder.")


def request(path, body=None):
    """Sends a request and returns the answer. Waits and tries again only when OpenRouter
    turned the request away: after a timeout it may already have been carried out and paid for."""
    headers = {"Content-Type": "application/json"}
    if body is not None:
        headers["Authorization"] = f"Bearer {key()}"
    for attempt in range(3):
        call = urllib.request.Request(API + path, None if body is None else json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(call, timeout=300) as reply:
                answer = json.load(reply)
            if error := answer.get("error"):
                sys.exit(f"OpenRouter: {error.get('message', error)}")
            return answer
        except urllib.error.HTTPError as e:
            try:
                message = json.load(e)["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = e.reason
            if e.code in (429, 502, 503) and attempt < 2:
                wait = e.headers.get("Retry-After") or ""
                time.sleep(min(30, int(wait) if wait.isdigit() else 5 * (attempt + 1)))
                continue
            hint = {401: " Check the key.", 402: " Add credits at openrouter.ai."}.get(e.code, "")
            sys.exit(f"OpenRouter refused ({e.code}): {' '.join(str(message).split())[:300]}{hint}")
        except (urllib.error.URLError, TimeoutError) as e:
            sys.exit(f"OpenRouter could not be reached: {getattr(e, 'reason', e)}")


def picture(image):
    """A picture as part of a message or a list of references."""
    data = io.BytesIO()
    image.convert("RGB").save(data, "JPEG", quality=90)
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode()}}


class Session:
    """Counts what one run costs, and stops before the next request once the budget is spent.
    The last request can go over it, as its price is only known afterwards."""

    def __init__(self, text_model, image_model, budget):
        self.text_model, self.image_model, self.budget, self.spent = text_model, image_model, budget, 0.0
        self._accepts = None

    def _send(self, path, body):
        if self.spent >= self.budget:
            sys.exit(f"Stopped: this run has cost ${self.spent:.2f} and its budget is ${self.budget:.2f}.")
        answer = request(path, body)
        self.spent += (answer.get("usage") or {}).get("cost") or 0
        return answer

    def chat(self, messages, tools):
        choice = self._send("/chat/completions", {"model": self.text_model, "messages": messages, "tools": tools, "max_tokens": 6000})["choices"][0]
        if error := choice.get("error"):
            sys.exit(f"{self.text_model}: {error.get('message', error)}")
        return choice["message"]

    @property
    def accepts(self):
        """What the image model can be asked for, such as its aspect ratios."""
        if self._accepts is None:
            endpoints = request(f"/images/models/{self.image_model}/endpoints").get("endpoints") or []
            if not endpoints or "input_references" not in endpoints[0]["supported_parameters"]:
                sys.exit(f"{self.image_model} cannot paint from pictures. Choose another image model.")
            self._accepts = endpoints[0]["supported_parameters"]
        return self._accepts

    def paint(self, prompt, images, ratio):
        """The first picture is the one to follow. As many of the others as the model takes are sent."""
        most = self.accepts["input_references"].get("max") or len(images)
        body = {"model": self.image_model, "prompt": prompt, "input_references": [picture(i) for i in images[:most]], "aspect_ratio": ratio}
        if "1K" in self.accepts.get("resolution", {}).get("values", []):
            body["resolution"] = "1K"
        data = self._send("/images", body)["data"]
        if not data or not data[0].get("b64_json"):
            sys.exit(f"{self.image_model} returned no picture.")
        return Image.open(io.BytesIO(base64.b64decode(data[0]["b64_json"]))).convert("RGB")
