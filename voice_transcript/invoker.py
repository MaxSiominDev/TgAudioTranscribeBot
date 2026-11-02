import logging
from typing import Any, Protocol

import requests

logger = logging.getLogger(__name__)

# Must match the package and function names in project.yml
WORKER_ACTION_PATH = "bot/transcribe"
INVOCATION_TIMEOUT = (5, 15)


class NamespaceContext(Protocol):
    @property
    def api_host(self) -> str: ...

    @property
    def namespace(self) -> str: ...


class WorkerInvoker:
    def __init__(
        self,
        api_key_id: str,
        api_secret: str,
        session: requests.Session | None = None,
    ) -> None:
        self._api_key_id = api_key_id
        self._api_secret = api_secret
        self._session = session or requests.Session()

    def invoke(self, context: NamespaceContext, params: dict[str, Any]) -> None:
        # context.api_host already includes the scheme.
        host = context.api_host.split("://", 1)[-1].rstrip("/")
        url = (
            f"https://{host}"
            f"/api/v1/namespaces/{context.namespace}/actions/{WORKER_ACTION_PATH}"
            "?blocking=false"
        )
        try:
            response = self._session.post(
                url,
                json=params,
                auth=(self._api_key_id, self._api_secret),
                timeout=INVOCATION_TIMEOUT,
            )
        except requests.RequestException as exc:
            raise WorkerInvokeError(f"Worker invocation failed: {type(exc).__name__}") from None
        if response.status_code // 100 != 2:
            raise WorkerInvokeError(f"Worker invocation returned HTTP {response.status_code}")


class WorkerInvokeError(Exception):
    pass
