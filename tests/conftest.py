from io import BytesIO

import pytest
from openpyxl import Workbook
from PIL import Image


def png():
    b = BytesIO()
    Image.new("RGB", (60, 80), "green").save(b, "PNG")
    return b.getvalue()


def excel(path, rows, header=("产品名称", "排版文案", "补充要求")):
    book = Workbook()
    book.active.append(header)
    for row in rows:
        book.active.append(row)
    book.save(path)
    return path


@pytest.fixture
def new_task(tmp_path):
    from huaxu.service import Service
    def make(count, first="images", mismatch=False):
        service = Service(tmp_path / "本地")
        task = service.create()
        names = [f"精华.v{i:02}" for i in range(count)]
        images = []
        for name in names:
            image = tmp_path / (name + ".PNG")
            image.write_bytes(png())
            images.append(image)
        if mismatch:
            names[-1] = "不同"
        rows = [(name, f"中文\n  {name}，0.5%！") for name in reversed(names)]
        sheet = excel(tmp_path / "中文.xlsx", rows)
        service.reference(task, images[0])
        if first == "images":
            service.images(task, images)
        service.apply(task, service.prepare(task, sheet))
        if first != "images":
            service.images(task, images)
        return service, task
    return make


class LocalProvider:
    def __init__(self):
        self.bodies = []
        self.queries = []

    def submit(self, body):
        self.bodies.append(body)
        return f"task-{len(self.bodies)}", "request"

    def poll(self, task):
        self.queries.append(task)
        return "SUCCEEDED", "private-url"

    def download(self, url):
        return png()


@pytest.fixture
def setup_batch(new_task):
    from huaxu.jobs import Worker
    from huaxu.matching import ready
    def make(count=3, **kw):
        s,t = new_task(count, **kw)
        provider = LocalProvider()
        worker = Worker(s, lambda _: provider)
        item = next(iter(ready(s.task(t))))
        sample = s.sample(t, item, "local", "first")
        assert worker.step()
        assert s.job(t, sample)["state"] == "succeeded"
        return s,t,worker,provider,sample
    return make
