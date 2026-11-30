/* global THREE */
'use strict';

const assetBase = new URL('.', document.currentScript.src);
const byId = (id) => document.getElementById(id);
const status = byId('status');
const radians = Math.PI / 180;
const vector = (a) => new THREE.Vector3(...a);
const zAxis = new THREE.Vector3(0, 0, 1);
const assemblyPath = 'assembly/ee211_phantomx_assembly.urdf';

async function get(path, format) {
  const response = await fetch(new URL(path, assetBase));
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response[format]();
}

async function loadAssembly(stl, chassisMaterial, armMaterial) {
  const xml = new DOMParser().parseFromString(await get(assemblyPath, 'text'), 'application/xml');
  if (xml.documentElement.tagName !== 'robot' || xml.querySelector('parsererror')) throw new Error('Invalid assembly URDF');
  const root = new THREE.Group();
  root.scale.setScalar(1000); // URDF metres → supplier CAD millimetres.
  const chassis = [];
  const links = new Map();
  const joints = new Map();
  const meshes = new Map();
  const visuals = [];
  const values = (node, attr, fallback = '0 0 0') => (node?.getAttribute(attr) ?? fallback).trim().split(/\s+/).map(Number);
  const origin = (object, node) => {
    object.position.fromArray(values(node, 'xyz'));
    object.rotation.set(...values(node, 'rpy'), 'ZYX');
  };
  const directory = new URL(assemblyPath, assetBase);
  async function addVisual(link, visual, isArm) {
    const shape = visual.querySelector('geometry').firstElementChild;
    let geometry;
    if (shape.tagName === 'mesh') {
      const url = new URL(shape.getAttribute('filename'), directory).href;
      if (!meshes.has(url)) meshes.set(url, stl(url));
      geometry = await meshes.get(url);
    } else if (shape.tagName === 'box') {
      geometry = new THREE.BoxGeometry(...values(shape, 'size'));
    } else if (shape.tagName === 'cylinder') {
      const radius = Number(shape.getAttribute('radius'));
      geometry = new THREE.CylinderGeometry(radius, radius, Number(shape.getAttribute('length')), 24).rotateX(Math.PI / 2);
    } else if (shape.tagName === 'sphere') {
      geometry = new THREE.SphereGeometry(Number(shape.getAttribute('radius')), 16, 12);
    } else {
      throw new Error(`Unsupported URDF visual: ${shape.tagName}`);
    }
    const mesh = new THREE.Mesh(geometry, isArm ? armMaterial : chassisMaterial);
    origin(mesh, visual.querySelector('origin'));
    mesh.scale.fromArray(values(shape, 'scale', '1 1 1'));
    mesh.renderOrder = isArm ? 1 : 0;
    link.add(mesh);
    if (!isArm) chassis.push(mesh);
  }
  for (const node of xml.querySelectorAll('robot > link')) {
    const name = node.getAttribute('name');
    const link = new THREE.Group();
    links.set(name, link);
    root.add(link);
    for (const visual of node.getElementsByTagName('visual')) {
      visuals.push(addVisual(link, visual, name.startsWith('phantomx_')));
    }
  }
  for (const node of xml.querySelectorAll('robot > joint')) {
    const parent = links.get(node.querySelector('parent').getAttribute('link'));
    const link = links.get(node.querySelector('child').getAttribute('link'));
    const frame = new THREE.Group();
    origin(frame, node.querySelector('origin'));
    parent.add(frame);
    frame.add(link);
    const axis = vector(values(node.querySelector('axis'), 'xyz', '1 0 0')).normalize();
    const type = node.getAttribute('type');
    const mimic = node.querySelector('mimic');
    const name = node.getAttribute('name');
    joints.set(name, { link, axis, type, mimic });
  }
  await Promise.all(visuals);

  function setPose(motion) {
    for (const [name, { link, axis, type, mimic }] of joints) {
      const source = mimic?.getAttribute('joint') ?? name;
      const value = (motion[source] ?? 0) * Number(mimic?.getAttribute('multiplier') ?? 1)
        + Number(mimic?.getAttribute('offset') ?? 0);
      if (type === 'prismatic') link.position.copy(axis).multiplyScalar(value);
      else if (type === 'revolute' || type === 'continuous') link.quaternion.setFromAxisAngle(axis, value);
    }
    root.updateMatrixWorld(true);
  }
  return { root, chassis, links, setPose };
}

