---
layout: page
title: Hand-Eye Calibration
permalink: /hand-eye-calibration/
nav_exclude: true
---

# Hand-Eye Calibration

ArUco gives the object pose in the **camera** frame; the arm needs it in its **base/gripper** frame. Hand-eye calibration solves the transform between them.

## Collect

Fix the tag; move the arm through 10–20 poses. At each pose record:

- the tag pose in the camera (`T_cam_tag`),
- the arm's end-effector pose (`T_base_ee`).

## Solve

With the tag fixed, the unknown is `X` (camera ↔ arm):

```text
A_i X = X B_i
```

where `A_i` is the relative arm motion and `B_i` the relative camera motion between poses. Stack the pairs and solve for `X` (least squares / SVD).

## Validate

Use `X` to turn tag poses into arm targets, pick the object at several poses, and report the residual of the solved transform and the pick success before/after. If the residual stays large even after hand-eye calibration, the error is likely in the FK; try kinematic calibration.
