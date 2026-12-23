"""Command-line entry point for the vision application."""

import argparse
import sqlite3
import sys
from pathlib import Path

from app.core.project import Project


def pipeline(args):
    project = Project.open(args.path)
    if args.command == "extract":
        from app.core.frames import extract
        print("Extracted", extract(project, args.video, args.step, args.fps), "frames")
    elif args.command == "import":
        from app.core.frames import import_images
        print("Imported", import_images(project, args.sources), "images")
    elif args.command == "annotate":
        from app.core.annotations import annotate
        print("Annotation", annotate(project, args.image, args.label, args.box))
    elif args.command == "export":
        from app.core.exporters import EXPORTERS
        output = args.output or project.root / "datasets" / args.format
        print(EXPORTERS[args.format](args.seed).export(
            project, output, args.val, test=args.test, skip_empty=not args.include_empty))
    elif args.command == "train":
        from app.core.trainer import start_training
        data = args.data or project.root / "datasets" / "yolo" / "data.yaml"
        process = start_training(project, data, args.model, args.epochs, args.batch,
                                 args.workers, args.device, args.imgsz)
        try:
            return process.wait()
        except KeyboardInterrupt:
            process.terminate()
            process.wait()
            return 130
    elif args.command == "detect":
        import cv2
        from app.core.detector import detect
        weights = args.weights
        if weights is None:
            candidates = (project.root / "runs").glob("train*/weights/best.pt")
            weights = max(candidates, key=lambda p: p.stat().st_mtime_ns, default=None)
            if weights is None:
                raise ValueError("Train a model first or supply --weights")
        count = 0
        try:
            for result in detect(project, args.source, weights, args.conf, args.iou):
                count += 1
                if not args.headless:
                    cv2.imshow("Detection", result.plot())
                    if cv2.waitKey(1) & 255 in (27, ord("q")):
                        break
        finally:
            if not args.headless:
                cv2.destroyAllWindows()
        print("Processed", count, "frames")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="diploma-vision")
    commands = parser.add_subparsers(required=True, dest="command")
    projects = commands.add_parser("project")
    projects.add_argument("action", choices=("create", "info", "validate"))
    projects.add_argument("path", type=Path)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("path", type=Path)
    extract = commands.add_parser("extract", parents=[common])
    extract.add_argument("video", type=Path)
    sampling = extract.add_mutually_exclusive_group()
    sampling.add_argument("--step", type=float, metavar="SECONDS",
                          help="Seconds between frames, e.g. 1 or 0.1")
    sampling.add_argument("--fps", type=float, help="Frames per second")
    commands.add_parser("import", parents=[common]).add_argument("sources", nargs="+")
    annotation = commands.add_parser("annotate", parents=[common])
    annotation.add_argument("image")
    annotation.add_argument("label")
    annotation.add_argument("box", nargs=4, type=float)
    export = commands.add_parser("export", parents=[common])
    export.add_argument("--format", choices=["yolo", "coco", "voc"], default="yolo")
    export.add_argument("--test", type=float, default=0)
    export.add_argument("--include-empty", action="store_true")
    export.add_argument("--output", type=Path)
    export.add_argument("--seed", type=int, default=42)
    export.add_argument("--val", type=float, default=0.2)
    train = commands.add_parser("train", parents=[common])
    train.add_argument("--data", type=Path)
    train.add_argument("--model", default="yolo12n.yaml")
    train.add_argument("--epochs", type=int, default=1)
    train.add_argument("--batch", type=int, default=2)
    train.add_argument("--workers", type=int, default=0)
    train.add_argument("--device", default="cpu")
    train.add_argument("--imgsz", type=int, default=640)
    detect = commands.add_parser("detect", parents=[common])
    detect.add_argument("source")
    detect.add_argument("--weights", type=Path)
    detect.add_argument("--headless", action="store_true")
    detect.add_argument("--conf", type=float, default=0.25)
    detect.add_argument("--iou", type=float, default=0.7)
    args = parser.parse_args(argv)
    try:
        if args.command != "project":
            return pipeline(args)
        if args.action == "create":
            project = Project.create(args.path)
            print(f"Created {project.root}")
        else:
            project = Project.open(args.path)
            if args.action == "info":
                print(f"Name: {project.name}\nDirectory: {project.root}\nSettings: {project.settings}")
            else:
                print(f"Valid project: {project.name}")
    except (ValueError, OSError, sqlite3.Error, ImportError, RuntimeError) as exc:
        print(f"Project error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