function groupVehicle(geometry, parts) {
  // Keep a single STL buffer: any face not in a measured arm part belongs to the vehicle layer.
  let first = 0;
  for (const [start, count] of Object.values(parts).sort((a, b) => a[0] - b[0])) {
    if (start > first) geometry.addGroup(first * 3, (start - first) * 3, 0);
    geometry.addGroup(start * 3, count * 3, 1);
    first = start + count;
  }
  const vertices = geometry.getAttribute('position').count;
  if (first * 3 < vertices) geometry.addGroup(first * 3, vertices - first * 3, 0);
}

function addJointControls(angles, maxOpening) {
  const fields = [['waist', 'Waist', 0], ['shoulder', 'Shoulder', angles[0]],
    ['elbow', 'Elbow', angles[1]], ['wrist', 'Wrist', angles[2]], ['opening', 'Jaw travel', maxOpening]];
  const panel = byId('joints');
  return fields.map(([key, label, initial]) => {
    const opening = key === 'opening';
    const unit = opening ? ' mm' : '°';
    const container = document.createElement('label');
    const input = document.createElement('input');
    const output = document.createElement('output');
    input.id = `joint-${key}`;
    input.type = 'range';
    input.min = opening ? '0' : '-150';
    input.max = opening ? String(maxOpening) : '150';
    input.step = '0.01';
    input.defaultValue = initial.toFixed(2);
    output.htmlFor = input.id;
    container.append(label, input, output);
    panel.insertBefore(container, byId('reset-pose'));
    return { input, output, unit };
  });
}

function showMeasurements(data) {
  const mm = (n) => n.toFixed(2);
  const row = (label, cad, ref) => {
    const tr = byId('measurements').insertRow();
    for (const text of [label, cad, ref]) tr.insertCell().textContent = text;
  };
  for (const [i, label] of ['Shoulder to elbow', 'Elbow to wrist'].entries()) {
    row(label, mm(data.cadLengths[i]), `URDF ${mm(data.urdf.link)}; mesh ${mm(data.referenceHornSpan)}`);
  }
  row('Arm width along motor axis', mm(data.cadArmWidth), mm(data.referenceArmWidth));
  row('Shoulder assembly width along motor axis', mm(data.cadShoulderWidth), mm(data.referenceShoulderWidth));
  const f = data.fingers[0];
  row('Aligned jaw surface distance (P95)', `CAD → reference ${mm(f.cadToRef[1])}`, `Reference → CAD ${mm(f.refToCad[1])}`);
}

