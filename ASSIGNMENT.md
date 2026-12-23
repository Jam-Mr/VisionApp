# Diploma Project Assignment

**Date:** Dec 3, 2026
**Student:** Elnar

**Topic:** Development of software for the full cycle of creating computer vision
models: from data collection to real-time object detection

## 1. Relevance and problem statement

Training a computer vision model (for example, YOLOv12) currently takes a lot of
time and many redundant actions, because each stage is performed in a separate tool:

- frames for annotation are collected manually from video or from a camera;
- objects in images are annotated in a separate program (for example, CVAT);
- model training is launched by a separate Python script;
- object detection is launched by yet another separate script.

Constant switching between tools, format conversion, and manual script setup slow
down the work and increase the probability of errors.

## 2. Goal

Create software that combines all stages of building a computer vision model in a
single application, without the need to switch to third-party tools.

## 3. Tasks

Develop an application consisting of four sequential stages.

### Stage 1. Image collection

- Extract frames from a video file (with the ability to set the extraction step or rate).
- Upload ready-made photos.
- Form a single set of images for further annotation.

### Stage 2. Object annotation

- Annotate objects in images with bounding boxes.
- Create and edit the list of object classes.
- Export the dataset in various formats: YOLO 1.1, COCO, and others.

### Stage 3. Model training

- Train a model (for example, YOLOv12) on the prepared dataset.
- Configure training parameters through the interface:
  - number of epochs;
  - compute device (CPU or GPU);
  - number of workers;
  - batch size;
  - other parameters if necessary.
- Display training progress and save the resulting model.

### Stage 4. Object detection (streaming)

Run the trained model on a video stream in two modes:

1. **Local mode:** draw bounding boxes around detected objects and display the image in a window.
2. **ROS2 mode:** everything from the local mode, plus:
   - publish information about detected objects (class, coordinates, confidence)
     to a ROS2 topic;
   - publish the image to a ROS2 topic for further processing by other nodes.

## 4. Expected result

A finished application that allows going from source video or photos to working
object detection (including ROS2 integration) in a single program, which reduces
model preparation time and the number of manual operations.
