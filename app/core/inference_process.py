"""Stream inference from a spawned worker so Qt never loads the model runtime."""
from multiprocessing import get_context

from app.core.ros import BridgeError


def _worker(pipe, stop, args, ros):
    from app.core.detector import preview_frames

    with pipe:
        try:
            for frame in preview_frames(*args, stop.is_set, ros):
                if stop.is_set():
                    return
                pipe.send(("frame", frame))
            pipe.send(("done", None))
        except BridgeError as exc:
            pipe.send(("bridge", str(exc)))
        except Exception as exc:
            pipe.send(("error", str(exc)))


def preview_frames(project, source, weights, confidence, iou, cancelled, ros=None):
    ctx = get_context("spawn")
    reader, writer = ctx.Pipe(duplex=False)
    stop = ctx.Event()
    args = project, source, weights, confidence, iou
    process = ctx.Process(target=_worker, args=(writer, stop, args, ros))
    with reader, writer:
        process.start()
        writer.close()
        try:
            while not cancelled():
                if not reader.poll(0.05):
                    continue
                try:
                    kind, value = reader.recv()
                except EOFError as exc:
                    raise RuntimeError("Inference worker exited unexpectedly") from exc
                if kind == "done":
                    return
                if kind == "bridge":
                    raise BridgeError(value)
                if kind == "error":
                    raise RuntimeError(value)
                yield value
        finally:
            stop.set()
            reader.close()
            process.join(3)
            if process.is_alive():
                process.kill()
                process.join()
            process.close()