async function run() {
  const stage = byId('stage');
  const loader = new THREE.STLLoader();
  const stl = async (path) => loader.parse(await get(path, 'arrayBuffer'));
  const refMat = new THREE.MeshStandardMaterial({
    color: 0x078bac, transparent: true, opacity: 0.55, depthWrite: false,
    // Keep the overlay visible where the calibrated jaw faces are coincident.
    polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1,
  });
  const chassisMat = new THREE.MeshStandardMaterial({ color: 0x445a98, transparent: true });
  const [data, cadGeometry, assembly] = await Promise.all([
    get('result.json', 'json'), stl('meshes/9614-3-tb4-mm.stl'), loadAssembly(stl, chassisMat, refMat),
  ]);
  const measured = Object.values(data.features).map(({ axis }) => vector(axis));
  cadGeometry.computeBoundingBox();
  const center = cadGeometry.boundingBox.getCenter(new THREE.Vector3());
  const size = cadGeometry.boundingBox.getSize(new THREE.Vector3());
  byId('vehicle-size').textContent = `Full robot envelope (X × Y × Z, including arm): ${size.toArray().map(n => n.toFixed(0)).join(' × ')} mm.`;

  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 2200);
  camera.up.copy(zAxis);
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  stage.append(renderer.domElement);
  const orbit = new THREE.OrbitControls(camera, renderer.domElement);
  orbit.minZoom = 0.45;
  orbit.maxZoom = 6;
  const light = new THREE.DirectionalLight(0xffffff, 0.85);
  light.position.set(400, -550, 700);
  scene.add(new THREE.HemisphereLight(0xf5fbff, 0x62768c, 1.35), light);

  groupVehicle(cadGeometry, data.parts);
  const bodyMat = new THREE.MeshStandardMaterial({ color: 0x60758c });
  const armMat = new THREE.MeshStandardMaterial({ color: 0x788696, transparent: true });
  const cad = new THREE.Mesh(cadGeometry, [bodyMat, armMat]);
  const { root: ref, chassis, links } = assembly;

  const dots = new THREE.SphereGeometry(2.3, 12, 8);
  function axisMarkers(color) {
    const group = new THREE.Group();
    const overlay = { color, transparent: true, depthTest: false, depthWrite: false };
    const material = new THREE.MeshBasicMaterial(overlay);
    const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(measured),
      new THREE.LineBasicMaterial(overlay));
    line.renderOrder = 2;
    line.frustumCulled = false;
    group.add(line);
    for (const point of measured) {
      const marker = new THREE.Mesh(dots, material);
      marker.position.copy(point);
      marker.renderOrder = 2;
      group.add(marker);
    }
    scene.add(group);
    return group;
  }
  const cadAxes = axisMarkers(0xb26508);
  const refAxes = axisMarkers(0x00839c);
  scene.add(cad, ref);

  const { jawFit } = data;
  const cadFaces = jawFit.faces.map(vector);
  const jawCenter = cadFaces[0].clone().lerp(cadFaces[1], 0.5);
  const referenceFace = vector(jawFit.referenceFace);
  const jawStatus = byId('jaw-fit');
  const axisFit = byId('axis-fit');
  byId('jaw-calibration').textContent = `Reset aligns the gripping faces. Each jaw has a ${jawFit.zeroOffset.toFixed(2)} mm outward offset and ${data.urdf.fingerMax} mm of travel.`;
  const jointFields = addJointControls(jawFit.angles, data.urdf.fingerMax);
  const resetPose = byId('reset-pose');
  const [, E, W] = measured;
  const showRef = byId('show-ref');
  const showLegacyChassis = byId('show-legacy-chassis');
  let drawPending = false;
  function draw() {
    if (drawPending) return;
    drawPending = true;
    requestAnimationFrame(() => {
      drawPending = false;
      renderer.render(scene, camera);
    });
  }
  orbit.addEventListener('change', draw);
  const view = byId('view');
  let direction = 'orbit';
  function frame() {
    camera.zoom = 1;
    if (view.value === 'vehicle') orbit.target.copy(center);
    else if (view.value === 'jaws') orbit.target.copy(jawCenter).x -= 7;
    else orbit.target.set(143, 0, 269);
    const look = direction === 'top' ? [0.05, 0, 620]
      : direction === 'side' ? [0, -620, 0] : [240, -580, 285];
    camera.position.copy(orbit.target).add(vector(look));
    orbit.update();
    resize();
  }
  function resize() {
    const { clientWidth: w, clientHeight: h } = stage;
    const span = view.value === 'vehicle' ? size.z * 1.26 : view.value === 'jaws' ? 94 : 265;
    const height = Math.max(span, span * 1.18 * h / w);
    camera.top = height / 2;
    camera.bottom = -camera.top;
    camera.right = camera.top * w / h;
    camera.left = -camera.right;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    draw();
  }

  const originOf = (name) => links.get(name).getWorldPosition(new THREE.Vector3());
  function update() {
    const [waist, pitch, bend, wristAngle, opening] = jointFields.map(({ input, output, unit }) => {
      output.textContent = `${(+input.value).toFixed(2)}${unit}`;
      return +input.value - +input.defaultValue;
    });
    assembly.setPose({
      waist: waist * radians, shoulder: pitch * radians, elbow: bend * radians,
      wrist_angle: wristAngle * radians, right_finger: opening / 1000,
    });
    const shoulder = originOf('phantomx_lower_arm_link');
    const elbow = originOf('phantomx_upper_arm_link');
    const wristCenter = originOf('phantomx_wrist_link');
    const elbowAxis = elbow.distanceTo(E).toFixed(2);
    const wristAxis = wristCenter.distanceTo(W).toFixed(2);
    let planeError = 0;
    let centerError = 0;
    for (const [i, name] of ['right_finger', 'left_finger'].entries()) {
      const face = links.get(`phantomx_${name}_link`).localToWorld(referenceFace.clone().multiplyScalar(0.001));
      planeError = Math.max(planeError, Math.abs(face.y - cadFaces[i].y));
      centerError = Math.max(centerError, face.distanceTo(cadFaces[i]));
    }
    cad.visible = byId('show-cad').checked;
    ref.visible = showRef.checked;
    for (const mesh of chassis) mesh.visible = showLegacyChassis.checked;
    armMat.opacity = ref.visible ? 0.72 : 1;
    armMat.transparent = ref.visible;
    refMat.opacity = +byId('opacity').value;
    chassisMat.opacity = cad.visible ? refMat.opacity * .7 : 1;
    chassisMat.depthWrite = !cad.visible;
    cadAxes.visible = byId('markers').checked && cad.visible;
    refAxes.visible = byId('markers').checked && ref.visible;
    const points = [shoulder, elbow, wristCenter];
    refAxes.children[0].geometry.setFromPoints(points);
    for (const [i, point] of points.entries()) refAxes.children[i + 1].position.copy(point);
    axisFit.hidden = !ref.visible;
    axisFit.textContent = `Reference URDF link spacing: ${data.urdf.link} mm. Axis offsets from CAD: elbow ${elbowAxis} mm, wrist ${wristAxis} mm.`;
    jawStatus.hidden = !ref.visible;
    if (ref.visible) {
      const forward = new THREE.Vector3(1, 0, 0).transformDirection(links.get('phantomx_wrist_link').matrixWorld);
      const forwardAngle = forward.angleTo(new THREE.Vector3(1, 0, 0)) / radians;
      jawStatus.textContent = `Gripping faces: normal offset ${planeError.toFixed(2)} mm · center offset ${centerError.toFixed(2)} mm · forward angle error ${forwardAngle.toFixed(2)}°`;
    }
    draw();
  }

  showMeasurements(data);
  byId('joints').hidden = false;
  for (const id of ['show-cad', 'show-ref', 'show-legacy-chassis', 'markers', 'opacity']) byId(id).addEventListener('input', update);
  function moveReference() {
    showRef.checked = true;
    update();
  }
  for (const { input } of jointFields) input.addEventListener('input', moveReference);
  resetPose.onclick = () => {
    for (const { input } of jointFields) input.value = input.defaultValue;
    moveReference();
  };
  byId('side').onclick = () => { direction = 'side'; frame(); };
  byId('orbit').onclick = () => { direction = 'orbit'; frame(); };
  view.onchange = () => {
    if (view.value === 'jaws') direction = 'top';
    else if (direction === 'top') direction = 'orbit';
    frame();
  };
  new ResizeObserver(resize).observe(stage);
  frame();
  update();
  status.hidden = true;
}

run().catch((error) => {
  status.hidden = false;
  status.setAttribute('role', 'alert');
  status.textContent = `Could not load the 3D viewer: ${error.message}`;
  console.error(error);
});
