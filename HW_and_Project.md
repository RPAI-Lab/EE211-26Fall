---
layout: page
title: Homework & Project 
description: Course Homework and Project.
---

<!-- ## Table of contents -->
{: .no_toc .text-delta }

1. TOC
{:toc}
{:.no_toc}
---


# Homework

<br>

**Assignment 1**
<br>

**Assignment 2**
<br>

**Assignment 3**
<br>

---

# Final Project



**Project Description & Grading**

- **Task**: autonomous navigation, pick & place, and visual detection on the robot.
- **Scoring**: 100 total = 70 baseline + 30 bonus.
- **Demo**: formal slot on **December 23**; early slot on **December 16**.
- **Runs**: each group gets **three runs**; bonus items are checked in the same runs with the same code, and the best result counts.

<img src="https://rpai-lab.github.io/EE211-25Fall/assets/images/proj_description_pic1.png" alt="map illustration" style="zoom:25%;" />


### Pick & Place <span style="float: right;">42 points</span>
> Pick the target cube, then place it onto the target area

- Pick the cube from a fixed pose, then place.  		<span style="float: right; color: #7253ed;">32 points</span>
- Pick the cube from a random pose within an area (position randomization ≈ 0.1 m, XY), then place.  		<span style="float: right; color: #7253ed;">+10 points</span>
<br>

### Navigation <span style="float: right;">38 points</span>
> Navigate autonomously across the given map

- Navigate on a map with fixed obstacles 				<span style="float: right; color: #7253ed;">28 points</span>
- Navigate on a map with randomly placed obstacles (position randomization ≈ 0.25 m, XY)  				<span style="float: right; color: #7253ed;">+10 points</span>


### Detection <span style="float: right;">15 points</span>
> Stop when the red light is on, continue when the green light is on, stop when the stop sign is detected

- Detect traffic lights and stop signs via camera    				<span style="float: right; color: #7253ed;">10 points</span>
- Detect them with YOLO  				<span style="float: right; color: #7253ed;">+5 points</span>


### System Analysis <span style="float: right;">+5 points</span>
> Send a concise report (2 pages max) with figures directly to TA Zhaoqing Zeng in a private QQ message by **December 22 at 23:59**. Use your own measurements. One category +3, any two +5; sub-tasks are not separately creditable.

- **Performance optimization** (+3 alone)

  <pre>
  ├─ Detection latency (before/after)
  └─ CPU load (before/after)
  </pre>

- **Calibration & alignment** (+3 alone)

  <pre>
  ├─ Timestamp provenance (vendor docs)
  └─ <a href="{{ site.baseurl }}/hand-eye-calibration/">Hand-eye calibration</a> (camera → gripper, residual)
  </pre>

- **Arm end-effector control** (+3 alone)

  <pre>
  ├─ RViz: overlay FK(command joints) vs FK(actual joints)
  └─ <a href="{{ site.baseurl }}/arm-end-effector-control/">Cartesian PID → IK → joint space</a>; report tracking error before/after
  </pre>

<br>

---

<br>

