#ifndef INDEX_HTML_H
#define INDEX_HTML_H

#include <Arduino.h>

const char INDEX_HTML[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
<title>AskalBot 3DOF Quadruped Controller</title>
<style>
  :root {
    --bg: #0f172a;
    --panel: #1e293b;
    --panel-alt: #273549;
    --accent: #38bdf8;
    --accent-hover: #0284c7;
    --success: #22c55e;
    --warn: #f59e0b;
    --danger: #ef4444;
    --text: #f8fafc;
    --muted: #94a3b8;
    --border: #334155;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; user-select: none; -webkit-user-select: none; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }
  header {
    background: var(--panel);
    border-bottom: 1px solid var(--border);
    padding: 10px 16px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 700;
    font-size: 1.1rem;
    color: var(--accent);
  }
  .telemetry {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    font-size: 0.8rem;
  }
  .badge {
    background: var(--panel-alt);
    border: 1px solid var(--border);
    padding: 4px 10px;
    border-radius: 999px;
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  .badge.ok { border-color: var(--success); color: #86efac; }
  .badge.warn { border-color: var(--warn); color: #fde047; }
  .nav-tabs {
    display: flex;
    gap: 6px;
  }
  .tab-btn {
    background: var(--panel-alt);
    color: var(--muted);
    border: 1px solid var(--border);
    padding: 7px 14px;
    border-radius: 8px;
    cursor: pointer;
    font-weight: 600;
    font-size: 0.85rem;
    transition: 0.15s;
  }
  .tab-btn.active {
    background: var(--accent);
    color: #0f172a;
    border-color: var(--accent);
  }
  main {
    flex: 1;
    padding: 14px;
    max-width: 1200px;
    width: 100%;
    margin: 0 auto;
  }
  .page { display: none; }
  .page.active { display: block; }

  /* Mode Bar */
  .mode-bar {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
    gap: 10px;
    margin-bottom: 14px;
  }
  .btn {
    background: var(--panel);
    color: var(--text);
    border: 1px solid var(--border);
    padding: 11px 14px;
    border-radius: 10px;
    font-weight: 700;
    font-size: 0.9rem;
    cursor: pointer;
    transition: 0.15s;
    text-align: center;
  }
  .btn:hover { border-color: var(--accent); }
  .btn.active-mode {
    background: var(--accent);
    color: #0f172a;
    border-color: var(--accent);
  }
  .btn.success { background: #15803d; border-color: var(--success); color: #fff; }
  .btn.warn { background: #b45309; border-color: var(--warn); color: #fff; }
  .btn.danger { background: #b91c1c; border-color: var(--danger); color: #fff; }

  /* Joysticks Layout */
  .control-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
    margin-bottom: 14px;
  }
  @media (max-width: 720px) {
    .control-grid { grid-template-columns: 1fr; }
  }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 14px;
  }
  .card-title {
    font-size: 0.95rem;
    font-weight: 700;
    margin-bottom: 6px;
    color: var(--accent);
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .card-sub {
    font-size: 0.78rem;
    color: var(--muted);
    margin-bottom: 12px;
  }
  .joy-wrap {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
  }
  .joystick-base {
    width: 210px;
    height: 210px;
    border-radius: 50%;
    background: radial-gradient(circle, #334155 0%, #0f172a 75%);
    border: 2px solid var(--border);
    position: relative;
    touch-action: none;
    box-shadow: inset 0 4px 15px rgba(0,0,0,0.6);
  }
  .joystick-cross-h, .joystick-cross-v {
    position: absolute;
    background: rgba(148, 163, 184, 0.2);
    pointer-events: none;
  }
  .joystick-cross-h { width: 100%; height: 1px; top: 50%; left: 0; }
  .joystick-cross-v { height: 100%; width: 1px; left: 50%; top: 0; }
  .joystick-stick {
    width: 64px;
    height: 64px;
    border-radius: 50%;
    background: radial-gradient(circle at 30% 30%, #7dd3fc, #0284c7);
    border: 2px solid #e0f2fe;
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    box-shadow: 0 4px 12px rgba(0,0,0,0.5);
    pointer-events: none;
  }
  .joy-readout {
    margin-top: 10px;
    font-size: 0.82rem;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }

  /* Sliders */
  .slider-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
    gap: 12px;
  }
  .slider-row {
    background: var(--panel-alt);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 12px;
  }
  .slider-header {
    display: flex;
    justify-content: space-between;
    font-size: 0.85rem;
    font-weight: 600;
    margin-bottom: 6px;
  }
  .slider-val { color: var(--accent); font-variant-numeric: tabular-nums; }
  input[type=range] {
    width: 100%;
    accent-color: var(--accent);
    cursor: pointer;
  }
  input[type=number] {
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 5px 8px;
    width: 78px;
    font-size: 0.85rem;
  }

  /* Calibration Grid */
  .calib-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
    gap: 14px;
    margin-top: 14px;
  }
  .servo-item {
    background: var(--panel-alt);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px;
    margin-top: 8px;
  }
  .servo-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
    font-weight: 600;
    font-size: 0.85rem;
  }
  .us-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-top: 8px;
    font-size: 0.8rem;
    color: var(--muted);
    flex-wrap: wrap;
  }
  .chk-label {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    cursor: pointer;
    font-size: 0.8rem;
    color: var(--text);
  }
</style>
</head>
<body>

<header>
  <div class="brand">
    <span>ASKAL-BOT 3DOF (4-BAR MG996R @ 6V)</span>
  </div>
  <div class="telemetry">
    <span class="badge" id="statId" style="border-color:#38bdf8;color:#38bdf8;">ID: ----</span>
    <span class="badge ok" id="statMode">MODE: DISARMED</span>
  </div>
  <div class="nav-tabs">
    <button class="tab-btn active" onclick="switchPage('control', this)">Controller &amp; Pose</button>
    <button class="tab-btn" onclick="switchPage('calibration', this)">Servo Calibration (90&deg; Zero)</button>
    <button class="tab-btn" onclick="switchPage('linkage', this)">4-Bar Linkage</button>
    <button class="tab-btn" onclick="switchPage('easing', this)">Easing &amp; Graph</button>
  </div>
</header>

<main>
  <!-- ==================== PAGE 1: CONTROLLER & INITIAL POSE ==================== -->
  <div id="page-control" class="page active">
    <div class="mode-bar">
      <button class="btn danger" id="btnArmToggle" onclick="toggleArm()">ARM ROBOT (PWM ON)</button>
      <button class="btn" id="btnModeTrot" onclick="setMode('TROT')">TROT GAIT</button>
      <button class="btn" id="btnModeWalk" onclick="setMode('WALK')">WALK GAIT</button>
      <button class="btn" id="btnModeStand" onclick="setMode('STAND')">STAND POSE</button>
      <button class="btn" id="btnModeSleep" onclick="setMode('SLEEP')">SLEEP POSE</button>
      <button class="btn warn" id="btnModeCalib" onclick="setMode('CALIB')">90&deg; ZERO LOCK</button>
    </div>

    <div class="control-grid">
      <!-- LEFT JOYSTICK -->
      <div class="card">
        <div class="card-title">
          <span>Left Joystick: Locomotion (Trot / Walk)</span>
          <label class="chk-label">
            <input type="checkbox" id="stepInPlace" onchange="sendControlPacket()"> Step in Place
          </label>
        </div>
        <div class="card-sub">Up/Down: Forward &amp; Backward Speed | Left/Right: Turn Left &amp; Right</div>
        <div class="joy-wrap">
          <div class="joystick-base" id="joyLeftBase">
            <div class="joystick-cross-h"></div>
            <div class="joystick-cross-v"></div>
            <div class="joystick-stick" id="joyLeftStick"></div>
          </div>
          <div class="joy-readout" id="joyLeftText">Fwd/Back: 0.00 | Turn L/R: 0.00</div>
        </div>
      </div>

      <!-- RIGHT JOYSTICK -->
      <div class="card">
        <div class="card-title">
          <span>Right Joystick: Body Attitude (Pitch &amp; Roll)</span>
          <label class="chk-label">
            <input type="checkbox" id="holdAttitude" onchange="onHoldAttitudeChange()"> Hold Tilt
          </label>
        </div>
        <div class="card-sub">
          Pitch Up: Head Up / Tail Down | Pitch Down: Head Down / Tail Up<br>
          Roll Left: Left Shoulders Down / Right Up | Roll Right: Right Down / Left Up
        </div>
        <div class="joy-wrap">
          <div class="joystick-base" id="joyRightBase">
            <div class="joystick-cross-h"></div>
            <div class="joystick-cross-v"></div>
            <div class="joystick-stick" id="joyRightStick"></div>
          </div>
          <div class="joy-readout" id="joyRightText">Pitch: 0.0&deg; | Roll: 0.0&deg;</div>
        </div>
      </div>
    </div>

    <!-- INITIAL STAND POSE & MG996R SPEED -->
    <div class="card">
      <div class="card-title">
        <span>Initial Stand Leg Pose (3DOF IK Target) &amp; MG996R 6V Travel Speed</span>
        <button class="btn success" style="padding:6px 12px;font-size:0.8rem;" onclick="savePoseConfig()">Save Pose &amp; Speed</button>
      </div>
      <div class="card-sub">
        Adjusts the neutral standing leg coordinate (X, Y, Z) fed directly into the 3DOF 4-bar parallel IK solver, and limits angular velocity to match MG996R @ 6V.
      </div>
      <div class="slider-grid">
        <div class="slider-row">
          <div class="slider-header">
            <span>Initial X (Forward / Back)</span>
            <span class="slider-val"><span id="valInitX">15.0</span> mm</span>
          </div>
          <input type="range" id="rngInitX" min="-45" max="45" step="0.5" value="15" oninput="updatePoseSliders()">
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Initial Y (Shoulder Width / Coxa)</span>
            <span class="slider-val"><span id="valInitY">26.5</span> mm</span>
          </div>
          <input type="range" id="rngInitY" min="5" max="55" step="0.5" value="26.5" oninput="updatePoseSliders()">
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Initial Z (Stand Height)</span>
            <span class="slider-val"><span id="valInitZ">-95.0</span> mm</span>
          </div>
          <input type="range" id="rngInitZ" min="-135" max="-50" step="1" value="-95" oninput="updatePoseSliders()">
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Walk / Push Speed (Stance)</span>
            <span class="slider-val"><span id="valServoSpeed">300</span> &deg;/s</span>
          </div>
          <input type="range" id="rngServoSpeed" min="60" max="800" step="10" value="300" oninput="updatePoseSliders()">
          <div style="display:flex;gap:6px;margin-top:6px;">
            <button class="btn" style="padding:3px 8px;font-size:0.72rem;flex:1;" onclick="setServoSpeedPreset(300, 400)">MG996R (300/400)</button>
            <button class="btn" style="padding:3px 8px;font-size:0.72rem;flex:1;" onclick="setServoSpeedPreset(350, 500)">Fast Trot (350/500)</button>
            <button class="btn" style="padding:3px 8px;font-size:0.72rem;flex:1;" onclick="setServoSpeedPreset(550, 750)">MG90S 9g (550/750)</button>
          </div>
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Fast Arch / Swing Speed (Balance Recovery)</span>
            <span class="slider-val"><span id="valSwingSpeed">450</span> &deg;/s</span>
          </div>
          <input type="range" id="rngSwingSpeed" min="60" max="800" step="10" value="450" oninput="updatePoseSliders()">
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Fixed Air Time (Constant — Ignores Throttle)</span>
            <span class="slider-val"><span id="valSwingTimeMs">200</span> ms</span>
          </div>
          <input type="range" id="rngSwingTimeMs" min="80" max="450" step="10" value="200" oninput="updatePoseSliders()">
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Max Trot Arch Ratio (&lt;50% = 4-Foot Overlap)</span>
            <span class="slider-val"><span id="valSwingDuty">35</span>% Air / <span id="valStanceDuty">65</span>% Ground</span>
          </div>
          <input type="range" id="rngSwingDuty" min="20" max="50" step="1" value="35" oninput="updatePoseSliders()">
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Walk Step Height</span>
            <span class="slider-val"><span id="valStepHeight">20</span> mm</span>
          </div>
          <input type="range" id="rngStepHeight" min="5" max="35" step="1" value="20" oninput="updatePoseSliders()">
        </div>

        <div class="slider-row">
          <div class="slider-header">
            <span>Walk Stride Length</span>
            <span class="slider-val"><span id="valStrideLength">28</span> mm</span>
          </div>
          <input type="range" id="rngStrideLength" min="10" max="45" step="1" value="28" oninput="updatePoseSliders()">
        </div>
      </div>
    </div>
  </div>

  <!-- ==================== PAGE 2: DEDICATED SERVO CALIBRATION ==================== -->
  <div id="page-calibration" class="page">
    <div class="card">
      <div class="card-title">
        <span>12x MG996R Servo Calibration (Default 90&deg; = ZERO Reference)</span>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn warn" style="padding:6px 12px;font-size:0.8rem;" onclick="resetAllTestAnglesTo90()">Hold All at 90&deg; Zero</button>
          <button class="btn" style="padding:6px 12px;font-size:0.8rem;" onclick="setMode('STAND')">Test in Stand Pose</button>
          <button class="btn danger" style="padding:6px 12px;font-size:0.8rem;" onclick="resetCalibrationToDefaults()">Reset Code Defaults</button>
          <button class="btn success" style="padding:6px 12px;font-size:0.8rem;" onclick="saveCalibration()">Save Calibration to Flash</button>
        </div>
      </div>
      <div class="card-sub">
        All servos use <strong>90&deg; as their ZERO position</strong>. Every setting takes effect live as you adjust it. Use the <strong>Test Angle (0&deg;&ndash;180&deg;)</strong> slider on each panel to sweep the servo and verify `minUs`, `maxUs`, `offset`, and `invert`.
      </div>
      <div id="calibContainer" class="calib-grid"></div>
    </div>
  </div>

  <!-- ==================== PAGE 3: 4-BAR LINKAGE GEOMETRY ==================== -->
  <div id="page-linkage" class="page">
    <div class="card">
      <div class="card-title">
        <span>4-Bar Parallel Linkage Geometry (mm) &amp; Live Kinematics Diagram</span>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button class="btn warn" style="padding:6px 12px;font-size:0.8rem;" onclick="resetLinkageDefaults()">Reset Defaults</button>
          <button class="btn success" style="padding:6px 12px;font-size:0.8rem;" onclick="saveLinkageConfig()">Save 4-Bar to Flash</button>
        </div>
      </div>
      <div class="card-sub">
        Adjust the physical bar lengths and top servo offset live. The diagram solves the exact 4-bar IK at your current Stand Pose (X, Z) and previews any reach or linkage-bind limits.
      </div>
      <div class="control-grid" style="align-items:start;">
        <div style="display:flex;flex-direction:column;align-items:center;gap:8px;">
          <canvas id="linkageCanvas" width="440" height="340" style="width:100%;max-width:440px;background:#0b101b;border:1px solid var(--border);border-radius:10px;"></canvas>
          <div id="linkageStatus" class="joy-readout" style="width:100%;text-align:center;">IK Status: Ready</div>
        </div>
        <div class="slider-grid" style="grid-template-columns:1fr;">
          <div class="slider-row">
            <div class="slider-header"><span>L_FEMUR (Upper Leg — Cyan)</span><span class="slider-val"><span id="valLFemur">80.0</span> mm</span></div>
            <input type="range" id="rngLFemur" min="40" max="140" step="0.1" value="80.0" oninput="updateLinkageSliders()">
          </div>
          <div class="slider-row">
            <div class="slider-header"><span>L_TIBIA (Lower Leg — Green)</span><span class="slider-val"><span id="valLTibia">88.0</span> mm</span></div>
            <input type="range" id="rngLTibia" min="40" max="150" step="0.1" value="88.0" oninput="updateLinkageSliders()">
          </div>
          <div class="slider-row">
            <div class="slider-header"><span>L_HORN (Top Servo Horn — Pink)</span><span class="slider-val"><span id="valLHorn">26.0</span> mm</span></div>
            <input type="range" id="rngLHorn" min="10" max="50" step="0.1" value="26.0" oninput="updateLinkageSliders()">
          </div>
          <div class="slider-row">
            <div class="slider-header"><span>L_ROD (Pushrod — Amber)</span><span class="slider-val"><span id="valLRod">100.0</span> mm</span></div>
            <input type="range" id="rngLRod" min="40" max="160" step="0.1" value="100.0" oninput="updateLinkageSliders()">
          </div>
          <div class="slider-row">
            <div class="slider-header"><span>L_COWBELL (Rear Extension — Orange)</span><span class="slider-val"><span id="valLCowbell">45.1</span> mm</span></div>
            <input type="range" id="rngLCowbell" min="15" max="80" step="0.1" value="45.1" oninput="updateLinkageSliders()">
          </div>
          <div class="slider-row">
            <div class="slider-header"><span>L_COXA (Hip Side Offset)</span><span class="slider-val"><span id="valLCoxa">26.53</span> mm</span></div>
            <input type="range" id="rngLCoxa" min="10" max="50" step="0.1" value="26.53" oninput="updateLinkageSliders()">
          </div>
          <div class="slider-row">
            <div class="slider-header"><span>S2_X / S2_Y (Top Servo Offset)</span><span class="slider-val">X:<span id="valS2X">20.0</span> / Y:<span id="valS2Y">20.0</span> mm</span></div>
            <div style="display:flex;gap:8px;">
              <input type="range" id="rngS2X" min="-50" max="50" step="0.1" value="20.0" oninput="updateLinkageSliders()" style="flex:1;">
              <input type="range" id="rngS2Y" min="-50" max="50" step="0.1" value="20.0" oninput="updateLinkageSliders()" style="flex:1;">
            </div>
          </div>
          <div class="slider-row">
            <div class="slider-header"><span>BODY LENGTH / WIDTH (Hip-to-Hip)</span><span class="slider-val">L:<span id="valBodyL">243.0</span> / W:<span id="valBodyW">133.2</span> mm</span></div>
            <div style="display:flex;gap:8px;">
              <input type="range" id="rngBodyL" min="80" max="400" step="0.5" value="243.0" oninput="updateLinkageSliders()" style="flex:1;">
              <input type="range" id="rngBodyW" min="50" max="280" step="0.5" value="133.2" oninput="updateLinkageSliders()" style="flex:1;">
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- ==================== PAGE 4: EASING CURVES & LIVE GRAPH ==================== -->
  <div id="page-easing" class="page">
    <div class="card">
      <div class="card-title">
        <span>Foot Arch &amp; Input Easing Curves (Live Animated Graph)</span>
        <button class="btn success" style="padding:6px 12px;font-size:0.8rem;" onclick="savePoseConfig()">Save Easing to Flash</button>
      </div>
      <div class="card-sub">
        Select how the foot accelerates on lift-off and softens on touchdown (top graph with live moving foot dot paced at your Fixed Air Time), and how smoothly joystick/tilt inputs ramp (bottom graph).
      </div>
      <div class="control-grid" style="align-items:start;">
        <div style="display:flex;flex-direction:column;align-items:center;gap:8px;">
          <canvas id="easingCanvas" width="460" height="340" style="width:100%;max-width:460px;background:#0b101b;border:1px solid var(--border);border-radius:10px;"></canvas>
          <div id="easingReadout" class="joy-readout" style="width:100%;text-align:center;">Curve: Smoothstep | Air Time: 200 ms</div>
        </div>
        <div style="display:flex;flex-direction:column;gap:12px;">
          <div class="slider-row">
            <div class="slider-header"><span>Swing Arch Easing Curve</span><span class="slider-val" id="valSwingCurveName">Smoothstep</span></div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:6px;">
              <button class="btn" id="btnCurve0" onclick="selectSwingCurve(0)">0: Linear (Off)</button>
              <button class="btn active-mode" id="btnCurve1" onclick="selectSwingCurve(1)">1: Smoothstep</button>
              <button class="btn" id="btnCurve2" onclick="selectSwingCurve(2)">2: Sine In-Out</button>
              <button class="btn" id="btnCurve3" onclick="selectSwingCurve(3)">3: Quintic (Snap)</button>
              <button class="btn" id="btnCurve4" style="grid-column:span 2;" onclick="selectSwingCurve(4)">4: Cycloid (Spot / MIT Cheetah)</button>
            </div>
          </div>
          <div class="slider-row">
            <div class="slider-header">
              <span>Joystick &amp; Tilt Easing Smoothness</span>
              <span class="slider-val"><span id="valInputEase">45</span>%</span>
            </div>
            <input type="range" id="rngInputEase" min="0" max="100" step="5" value="45" oninput="updatePoseSliders()">
          </div>
          <div class="slider-row">
            <div class="slider-header">
              <span>Fixed Air Time Preview (Linked to Speed)</span>
              <span class="slider-val"><span id="valSwingTimeMsEase">200</span> ms</span>
            </div>
            <input type="range" id="rngSwingTimeMsEase" min="80" max="450" step="10" value="200" oninput="syncAirTimeFromEase()">
          </div>
        </div>
      </div>
    </div>
  </div>
</main>

<script>
const legNames = [
  "Leg 0: Front-Left (FL)",
  "Leg 1: Front-Right (FR)",
  "Leg 2: Rear-Left (RL)",
  "Leg 3: Rear-Right (RR)"
];
const jointNames = ["Coxa (Shoulder)", "Femur (Bottom Servo)", "Tibia (Top 4-Bar Servo)"];

let calibData = [];
let joyLeft = { x: 0, y: 0 };
let joyRight = { x: 0, y: 0 };
let controlTimer = null;

let swingCurveIdx = 1;
const curveNames = ["Linear (Off)", "Smoothstep", "Sine In-Out", "Quintic (Snap)", "Cycloid (Spot)"];

function switchPage(pageId, btn) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('page-' + pageId).classList.add('active');
  btn.classList.add('active');
  if (pageId === 'calibration') {
    setMode('CALIB');
  } else if (pageId === 'linkage') {
    drawLinkageDiagram();
  } else if (pageId === 'easing') {
    drawEasingGraph();
  }
}

function evalSwingCurve(curve, s) {
  let sx = s, sz = Math.sin(s * Math.PI);
  if (curve === 1) { sx = s * s * (3 - 2 * s); sz = sz * sz; }
  else if (curve === 2) { sx = 0.5 - 0.5 * Math.cos(s * Math.PI); sz = Math.pow(Math.max(0, sz), 1.5); }
  else if (curve === 3) { sx = s * s * s * (s * (s * 6 - 15) + 10); sz = sz * sz * sz; }
  else if (curve === 4) { const t = 2 * Math.PI * s; sx = s - Math.sin(t) / (2 * Math.PI); sz = 0.5 * (1 - Math.cos(t)); }
  return { sx, sz };
}

function selectSwingCurve(idx) {
  swingCurveIdx = idx;
  for (let i = 0; i < 5; i++) {
    const b = document.getElementById('btnCurve' + i);
    if (b) b.classList.toggle('active-mode', i === idx);
  }
  const lbl = document.getElementById('valSwingCurveName');
  if (lbl) lbl.textContent = curveNames[idx] || 'Smoothstep';
  updatePoseSliders();
  drawEasingGraph();
}

function syncAirTimeFromEase() {
  const v = document.getElementById('rngSwingTimeMsEase').value;
  document.getElementById('rngSwingTimeMs').value = v;
  updatePoseSliders();
}

function drawEasingGraph() {
  const c = document.getElementById('easingCanvas');
  if (!c) return;
  const ctx = c.getContext('2d');
  const W = c.width, H = c.height;
  ctx.clearRect(0, 0, W, H);

  const airMs = parseFloat(document.getElementById('rngSwingTimeMs').value) || 200;
  const easePct = parseFloat(document.getElementById('rngInputEase').value) || 0;
  const alpha = 1.0 - (easePct / 100.0) * 0.88;

  // Top Plot: Foot Arch X(s) and Z(s) (y=18..162)
  const gx = 36, gw = W - 52, gy1 = 24, gh1 = 132;
  ctx.strokeStyle = '#1e293b'; ctx.lineWidth = 1;
  ctx.strokeRect(gx, gy1, gw, gh1);
  ctx.fillStyle = '#94a3b8'; ctx.font = '11px monospace';
  ctx.fillText('1. FOOT SWING ARCH: X Progress (Cyan) & Z Lift (Green)', gx, 15);

  // Plot X(s) and Z(s)
  ctx.beginPath(); ctx.strokeStyle = '#38bdf8'; ctx.lineWidth = 2.5;
  for (let i = 0; i <= 80; i++) {
    const s = i / 80;
    const { sx } = evalSwingCurve(swingCurveIdx, s);
    const px = gx + s * gw, py = gy1 + gh1 - sx * (gh1 - 10) - 5;
    if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }
  ctx.stroke();

  ctx.beginPath(); ctx.strokeStyle = '#22c55e'; ctx.lineWidth = 2.5;
  for (let i = 0; i <= 80; i++) {
    const s = i / 80;
    const { sz } = evalSwingCurve(swingCurveIdx, s);
    const px = gx + s * gw, py = gy1 + gh1 - sz * (gh1 - 10) - 5;
    if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
  }
  ctx.stroke();

  // Animated Foot Dot tracing real airMs duration (with 350ms ground pause)
  const cycleMs = airMs + 350;
  const tMs = performance.now() % cycleMs;
  const sAnim = Math.min(1.0, tMs / airMs);
  const { sx: ax, sz: az } = evalSwingCurve(swingCurveIdx, sAnim);
  const dotX = gx + ax * gw;
  const dotY = gy1 + gh1 - az * (gh1 - 10) - 5;
  ctx.fillStyle = '#facc15';
  ctx.beginPath(); ctx.arc(dotX, dotY, 6, 0, Math.PI * 2); ctx.fill();
  ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.5; ctx.stroke();

  // Bottom Plot: Joystick Step Response 0->100% over 500ms (y=192..324)
  const gy2 = 194, gh2 = 128;
  ctx.strokeStyle = '#1e293b'; ctx.lineWidth = 1;
  ctx.strokeRect(gx, gy2, gw, gh2);
  ctx.fillStyle = '#94a3b8'; ctx.font = '11px monospace';
  ctx.fillText(`2. JOYSTICK STEP RESPONSE (0 -> 100% over 500ms | Smooth: ${easePct}%)`, gx, 185);

  // Target step line
  ctx.strokeStyle = '#475569'; ctx.setLineDash([4, 4]);
  ctx.beginPath(); ctx.moveTo(gx, gy2 + 12); ctx.lineTo(gx + gw, gy2 + 12); ctx.stroke();
  ctx.setLineDash([]);

  // Smoothed curve at 50Hz (25 ticks = 500ms)
  ctx.beginPath(); ctx.strokeStyle = '#a855f7'; ctx.lineWidth = 2.5;
  let val = 0, rise95Ms = 20;
  for (let k = 0; k <= 25; k++) {
    const px = gx + (k / 25) * gw;
    const py = gy2 + gh2 - val * (gh2 - 18) - 6;
    if (k === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    if (val < 0.95) rise95Ms = (k + 1) * 20;
    val += (1.0 - val) * alpha;
  }
  ctx.stroke();

  const rd = document.getElementById('easingReadout');
  if (rd) rd.textContent = `Curve: ${curveNames[swingCurveIdx]} | Air Time: ${airMs}ms | 95% Ramp: ~${easePct === 0 ? 20 : rise95Ms}ms`;
}
setInterval(() => {
  const ep = document.getElementById('page-easing');
  if (ep && ep.classList.contains('active')) drawEasingGraph();
}, 33);

function resetAllTestAnglesTo90() {
  calibData.forEach((leg, legIdx) => {
    leg.forEach((srv, jIdx) => {
      srv.angle = 90;
      const el = document.getElementById(`s_${legIdx}_${jIdx}_ang`);
      const lbl = document.getElementById(`s_${legIdx}_${jIdx}_ang_lbl`);
      if (el) el.value = 90;
      if (lbl) lbl.textContent = '90';
    });
  });
  fetch('/api/mode?mode=CALIB&reset90=1', { method: 'POST' })
    .then(r => r.json())
    .then(d => updateModeUI(d.mode))
    .catch(() => {});
}

let robotArmed = false;

function toggleArm() {
  const next = robotArmed ? 0 : 1;
  fetch('/api/arm?armed=' + next, { method: 'POST' })
    .then(r => r.json())
    .then(d => {
      updateArmUI(!!d.armed, !!d.disarming);
      if (d.mode) updateModeUI(d.mode);
    })
    .catch(() => {});
}

function updateArmUI(armed, disarming) {
  robotArmed = armed;
  const btn = document.getElementById('btnArmToggle');
  if (!btn) return;
  if (disarming) {
    btn.textContent = 'DISARMING (FOLDING)...';
    btn.className = 'btn warn';
  } else if (armed) {
    btn.textContent = 'DISARM (FOLD & PWM OFF)';
    btn.className = 'btn success';
  } else {
    btn.textContent = 'ARM ROBOT (PWM ON)';
    btn.className = 'btn danger';
  }
}

function setMode(mode) {
  fetch('/api/mode?mode=' + encodeURIComponent(mode), { method: 'POST' })
    .then(r => r.json())
    .then(d => {
      if (d.armed !== undefined) updateArmUI(!!d.armed, false);
      updateModeUI(d.mode);
    })
    .catch(() => {});
}

function updateModeUI(mode) {
  document.getElementById('statMode').textContent = 'MODE: ' + mode;
  ['Stand', 'Walk', 'Trot', 'Sleep', 'Calib'].forEach(m => {
    const el = document.getElementById('btnMode' + m);
    if (el) el.classList.toggle('active-mode', m.toUpperCase() === mode);
  });
}

// Joystick Handler
function setupJoystick(baseId, stickId, onMove, shouldSpringBack) {
  const base = document.getElementById(baseId);
  const stick = document.getElementById(stickId);
  let dragging = false;
  const maxRadius = 70;

  function handlePointer(clientX, clientY) {
    const rect = base.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    let dx = clientX - cx;
    let dy = clientY - cy;
    const dist = Math.hypot(dx, dy);
    if (dist > maxRadius) {
      dx = (dx / dist) * maxRadius;
      dy = (dy / dist) * maxRadius;
    }
    stick.style.transform = `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px))`;
    const normX = +(dx / maxRadius).toFixed(2);
    const normY = +(-dy / maxRadius).toFixed(2); // Up is positive
    onMove(normX, normY);
  }

  function resetStick() {
    if (!shouldSpringBack()) return;
    stick.style.transform = 'translate(-50%, -50%)';
    onMove(0, 0);
  }

  base.addEventListener('pointerdown', e => {
    dragging = true;
    base.setPointerCapture(e.pointerId);
    handlePointer(e.clientX, e.clientY);
  });
  base.addEventListener('pointermove', e => {
    if (!dragging) return;
    handlePointer(e.clientX, e.clientY);
  });
  base.addEventListener('pointerup', () => { dragging = false; resetStick(); });
  base.addEventListener('pointercancel', () => { dragging = false; resetStick(); });
}

function onHoldAttitudeChange() {
  if (!document.getElementById('holdAttitude').checked) {
    document.getElementById('joyRightStick').style.transform = 'translate(-50%, -50%)';
    joyRight.x = 0;
    joyRight.y = 0;
    document.getElementById('joyRightText').innerHTML = `Pitch: 0.0&deg; | Roll: 0.0&deg;`;
    sendControlPacket();
  }
}

setupJoystick('joyLeftBase', 'joyLeftStick', (x, y) => {
  joyLeft.x = x;
  joyLeft.y = y;
  document.getElementById('joyLeftText').textContent =
    `Fwd/Back: ${y.toFixed(2)} | Turn L/R: ${x.toFixed(2)}`;
  sendControlPacket();
}, () => true);

setupJoystick('joyRightBase', 'joyRightStick', (x, y) => {
  joyRight.x = x;
  joyRight.y = y;
  const pitchDeg = (y * 15).toFixed(1);
  const rollDeg = (x * 15).toFixed(1);
  document.getElementById('joyRightText').innerHTML =
    `Pitch: ${pitchDeg}&deg; | Roll: ${rollDeg}&deg;`;
  sendControlPacket();
}, () => !document.getElementById('holdAttitude').checked);

let controlInFlight = false;
let controlPending = false;
function sendControlPacket() {
  if (controlInFlight) {
    controlPending = true;
    return;
  }
  controlInFlight = true;
  const q = new URLSearchParams({
    fwd: joyLeft.y,
    turn: joyLeft.x,
    pitch: joyRight.y,
    roll: joyRight.x,
    step: document.getElementById('stepInPlace').checked ? 1 : 0
  });
  fetch('/api/control?' + q.toString(), { method: 'POST' })
    .catch(() => {})
    .finally(() => {
      controlInFlight = false;
      if (controlPending) {
        controlPending = false;
        sendControlPacket();
      }
    });
}

// Pose & Split Speed Sliders
let poseTimer = null;
function updatePoseSliders() {
  const x = document.getElementById('rngInitX').value;
  const y = document.getElementById('rngInitY').value;
  const z = document.getElementById('rngInitZ').value;
  const spd = document.getElementById('rngServoSpeed').value;
  const swgSpd = document.getElementById('rngSwingSpeed').value;
  const swgTimeMs = document.getElementById('rngSwingTimeMs').value;
  const swgDutyPct = parseInt(document.getElementById('rngSwingDuty').value) || 35;
  const swgDuty = (swgDutyPct / 100.0).toFixed(2);
  const inEasePct = parseInt(document.getElementById('rngInputEase').value) || 0;
  const inEase = (inEasePct / 100.0).toFixed(2);
  const sh = document.getElementById('rngStepHeight').value;
  const sl = document.getElementById('rngStrideLength').value;

  document.getElementById('valInitX').textContent = (+x).toFixed(1);
  document.getElementById('valInitY').textContent = (+y).toFixed(1);
  document.getElementById('valInitZ').textContent = (+z).toFixed(1);
  document.getElementById('valServoSpeed').textContent = spd;
  document.getElementById('valSwingSpeed').textContent = swgSpd;
  document.getElementById('valSwingTimeMs').textContent = swgTimeMs;
  const easeTimeEl = document.getElementById('rngSwingTimeMsEase');
  if (easeTimeEl) easeTimeEl.value = swgTimeMs;
  const easeTimeVal = document.getElementById('valSwingTimeMsEase');
  if (easeTimeVal) easeTimeVal.textContent = swgTimeMs;
  document.getElementById('valSwingDuty').textContent = swgDutyPct;
  document.getElementById('valStanceDuty').textContent = (100 - swgDutyPct);
  document.getElementById('valInputEase').textContent = inEasePct;
  document.getElementById('valStepHeight').textContent = sh;
  document.getElementById('valStrideLength').textContent = sl;
  drawLinkageDiagram();
  drawEasingGraph();

  clearTimeout(poseTimer);
  poseTimer = setTimeout(() => {
    const q = new URLSearchParams({
      x, y, z, speed: spd, swingSpeed: swgSpd, swingTimeMs: swgTimeMs,
      swingDuty: swgDuty, swingCurve: swingCurveIdx, inputEase: inEase,
      stepH: sh, stride: sl, save: 0
    });
    fetch('/api/pose?' + q.toString(), { method: 'POST' }).catch(() => {});
  }, 50);
}

function setServoSpeedPreset(stanceSpd, swingSpd) {
  document.getElementById('rngServoSpeed').value = stanceSpd;
  if (swingSpd !== undefined) document.getElementById('rngSwingSpeed').value = swingSpd;
  updatePoseSliders();
}

function savePoseConfig() {
  const x = document.getElementById('rngInitX').value;
  const y = document.getElementById('rngInitY').value;
  const z = document.getElementById('rngInitZ').value;
  const spd = document.getElementById('rngServoSpeed').value;
  const swgSpd = document.getElementById('rngSwingSpeed').value;
  const swgTimeMs = document.getElementById('rngSwingTimeMs').value;
  const swgDuty = ((parseInt(document.getElementById('rngSwingDuty').value) || 35) / 100.0).toFixed(2);
  const inEase = ((parseInt(document.getElementById('rngInputEase').value) || 0) / 100.0).toFixed(2);
  const sh = document.getElementById('rngStepHeight').value;
  const sl = document.getElementById('rngStrideLength').value;
  const q = new URLSearchParams({
    x, y, z, speed: spd, swingSpeed: swgSpd, swingTimeMs: swgTimeMs,
    swingDuty: swgDuty, swingCurve: swingCurveIdx, inputEase: inEase,
    stepH: sh, stride: sl, save: 1
  });
  fetch('/api/pose?' + q.toString(), { method: 'POST' })
    .then(() => alert('Pose, Speed, Air Time & Easing saved to Flash!'))
    .catch(() => {});
}

// 4-Bar Linkage Geometry Sliders & Live Canvas Schematic
let linkageTimer = null;
function getLinkageParams() {
  return {
    coxa: parseFloat(document.getElementById('rngLCoxa').value) || 26.53,
    femur: parseFloat(document.getElementById('rngLFemur').value) || 80.0,
    tibia: parseFloat(document.getElementById('rngLTibia').value) || 88.0,
    horn: parseFloat(document.getElementById('rngLHorn').value) || 26.0,
    rod: parseFloat(document.getElementById('rngLRod').value) || 100.0,
    cowbell: parseFloat(document.getElementById('rngLCowbell').value) || 45.1,
    s2x: parseFloat(document.getElementById('rngS2X').value) || 20.0,
    s2y: parseFloat(document.getElementById('rngS2Y').value) || 20.0,
    bodyL: parseFloat(document.getElementById('rngBodyL').value) || 243.0,
    bodyW: parseFloat(document.getElementById('rngBodyW').value) || 133.2
  };
}

function drawLinkageDiagram() {
  const canvas = document.getElementById('linkageCanvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W = canvas.width, H = canvas.height;
  ctx.clearRect(0, 0, W, H);

  const p = getLinkageParams();
  const initX = parseFloat(document.getElementById('rngInitX').value) || 15.0;
  const initY = parseFloat(document.getElementById('rngInitY').value) || p.coxa;
  const initZ = parseFloat(document.getElementById('rngInitZ').value) || -95.0;

  // Solve 3DOF + 4-Bar IK matching firmware solveLegIK(-x, -L_p)
  const L_yz = Math.hypot(initY, initZ);
  const L_p = Math.sqrt(Math.max(1.0, L_yz * L_yz - p.coxa * p.coxa));
  const footX = -initX;
  const footY = -L_p;

  const dist = Math.hypot(footX, footY);
  const reachableLeg = (dist <= p.femur + p.tibia - 0.5) && (dist >= Math.abs(p.femur - p.tibia) + 0.5);
  const clampedDist = Math.max(Math.abs(p.femur - p.tibia) + 0.5, Math.min(p.femur + p.tibia - 0.5, dist));
  const fx = dist > 0.01 ? footX * (clampedDist / dist) : 0;
  const fy = dist > 0.01 ? footY * (clampedDist / dist) : -clampedDist;

  const alpha = Math.atan2(fy, fx);
  let cosBeta = (p.femur * p.femur + clampedDist * clampedDist - p.tibia * p.tibia) / (2 * p.femur * clampedDist);
  cosBeta = Math.max(-1, Math.min(1, cosBeta));
  const theta_f = alpha + Math.acos(cosBeta);

  const Kx = p.femur * Math.cos(theta_f);
  const Ky = p.femur * Math.sin(theta_f);
  const theta_t = Math.atan2(fy - Ky, fx - Kx);
  const Cx = Kx - p.cowbell * Math.cos(theta_t);
  const Cy = Ky - p.cowbell * Math.sin(theta_t);

  const dx = Cx - p.s2x, dy = Cy - p.s2y;
  const dRaw = Math.hypot(dx, dy);
  const minD = Math.abs(p.rod - p.horn) + 0.5;
  const maxD = (p.rod + p.horn) - 0.5;
  const bindWarn = (dRaw < minD || dRaw > maxD);
  const d = Math.max(minD, Math.min(maxD, dRaw));

  const gamma = Math.atan2(dy, dx);
  let cosPhi = (p.horn * p.horn + d * d - p.rod * p.rod) / (2 * p.horn * d);
  cosPhi = Math.max(-1, Math.min(1, cosPhi));
  const theta_h = gamma + Math.acos(cosPhi);

  const Hx = p.s2x + p.horn * Math.cos(theta_h);
  const Hy = p.s2y + p.horn * Math.sin(theta_h);

  // Coordinate Transform (mm -> canvas px, origin S1 near top-center)
  const scale = 1.65;
  const ox = W * 0.48, oy = H * 0.34;
  const toX = mm => ox + mm * scale;
  const toY = mm => oy - mm * scale;

  // Grid
  ctx.strokeStyle = '#1b2438';
  ctx.lineWidth = 1;
  for (let gx = -140; gx <= 140; gx += 20) {
    ctx.beginPath(); ctx.moveTo(toX(gx), 0); ctx.lineTo(toX(gx), H); ctx.stroke();
  }
  for (let gy = -160; gy <= 80; gy += 20) {
    ctx.beginPath(); ctx.moveTo(0, toY(gy)); ctx.lineTo(W, toY(gy)); ctx.stroke();
  }

  // Ground line at foot Y
  ctx.strokeStyle = '#334155';
  ctx.setLineDash([5, 5]);
  ctx.beginPath(); ctx.moveTo(0, toY(fy)); ctx.lineTo(W, toY(fy)); ctx.stroke();
  ctx.setLineDash([]);

  // Chassis link S1 -> S2 (dashed reference)
  ctx.strokeStyle = '#64748b';
  ctx.lineWidth = 2;
  ctx.setLineDash([4, 4]);
  ctx.beginPath(); ctx.moveTo(toX(0), toY(0)); ctx.lineTo(toX(p.s2x), toY(p.s2y)); ctx.stroke();
  ctx.setLineDash([]);

  const drawBar = (x1, y1, x2, y2, color, width) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(toX(x1), toY(y1)); ctx.lineTo(toX(x2), toY(y2)); ctx.stroke();
  };
  const drawJoint = (x, y, r, color, lbl) => {
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.arc(toX(x), toY(y), r, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 1.5; ctx.stroke();
    if (lbl) {
      ctx.fillStyle = '#e2e8f0';
      ctx.font = '11px monospace';
      ctx.fillText(lbl, toX(x) + 8, toY(y) - 6);
    }
  };

  // Draw the 4-Bar Linkage Bars
  drawBar(0, 0, Kx, Ky, '#38bdf8', 7);          // Femur (Cyan)
  drawBar(Kx, Ky, fx, fy, '#22c55e', 7);        // Tibia (Green)
  drawBar(Kx, Ky, Cx, Cy, '#f97316', 5);        // Cowbell (Orange)
  drawBar(p.s2x, p.s2y, Hx, Hy, '#ec4899', 5);  // Top Servo Horn (Pink)
  drawBar(Hx, Hy, Cx, Cy, '#f59e0b', 4);        // Pushrod (Amber)

  // Draw Joints & Labels
  drawJoint(0, 0, 7, '#38bdf8', 'S1 (Femur)');
  drawJoint(p.s2x, p.s2y, 7, '#ec4899', 'S2 (Tibia)');
  drawJoint(Kx, Ky, 5, '#e2e8f0', 'Knee');
  drawJoint(Cx, Cy, 4, '#f97316', 'Pin C');
  drawJoint(Hx, Hy, 4, '#f59e0b', 'Horn H');
  drawJoint(fx, fy, 6, '#22c55e', `Foot (${initX.toFixed(0)}, ${initZ.toFixed(0)})`);

  const femurSrv = 180 + (theta_f * 180 / Math.PI);
  const tibiaSrv = 45 + (theta_h * 180 / Math.PI);
  const stEl = document.getElementById('linkageStatus');
  if (stEl) {
    const warn = (!reachableLeg || bindWarn) ? ' [LIMIT/BIND WARNING]' : ' [OK]';
    stEl.textContent = `Femur Servo: ${femurSrv.toFixed(1)}° | Tibia Horn: ${tibiaSrv.toFixed(1)}° | Rod d=${dRaw.toFixed(1)}mm${warn}`;
    stEl.style.color = (!reachableLeg || bindWarn) ? '#ef4444' : '#22c55e';
  }
}

function updateLinkageSliders() {
  const p = getLinkageParams();
  document.getElementById('valLCoxa').textContent = p.coxa.toFixed(2);
  document.getElementById('valLFemur').textContent = p.femur.toFixed(1);
  document.getElementById('valLTibia').textContent = p.tibia.toFixed(1);
  document.getElementById('valLHorn').textContent = p.horn.toFixed(1);
  document.getElementById('valLRod').textContent = p.rod.toFixed(1);
  document.getElementById('valLCowbell').textContent = p.cowbell.toFixed(1);
  document.getElementById('valS2X').textContent = p.s2x.toFixed(1);
  document.getElementById('valS2Y').textContent = p.s2y.toFixed(1);
  document.getElementById('valBodyL').textContent = p.bodyL.toFixed(1);
  document.getElementById('valBodyW').textContent = p.bodyW.toFixed(1);
  drawLinkageDiagram();

  clearTimeout(linkageTimer);
  linkageTimer = setTimeout(() => {
    const q = new URLSearchParams({ ...p, save: 0 });
    fetch('/api/linkage?' + q.toString(), { method: 'POST' }).catch(() => {});
  }, 60);
}

function resetLinkageDefaults() {
  const defs = { rngLCoxa: 26.53, rngLFemur: 80.0, rngLTibia: 88.0, rngLHorn: 26.0, rngLRod: 100.0, rngLCowbell: 45.1, rngS2X: 20.0, rngS2Y: 20.0, rngBodyL: 243.0, rngBodyW: 133.2 };
  Object.entries(defs).forEach(([id, v]) => { document.getElementById(id).value = v; });
  updateLinkageSliders();
}

function saveLinkageConfig() {
  const p = getLinkageParams();
  const q = new URLSearchParams({ ...p, save: 1 });
  fetch('/api/linkage?' + q.toString(), { method: 'POST' })
    .then(() => alert('4-Bar Linkage dimensions saved to Flash!'))
    .catch(() => {});
}

// Calibration UI Builder
function renderCalibrationUI() {
  const container = document.getElementById('calibContainer');
  container.innerHTML = '';
  calibData.forEach((leg, legIdx) => {
    const card = document.createElement('div');
    card.className = 'card';
    const pinSummary = leg.map(s => s.pin).join(', ');
    let html = `
      <div class="card-title">
        <span>${legNames[legIdx]} [Pins ${pinSummary}]</span>
        <button class="btn" style="padding:3px 8px;font-size:0.75rem;" onclick="resetLegTestAngles(${legIdx})">Leg to 90&deg;</button>
      </div>
    `;
    leg.forEach((srv, jIdx) => {
      const idPrefix = `s_${legIdx}_${jIdx}`;
      const testAng = (srv.angle !== undefined) ? srv.angle : 90;
      html += `
        <div class="servo-item">
          <div class="servo-top">
            <span>${jointNames[jIdx]} (PCA Pin ${srv.pin})</span>
            <label class="chk-label">
              <input type="checkbox" id="${idPrefix}_inv" ${srv.invert ? 'checked' : ''}
                onchange="onServoCalibChange(${legIdx}, ${jIdx}, 'param')"> Invert
            </label>
          </div>
          <div class="slider-header">
            <span>Test Angle (0&deg;&ndash;180&deg; Raw, No Offset):</span>
            <span class="slider-val"><span id="${idPrefix}_ang_lbl">${testAng}</span>&deg;</span>
          </div>
          <input type="range" id="${idPrefix}_ang" min="0" max="180" step="1" value="${testAng}"
            oninput="onServoCalibChange(${legIdx}, ${jIdx}, 'angle')" style="margin-bottom:8px;">
          <div class="slider-header">
            <span>Offset from 90&deg; Zero:</span>
            <span class="slider-val"><span id="${idPrefix}_off_lbl">${srv.offset.toFixed(1)}</span>&deg;</span>
          </div>
          <input type="range" id="${idPrefix}_off" min="-90" max="90" step="0.5" value="${srv.offset}"
            oninput="onServoCalibChange(${legIdx}, ${jIdx}, 'offset')">
          <div class="us-row">
            <label>Min uS:
              <input type="number" id="${idPrefix}_min" min="350" max="1500" step="10" value="${srv.minUs}"
                oninput="onServoCalibChange(${legIdx}, ${jIdx}, 'param')">
            </label>
            <label>Max uS:
              <input type="number" id="${idPrefix}_max" min="1500" max="2700" step="10" value="${srv.maxUs}"
                oninput="onServoCalibChange(${legIdx}, ${jIdx}, 'param')">
            </label>
            <button class="btn" style="padding:4px 8px;font-size:0.75rem;"
              onclick="resetServoTestAngle(${legIdx}, ${jIdx})">90&deg;</button>
            <button class="btn" style="padding:4px 8px;font-size:0.75rem;"
              onclick="resetServoOffset(${legIdx}, ${jIdx})">0&deg; Off</button>
          </div>
        </div>
      `;
    });
    card.innerHTML = html;
    container.appendChild(card);
  });
}

let calibInFlight = false;
let pendingCalibQueue = {};

function flushCalibQueue() {
  if (calibInFlight) return;
  const keys = Object.keys(pendingCalibQueue);
  if (keys.length === 0) return;

  const key = keys[0];
  const params = pendingCalibQueue[key];
  delete pendingCalibQueue[key];

  calibInFlight = true;
  const q = new URLSearchParams(params);
  fetch('/api/calib?' + q.toString(), { method: 'POST' })
    .catch(() => {})
    .finally(() => {
      calibInFlight = false;
      flushCalibQueue();
    });
}

function onServoCalibChange(legIdx, jIdx, source = 'param') {
  const idPrefix = `s_${legIdx}_${jIdx}`;
  let ang = parseFloat(document.getElementById(`${idPrefix}_ang`).value);
  const off = parseFloat(document.getElementById(`${idPrefix}_off`).value) || 0;
  const minUs = parseInt(document.getElementById(`${idPrefix}_min`).value) || 500;
  const maxUs = parseInt(document.getElementById(`${idPrefix}_max`).value) || 2500;
  const inv = document.getElementById(`${idPrefix}_inv`).checked ? 1 : 0;

  // Track whether this servo is currently in raw Test Angle mode (no offset) or Offset mode (90 + offset)
  if (source === 'angle') {
    calibData[legIdx][jIdx].rawMode = true;
  } else if (source === 'offset') {
    calibData[legIdx][jIdx].rawMode = false;
    ang = 90;
    document.getElementById(`${idPrefix}_ang`).value = 90;
  }
  const isRaw = !!calibData[legIdx][jIdx].rawMode;
  const validAng = isNaN(ang) ? 90 : ang;

  document.getElementById(`${idPrefix}_ang_lbl`).textContent = validAng.toFixed(0);
  document.getElementById(`${idPrefix}_off_lbl`).textContent = off.toFixed(1);
  calibData[legIdx][jIdx].angle = validAng;
  calibData[legIdx][jIdx].offset = off;
  calibData[legIdx][jIdx].minUs = minUs;
  calibData[legIdx][jIdx].maxUs = maxUs;
  calibData[legIdx][jIdx].invert = !!inv;

  updateModeUI('CALIB');
  pendingCalibQueue[`${legIdx}_${jIdx}`] = {
    leg: legIdx,
    joint: jIdx,
    angle: validAng,
    offset: off,
    minUs: minUs,
    maxUs: maxUs,
    invert: inv,
    raw: isRaw ? 1 : 0
  };
  flushCalibQueue();
}

function resetServoTestAngle(legIdx, jIdx) {
  const idPrefix = `s_${legIdx}_${jIdx}`;
  document.getElementById(`${idPrefix}_ang`).value = 90;
  onServoCalibChange(legIdx, jIdx, 'angle');
}

function resetLegTestAngles(legIdx) {
  for (let jIdx = 0; jIdx < 3; jIdx++) {
    document.getElementById(`s_${legIdx}_${jIdx}_ang`).value = 90;
    onServoCalibChange(legIdx, jIdx, 'angle');
  }
}

function resetServoOffset(legIdx, jIdx) {
  const idPrefix = `s_${legIdx}_${jIdx}`;
  document.getElementById(`${idPrefix}_off`).value = 0;
  onServoCalibChange(legIdx, jIdx, 'offset');
}

function saveCalibration() {
  fetch('/api/calib/save', { method: 'POST' })
    .then(() => alert('All 12 Servo Calibration settings saved to Flash!'))
    .catch(() => {});
}

function resetCalibrationToDefaults() {
  if (!confirm('Reset all 12 servos to the default configuration in main.cpp?')) return;
  fetch('/api/calib/reset', { method: 'POST' })
    .then(() => {
      setTimeout(() => location.reload(), 600);
    })
    .catch(() => {});
}

// Initial state load & telemetry polling
function fetchInitialConfig() {
  fetch('/api/config')
    .then(r => r.json())
    .then(d => {
      if (d.id) {
        const idEl = document.getElementById('statId');
        if (idEl) idEl.textContent = 'ID: ' + d.id + (d.boundTo ? ' [BND]' : ' [FREE]');
      }
      if (d.armed !== undefined) updateArmUI(!!d.armed, !!d.disarming);
      updateModeUI(d.mode);
      document.getElementById('rngInitX').value = d.initX;
      document.getElementById('rngInitY').value = d.initY;
      document.getElementById('rngInitZ').value = d.initZ;
      document.getElementById('rngServoSpeed').value = d.servoSpeed;
      if (d.swingSpeed !== undefined) document.getElementById('rngSwingSpeed').value = d.swingSpeed;
      const airMs = d.swingTimeMs !== undefined ? Math.round(d.swingTimeMs) : 200;
      document.getElementById('rngSwingTimeMs').value = airMs;
      const easeTimeEl = document.getElementById('rngSwingTimeMsEase');
      if (easeTimeEl) easeTimeEl.value = airMs;
      const easeTimeVal = document.getElementById('valSwingTimeMsEase');
      if (easeTimeVal) easeTimeVal.textContent = airMs;
      const dutyPct = d.swingDuty !== undefined ? Math.round(d.swingDuty * 100) : 35;
      document.getElementById('rngSwingDuty').value = dutyPct;
      const easePct = d.inputEase !== undefined ? Math.round(d.inputEase * 100) : 45;
      document.getElementById('rngInputEase').value = easePct;
      swingCurveIdx = d.swingCurve !== undefined ? parseInt(d.swingCurve) : 1;
      for (let i = 0; i < 5; i++) {
        const b = document.getElementById('btnCurve' + i);
        if (b) b.classList.toggle('active-mode', i === swingCurveIdx);
      }
      const cLbl = document.getElementById('valSwingCurveName');
      if (cLbl) cLbl.textContent = curveNames[swingCurveIdx] || 'Smoothstep';
      drawEasingGraph();
      document.getElementById('rngStepHeight').value = d.stepHeight;
      document.getElementById('rngStrideLength').value = d.strideLength;

      document.getElementById('valInitX').textContent = (+d.initX).toFixed(1);
      document.getElementById('valInitY').textContent = (+d.initY).toFixed(1);
      document.getElementById('valInitZ').textContent = (+d.initZ).toFixed(1);
      document.getElementById('valServoSpeed').textContent = d.servoSpeed;
      document.getElementById('valSwingSpeed').textContent = d.swingSpeed !== undefined ? d.swingSpeed : 450;
      document.getElementById('valSwingTimeMs').textContent = airMs;
      document.getElementById('valSwingDuty').textContent = dutyPct;
      document.getElementById('valStanceDuty').textContent = 100 - dutyPct;
      document.getElementById('valInputEase').textContent = easePct;
      document.getElementById('valStepHeight').textContent = d.stepHeight;
      document.getElementById('valStrideLength').textContent = d.strideLength;

      if (d.linkage) {
        document.getElementById('rngLCoxa').value = d.linkage.coxa;
        document.getElementById('rngLFemur').value = d.linkage.femur;
        document.getElementById('rngLTibia').value = d.linkage.tibia;
        document.getElementById('rngLHorn').value = d.linkage.horn;
        document.getElementById('rngLRod').value = d.linkage.rod;
        document.getElementById('rngLCowbell').value = d.linkage.cowbell;
        document.getElementById('rngS2X').value = d.linkage.s2x;
        document.getElementById('rngS2Y').value = d.linkage.s2y;
        if (d.linkage.bodyL !== undefined) document.getElementById('rngBodyL').value = d.linkage.bodyL;
        if (d.linkage.bodyW !== undefined) document.getElementById('rngBodyW').value = d.linkage.bodyW;
        document.getElementById('valLCoxa').textContent = (+d.linkage.coxa).toFixed(2);
        document.getElementById('valLFemur').textContent = (+d.linkage.femur).toFixed(1);
        document.getElementById('valLTibia').textContent = (+d.linkage.tibia).toFixed(1);
        document.getElementById('valLHorn').textContent = (+d.linkage.horn).toFixed(1);
        document.getElementById('valLRod').textContent = (+d.linkage.rod).toFixed(1);
        document.getElementById('valLCowbell').textContent = (+d.linkage.cowbell).toFixed(1);
        document.getElementById('valS2X').textContent = (+d.linkage.s2x).toFixed(1);
        document.getElementById('valS2Y').textContent = (+d.linkage.s2y).toFixed(1);
        if (d.linkage.bodyL !== undefined) document.getElementById('valBodyL').textContent = (+d.linkage.bodyL).toFixed(1);
        if (d.linkage.bodyW !== undefined) document.getElementById('valBodyW').textContent = (+d.linkage.bodyW).toFixed(1);
      }
      drawLinkageDiagram();

      calibData = d.legs;
      renderCalibrationUI();
    })
    .catch(() => {});
}

window.addEventListener('DOMContentLoaded', () => {
  fetchInitialConfig();
  setInterval(() => {
    fetch('/api/ping')
      .then(r => r.json())
      .then(d => {
        if (d.id) {
          const idEl = document.getElementById('statId');
          if (idEl) idEl.textContent = 'ID: ' + d.id + (d.boundTo ? ' [BND]' : ' [FREE]');
        }
        if (d.armed !== undefined) updateArmUI(!!d.armed, !!d.disarming);
        if (d.mode) updateModeUI(d.mode);
      })
      .catch(() => {});
  }, 1000);
});
</script>
</body>
</html>
)rawliteral";

#endif // INDEX_HTML_H
