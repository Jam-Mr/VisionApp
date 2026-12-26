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
        print("Extracted", extract(project, args.video, args.step, args.fps,
                                   start=args.start_frame, end=args.end_frame), "frames")
    elif args.command == "import":
        from app.core.frames import import_images
        def report_unreadable(path, error):
            print(f"Skipped {path.name} ({error})", file=sys.stderr)
        print("Imported", import_images(project, args.sources, on_unreadable=report_unreadable), "images")
    elif args.command == "annotate":
        from app.core.annotations import annotate
        print("Annotation", annotate(project, args.image, args.label, args.box))
    elif args.command == "auto-annotate":
        from app.core.auto_annotate import generate
        def report(done, total, added):
            print("PROGRESS", done, total, added, flush=True)
        total, added = generate(project, args.weights, args.conf, report, iou=args.iou, image_id=args.image_id,
                                project_classes=args.project_classes, prompts=args.prompt)
        print("RESULT", total, added, flush=True)
    elif args.command == "track":
        from app.core.editor import Editor
        from app.core.tracks import TrackCommand
        store = Editor(project)
        with store.connection() as db:
            row = db.execute("SELECT id FROM images WHERE filename=?", (args.image,)).fetchone()
        if not row:
            raise ValueError("Unknown frame")
        box = next((b for b in store.boxes(row[0]) if b[0] == args.box), None)
        command = TrackCommand(args.track, box, box, "outside" if args.outside else "link")
        command.apply(store, row[0])
        print("Track", command.track)
    elif args.command == "export":
        from app.core.exporters import EXPORTERS
        output = args.output or project.root / "datasets" / args.format
        print(EXPORTERS[args.format](args.seed).export(
            project, output, args.val, test=args.test, skip_empty=not args.include_empty,
            by_video=not args.random_split))
    elif args.command == "train":
        from app.core.trainer import latest_dataset, start_training
        from app.core.revisions import is_stale
        data = args.data or latest_dataset(project)
        if data is None:
            raise ValueError("Export a YOLO dataset first or supply --data.")
        if is_stale(project, data):
            print("Project data changed since export. Training will use the saved dataset.", file=sys.stderr)
        process = start_training(project, data, args.model, args.epochs, args.batch,
                                 args.workers, args.device, args.imgsz, args.patience)
        try:
            return process.wait()
        except KeyboardInterrupt:
            # The foreground worker receives the same console interrupt.
            print("Stopping after this epoch. Press Ctrl+C again to force stop.", file=sys.stderr)
            try:
                process.wait()
            except KeyboardInterrupt:
                process.kill()
                process.wait()
            return 130
    elif args.command == "detect":
        import cv2
        from app.core.detector import detect, latest_weights
        weights = args.weights
        if weights is None:
            weights = latest_weights(project)
            if weights is None:
                raise ValueError("Train a model first or supply --weights")
        from contextlib import closing
        from app.core.detector import preview_frames
        from app.core.ros import defaults

        count = 0
        if args.ros2:
            source = int(args.source) if args.source.isdecimal() else args.source
            frames = preview_frames(project, source, weights, args.conf, args.iou, lambda: False, defaults())
        else:
            frames = detect(project, args.source, weights, args.conf, args.iou)
        try:
            with closing(frames):
                for result in frames:
                    count += 1
                    if not args.headless:
                        cv2.imshow("Detection", result[0] if args.ros2 else result.plot())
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
    extract.add_argument("--start-frame", type=int, default=0, help="First source frame, zero-based")
    extract.add_argument("--end-frame", type=int, help="Last source frame, inclusive")
    sampling = extract.add_mutually_exclusive_group()
    sampling.add_argument("--step", type=float, metavar="SECONDS",
                          help="Seconds between frames, e.g. 1 or 0.1")
    sampling.add_argument("--fps", type=float, help="Frames per second")
    commands.add_parser("import", parents=[common]).add_argument("sources", nargs="+")
    annotation = commands.add_parser("annotate", parents=[common])
    annotation.add_argument("image")
    annotation.add_argument("label")
    annotation.add_argument("box", nargs=4, type=float)
    auto = commands.add_parser("auto-annotate", parents=[common])
    auto.add_argument("--image-id", type=int, help="Scan only this unlabeled project image ID")
    mode = auto.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--project-classes", action="store_true", help="Use local YOLOE text prompts")
    auto.add_argument("--prompt", action="append", default=[], metavar="ID=TEXT")
    auto.add_argument("--conf", type=float, default=0.5)
    auto.add_argument("--iou", type=float, default=0.7, help="NMS overlap threshold (default 0.70)")
    track = commands.add_parser("track", parents=[common])
    track.add_argument("image")
    track.add_argument("--track", type=int, help="Existing track ID")
    point = track.add_mutually_exclusive_group(required=True)
    point.add_argument("--box", type=int, help="Annotation ID to use as a keyframe")
    point.add_argument("--outside", action="store_true")
    export = commands.add_parser("export", parents=[common])
    export.add_argument("--format", choices=["yolo", "coco", "voc"], default="yolo")
    export.add_argument("--test", type=float, default=0)
    export.add_argument("--include-empty", action="store_true")
    export.add_argument("--random-split", action="store_true", help="Allow frames from one video in multiple subsets")
    export.add_argument("--output", type=Path)
    export.add_argument("--seed", type=int, default=42)
    export.add_argument("--val", type=float, default=0.2)
    train = commands.add_parser("train", parents=[common])
    train.add_argument("--data", type=Path)
    train.add_argument("--model", default="yolo12n.yaml")
    train.add_argument("--epochs", type=int, default=1)
    train.add_argument("--patience", type=int, default=100)
    train.add_argument("--batch", type=int, default=2)
    train.add_argument("--workers", type=int, default=0)
    train.add_argument("--device", default="cpu")
    train.add_argument("--imgsz", type=int, default=640)
    detect = commands.add_parser("detect", parents=[common])
    detect.add_argument("source")
    detect.add_argument("--weights", type=Path)
    detect.add_argument("--headless", action="store_true")
    detect.add_argument("--ros2", action="store_true", help="Publish video, camera or RTSP results to ROS2")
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
