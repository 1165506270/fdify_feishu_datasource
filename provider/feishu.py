from dify_plugin.interfaces.datasource import DatasourceProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError
from typing import Mapping, Any
import requests # 用于 API 调用示例


class FeishuWikiProvider(DatasourceProvider):
    def _validate_credentials(self, credentials: Mapping[str, Any]) -> None:
        app_id = credentials.get("app_id")
        app_secret = credentials.get("app_secret")
        if not app_id or not app_secret:
            raise ToolProviderCredentialValidationError("API ID or API Secret is missing.")

        try:
            data = {
                'app_id': app_id,
                'app_secret': app_secret
            }
            # 模拟一个测试 API 调用来验证密钥
            response = requests.post(
                "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                headers={"Content-Type": "application/json"},
                json=data
            )
            response.raise_for_status() # 如果是 4xx/5xx 状态码，则抛出异常
        except requests.RequestException as e:
            # 必须将外部异常转换为 Dify 的特定验证错误
            raise ToolProviderCredentialValidationError(f"API validation failed: {e}")
