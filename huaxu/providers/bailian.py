import re
from urllib.parse import urlsplit

import httpx

from ..files import MAX_OUTPUT, decode
from ..prompts import MODEL, MODELS

BASE = "https://dashscope.aliyuncs.com/api/v1"
ID = re.compile(r"[\w-]{1,128}", re.ASCII)


class RemoteError(Exception):
    def __init__(self, message, state="unknown", pause=False, delay=0):
        super().__init__(message)
        self.state, self.pause, self.delay = state, pause, delay


class CertificateSetupError(RemoteError):
    """Raised before an HTTP request has been sent."""

    def __init__(self, state):
        super().__init__("无法加载安全连接所需的证书文件，请重新安装最新版画序。", state, True)


def https_client(timeout, failure_state, transport=None):
    try:
        return httpx.Client(transport=transport, trust_env=False, timeout=timeout)
    except OSError:
        raise CertificateSetupError(failure_state) from None


class Bailian:
    def __init__(self, key, transport=None):
        if not key or not re.fullmatch(r"[!-~]+", key):
            raise ValueError("请检查北京地域 API Key 是否完整")
        self._key = key
        self._transport = transport

    def _request(self, path, body=None):
        headers = {"Authorization":"Bearer " + self._key}
        writing = body is not None
        if writing:
            headers["X-DashScope-Async"] = "enable"
        try:
            with https_client(90 if writing else 18, "failed" if writing else "unknown", self._transport) as client:
                r = client.request("POST" if writing else "GET", BASE + path, json=body, headers=headers)
            if r.status_code in (401, 402, 403):
                raise RemoteError("请检查密钥或权限、账户状态和北京地域。", "failed" if writing else "unknown", True)
            if r.status_code == 429:
                wait = r.headers.get("retry-after", "")
                raise RemoteError("请求过于频繁，请稍后核对。", "unknown" if writing else "poll",
                                  writing, int(wait[:6]) if wait.isdigit() else 30)
            if r.status_code in (400, 404, 413, 422):
                raise RemoteError("请求被拒绝，请检查模型权限、素材或任务有效期。", "failed" if writing else "unknown")
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict) or not isinstance(data.get("output"), dict):
                raise ValueError
            return data
        except (httpx.HTTPError, ValueError, OSError):
            raise RemoteError("连接中断或返回异常，请核对原任务。", "unknown" if writing else "poll") from None

    def probe(self, model=MODEL):
        if model not in MODELS:
            raise ValueError("请选择可用的模型")
        try:
            models = self._request("/models?model=" + model)["output"].get("models")
            if models:
                return "连接正常"
        except CertificateSetupError as exc:
            return str(exc)
        except RemoteError as exc:
            if exc.pause:
                return "请检查密钥或权限"
        return "暂时无法验证，请检查网络或模型列表权限"

    def submit(self, body):
        data = self._request("/services/aigc/image-generation/generation", body)
        task = data["output"].get("task_id")
        if not isinstance(task, str) or not ID.fullmatch(task):
            raise RemoteError("未收到任务编号，请先在百炼核对。")
        rid = data.get("request_id")
        return task, rid if isinstance(rid, str) and ID.fullmatch(rid) else ""

    def poll(self, task):
        if not ID.fullmatch(task):
            raise RemoteError("请核对任务编号。")
        out = self._request("/tasks/" + task)["output"]
        status = out.get("task_status")
        if status == "SUCCEEDED":
            try:
                for choice in out["choices"]:
                    for part in choice["message"]["content"]:
                        if isinstance(part.get("image"), str):
                            return status, part["image"]
            except (TypeError, KeyError, AttributeError):
                pass
            raise RemoteError("未取得图片，请重新查询下载。", "download_failed")
        if status in ("PENDING", "RUNNING", "CANCELED"):
            return status, ""
        if status == "FAILED":
            code = str(out.get("code", ""))
            if any(k in code.lower() for k in ("access", "account", "quota", "balance", "auth", "arrear")):
                raise RemoteError("请检查账户和模型权限。", "failed", True)
            raise RemoteError("百炼生成失败，请核对输入后重试。", "failed")
        raise RemoteError("百炼暂时无法确认结果，请核对任务编号。")

    def download(self, url):
        try:
            u = urlsplit(url)
            if u.scheme != "https" or not re.fullmatch(r"[a-z0-9.-]+\.oss-[a-z0-9-]+\.aliyuncs\.com", u.netloc):
                raise ValueError
            with https_client(60, "download_failed", self._transport) as client:
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    buf = bytearray()
                    for part in response.iter_bytes(65536):
                        if len(buf) + len(part) > MAX_OUTPUT:
                            raise ValueError
                        buf.extend(part)
            data = bytes(buf)
            decode(data, output=True)
            return data
        except (httpx.HTTPError, ValueError, OSError):
            raise RemoteError("成品下载或校验失败，请补下载。链接可能已过期。", "download_failed") from None
