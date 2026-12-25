import base64
import json
import urllib.error
import urllib.request
from collections.abc import Generator

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from dify_plugin.file.file import File

from quota import check_quota, consume


class Image2ImageTool(Tool):
    """图生图（投喂图片）：以用户上传的图片为参考，按提示词生成新图。
    经 New-API 网关调用 qwen-image-3.0（图像编辑），复用现有令牌，无需额外配置。"""

    def _invoke(self, tool_parameters: dict) -> Generator[ToolInvokeMessage, None, None]:
        prompt = (tool_parameters.get("prompt") or "").strip()
        image = tool_parameters.get("image")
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

        if not isinstance(image, File):
            yield self.create_text_message("❌ 请先在输入框上传一张参考图片（点回形针📎图标）。")
            return

        try:
            img_bytes = image.blob
        except Exception as e:
            yield self.create_text_message(f"❌ 读取上传图片失败：{type(e).__name__} {str(e)[:200]}（url={getattr(image, 'url', '')[:120]}）")
            return
        if not img_bytes:
            yield self.create_text_message("❌ 图片内容为空，请重新上传。")
            return

        mime = getattr(image, "mime_type", None) or "image/png"
        if mime == "image/x-png":
            mime = "image/png"
        if mime not in ("image/png", "image/jpeg", "image/jpg", "image/webp", "image/bmp"):
            mime = "image/png"
        b64 = base64.b64encode(img_bytes).decode("ascii")

        if not prompt:
            prompt = "参考这张图片，生成一张细节丰富、画质高清的效果图。"

        yield self.create_text_message(f"🎨 正在参考你的图片生成（约 10~40 秒）...（今日剩余 {limit - used - 1} 张）")

        body = {
            "model": "qwen-image-3.0",
            "prompt": prompt,
            "image": f"data:{mime};base64,{b64}",
            "size": size,
            "n": 1,
            "response_format": "b64_json",
        }

        req = urllib.request.Request(
            base_url + "/images/generations",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=240) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read()[:300].decode("utf-8", "ignore")
            except Exception:
                pass
            yield self.create_text_message(f"❌ 生成失败（HTTP {e.code}）：{detail}")
            return
        except Exception as e:
            yield self.create_text_message(f"❌ 生成失败：{type(e).__name__}")
            return

        consume(self.runtime.user_id, credentials)

        item = (data.get("data") or [{}])[0]
        b64_out = item.get("b64_json")
        if b64_out:
            try:
                img = base64.b64decode(b64_out)
                yield self.create_blob_message(blob=img, meta={"mime_type": "image/png"})
                yield self.create_text_message("🎉 图片生成完成！")
                return
            except Exception:
                yield self.create_text_message("❌ 图片数据解析失败")
                return

        url = item.get("url")
        if url:
            try:
                with urllib.request.urlopen(url, timeout=120) as r:
                    img = r.read()
                mime_out = "image/png" if img[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
                yield self.create_blob_message(blob=img, meta={"mime_type": mime_out})
                yield self.create_text_message("🎉 图片生成完成！")
                return
            except Exception:
                yield self.create_text_message(f"⚠️ 图片已生成但下载失败，可复制链接查看：{url}")
                return

        yield self.create_text_message("❌ 生成失败：接口未返回图片数据")
