import json
from .base import Exporter


class YoloExporter(Exporter):
    def write_sample(self, root, group, item, names):
        super().write_sample(root, group, item, names)
        directory = root / "labels" / group
        directory.mkdir(parents=True, exist_ok=True)
        w, h = item.width, item.height
        lines = []
        for cls, x, y, r, b in item.boxes:
            values = ((x+r)/(2*w), (y+b)/(2*h), (r-x)/w, (b-y)/h)
            lines.append(str(cls) + " " + " ".join(f"{v:.10g}" for v in values))
        label = directory / f"{item.key}.txt"
        label.write_text("".join(line + "\n" for line in lines), encoding="utf-8")

    def finish(self, root, groups, names):
        paths = "".join(f"{group}: images/{group}\n" for group in groups)
        (root / "data.yaml").write_text(paths + "names: " + json.dumps(names, ensure_ascii=False)
                                        + "\n", encoding="utf-8")
        return "data.yaml"
