import base64
import json
import urllib.error
import urllib.request
from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from quota import check_quota, consume


class Text2ImageTool(Tool):
    def _invoke(self, tool_parameters: dict) -> Generator[ToolInvokeMessage, None, None]:
        prompt = (tool_parameters.get("prompt") or "").strip()
        if not prompt:
            yield self.create_text_message("请输入提示词")
            return

        size = tool_parameters.get("size") or "1024x1024"

        credentials = self.runtime.credentials or {}
        api_key = credentials.get("api_key", "")
        base_url = (credentials.get("base_url") or "http://host.docker.internal:3001/v1").rstrip("/")
        if not api_key:
            yield self.create_text_message("❌ 插件凭证未配置 API Key。")
            return

        allowed, limit, used = check_quota(self.runtime.user_id, credentials)
        if not allowed:
            yield self.create_text_message(f"⛔ 你今天的生图额度已用完（每天 {limit} 张）。明天再来，或者请老师帮忙～")
            return

        yield self.create_text_message(f"🎨 正在生成图片，请稍候（约 5~15 秒）...（今日剩余 {limit - used - 1} 张）")

        body = json.dumps({
            "model": "wanx2.1-t2i-turbo",
            "prompt": prompt,
            "size": size,
            "n": 1,
            "response_format": "b64_json",
        }).encode("utf-8")

        req = urllib.request.Request(
            base_url + "/images/generations",
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read()[:200].decode("utf-8", "ignore")
            except Exception:
                pass
            yield self.create_text_message(f"❌ 生成失败（HTTP {e.code}）：{detail}")
            return
        except Exception as e:
            yield self.create_text_message(f"❌ 生成失败：{type(e).__name__}")
            return

        consume(self.runtime.user_id, credentials)

        item = (data.get("data") or [{}])[0]
        b64 = item.get("b64_json")
        if b64:
            try:
                img = base64.b64decode(b64)
            except Exception:
                yield self.create_text_message("❌ 图片数据解析失败")
                return
            yield self.create_blob_message(blob=img, meta={"mime_type": "image/png"})
            yield self.create_text_message("🎉 图片生成完成！")
            return

        url = item.get("url")
        if url:
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    img = r.read()
                yield self.create_blob_message(blob=img, meta={"mime_type": "image/png"})
                yield self.create_text_message("🎉 图片生成完成！")
                return
            except Exception:
                yield self.create_text_message("❌ 图片已生成但下载失败，请重试")
                return

        yield self.create_text_message("❌ 生成失败：接口未返回图片数据")
