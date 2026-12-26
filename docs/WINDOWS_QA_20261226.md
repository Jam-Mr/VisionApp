# Windows desktop QA, 26 December 2026

## Operator test

The operator launched Open Vision Studio.cmd and verified project creation and cancellation, console follow, manual scrolling, Jump to latest, settings and layout toggles, the grouping-off caution on the earlier linked project, Detection input checks and the missing ROS2 hint. Local detection processed the entire clip and displayed cars at confidence 0.25. Camera, RTSP and ROS2 hardware were untested.

On an RTX 3070 the operator trained yolo11n.yaml from scratch for 50 epochs in 117.964 s with image size 640, batch 2, workers 0 and patience 0. All 33 images were annotated with 44 boxes (38 car, 6 mouse). Both classes appeared in each subset (26 training images and 7 validation images).

Reported final loss was 1.89618, precision 0.86772, recall 0.50, mAP50 0.43242 and mAP50-95 0.24662. All images came from one video and lacked source links. Grouping could not prevent leakage. These results demonstrate workflow completion only. Use independent videos for quality evaluation.

## Local preview experiment

One run per condition used a temporary copy of the same best.pt and the same 1080 × 1920, 30.007 FPS video.mp4. Both used confidence 0.25 and IoU 0.70. Timing included worker startup, pipe transfer, Qt image copies and shutdown, excluding widget painting. Steady FPS covers frames 31–389.

| Pipe image | Wall seconds | First frame seconds | FPS after first frame | Steady FPS | Frames | Detections |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1080 × 1920 | 21.89 | 3.22 | 21.38 | 21.30 | 389 | 639 |
| 720 × 1280 | 21.80 | 3.17 | 21.36 | 21.29 | 389 | 639 |

The baseline printed all measurements before Windows refused to remove the current temporary directory. The second run restored the working directory before cleanup. Resizing after inference and ROS publication showed no meaningful speed gain, so the desktop retains full resolution. Both runs counted three cars on the last frame. The operator observed one box at IoU 0.45 on that frame. This example does not establish accuracy. Lower IoU can suppress distinct overlapping objects.

## Desktop regression and suggestion review

The operator reopened QA50 through the launcher. Grouping was checked and the missing-provenance warning appeared. COCO and Pascal VOC each exported 33 images (26 training, 7 validation). COCO contained 33 training annotations and 11 validation annotations. VOC produced 33 XML files.

Detection opened with IoU 0.45, Start disabled for a blank source and the ROS2 availability hint visible. The operator stopped at frame 264, restarted and reached frame 389 at a displayed 21.3 FPS. The last frame showed one car at confidence 0.57.

In DotQA-20261226, full-clip extraction added seven images and skipped six duplicates, bringing the total to 13. At confidence 0.25 the QA50 YOLO11n checkpoint produced 11 suggestions on seven scanned frames. The operator accepted one on frame 181 and rejected three on frame 211. Export excluded the four images still awaiting review.

## Auto-annotation IoU comparison

Two temporary projects used copies of the same seven JPEGs (181 through 361) and the same trusted checkpoint at confidence 0.25. The CLI default of 0.70 produced 11 suggestions. The new desktop default of 0.45 produced nine. Frames 211 and 331 each went from three boxes to two. On frame 211 the 0.344 suggestion disappeared and the 0.822 and 0.612 suggestions remained. Review is still needed to distinguish duplicates from separate objects.

Portable Python passed all 91 tests, including dialog and CLI threshold forwarding, review and single-frame coverage. Training already defaulted to 50 epochs and permits one-epoch smoke tests.

## Round 3 desktop verification

The operator confirmed the Auto-annotate dialog opened at IoU 0.45. With QA50 weights and confidence 0.25, scanning the two eligible frames in DotQA-20261226 produced two suggestions on frame 211 (82% and 61%). The earlier 34% duplicate was absent.

Reopening DotQA-50epochs exposed an empty Training monitor despite saved results. Training now offers a read-only selector for previous runs. An offscreen check using temporary copies of results.csv and args.yaml loaded all 50 epochs and reproduced the reported last-row metrics. The worker did not persist console output or an exit status. Recorded epoch counts and checkpoint presence alone cannot distinguish success, interruption or failure. Final interactive desktop regression passed: reopening the QA50 project restored all 50 recorded epochs, box-loss and mAP50-95 graphs, the final CSV metrics, the saved-run selector, and the Use in Detection action pointing to the original best.pt. Returning to Training preserved the restored view. The full automated suite passed 93 of 93 tests.
