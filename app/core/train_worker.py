"""Internal Ultralytics subprocess entry point."""
import sys
from pathlib import Path


def run(root, dataset, model, epochs, batch, workers, device, imgsz):
    from ultralytics import YOLO

    network = YOLO(model)
    network.train(data=dataset, project=str(Path(root) / "runs"), name="train",
                  epochs=int(epochs), batch=int(batch), workers=int(workers),
                  device=device, imgsz=int(imgsz), amp=False, plots=False)
    print(network.trainer.best)


if __name__ == "__main__":
    run(*sys.argv[1:])
