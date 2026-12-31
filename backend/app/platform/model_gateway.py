"""Optional language-model providers behind one interface.

RepoGuardian works without any of them. A provider counts as available only when it is
configured, allowed by AI_PROVIDER_MODE and, for Ollama, answering right now with the chosen model installed.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from time import perf_counter
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import settings


class ModelTask(StrEnum):
    INTENT_CLASSIFICATION = "intent_classification"
    QUERY_PLANNING = "query_planning"
    EVIDENCE_SUMMARY = "evidence_summary"
    CODE_EXPLANATION = "code_explanation"
    PR_RISK = "pr_risk"
    BLAST_RADIUS = "blast_radius"
    INCIDENT_HYPOTHESIS = "incident_hypothesis"
    TEST_RECOMMENDATION = "test_recommendation"
    POLICY_CHECK = "policy_check"
    MODEL_EVALUATION = "model_evaluation"


@dataclass
class ModelRequest:
    task: str
    prompt: str
    repository_visibility: str = "public"
    require_json: bool = False


@dataclass
class ModelResponse:
    provider: str
    model: str
    task: str
    status: str
    content: str
    latency_ms: int
    error: str | None = None
    tokens: int | None = None


class ModelProvider(Protocol):
    name: str
    model: str

    def configured(self) -> bool: ...

    def generate(self, request: ModelRequest) -> ModelResponse: ...


@dataclass
class ProviderCircuit:
    failures: int = 0
    successes: int = 0
    opened_until: datetime | None = None
    last_error: str | None = None

    def allow(self) -> bool:
        return self.opened_until is None or datetime.now(UTC) >= self.opened_until

    def record_success(self) -> None:
        self.successes += 1
        self.failures = 0
        self.opened_until = None
        self.last_error = None

    def record_failure(self, error: str | None = None) -> None:
        self.failures += 1
        self.last_error = error
        if self.failures >= 3:
            self.opened_until = datetime.now(UTC) + timedelta(minutes=5)


def _elapsed(start: float) -> int:
    return int((perf_counter() - start) * 1000)


class DeterministicProvider:
    name = "deterministic"
    model = "rules"

    def configured(self) -> bool:
        return True

    def generate(self, request: ModelRequest) -> ModelResponse:
        task = normalize_task(request.task)
        return ModelResponse(self.name, self.model, task, "OK", "No language model was used. RepoGuardian answers from its own rules and repository evidence.", 0)


CHAT_ENDPOINTS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
}
HTTP_ERRORS = {400: "The provider rejected the request", 401: "The API key was rejected", 402: "The account has no credit", 403: "The API key has no access to this model", 404: "The model was not found", 429: "The provider's rate limit or quota was reached"}


@dataclass
class ChatCompletionsProvider:
    """Any provider that offers the OpenAI-style chat completions endpoint."""

    name: str
    model: str
    api_key: str | None = None
    timeout_seconds: int = 30

    def configured(self) -> bool:
        return bool(self.api_key) and self.name in CHAT_ENDPOINTS

    def generate(self, request: ModelRequest) -> ModelResponse:
        start, task = perf_counter(), normalize_task(request.task)
        if not self.configured():
            return ModelResponse(self.name, self.model, task, "NOT_CONFIGURED", "", 0, error="Provider is not configured")
        limit_field = "max_tokens" if self.name == "openrouter" else "max_completion_tokens"
        payload: dict[str, Any] = {"model": self.model, "messages": [{"role": "user", "content": request.prompt}], limit_field: 600}
        if request.require_json:
            payload["response_format"] = {"type": "json_object"}
        http_request = Request(CHAT_ENDPOINTS[self.name], data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}", "User-Agent": "RepoGuardian"}, method="POST")
        try:
            with urlopen(http_request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
            content = str(body["choices"][0]["message"].get("content") or "")
        except HTTPError as exc:
            # The provider's own message may echo the request, so only the status is reported.
            return ModelResponse(self.name, self.model, task, "ERROR", "", _elapsed(start), error=HTTP_ERRORS.get(exc.code, f"The provider answered with status {exc.code}"))
        except (OSError, URLError):
            return ModelResponse(self.name, self.model, task, "ERROR", "", _elapsed(start), error="The provider could not be reached")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            return ModelResponse(self.name, self.model, task, "ERROR", "", _elapsed(start), error="The provider sent an unexpected response")
        tokens = (body.get("usage") or {}).get("total_tokens")
        return ModelResponse(self.name, self.model, task, "OK" if content else "ERROR", content, _elapsed(start), error=None if content else "The provider sent an empty answer", tokens=tokens if isinstance(tokens, int) else None)


@dataclass
class OllamaProvider:
    name: str
    model: str
    base_url: str
    timeout_seconds: int = 60

    def configured(self) -> bool:
        if settings.is_serverless:
            return False
        try:
            with urlopen(f"{self.base_url.rstrip('/')}/api/tags", timeout=0.5) as response:
                installed = {str(row.get("name")) for row in json.loads(response.read()).get("models") or []}
        except (OSError, URLError, ValueError, AttributeError):
            return False
        return (self.model if ":" in self.model else f"{self.model}:latest") in installed

    def generate(self, request: ModelRequest) -> ModelResponse:
        start, task = perf_counter(), normalize_task(request.task)
        if not self.configured():
            reason = "Ollama is for local use only" if settings.is_serverless else f"Ollama is not running, or the model {self.model} is not installed in it"
            return ModelResponse(self.name, self.model, task, "NOT_CONFIGURED", "", _elapsed(start), error=reason)
        payload: dict[str, object] = {"model": self.model, "prompt": request.prompt, "stream": False, "options": {"num_ctx": 4096, "num_predict": 600, "temperature": 0.1}}
        if request.require_json:
            payload["format"] = "json"
        try:
            http_request = Request(f"{self.base_url.rstrip('/')}/api/generate", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            with urlopen(http_request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return ModelResponse(self.name, self.model, task, "ERROR", "", _elapsed(start), error=f"The model {self.model} is not installed in Ollama" if exc.code == 404 else f"Ollama answered with status {exc.code}")
        except (OSError, URLError, ValueError):
            return ModelResponse(self.name, self.model, task, "ERROR", "", _elapsed(start), error="Ollama did not answer in time")
        tokens = body.get("eval_count")
        return ModelResponse(self.name, self.model, task, "OK", str(body.get("response", "")), _elapsed(start), tokens=tokens if isinstance(tokens, int) else None)


PROBE_SECONDS = 30


@dataclass
class ModelGateway:
    providers: dict[str, ModelProvider]
    priority: list[str]
    circuits: dict[str, ProviderCircuit] = field(default_factory=dict)
    telemetry: list[ModelResponse] = field(default_factory=list)
    _probes: dict[str, tuple[float, bool]] = field(default_factory=dict)

    @classmethod
    def from_settings(cls) -> ModelGateway:
        providers: dict[str, ModelProvider] = {
            "ollama": OllamaProvider("ollama", settings.ollama_model, settings.ollama_base_url, settings.ollama_timeout_seconds),
            "groq": ChatCompletionsProvider("groq", settings.groq_model, settings.groq_api_key),
            "openrouter": ChatCompletionsProvider("openrouter", settings.openrouter_model, settings.openrouter_api_key),
            "openai": ChatCompletionsProvider("openai", settings.openai_model, settings.openai_api_key),
            "deterministic": DeterministicProvider(),
        }
        if settings.ai_provider_mode == "auto":
            priority = [name for item in settings.ai_provider_priority.split(",") if (name := item.strip()) in providers]
        else:
            priority = [settings.ai_provider_mode]
        return cls(providers=providers, priority=list(dict.fromkeys([*priority, "deterministic"])))

    def _circuit(self, name: str) -> ProviderCircuit:
        return self.circuits.setdefault(name, ProviderCircuit())

    def _configured(self, name: str) -> bool:
        """`configured()`, remembered briefly because checking Ollama is a network call."""
        checked, value = self._probes.get(name, (0.0, False))
        if not checked or time.monotonic() - checked > PROBE_SECONDS:
            value = self.providers[name].configured()
            self._probes[name] = (time.monotonic(), value)
        return value

    @staticmethod
    def _may_receive(name: str, visibility: str) -> bool:
        """Private repository text stays on this machine unless the owner opted in."""
        return visibility == "public" or name in {"ollama", "deterministic"} or settings.allow_external_model_for_private_repos

    def _live(self, visibility: str) -> list[str]:
        names = []
        for name in self.priority:
            if name == "deterministic":
                break  # everything listed after it is a fallback that must not run
            if name in self.providers and self._may_receive(name, visibility) and self._circuit(name).allow() and self._configured(name):
                names.append(name)
        return names

    def has_live_provider(self, visibility: str = "public") -> bool:
        return bool(self._live(visibility))

    def active_provider(self, visibility: str = "public") -> str:
        return next(iter(self._live(visibility)), "deterministic")

    def _call(self, name: str, request: ModelRequest) -> ModelResponse:
        response = self.providers[name].generate(request)
        self.telemetry = [*self.telemetry[-99:], response]
        if response.status == "OK":
            self._circuit(name).record_success()
        else:
            self._circuit(name).record_failure(response.error)
        return response

    def generate_live(self, request: ModelRequest) -> ModelResponse | None:
        """Try the live providers in order. Returns the last failure if all of them fail."""
        response = None
        for name in self._live(request.repository_visibility):
            response = self._call(name, request)
            if response.status == "OK":
                return response
        return response

    def generate(self, request: ModelRequest) -> ModelResponse:
        for name in self.priority:
            if name in self.providers and self._may_receive(name, request.repository_visibility) and self._circuit(name).allow():
                response = self._call(name, request)
                if response.status == "OK":
                    return response
        return self._call("deterministic", request)

    def status(self) -> list[dict[str, object]]:
        rows = []
        for name, provider in self.providers.items():
            circuit = self._circuit(name)
            configured = self._configured(name)
            enabled = name in self.priority
            state = "ALWAYS_ON" if name == "deterministic" else "OFF" if not enabled else "NOT_CONFIGURED" if not configured else "PAUSED_AFTER_ERRORS" if not circuit.allow() else "FAILING" if circuit.failures else "WORKING" if circuit.successes else "CONFIGURED_NOT_TESTED"
            rows.append(
                {
                    "provider": name,
                    "model": provider.model,
                    "configured": configured,
                    "enabled": enabled,
                    "state": state,
                    "runs_locally": name in {"ollama", "deterministic"},
                    "circuit_open": not circuit.allow(),
                    "successes": circuit.successes,
                    "failures": circuit.failures,
                    "last_error": circuit.last_error,
                }
            )
        return rows


_gateway: tuple[tuple[object, ...], ModelGateway] | None = None


def get_gateway() -> ModelGateway:
    """One gateway per configuration, so failures seen by one request protect the next."""
    global _gateway
    key = (
        settings.ai_provider_mode, settings.ai_provider_priority, settings.ollama_base_url, settings.ollama_model, settings.groq_api_key, settings.groq_model,
        settings.openrouter_api_key, settings.openrouter_model, settings.openai_api_key, settings.openai_model, settings.is_serverless,
    )
    if _gateway is None or _gateway[0] != key:
        _gateway = (key, ModelGateway.from_settings())
    return _gateway[1]


def normalize_task(task: str) -> str:
    aliases = {"intent": ModelTask.INTENT_CLASSIFICATION.value, "summary": ModelTask.EVIDENCE_SUMMARY.value, "probe": ModelTask.MODEL_EVALUATION.value}
    return aliases.get(task.lower(), task.lower())
