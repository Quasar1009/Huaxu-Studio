import os
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, PatternFill, Font
from openpyxl.utils import get_column_letter

from .files import FORMATS, MAX_INPUT, atomic, input_bytes

COLUMNS = ("产品名称", "排版文案", "补充要求")


def uid():
    return uuid4().hex


def template(path):
    book = Workbook()
    ws = book.active
    ws.title = "产品文案"
    ws.append(COLUMNS)
    ws.append(["玫瑰柔顺洗发水", "柔顺花漾\n玫瑰花香，丝滑柔顺", "突出玫瑰花瓣"])
    ws.append(["柑橘护发精油", "轻盈亮泽\n一抹柔顺，告别毛躁", "暖调自然光"])
    ws.append(["薰衣草修护发膜", "晚安发膜\n薰衣草香，柔润发丝", None])
    ws.freeze_panes = "A2"
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="694AE8")
    for col, width in zip("ABC", [30, 50, 36]):
        ws.column_dimensions[col].width = width
        ws.column_dimensions[col].number_format = "@"
        ws.column_dimensions[col].alignment = Alignment(wrap_text=True, vertical="center")
    for row in ws.rows:
        ws.row_dimensions[row[0].row].height = 38
        for c in row:
            c.number_format = "@"
            c.alignment = Alignment(wrap_text=True, vertical="center")
    book.save(path)


def read_sheet(path):
    if path.suffix.lower() != ".xlsx":
        raise ValueError("请选择 .xlsx 表格")
    try:
        with ZipFile(path) as archive:
            if sum(i.file_size for i in archive.infolist()) > 100*1024**2:
                raise ValueError("表格过大，请拆分后导入")
        book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
        try:
            ws = book.worksheets[0]
            if (ws.max_row or 0) * (ws.max_column or 0) > 5_000_000:
                raise ValueError("工作表范围过大，请将有效数据粘贴到新表")
            lines = ws.iter_rows()
            header = [str(c.value or "").strip() for c in next(lines, ())]
            for label in COLUMNS:
                if header.count(label) > 1:
                    raise ValueError(f"第一行有重复的「{label}」列")
                if label not in header and label in COLUMNS[:2]:
                    raise ValueError(f"第一行缺少「{label}」列，请使用画序模板")
            indexes = [header.index(k) if k in header else None for k in COLUMNS]
            rows = []
            for line, cells in enumerate(lines, 2):
                values, errors = [], []
                for title, idx in zip(COLUMNS, indexes):
                    c = cells[idx] if idx is not None and idx < len(cells) else None
                    v = c.value if c else None
                    if v is not None and (c.data_type in ("f","e") or not isinstance(v, str)):
                        what = "公式" if c.data_type == "f" else "非文本值"
                        errors.append(f"{get_column_letter(idx+1)}{line} {title}为{what}，请粘贴为文本")
                        v = ""
                    values.append((v or "").replace("\r\n","\n").replace("\r","\n"))
                if not errors and not any(s.strip() for s in values):
                    continue
                name, copy, note = values
                rows.append(dict(id=uid(), name=name.strip(), copy=copy, note=note, raw=values,
                                 line=line, errors=errors))
            return dict(filename=path.name, sheet=ws.title, rows=rows)
        finally:
            book.close()
    except ValueError as exc:
        if str(exc).startswith(("第一行","表格过大","工作表范围")):
            raise
        raise ValueError("无法解析表格，请另存为 .xlsx 再试") from None
    except Exception:
        raise ValueError("无法读取 Excel，请确认文件未加密且可正常打开") from None


def iter_images(paths):
    for path in map(Path, paths):
        if path.is_dir():
            for root, dirs, files in os.walk(path, followlinks=False):
                dirs[:] = [d for d in dirs if not (Path(root)/d).is_junction()]
                for name in sorted(files):
                    entry = Path(root)/name
                    if not entry.is_symlink() and entry.suffix.lower() in FORMATS:
                        yield entry, str(entry.relative_to(path.parent))
        else:
            yield path, path.name


def import_asset(path, relative, directory):
    result = dict(id=uid(), file=uid(), name=path.stem.strip(), original=relative, errors=[])
    try:
        if path.suffix.lower() not in FORMATS:
            raise ValueError("支持 JPG、JPEG、PNG 和 WebP")
        with path.open("rb") as f:
            raw = f.read(MAX_INPUT+1)
        data, w, h = input_bytes(raw, path.suffix)
    except (ValueError, OSError) as exc:
        result["errors"] = [str(exc) if isinstance(exc, ValueError) else "无法读取文件"]
    else:
        atomic(directory/result["file"], data)
        result.update(w=w,h=h)
    return result
