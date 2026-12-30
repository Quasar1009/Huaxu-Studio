def groups(task):
    grouped = {}
    for side in ("images", "rows"):
        for src in task[side]:
            name = src["name"].strip()
            key = name or ("empty", src["id"])
            group = grouped.setdefault(key, dict(name=name, images=[], rows=[], errors=[]))
            group[side].append(src)
    for g in grouped.values():
        images, rows, errors = g["images"], g["rows"], g["errors"]
        if not g["name"]:
            errors.append("产品名称为空")
        if len(images) > 1:
            errors.append("图片重名")
        if len(rows) > 1:
            errors.append("Excel 名称重复")
        for src in images + rows:
            errors.extend(src["errors"])
        if any(not r["copy"].strip() and not r["errors"] for r in rows):
            errors.append("排版文案为空")
        if not images:
            errors.append("缺少同名图片")
        if not rows:
            errors.append("Excel 中没有同名产品")
        g["id"] = (images or rows)[0]["id"]
    return list(grouped.values())


def ready(task):
    return {g["id"]:g for g in groups(task) if not g["errors"]}


def find(records, key):
    for record in records:
        if record["id"] == key:
            return record
    raise ValueError("素材已变化，请重新选择")


def edit(task, image_id, row_id, name, copy, note):
    name = name.strip()
    if not name or not (image_id or row_id):
        raise ValueError("请填写产品名称并选择素材")
    image = find(task["images"], image_id) if image_id else None
    row = find(task["rows"], row_id) if row_id else None
    if image and row and image["name"] != row["name"]:
        for group in groups(task):
            if group["images"] and group["rows"] and (image in group["images"] or row in group["rows"]):
                raise ValueError("所选图片或文案已有匹配，请先解除冲突")
    if image and row:
        if any(x["name"] == name and x["id"] not in (image_id,row_id)
               for x in task["images"] + task["rows"]):
            raise ValueError("该名称存在其他记录，请先改名或排除多余项")
    if image:
        image["name"] = name
    if not row and copy.strip():
        from .imports import uid
        row = dict(id=uid(), line=None)
        task["rows"].append(row)
    if row:
        if not copy.strip():
            raise ValueError("请填写排版文案")
        row.update(name=name, copy=copy, note=note, edited=True, errors=[])
