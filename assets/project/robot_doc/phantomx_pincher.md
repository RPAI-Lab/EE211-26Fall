---
layout: page
title: PhantomX Pincher
description: Full robot CAD, arm comparison, and ROS 2 Humble packages for the AX-12A arm.
nav_exclude: true
---

[← Robot Configuration]({{ '/assets/project/robot_doc/#robot-configuration' | relative_url }})

# PhantomX Pincher

{% assign viewer = '/assets/project/phantomx_pincher/viewer/' %}
<link rel="stylesheet" href="{{ viewer | append: 'viewer.css' | relative_url }}">
<div class="pincher-viewer" lang="en">
  <div class="controls">
    <select id="view" aria-label="Camera view"><option value="vehicle">Full robot</option><option value="arm">Arm close-up</option><option value="jaws">Gripper top view</option></select>
    <button id="orbit" type="button">Angled</button>
    <button id="side" type="button">Side</button>
    <label><input id="show-cad" type="checkbox" checked>Supplier CAD</label>
    <label><input id="show-ref" type="checkbox" checked>PhantomX URDF</label>
    <label><input id="show-legacy-chassis" type="checkbox" checked>Legacy chassis</label>
    <label>Opacity <input id="opacity" aria-label="URDF overlay opacity" type="range" min="0.15" max="1" step="0.05" value="0.55"></label>
    <label><input id="markers" type="checkbox" checked>Axes</label>
  </div>
  <div id="joints" class="controls" role="group" aria-label="Pincher joint controls" hidden>
    <button id="reset-pose" type="button">Reset to CAD pose</button>
  </div>
  <div id="stage" aria-label="3D view of the full robot and reference arm"></div>
  <p id="status" role="status">Loading meshes…</p>
  <p id="jaw-fit" hidden></p>
  <details>
    <summary>CAD measurements and sources</summary>
    <p id="vehicle-size"></p>
    <p id="axis-fit"></p>
    <p id="jaw-calibration"></p>
    <div class="table-wrapper">
      <table aria-label="CAD and Pincher dimensions"><thead><tr><th>Measurement (mm)</th><th>Supplier CAD</th><th>Pincher reference</th></tr></thead><tbody id="measurements"></tbody></table>
    </div>
    <p>The overlay loads the <a href="{{ viewer | append: 'assembly/ee211_phantomx_assembly.urdf' | relative_url }}">assembly URDF</a>: legacy chassis and <a href="https://github.com/Viejony/phantomx_pincher">Viejony PhantomX Pincher</a> meshes. The supplier CAD is a separate comparison layer. Measurements are from CAD, not hardware.</p>
  </details>
</div>
<script defer src="{{ viewer | append: 'lib/three.min.js' | relative_url }}"></script>
<script defer src="{{ viewer | append: 'lib/STLLoader.js' | relative_url }}"></script>
<script defer src="{{ viewer | append: 'lib/OrbitControls.js' | relative_url }}"></script>
<script defer src="{{ viewer | append: 'viewer.js' | relative_url }}"></script>

## ROS 2 Humble downloads

- [AX-12A driver + example]({{ '/assets/project/phantomx_pincher/downloads/ee211_pincher_driver.zip' | relative_url }})
- [Legacy chassis + PhantomX Pincher (URDF and RViz)]({{ '/assets/project/phantomx_pincher/downloads/ee211_pincher_description.zip' | relative_url }})

Use a separate workspace and follow the package README. The driver defaults to read-only; calibrate the actual arm before enabling motion.
