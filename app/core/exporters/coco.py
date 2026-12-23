import json
from .base import Exporter


class CocoExporter(Exporter):
    def finish(self, root, groups, names):
        directory = root / "annotations"
        directory.mkdir()
        categories = [{"id": i, "name": name} for i, name in enumerate(names, 1)]
        for group, samples in groups.items():
            images, labels = [], []
            for item in samples:
                images.append(dict(id=item.key, file_name=item.filename,
                                   width=item.width, height=item.height))
                for cls, x, y, r, b in item.boxes:
                    labels.append(dict(id=len(labels)+1, image_id=item.key, category_id=cls+1,
                                       bbox=[x, y, r-x, b-y], area=(r-x)*(b-y), iscrowd=0))
            output = directory / f"instances_{group}.json"
            output.write_text(json.dumps(dict(images=images, annotations=labels,
                                              categories=categories), ensure_ascii=False), encoding="utf8")
        return "annotations"
