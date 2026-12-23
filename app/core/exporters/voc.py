import math
import shutil
import xml.etree.ElementTree as ET

from .base import Exporter


def field(parent, name, value):
    ET.SubElement(parent, name).text = str(value)


class VocExporter(Exporter):
    def write_sample(self, root, group, item, names):
        images = root / "JPEGImages"
        labels = root / "Annotations"
        images.mkdir(exist_ok=True)
        labels.mkdir(exist_ok=True)
        from PIL import Image, ImageOps
        filename = f"{item.key}.jpg"
        with Image.open(item.path) as image:
            if image.format == "JPEG" and image.getexif().get(274, 1) == 1 and image.mode == "RGB":
                shutil.copyfile(item.path, images / filename)
            else:
                ImageOps.exif_transpose(image).convert("RGB").save(images / filename, quality=95)
        xml = ET.Element("annotation")
        field(xml, "folder", "JPEGImages")
        field(xml, "filename", filename)
        size = ET.SubElement(xml, "size")
        for tag, value in zip(("width", "height", "depth"), (item.width, item.height, 3)):
            field(size, tag, value)
        for cls, x, y, r, b in item.boxes:
            obj = ET.SubElement(xml, "object")
            field(obj, "name", names[cls])
            field(obj, "pose", "Unspecified")
            field(obj, "truncated", 0)
            field(obj, "difficult", 0)
            box = ET.SubElement(obj, "bndbox")
            field(box, "xmin", math.floor(x)+1)
            field(box, "ymin", math.floor(y)+1)
            field(box, "xmax", math.ceil(r))
            field(box, "ymax", math.ceil(b))
        ET.indent(xml)
        ET.ElementTree(xml).write(labels / f"{item.key}.xml", encoding="utf-8")

    def finish(self, root, groups, names):
        directory = root / "ImageSets" / "Main"
        directory.mkdir(parents=True)
        for group, items in groups.items():
            (directory / f"{group}.txt").write_text(
                "".join(f"{item.key}\n" for item in items), encoding="utf8")
        return "ImageSets/Main"
