import base64
import io
import os
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

MAX_INPUT = 10 * 1024 * 1024
MAX_OUTPUT = 32 * 1024 * 1024
FORMATS = {".png":"PNG", ".jpg":"JPEG", ".jpeg":"JPEG", ".webp":"WEBP"}


def atomic(path: Path, data: bytes):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        file = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            file.replace(path)
        finally:
            tmp.close()
            file.unlink(missing_ok=True)


def decode(raw, *, output=False):
    if len(raw) > (MAX_OUTPUT if output else MAX_INPUT):
        raise ValueError("成品超出 32 MB 限制" if output else "单张图片不能超过 10 MB")
    try:
        im = Image.open(io.BytesIO(raw), formats=["PNG"] if output else list(set(FORMATS.values())))
        w, h = im.size
        if max(w, h) > 8000 or max(w, h) > 10 * min(w, h):
            raise ValueError("边长需为 1–8000 像素，长短边比不能超过 10")
        if getattr(im, "is_animated", False):
            raise ValueError("请改用静态图片")
        im.load()
        return im
    except (OSError, SyntaxError, Image.DecompressionBombError, EOFError) as exc:
        raise ValueError("图片损坏或格式不支持，请重新选择") from exc


def input_bytes(raw, suffix=None):
    im = decode(raw)
    if suffix and FORMATS.get(suffix.lower()) != im.format:
        raise ValueError("文件扩展名与图片格式不符")
    fmt = im.format
    clean = ImageOps.exif_transpose(im)
    if clean.mode == "P":
        clean = clean.convert("RGBA")
    if fmt == "JPEG" and clean.mode not in ("RGB", "L"):
        clean = clean.convert("RGB")
    clean.info.clear()
    out = io.BytesIO()
    clean.save(out, fmt, quality=97, lossless=True)
    if out.tell() > MAX_INPUT:
        raise ValueError("移除元数据后超过 10 MB，请调整副本后再导入")
    return out.getvalue(), clean.width, clean.height


def preview(path, edge):
    with Image.open(path) as im:
        im.thumbnail((edge, edge))
        out = io.BytesIO()
        im.convert("RGBA").save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")


def export_copy(directory, name, data):
    import re
    stem = re.sub(r'[\x00-\x1f\\/:*?"<>|]', "_", name).strip().rstrip(". ") or "成品"
    if re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]", stem.split(".")[0].rstrip(), re.I):
        stem = "_" + stem
    limit = min(110, 240-len(str(directory)))
    if limit < 8:
        raise ValueError("导出路径太长，请换用较短的目录")
    stem = stem.encode("utf-16-le")[:limit*2].decode("utf-16-le","ignore").rstrip(". ")
    for i in range(1,10001):
        target = directory/(stem + (f" ({i})" if i>1 else "") + ".png")
        try:
            stream = target.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write(data)
        except OSError:
            target.unlink(missing_ok=True)
            raise
        return target.name
    raise ValueError("同名文件过多，请更换目录")
