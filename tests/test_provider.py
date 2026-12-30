import base64
import io
import json

import httpx
import pytest
from PIL import Image

from huaxu.prompts import payload, auto_size
from huaxu.providers.bailian import Bailian, RemoteError
from huaxu.files import input_bytes

COPY = '  柔顺「花漾」\n\n500mL，浓度 0.5%！ “手写”  '
SNAP = dict(reference="ref", product="bottle", copy=COPY, note="花瓣",
            common="明亮", mode=1, size="960*1280", model="qwen-image-2.1-turbo")
URL = "https://dashscope-result-sz.oss-cn-shenzhen.aliyuncs.com/test.png?token=private"


def picture(format="PNG", size=(42, 56)):
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, format)
    return out.getvalue()


@pytest.mark.parametrize("instruction,count", [("", 2), ("  ", 2), ("放大标题", 3)])
def test_order_and_copy(instruction, count):
    images = {"ref": picture(), "bottle": picture("JPEG"), "current": picture(size=(40, 40))}
    body = payload(dict(SNAP, revision=1, parent="current", redo=instruction, unrelated="不可发送"), images.__getitem__)
    parts = body["input"]["messages"][0]["content"]
    assert len(parts) == count + 1
    assert [base64.b64decode(p["image"].split(",")[1]) for p in parts[:-1]] == list(images.values())[:count]
    assert parts[1]["image"].startswith("data:image/jpeg;")
    assert parts[-1]["text"].endswith(COPY)
    assert ("图 3" in parts[-1]["text"]) == (count == 3)
    assert "不可发送" not in str(body)
    assert body["parameters"] == {"size": "960*1280", "n": 1, "prompt_extend": False}


def test_modes_and_ratio():
    assert len({str(payload(dict(SNAP, mode=m), lambda _: picture())) for m in range(3)}) == 3
    assert auto_size(120, 160) == "960*1280"
    assert auto_size(900, 100) is None
    for size in ["10*10", "2049*2049", "4608*512", "1024x1024"]:
        with pytest.raises(ValueError):
            payload(dict(SNAP, size=size), lambda _: picture())


def test_input_limits():
    for raw in [b"bad", picture(size=(8001, 1000)), picture(size=(11, 1)), b"a" * 10485761]:
        with pytest.raises(ValueError):
            input_bytes(raw)


def test_probe_async_and_private_download():
    seen = []
    def handler(r):
        seen.append((r.method, r.url.path))
        if r.url.host != "dashscope.aliyuncs.com":
            assert "authorization" not in r.headers
            return httpx.Response(200, content=picture())
        assert r.headers["authorization"] == "Bearer test"
        if r.url.path == "/api/v1/models":
            return httpx.Response(200, json={"output": {"models": [{"model": SNAP["model"]}]}})
        if r.method == "POST":
            assert r.headers["X-DashScope-Async"] == "enable"
            assert json.loads(r.content)["model"] == SNAP["model"]
            return httpx.Response(200, json={"output":{"task_id":"job-1"}, "request_id":"req-1"})
        return httpx.Response(200, json={"output":{"task_status":"SUCCEEDED", "choices":[
            {"message":{"content":[{"text":"skip"}, {"image":URL}]}}]}})
    api = Bailian("test", httpx.MockTransport(handler))
    assert api.probe() == "连接正常"
    assert seen == [("GET", "/api/v1/models")]
    assert api.submit(payload(SNAP, lambda _: picture())) == ("job-1", "req-1")
    assert api.poll("job-1") == ("SUCCEEDED", URL)
    assert api.download(URL) == picture()
    assert seen[1:3] == [("POST", "/api/v1/services/aigc/image-generation/generation"),
                          ("GET", "/api/v1/tasks/job-1")]


@pytest.mark.parametrize("url", ["http://x.aliyuncs.com", "https://localhost:345",
                                 "https://evilaliyuncs.com", "https://dashscope.aliyuncs.com@evil.org"])
def test_unsafe_download(url):
    with pytest.raises(RemoteError):
        Bailian("test", httpx.MockTransport(lambda _: pytest.fail())).download(url)


def test_timeout_is_uncertain_and_redacted():
    calls = []
    def timeout(r):
        calls.append(r)
        raise httpx.ReadTimeout("private")
    with pytest.raises(RemoteError) as e:
        Bailian("secret", httpx.MockTransport(timeout)).submit({})
    assert e.value.state == "unknown" and len(calls) == 1
    assert "private" not in str(e.value) and "secret" not in str(e.value)


def test_missing_tls_file_is_not_an_export_or_key_error(monkeypatch):
    import ssl

    def missing(*args, **kwargs):
        raise FileNotFoundError("sensitive path")

    monkeypatch.setattr(ssl, "create_default_context", missing)
    api = Bailian("test")
    message = api.probe()
    assert "证书" in message and "安装" in message and "sensitive" not in message
    with pytest.raises(RemoteError) as e:
        api.submit({})
    assert e.value.state == "failed" and e.value.pause
    with pytest.raises(RemoteError) as e:
        api.poll("job-1")
    assert e.value.state == "unknown" and e.value.pause
    with pytest.raises(RemoteError) as e:
        api.download(URL)
    assert e.value.state == "download_failed" and e.value.pause


def test_probe_permission_and_network_failures_differ():
    def client(status):
        return Bailian("test",httpx.MockTransport(lambda r:httpx.Response(status)))
    assert client(401).probe()=="请检查密钥或权限"
    assert "网络" in client(503).probe()

