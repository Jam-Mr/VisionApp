"""Isolated training worker and lightweight CUDA discovery entry point."""
import json
import os
import signal
import sys
from pathlib import Path


def devices():
    import torch
    return [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]


def run(directory, dataset, model, epochs, batch, workers, device, imgsz, patience, *,
        interrupted=lambda: False):
    from ultralytics import YOLO

    output = Path(directory)
    if device == "auto":
        device = "0" if devices() else "cpu"
    print(f"Training {model} on device {device}")
    network = YOLO(model)
    stop_file = Path(os.environ["VISION_STOP_FILE"]) if "VISION_STOP_FILE" in os.environ else None

    def check_stop(trainer):
        if interrupted() or (stop_file and stop_file.is_file()):
            trainer.stop = True
            print("Stop requested. Saving this epoch before exit.", flush=True)

    network.add_callback("on_train_epoch_end", check_stop)
    network.train(data=dataset, project=str(output.parent), name=output.name,
                  epochs=int(epochs), batch=int(batch), workers=int(workers),
                  device=device, imgsz=int(imgsz), patience=int(patience), amp=False, plots=False)
    print(network.trainer.best)


if __name__ == "__main__":
    if sys.argv[1:] == ["--devices"]:
        print(json.dumps(devices()))
    else:
        from threading import Event
        requested = Event()
        signal.signal(signal.SIGINT, lambda *_: requested.set())
        run(*sys.argv[1:], interrupted=requested.is_set)
