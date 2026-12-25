"""Isolated training worker and lightweight CUDA discovery entry point."""
import json
import sys
from pathlib import Path


def devices():
    import torch
    return [torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())]


def run(directory, dataset, model, epochs, batch, workers, device, imgsz, patience):
    from ultralytics import YOLO

    output = Path(directory)
    if device == "auto":
        device = "0" if devices() else "cpu"
    print(f"Training {model} on device {device}")
    network = YOLO(model)
    network.train(data=dataset, project=str(output.parent), name=output.name,
                  epochs=int(epochs), batch=int(batch), workers=int(workers),
                  device=device, imgsz=int(imgsz), patience=int(patience), amp=False, plots=False)
    print(network.trainer.best)


if __name__ == "__main__":
    if sys.argv[1:] == ["--devices"]:
        print(json.dumps(devices()))
    else:
        run(*sys.argv[1:])
