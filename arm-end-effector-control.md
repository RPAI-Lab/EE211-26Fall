---
layout: page
title: Arm End-Effector Control
permalink: /arm-end-effector-control/
nav_exclude: true
---

# Arm End-Effector Control

The arm's position loop is open: the joint encoders report where the arm is, but the target comes from IK on a model. Model error, gravity sag and compliance leave a residual end-effector error. Close it in Cartesian space, then map the correction back through IK.

## 1. See the error first (RViz)

Publish two arms in RViz:

- **FK(command joints)** — the pose the controller asked for.
- **FK(actual joints)** — the pose the encoders report.

Their gap is the tracking error. Do this before tuning: a constant offset means bias, a lag means gain too low, oscillation means gain too high.

## 2. Cartesian PID

Each control tick:

```text
e = p_target - p_actual
p_cmd = p_target + Kp*e + Ki*integral(e) + Kd*de/dt
```

Start with Kp, add Ki to remove steady-state bias, add Kd if it overshoots.

## 3. IK back to joint space

Solve `q_cmd = IK(p_cmd)` within the joint limits, send `q_cmd`, repeat. Clip the per-tick joint step so the command stays feasible.

## 4. Report

Plot the end-effector tracking error (norm and per-axis) before/after on the real robot. State the control rate, gains, and residual.
