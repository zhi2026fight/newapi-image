from typing import Any

from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError


class NewApiImageProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_key = credentials.get("api_key")
        if not api_key:
            raise ToolProviderCredentialValidationError("API Key 不能为空")
        base_url = credentials.get("base_url")
        if not base_url:
            raise ToolProviderCredentialValidationError("Base URL 不能为空")
