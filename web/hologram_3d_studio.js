/* J.A.R.V.I.S. 3D Hologram & CAD Engineering Studio (Blender-Grade PBR Three.js r128 Engine) */

(function () {
  "use strict";

  const API_BASE = "/api/hologram_3d";

  let studioState = null;
  let isOpen = false;
  let animFrameId = null;

  // Three.js scene objects
  let scene = null;
  let camera = null;
  let renderer = null;
  let controls = null;
  let raycaster = null;
  let pointerVec = null;

  let modelRootGroup = null;
  let turntableGroup = null;
  let handGroup = null;
  let airflowGroup = null;

  // Shared procedural PBR textures cache
  let pbrTextures = null;

  // Component registries: id -> { group, spec, basePos, originalMats, xrayMats, heatMats, meshes, xrayEdgeLines }
  let componentEntries = {};
  let rotatingNodes = []; // { mesh, axis, speedFactor }
  let aioLcdTex = null;
  let aioLcdCtx = null;
  let lastLcdTemp = -1;

  // Animation interpolation state
  let explodeProgress = 0;
  let targetExplode = 0;
  let airflowParticles = []; // { mesh, curve, t, speed }
  let handJoints = [];
  let handPinchSphere = null;
  let handPointerNDC = { x: -0.58, y: -0.05 };
  let handPinchAmount = 0;
  let handIsDragging = false;
  let buildStepsRevealCount = 11;
  let buildTimer = null;

  // Reactor models explode into a vertical stack of layers (disc tilts face-up, layers rise along local Z)
  const REACTOR_MODELS = ["mark6_reactor", "cave_reactor"];
  let poseTilt = -0.1;
  let poseScale = 1;
  let poseY = 0.15;
  let verticalAxisGuide = null;

  function computePoseTarget() {
    const isReactor = !!studioState && REACTOR_MODELS.indexOf(studioState.active_model) >= 0;
    const exploded = !!studioState && !!studioState.exploded;
    if (!isReactor) return { tilt: 0, scale: 1, y: 0 };
    return exploded ? { tilt: -1.08, scale: 0.60, y: 0.46 } : { tilt: -0.14, scale: 0.96, y: 0.22 };
  }

  function updateModelPose(immediate) {
    if (!modelRootGroup) return;
    const tg = computePoseTarget();
    const k = immediate ? 1 : 0.085;
    poseTilt += (tg.tilt - poseTilt) * k;
    poseScale += (tg.scale - poseScale) * k;
    poseY += (tg.y - poseY) * k;
    modelRootGroup.rotation.x = poseTilt;
    modelRootGroup.scale.setScalar(poseScale);
    modelRootGroup.position.y = poseY;
    if (verticalAxisGuide) {
      const isReactor = !!studioState && REACTOR_MODELS.indexOf(studioState.active_model) >= 0;
      verticalAxisGuide.visible = isReactor && !!studioState.exploded && explodeProgress > 0.15;
    }
  }

  function authHeaders() {
    const h = { "Content-Type": "application/json" };
    if (window.JARVIS_TOKEN) h["X-Jarvis-Token"] = window.JARVIS_TOKEN;
    return h;
  }

  function ensureModalDOM() {
    if (document.getElementById("hologram-3d-modal")) return;

    const modal = document.createElement("div");
    modal.id = "hologram-3d-modal";
    modal.className = "h3d-modal h3d-hidden";
    modal.innerHTML = `
      <div class="h3d-grid-bg"></div>

      <header class="h3d-topbar">
        <div class="h3d-top-left">
          <button id="h3d-gesture-pill" class="h3d-pill-badge h3d-pill-gesture is-active" onclick="window.toggleH3DGesture()" title="เปิด/ปิดระบบมือโฮโลแกรม 3 มิติ">
            <span class="h3d-pill-dot"></span>
            <span>มือ 3D</span>
          </button>
          <div class="h3d-model-tabs" id="h3d-model-tabs">
            <button class="h3d-tab-btn is-active" data-model="gaming_pc" onclick="window.sendHologram3DCommand('คอมพิวเตอร์เกมมิ่ง', 'gaming_pc')">คอม RTX 5090</button>
            <button class="h3d-tab-btn" data-model="jet_engine" onclick="window.sendHologram3DCommand('เครื่องยนต์เจ็ท', 'jet_engine')">เครื่องเจ็ท TF-02</button>
            <button class="h3d-tab-btn" data-model="mark6_reactor" onclick="window.sendHologram3DCommand('เตาอาร์คธาตุใหม่', 'mark6_reactor')">เตาอาร์คธาตุใหม่</button>
            <button class="h3d-tab-btn" data-model="cave_reactor" onclick="window.sendHologram3DCommand('เตาอาร์ครุ่นถ้ำ', 'cave_reactor')">เตาอาร์ครุ่นถ้ำ</button>
          </div>
        </div>

        <div id="h3d-center-pill" class="h3d-center-pill">
          <span class="h3d-pill-dot"></span>
          <span id="h3d-center-pill-text">สร้างในรูปแบบ 3 มิติ</span>
        </div>

        <div class="h3d-top-right">
          <button id="h3d-btn-explode" class="h3d-action-btn" onclick="window.toggleH3DExplode()">แยกชิ้นส่วน</button>
          <button id="h3d-btn-power" class="h3d-action-btn is-power" onclick="window.sendHologram3DCommand('เต็มกำลัง')">เต็มกำลัง 100%</button>
          <button id="h3d-btn-airflow" class="h3d-action-btn is-airflow" onclick="window.sendHologram3DCommand('ดูทิศทางลม')">ทิศทางลม</button>
          <button id="h3d-btn-xray" class="h3d-action-btn" onclick="window.sendHologram3DCommand('เอ็กซเรย์')">เอ็กซเรย์</button>
          <button id="h3d-btn-builder" class="h3d-action-btn" onclick="window.toggleH3DBuildModal()">+ สร้าง 3 มิติ</button>
          <button class="h3d-close-btn" onclick="window.toggleHologram3DStudio(false)">✕ ปิด</button>
        </div>
      </header>

      <div id="h3d-build-modal" class="h3d-build-modal h3d-hidden">
        <div style="font-family:var(--h3d-font-body);font-size:12px;color:var(--h3d-neon-green);font-weight:700;letter-spacing:0.04em;">
          ◆ สร้างแบบจำลอง 3 มิติด้วย AI
        </div>
        <div style="font-size:11px;color:var(--h3d-text-muted);margin-top:4px;line-height:1.45;">
          ระบุสิ่งประดิษฐ์หรือโครงสร้างที่ต้องการให้ระบบสร้างเป็นโมเดล 3 มิติ (เช่น โดรนสี่ใบพัด, แขนกลหุ่นยนต์)
        </div>
        <input id="h3d-build-prompt" class="h3d-build-input" type="text" placeholder="เช่น โดรนสี่ใบพัดอัตโนมัติ หรือ แขนกลหุ่นยนต์"
          onkeydown="if(event.key==='Enter') window.submitH3DBuild()" />
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button class="h3d-action-btn" onclick="window.toggleH3DBuildModal(false)">ยกเลิก</button>
          <button class="h3d-send-btn" onclick="window.submitH3DBuild()">สร้าง 3 มิติ</button>
        </div>
      </div>

      <main class="h3d-stage" id="h3d-stage">
        <div id="h3d-webgl-container"></div>
        <svg id="h3d-leader-svg" class="h3d-leader-svg"></svg>
        <div id="h3d-callout-layer" class="h3d-callout-layer"></div>
        <div id="h3d-thermal-layer" class="h3d-thermal-layer"></div>

        <div id="h3d-target-brackets" class="h3d-target-brackets h3d-hidden">
          <div class="h3d-bracket-corner h3d-bracket-tl"></div>
          <div class="h3d-bracket-corner h3d-bracket-tr"></div>
          <div class="h3d-bracket-corner h3d-bracket-bl"></div>
          <div class="h3d-bracket-corner h3d-bracket-br"></div>
        </div>

        <div id="h3d-extreme-temp" class="h3d-extreme-temp-banner h3d-hidden">
          <div class="h3d-extreme-temp-kicker">อุณหภูมิแกนห้องเผาไหม้สูงสุด</div>
          <div class="h3d-extreme-temp-val">1,890°C</div>
        </div>

        <div id="h3d-heat-pill" class="h3d-heat-pill h3d-hidden">
          <span class="h3d-pill-dot"></span>
          <span>โหมดความร้อน</span>
        </div>

        <aside class="h3d-build-card" id="h3d-build-card">
          <div class="h3d-build-header">
            <span id="h3d-build-title">คอมพิวเตอร์เกมมิ่ง · 10 ชิ้น</span>
            <span id="h3d-build-prims">42 โครงสร้าง</span>
          </div>
          <div class="h3d-build-list" id="h3d-build-list"></div>
          <div class="h3d-build-footer">
            <span id="h3d-build-status">กำลังเปิดเครื่อง...</span>
            <span id="h3d-build-temp-summary">CPU 36° · GPU 74°</span>
          </div>
        </aside>

        <aside class="h3d-parts-panel">
          <div class="h3d-parts-title">
            <span>รายการชิ้นส่วน</span>
            <span id="h3d-parts-count">10</span>
          </div>
          <div class="h3d-parts-list" id="h3d-parts-list"></div>
        </aside>

        <section class="h3d-bottom-center">
          <div class="h3d-info-card">
            <div class="h3d-info-top">
              <span class="h3d-info-cat" id="h3d-info-cat">สร้างในรูปแบบ 3 มิติ</span>
              <span class="h3d-info-temp" id="h3d-info-temp">ปกติ · 36°C</span>
            </div>
            <p class="h3d-info-desc" id="h3d-info-desc">ห้องปฏิบัติการโฮโลแกรม 3 มิติพร้อมใช้งานแล้วครับท่าน</p>
            <div class="h3d-info-specs" id="h3d-info-specs"></div>
          </div>

          <form id="h3d-command-form" class="h3d-command-bar" onsubmit="event.preventDefault(); window.submitH3DInput();">
            <input id="h3d-command-input" class="h3d-command-input" type="text"
              placeholder="พิมพ์คำสั่งภาษาไทย (เช่น 'แยกชิ้นส่วน', 'เต็มกำลัง', 'ดูทิศทางลม', 'ดูการ์ดจอ', 'เครื่องยนต์เจ็ท', 'ห้องเผาไหม้', 'สร้างโดรน')..." />
            <button id="h3d-send-btn" type="submit" class="h3d-send-btn">สั่งงาน</button>
          </form>

          <div class="h3d-quick-prompts">
            <button class="h3d-prompt-chip" onclick="window.sendHologram3DCommand('แยกชิ้นส่วน')">แยกชิ้นส่วน</button>
            <button class="h3d-prompt-chip" onclick="window.sendHologram3DCommand('เต็มกำลัง')">เต็มกำลัง 100%</button>
            <button class="h3d-prompt-chip" onclick="window.sendHologram3DCommand('ดูทิศทางลม')">ดูทิศทางลม</button>
            <button class="h3d-prompt-chip" onclick="window.sendHologram3DCommand('เตาอาร์คธาตุใหม่')">เตาอาร์คธาตุใหม่</button>
            <button class="h3d-prompt-chip" onclick="window.sendHologram3DCommand('เตาอาร์ครุ่นถ้ำ')">เตาอาร์ครุ่นถ้ำ</button>
            <button class="h3d-prompt-chip" onclick="window.sendHologram3DCommand('ประกอบกลับ')">ประกอบกลับ</button>
          </div>
        </section>
      </main>
    `;
    document.body.appendChild(modal);

    const cmdForm = document.getElementById("h3d-command-form");
    const sendBtn = document.getElementById("h3d-send-btn");
    if (cmdForm) {
      cmdForm.addEventListener("submit", (e) => {
        e.preventDefault();
        window.submitH3DInput();
      });
    }
    if (sendBtn) {
      sendBtn.addEventListener("click", (e) => {
        e.preventDefault();
        window.submitH3DInput();
      });
    }
  }

  function makeCanvasTexture(width, height, drawFn, repeatX = 1, repeatY = 1) {
    const c = document.createElement("canvas");
    c.width = width;
    c.height = height;
    const ctx = c.getContext("2d");
    drawFn(ctx, width, height);
    const tex = new THREE.CanvasTexture(c);
    if (repeatX > 1 || repeatY > 1) {
      tex.wrapS = THREE.RepeatWrapping;
      tex.wrapT = THREE.RepeatWrapping;
      tex.repeat.set(repeatX, repeatY);
    }
    tex.needsUpdate = true;
    return { tex, ctx, canvas: c };
  }

  function ensurePBRTextures() {
    if (pbrTextures) return pbrTextures;

    // 1. Anisotropic brushed metal bump/roughness map
    const brushed = makeCanvasTexture(
      256,
      256,
      (ctx, w, h) => {
        ctx.fillStyle = "#888888";
        ctx.fillRect(0, 0, w, h);
        for (let y = 0; y < h; y++) {
          const v = 115 + Math.floor(Math.random() * 55);
          ctx.fillStyle = `rgb(${v},${v},${v})`;
          ctx.fillRect(0, y, w, 1);
        }
        // Subtle machined panel seams
        ctx.strokeStyle = "#404040";
        ctx.lineWidth = 2;
        ctx.strokeRect(6, 6, w - 12, h - 12);
      },
      2,
      2
    ).tex;

    // 2. High-density PCB circuit traces & gold pads texture
    const pcb = makeCanvasTexture(512, 512, (ctx, w, h) => {
      ctx.fillStyle = "#090d14";
      ctx.fillRect(0, 0, w, h);

      // Fine copper traces under dark solder mask
      ctx.strokeStyle = "rgba(34, 211, 238, 0.14)";
      ctx.lineWidth = 1.5;
      for (let i = 0; i < 42; i++) {
        const x0 = (i * 37) % w;
        const y0 = (i * 53) % h;
        ctx.beginPath();
        ctx.moveTo(x0, y0);
        ctx.lineTo(x0 + 45, y0);
        ctx.lineTo(x0 + 75, y0 + 30);
        ctx.lineTo(x0 + 75, y0 + 85);
        ctx.stroke();
      }

      // Gold SMD pads & VRM solder points
      ctx.fillStyle = "#d97706";
      for (let i = 0; i < 90; i++) {
        const px = (i * 71 + 19) % (w - 20);
        const py = (i * 43 + 11) % (h - 20);
        ctx.fillRect(px, py, 4, 4);
      }

      // ROG Cyber-slash diagonal silkscreen lines
      ctx.strokeStyle = "rgba(56, 189, 248, 0.25)";
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(40, h - 40);
      ctx.lineTo(w - 40, 40);
      ctx.moveTo(85, h - 40);
      ctx.lineTo(w - 40, 85);
      ctx.stroke();
    }).tex;

    // 3. Carbon fiber twill weave texture
    const carbon = makeCanvasTexture(
      128,
      128,
      (ctx, w, h) => {
        ctx.fillStyle = "#141a23";
        ctx.fillRect(0, 0, w, h);
        const step = 16;
        for (let y = 0; y < h; y += step) {
          for (let x = 0; x < w; x += step) {
            const even = ((x + y) / step) % 2 === 0;
            ctx.fillStyle = even ? "#242f3d" : "#0e131a";
            ctx.fillRect(x, y, step / 2, step);
            ctx.fillStyle = even ? "#0e131a" : "#2b3848";
            ctx.fillRect(x + step / 2, y, step / 2, step);
          }
        }
      },
      6,
      6
    ).tex;

    // 4. Perforated hexagonal airflow mesh texture
    const meshPerf = makeCanvasTexture(
      128,
      128,
      (ctx, w, h) => {
        ctx.fillStyle = "#161e29";
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = "#04070a";
        const r = 4.2;
        for (let y = 8; y < h; y += 14) {
          const shift = (Math.floor(y / 14) % 2) * 7;
          for (let x = 8 + shift; x < w; x += 14) {
            ctx.beginPath();
            ctx.arc(x, y, r, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      },
      5,
      5
    ).tex;

    pbrTextures = { brushed, pcb, carbon, meshPerf };
    return pbrTextures;
  }

  // Creates a beveled/chamfered 3D box (like Blender Bevel Modifier) so edges catch specular light
  function createBeveledBoxGeo(w, h, d, bevel = 0.025, segments = 2) {
    const r = Math.min(bevel, w * 0.2, h * 0.2, d * 0.2);
    const iw = Math.max(0.01, w - r * 2);
    const ih = Math.max(0.01, h - r * 2);
    const id = Math.max(0.01, d - r * 2);
    const hw = iw / 2;
    const hh = ih / 2;

    const shape = new THREE.Shape();
    shape.moveTo(-hw, -hh);
    shape.lineTo(hw, -hh);
    shape.lineTo(hw, hh);
    shape.lineTo(-hw, hh);
    shape.closePath();

    const geo = new THREE.ExtrudeGeometry(shape, {
      depth: id,
      bevelEnabled: true,
      bevelSegments: segments,
      steps: 1,
      bevelSize: r,
      bevelThickness: r,
    });
    geo.center();
    return geo;
  }

  // Adds subtle CAD architectural edge highlight lines (Blender Viewport Cavity/Ridge effect)
  function addBevelEdgeHighlight(mesh, colorHex = 0x94a3b8, opacity = 0.22, thresholdAngle = 28) {
    try {
      const edges = new THREE.EdgesGeometry(mesh.geometry, thresholdAngle);
      const line = new THREE.LineSegments(
        edges,
        new THREE.LineBasicMaterial({
          color: colorHex,
          transparent: true,
          opacity,
        })
      );
      line.userData.isEdgeHighlight = true;
      mesh.add(line);
    } catch (_) {}
  }

  // Bakes a studio HDRI softbox environment map via PMREMGenerator (Blender Cycles/Eevee studio look)
  function buildStudioEnvironmentMap(webGLRenderer) {
    if (typeof THREE.PMREMGenerator !== "function") return null;
    try {
      const pmrem = new THREE.PMREMGenerator(webGLRenderer);
      pmrem.compileCubemapShader();

      const envScene = new THREE.Scene();
      envScene.background = new THREE.Color(0x060b10);

      const panelGeo = new THREE.PlaneGeometry(12, 12);

      // Top overhead softbox
      const topSoftbox = new THREE.Mesh(panelGeo, new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }));
      topSoftbox.position.set(0, 10, 0);
      topSoftbox.rotation.x = Math.PI / 2;
      envScene.add(topSoftbox);

      // Front-left cyan rim diffuser
      const leftSoftbox = new THREE.Mesh(panelGeo, new THREE.MeshBasicMaterial({ color: 0x38bdf8, side: THREE.DoubleSide }));
      leftSoftbox.position.set(-10, 3, 6);
      leftSoftbox.lookAt(0, 0, 0);
      envScene.add(leftSoftbox);

      // Front-right warm key softbox
      const rightSoftbox = new THREE.Mesh(panelGeo, new THREE.MeshBasicMaterial({ color: 0xffedd5, side: THREE.DoubleSide }));
      rightSoftbox.position.set(10, 4, 7);
      rightSoftbox.lookAt(0, 0, 0);
      envScene.add(rightSoftbox);

      // Rear-right warm orange kicker
      const backSoftbox = new THREE.Mesh(panelGeo, new THREE.MeshBasicMaterial({ color: 0xf97316, side: THREE.DoubleSide }));
      backSoftbox.position.set(8, -2, -9);
      backSoftbox.lookAt(0, 0, 0);
      envScene.add(backSoftbox);

      // Cool studio floor bounce
      const floorBounce = new THREE.Mesh(panelGeo, new THREE.MeshBasicMaterial({ color: 0x0f293a, side: THREE.DoubleSide }));
      floorBounce.position.set(0, -9, 0);
      floorBounce.rotation.x = -Math.PI / 2;
      envScene.add(floorBounce);

      const rt = pmrem.fromScene(envScene, 0.04);
      pmrem.dispose();
      return rt.texture;
    } catch (e) {
      console.warn("[Hologram3D] PMREM environment fallback:", e);
      return null;
    }
  }

  function buildStudioTurntable() {
    const grp = new THREE.Group();
    const { tex } = makeCanvasTexture(512, 512, (ctx, w, h) => {
      ctx.clearRect(0, 0, w, h);
      const cx = w / 2;
      const cy = h / 2;

      // Soft radial dark reflection base
      const grad = ctx.createRadialGradient(cx, cy, 10, cx, cy, 248);
      grad.addColorStop(0, "rgba(14, 165, 233, 0.16)");
      grad.addColorStop(0.55, "rgba(16, 185, 129, 0.08)");
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(cx, cy, 248, 0, Math.PI * 2);
      ctx.fill();

      // Concentric precision CAD rings
      ctx.strokeStyle = "rgba(56, 189, 248, 0.32)";
      ctx.lineWidth = 1.5;
      [110, 175, 225, 240].forEach((r) => {
        ctx.beginPath();
        ctx.arc(cx, cy, r, 0, Math.PI * 2);
        ctx.stroke();
      });

      // Degree tick marks around outer ring
      ctx.strokeStyle = "rgba(0, 255, 157, 0.42)";
      for (let deg = 0; deg < 360; deg += 5) {
        const rad = (deg * Math.PI) / 180;
        const r1 = deg % 30 === 0 ? 212 : 220;
        const r2 = 225;
        ctx.lineWidth = deg % 30 === 0 ? 2 : 1;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(rad) * r1, cy + Math.sin(rad) * r1);
        ctx.lineTo(cx + Math.cos(rad) * r2, cy + Math.sin(rad) * r2);
        ctx.stroke();
      }
    });

    const disc = new THREE.Mesh(
      new THREE.PlaneGeometry(5.6, 5.6),
      new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false })
    );
    disc.rotation.x = -Math.PI / 2;
    disc.position.y = -1.72;
    grp.add(disc);
    return grp;
  }

  function drawAioLcd(tempC, isPower) {
    if (!aioLcdCtx || !aioLcdTex) return;
    if (lastLcdTemp === tempC && aioLcdTex._lastPower === isPower) return;
    lastLcdTemp = tempC;
    aioLcdTex._lastPower = isPower;
    const ctx = aioLcdCtx;
    const w = 512;
    const h = 512;
    ctx.clearRect(0, 0, w, h);

    // Deep OLED circular face with radial vignette
    const bgGrad = ctx.createRadialGradient(256, 256, 30, 256, 256, 246);
    bgGrad.addColorStop(0, "#0b1522");
    bgGrad.addColorStop(0.75, "#05080e");
    bgGrad.addColorStop(1, "#020305");
    ctx.fillStyle = bgGrad;
    ctx.beginPath();
    ctx.arc(256, 256, 246, 0, Math.PI * 2);
    ctx.fill();

    // Outer infinity-mirror tick marks
    for (let i = 0; i < 48; i++) {
      const a = (i / 48) * Math.PI * 2;
      ctx.strokeStyle = i % 4 === 0 ? "rgba(56,189,248,0.45)" : "rgba(255,255,255,0.12)";
      ctx.lineWidth = i % 4 === 0 ? 3 : 1.5;
      ctx.beginPath();
      ctx.moveTo(256 + Math.cos(a) * 218, 256 + Math.sin(a) * 218);
      ctx.lineTo(256 + Math.cos(a) * 232, 256 + Math.sin(a) * 232);
      ctx.stroke();
    }

    // Glowing arc gauge track
    const ringColor = tempC >= 65 ? "#ff5226" : tempC >= 50 ? "#fbbf24" : "#22d3ee";
    ctx.strokeStyle = "rgba(255,255,255,0.1)";
    ctx.lineWidth = 24;
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.arc(256, 256, 188, Math.PI * 0.75, Math.PI * 2.25);
    ctx.stroke();

    const pct = Math.min(1, Math.max(0.15, (tempC - 20) / 70));
    ctx.strokeStyle = ringColor;
    ctx.lineWidth = 24;
    ctx.beginPath();
    ctx.arc(256, 256, 188, Math.PI * 0.75, Math.PI * (0.75 + 1.5 * pct));
    ctx.stroke();

    // Top small header
    ctx.fillStyle = "#38bdf8";
    ctx.font = "bold 24px monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("KRAKEN ELITE", 256, 128);

    // Big temperature number
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 138px sans-serif";
    ctx.fillText(`${tempC}°`, 264, 240);

    // Subtitle & RPM
    ctx.fillStyle = isPower ? "#ff8659" : "#94a3b8";
    ctx.font = "bold 36px monospace";
    ctx.fillText(isPower ? "CPU · 100%" : "CPU · LIQUID", 256, 344);

    ctx.fillStyle = "#64748b";
    ctx.font = "600 22px monospace";
    ctx.fillText(isPower ? "2,800 RPM" : "1,240 RPM", 256, 392);

    aioLcdTex.needsUpdate = true;
  }

  function initThreeScene() {
    if (renderer) return true;
    const container = document.getElementById("h3d-webgl-container");
    if (!container || typeof THREE === "undefined") {
      return false;
    }

    const rawW = container.clientWidth || window.innerWidth || 1280;
    const rawH = container.clientHeight || (window.innerHeight ? window.innerHeight - 53 : 767);
    const w = rawW < 300 ? 1280 : rawW;
    const h = rawH < 200 ? 767 : rawH;

    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(38, w / Math.max(1, h), 0.1, 100);
    // 3/4 Blender hero camera angle showcasing depth, glass panels, and internal components
    camera.position.set(1.75, 0.75, 5.75);

    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    } catch (e) {
      console.warn("[Hologram3D] WebGLRenderer unavailable:", e);
      return false;
    }
    renderer.setSize(w, h);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = THREE.sRGBEncoding;
    if (THREE.ACESFilmicToneMapping !== undefined) {
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.22;
    }
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.physicallyCorrectLights = true;

    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    // Bake and attach Studio HDRI Environment Reflections
    const envTex = buildStudioEnvironmentMap(renderer);
    if (envTex) {
      scene.environment = envTex;
    }
    ensurePBRTextures();

    if (typeof THREE.OrbitControls === "function") {
      controls = new THREE.OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      controls.dampingFactor = 0.06;
      controls.maxDistance = 12;
      controls.minDistance = 2.4;
      controls.target.set(-0.1, 0.0, 0.0);
      controls.update();
    }

    raycaster = new THREE.Raycaster();
    pointerVec = new THREE.Vector2();

    // Multi-point Blender Cycles Studio Lighting Rig (High-contrast key + rim + moody ambient)
    const hemiLight = new THREE.HemisphereLight(0xdbeafe, 0x060b10, 0.92);
    scene.add(hemiLight);

    const keyLight = new THREE.DirectionalLight(0xfff5e6, 3.6);
    keyLight.position.set(5.5, 8.0, 6.5);
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.width = 1024;
    keyLight.shadow.mapSize.height = 1024;
    keyLight.shadow.bias = -0.0005;
    scene.add(keyLight);

    const fillCyan = new THREE.DirectionalLight(0x38bdf8, 1.15);
    fillCyan.position.set(-6.0, 3.0, 4.5);
    scene.add(fillCyan);

    const rimEmerald = new THREE.PointLight(0x00ff9d, 2.2, 18);
    rimEmerald.position.set(-4.5, 4.2, -4.5);
    scene.add(rimEmerald);

    const rimWarm = new THREE.PointLight(0xff7849, 2.6, 16);
    rimWarm.position.set(4.8, -2.2, 4.0);
    scene.add(rimWarm);

    turntableGroup = buildStudioTurntable();
    scene.add(turntableGroup);

    modelRootGroup = new THREE.Group();
    scene.add(modelRootGroup);

    airflowGroup = new THREE.Group();
    scene.add(airflowGroup);

    handGroup = buildHolographicHand3D();
    scene.add(handGroup);

    // Interactive pointer tracking for 3D Hand + component picking
    const domEl = renderer.domElement;
    domEl.addEventListener("pointermove", (ev) => {
      const rect = domEl.getBoundingClientRect();
      handPointerNDC.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      handPointerNDC.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      pointerVec.x = handPointerNDC.x;
      pointerVec.y = handPointerNDC.y;
    });

    domEl.addEventListener("pointerdown", () => {
      handIsDragging = true;
      handPinchAmount = 1;
    });

    domEl.addEventListener("pointerup", (ev) => {
      handIsDragging = false;
      handPinchAmount = 0;
      const rect = domEl.getBoundingClientRect();
      pointerVec.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      pointerVec.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      pickComponentAtPointer();
    });

    window.addEventListener("resize", handleResize);
    return true;
  }

  function handleResize() {
    if (!renderer || !camera) return;
    const container = document.getElementById("h3d-webgl-container");
    if (!container) return;
    const rawW = container.clientWidth || window.innerWidth || 1280;
    const rawH = container.clientHeight || (window.innerHeight ? window.innerHeight - 53 : 767);
    const w = rawW < 300 ? 1280 : rawW;
    const h = rawH < 200 ? 767 : rawH;
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  }

  function pickComponentAtPointer() {
    if (!raycaster || !camera || !modelRootGroup) return;
    raycaster.setFromCamera(pointerVec, camera);
    const meshes = [];
    Object.values(componentEntries).forEach((entry) => {
      entry.meshes.forEach((m) => meshes.push(m));
    });
    const hits = raycaster.intersectObjects(meshes, false);
    if (hits.length > 0) {
      let cur = hits[0].object;
      while (cur && !cur.userData.componentId) {
        cur = cur.parent;
      }
      if (cur && cur.userData.componentId) {
        window.sendHologram3DCommand(cur.userData.componentId);
      }
    }
  }

  function registerComponentMeshTree(compSpec, group, basePos) {
    const originalMats = new Map();
    const xrayMats = new Map();
    const heatMats = new Map();
    const meshes = [];
    const xrayEdgeLines = [];
    const sprites = [];

    group.position.set(basePos[0], basePos[1], basePos[2]);
    group.traverse((obj) => {
      obj.userData.componentId = compSpec.id;
      if (obj.isSprite) sprites.push(obj);
      if (obj.isMesh && obj.material) {
        obj.castShadow = true;
        obj.receiveShadow = true;
        meshes.push(obj);
        originalMats.set(obj.uuid, obj.material);

        // Dual-pass Blender X-Ray Ghost Shader: translucent physical emerald glass + architectural edge lines
        const holoMat = new THREE.MeshPhysicalMaterial({
          color: 0x053b28,
          emissive: 0x00ff88,
          emissiveIntensity: 0.25,
          metalness: 0.35,
          roughness: 0.15,
          transparent: true,
          opacity: 0.18,
          depthWrite: false,
        });
        xrayMats.set(obj.uuid, holoMat);

        // Add dedicated X-ray CAD edge overlay so intricate fins, blades & chamfers shine in X-Ray mode
        try {
          if (obj.geometry.userData && obj.geometry.userData.noEdges) throw new Error("skip-edges");
          const edgeGeo = new THREE.EdgesGeometry(obj.geometry, 24);
          const edgeLine = new THREE.LineSegments(
            edgeGeo,
            new THREE.LineBasicMaterial({
              color: 0x00ff9d,
              transparent: true,
              opacity: 0.52,
            })
          );
          edgeLine.visible = false;
          edgeLine.userData.isXrayOutline = true;
          obj.add(edgeLine);
          xrayEdgeLines.push(edgeLine);
        } catch (_) {}

        const isHot = compSpec.load_temp_c >= 68;
        const origMat = obj.material;
        const heatMat = new THREE.MeshPhysicalMaterial({
          color: isHot ? 0xff5a1f : 0x0ea5e9,
          emissive: isHot ? 0xff2e00 : 0x0284c7,
          emissiveIntensity: isHot ? 0.62 : 0.28,
          metalness: 0.72,
          roughness: 0.22,
          clearcoat: 0.65,
          clearcoatRoughness: 0.15,
          bumpMap: origMat.bumpMap || null,
          bumpScale: origMat.bumpScale || 0.008,
          map: origMat.map || null,
          transparent: true,
          opacity: 0.96,
        });
        heatMats.set(obj.uuid, heatMat);
      }
    });

    modelRootGroup.add(group);
    componentEntries[compSpec.id] = {
      spec: compSpec,
      group,
      basePos: new THREE.Vector3(basePos[0], basePos[1], basePos[2]),
      explodeVec: new THREE.Vector3(...(compSpec.explode_vector || [0, 0, 1])),
      originalMats,
      xrayMats,
      heatMats,
      meshes,
      xrayEdgeLines,
      sprites,
    };
  }

  // Builds a high-detail Blender-grade axial cooling fan with chamfered frame, halo LED ring, hub cap & swept airfoil blades
  function createDetailedFanUnit(radius, bladeCount, ringColor, bladeColor, withFrameBox = false) {
    const texs = ensurePBRTextures();
    const grp = new THREE.Group();

    if (withFrameBox) {
      const boxSize = radius * 2.12;
      const housing = new THREE.Mesh(
        createBeveledBoxGeo(boxSize, boxSize, 0.14, 0.025, 2),
        new THREE.MeshStandardMaterial({
          color: 0x131922,
          metalness: 0.65,
          roughness: 0.35,
          bumpMap: texs.brushed,
          bumpScale: 0.004,
        })
      );
      grp.add(housing);

      // 4 Metallic corner screws
      const screwGeo = new THREE.CylinderGeometry(0.028, 0.028, 0.16, 10);
      const screwMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.95, roughness: 0.15 });
      const off = radius * 0.86;
      [
        [-off, -off],
        [off, -off],
        [-off, off],
        [off, off],
      ].forEach(([sx, sy]) => {
        const s = new THREE.Mesh(screwGeo, screwMat);
        s.rotation.x = Math.PI / 2;
        s.position.set(sx, sy, 0);
        grp.add(s);
      });
    }

    // Dual concentric RGB Halo Rings
    const outerHalo = new THREE.Mesh(
      new THREE.TorusGeometry(radius, 0.036, 16, 48),
      new THREE.MeshStandardMaterial({
        color: 0x1e293b,
        emissive: ringColor,
        emissiveIntensity: 0.95,
        metalness: 0.8,
        roughness: 0.2,
      })
    );
    grp.add(outerHalo);

    const innerHalo = new THREE.Mesh(
      new THREE.TorusGeometry(radius * 0.93, 0.015, 12, 48),
      new THREE.MeshBasicMaterial({ color: ringColor })
    );
    innerHalo.position.z = 0.02;
    grp.add(innerHalo);

    const rotor = new THREE.Group();
    const hub = new THREE.Mesh(
      new THREE.CylinderGeometry(radius * 0.27, radius * 0.27, 0.1, 24),
      new THREE.MeshPhysicalMaterial({
        color: 0x1e293b,
        metalness: 0.92,
        roughness: 0.16,
        clearcoat: 0.8,
        bumpMap: texs.brushed,
        bumpScale: 0.005,
      })
    );
    hub.rotation.x = Math.PI / 2;
    rotor.add(hub);

    // Metallic concentric center ring on fan hub
    const hubCap = new THREE.Mesh(
      new THREE.RingGeometry(radius * 0.12, radius * 0.19, 24),
      new THREE.MeshBasicMaterial({ color: ringColor, side: THREE.DoubleSide })
    );
    hubCap.position.z = 0.055;
    rotor.add(hubCap);

    // Swept 3D airfoil fan blades
    const bladeGeo = createBeveledBoxGeo(radius * 0.68, 0.024, radius * 0.22, 0.006, 1);
    const bladeMat = new THREE.MeshPhysicalMaterial({
      color: bladeColor,
      emissive: ringColor,
      emissiveIntensity: 0.18,
      metalness: 0.65,
      roughness: 0.25,
      clearcoat: 0.5,
    });
    for (let i = 0; i < bladeCount; i++) {
      const pivot = new THREE.Group();
      const b = new THREE.Mesh(bladeGeo, bladeMat);
      b.position.x = radius * 0.52;
      b.rotation.x = 0.48;
      b.rotation.y = 0.12;
      pivot.add(b);
      pivot.rotation.z = (i / bladeCount) * Math.PI * 2;
      rotor.add(pivot);
    }
    grp.add(rotor);
    rotatingNodes.push({ mesh: rotor, axis: "z", speedFactor: 1.0 });
    return grp;
  }

  function buildGamingPC3D(modelSpec) {
    const byId = Object.fromEntries(modelSpec.components.map((c) => [c.id, c]));
    const texs = ensurePBRTextures();

    // 1. NZXT H9 Flow Dual-Chamber Panoramic Chassis
    {
      const g = new THREE.Group();
      const chassisMat = new THREE.MeshPhysicalMaterial({
        color: 0x141b24,
        metalness: 0.82,
        roughness: 0.28,
        clearcoat: 0.35,
        bumpMap: texs.brushed,
        bumpScale: 0.006,
      });
      const meshPanelMat = new THREE.MeshStandardMaterial({
        color: 0x1a2330,
        metalness: 0.75,
        roughness: 0.42,
        map: texs.meshPerf,
        bumpMap: texs.meshPerf,
        bumpScale: 0.012,
      });
      const glassMat = new THREE.MeshPhysicalMaterial({
        color: 0xa5f3fc,
        transparent: true,
        opacity: 0.15,
        roughness: 0.05,
        metalness: 0.1,
        clearcoat: 1.0,
        clearcoatRoughness: 0.04,
      });

      // Beveled Top & Bottom Chassis Deck
      const bottomDeck = new THREE.Mesh(createBeveledBoxGeo(3.64, 0.15, 1.96, 0.03, 2), chassisMat);
      bottomDeck.position.y = -1.52;
      addBevelEdgeHighlight(bottomDeck, 0x38bdf8, 0.22);
      g.add(bottomDeck);

      const topDeck = new THREE.Mesh(createBeveledBoxGeo(3.64, 0.14, 1.96, 0.03, 2), meshPanelMat);
      topDeck.position.y = 1.56;
      addBevelEdgeHighlight(topDeck, 0x38bdf8, 0.22);
      g.add(topDeck);

      // 4 Machined aluminum case feet with rubber rings
      const footGeo = new THREE.CylinderGeometry(0.14, 0.16, 0.14, 20);
      const footMat = new THREE.MeshStandardMaterial({ color: 0x0b0f15, metalness: 0.9, roughness: 0.2 });
      [
        [-1.55, -1.65, -0.75],
        [1.55, -1.65, -0.75],
        [-1.55, -1.65, 0.75],
        [1.55, -1.65, 0.75],
      ].forEach(([fx, fy, fz]) => {
        const ft = new THREE.Mesh(footGeo, footMat);
        ft.position.set(fx, fy, fz);
        g.add(ft);
      });

      // Structural Rear & Right Pillars + Inner Dual-Chamber Motherboard Tray
      const leftRearPillar = new THREE.Mesh(createBeveledBoxGeo(0.16, 3.1, 1.94, 0.02, 2), chassisMat);
      leftRearPillar.position.x = -1.74;
      addBevelEdgeHighlight(leftRearPillar, 0x64748b, 0.25);
      g.add(leftRearPillar);

      const rightPillar = new THREE.Mesh(createBeveledBoxGeo(0.14, 3.1, 1.94, 0.02, 2), chassisMat);
      rightPillar.position.x = 1.74;
      addBevelEdgeHighlight(rightPillar, 0x64748b, 0.25);
      g.add(rightPillar);

      // Inner motherboard partition wall with cable routing grommets
      const mbTray = new THREE.Mesh(createBeveledBoxGeo(3.38, 2.95, 0.06, 0.015, 1), chassisMat);
      mbTray.position.set(0, 0.02, -0.56);
      g.add(mbTray);

      // Rubber cable management grommets on motherboard tray
      const grommetMat = new THREE.MeshStandardMaterial({ color: 0x090c10, roughness: 0.8, metalness: 0.1 });
      for (let i = -1; i <= 1; i++) {
        const gr = new THREE.Mesh(createBeveledBoxGeo(0.18, 0.58, 0.09, 0.02, 1), grommetMat);
        gr.position.set(0.68, i * 0.72, -0.54);
        g.add(gr);
      }

      // Panoramic Front Tempered Glass with beveled seam & 4 thumbscrews
      const frontGlass = new THREE.Mesh(createBeveledBoxGeo(3.38, 2.96, 0.04, 0.01, 1), glassMat);
      frontGlass.position.z = 0.95;
      addBevelEdgeHighlight(frontGlass, 0x7dd3fc, 0.35);
      g.add(frontGlass);

      // NZXT CNC Anodized Top Badge Plate
      const { tex: badgeTex } = makeCanvasTexture(256, 64, (ctx) => {
        ctx.fillStyle = "#0b1118";
        ctx.fillRect(0, 0, 256, 64);
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 3;
        ctx.strokeRect(4, 4, 248, 56);
        ctx.fillStyle = "#f8fafc";
        ctx.font = "bold 34px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("N Z X T · H9", 128, 33);
      });
      const badgePlate = new THREE.Mesh(
        createBeveledBoxGeo(0.84, 0.2, 0.04, 0.01, 1),
        new THREE.MeshBasicMaterial({ map: badgeTex })
      );
      badgePlate.position.set(-1.12, 1.56, 0.98);
      g.add(badgePlate);

      registerComponentMeshTree(byId.case_frame, g, [0, 0, 0]);
    }

    // 2. ROG STRIX Z890 Motherboard (Circuit PCB, Steel PCIe Armor, Socket, Capacitors, Q-Code LED, 24-Pin Cable)
    {
      const g = new THREE.Group();
      const pcbMat = new THREE.MeshPhysicalMaterial({
        color: 0x0e1520,
        map: texs.pcb,
        bumpMap: texs.pcb,
        bumpScale: 0.008,
        metalness: 0.55,
        roughness: 0.32,
        clearcoat: 0.45,
      });
      const pcb = new THREE.Mesh(createBeveledBoxGeo(1.94, 2.16, 0.08, 0.015, 2), pcbMat);
      addBevelEdgeHighlight(pcb, 0x38bdf8, 0.24);
      g.add(pcb);

      // LGA 1851 Metallic CPU Socket Retention Frame
      const socketFrame = new THREE.Mesh(
        createBeveledBoxGeo(0.54, 0.54, 0.06, 0.012, 1),
        new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.92, roughness: 0.18 })
      );
      socketFrame.position.set(0.1, 0.37, 0.05);
      g.add(socketFrame);

      // ROG STRIX Rear I/O Armor Shroud with backlit Cyber-Logo
      const { tex: strixTex } = makeCanvasTexture(256, 512, (ctx) => {
        ctx.fillStyle = "#121a26";
        ctx.fillRect(0, 0, 256, 512);
        // RGB cyber slash
        const grad = ctx.createLinearGradient(0, 0, 256, 512);
        grad.addColorStop(0, "#00ff9d");
        grad.addColorStop(0.5, "#22d3ee");
        grad.addColorStop(1, "#a855f7");
        ctx.strokeStyle = grad;
        ctx.lineWidth = 10;
        ctx.beginPath();
        ctx.moveTo(30, 120);
        ctx.lineTo(226, 40);
        ctx.moveTo(30, 160);
        ctx.lineTo(226, 80);
        ctx.stroke();

        ctx.fillStyle = "#f8fafc";
        ctx.font = "bold 34px monospace";
        ctx.textAlign = "center";
        ctx.fillText("ROG STRIX", 128, 280);
        ctx.fillStyle = "#38bdf8";
        ctx.font = "bold 26px monospace";
        ctx.fillText("Z890-E", 128, 326);
      });
      const ioArmor = new THREE.Mesh(
        createBeveledBoxGeo(0.46, 0.94, 0.15, 0.02, 2),
        new THREE.MeshPhysicalMaterial({
          map: strixTex,
          metalness: 0.78,
          roughness: 0.24,
          clearcoat: 0.6,
        })
      );
      ioArmor.position.set(-0.68, 0.45, 0.09);
      addBevelEdgeHighlight(ioArmor, 0x38bdf8, 0.3);
      g.add(ioArmor);

      // Z890 Chipset Lower-Right Brushed Aluminum Heatsink
      const chipsetSink = new THREE.Mesh(
        createBeveledBoxGeo(0.68, 0.56, 0.11, 0.018, 2),
        new THREE.MeshPhysicalMaterial({
          color: 0x1e293b,
          metalness: 0.88,
          roughness: 0.22,
          bumpMap: texs.brushed,
          bumpScale: 0.006,
        })
      );
      chipsetSink.position.set(0.45, -0.56, 0.07);
      addBevelEdgeHighlight(chipsetSink, 0x00ff9d, 0.3);
      g.add(chipsetSink);

      // 3 Steel-Reinforced PCIe Gen 5.0 x16 Slots
      const slotMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.95, roughness: 0.15 });
      [-0.22, -0.52, -0.82].forEach((sy) => {
        const slot = new THREE.Mesh(createBeveledBoxGeo(1.05, 0.06, 0.07, 0.008, 1), slotMat);
        slot.position.set(-0.18, sy, 0.05);
        g.add(slot);
      });

      // Audio Capacitor Row & CMOS Battery
      const capGeo = new THREE.CylinderGeometry(0.032, 0.032, 0.08, 14);
      const capMat = new THREE.MeshStandardMaterial({ color: 0xfbbf24, metalness: 0.9, roughness: 0.15 });
      for (let i = 0; i < 6; i++) {
        const cap = new THREE.Mesh(capGeo, capMat);
        cap.rotation.x = Math.PI / 2;
        cap.position.set(-0.84, -0.25 - i * 0.12, 0.06);
        g.add(cap);
      }

      // Q-Code Digital Diagnostic Display ("A0")
      const { tex: qcodeTex } = makeCanvasTexture(128, 64, (ctx) => {
        ctx.fillStyle = "#05070a";
        ctx.fillRect(0, 0, 128, 64);
        ctx.strokeStyle = "#334155";
        ctx.lineWidth = 4;
        ctx.strokeRect(2, 2, 124, 60);
        ctx.fillStyle = "#00ff9d";
        ctx.font = "bold 42px monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("A0", 64, 34);
      });
      const qcodeBox = new THREE.Mesh(
        new THREE.BoxGeometry(0.22, 0.11, 0.06),
        new THREE.MeshBasicMaterial({ map: qcodeTex })
      );
      qcodeBox.position.set(0.75, 0.88, 0.06);
      g.add(qcodeBox);

      // Braided 24-Pin ATX Power Cable curving into motherboard tray
      const atxCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.88, 0.25, 0.08),
        new THREE.Vector3(1.12, 0.25, 0.16),
        new THREE.Vector3(1.15, 0.25, -0.14),
      ]);
      const atxCable = new THREE.Mesh(
        new THREE.TubeGeometry(atxCurve, 16, 0.065, 10, false),
        new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6, metalness: 0.25 })
      );
      g.add(atxCable);

      registerComponentMeshTree(byId.motherboard, g, [-0.45, 0.08, -0.45]);
    }

    // 3. Top 360mm Dual-Fin Radiator (Corrugated Fin Array + End Tanks + Brass Fittings + 3 Halo Fans)
    {
      const g = new THREE.Group();
      const frameMat = new THREE.MeshPhysicalMaterial({
        color: 0x161f2c,
        metalness: 0.85,
        roughness: 0.24,
        bumpMap: texs.brushed,
        bumpScale: 0.005,
      });

      const radOuter = new THREE.Mesh(createBeveledBoxGeo(2.82, 0.24, 0.94, 0.025, 2), frameMat);
      addBevelEdgeHighlight(radOuter, 0x38bdf8, 0.25);
      g.add(radOuter);

      // 34 Exposed Aluminum Radiator Cooling Fins
      const finMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.9, roughness: 0.22 });
      const finGeo = new THREE.BoxGeometry(0.018, 0.26, 0.84);
      for (let i = -16; i <= 16; i++) {
        const fin = new THREE.Mesh(finGeo, finMat);
        fin.position.x = i * 0.075;
        g.add(fin);
      }

      // 3 Halo-RGB Static Pressure Fans mounted below radiator
      for (let i = -1; i <= 1; i++) {
        const f = createDetailedFanUnit(0.37, 9, 0x38bdf8, 0x1e293b, true);
        f.rotation.x = Math.PI / 2;
        f.position.set(i * 0.86, -0.17, 0);
        g.add(f);
      }
      registerComponentMeshTree(byId.top_radiator, g, [-0.1, 1.32, 0]);
    }

    // 4. NZXT Kraken Elite AIO Liquid Cooler Pump with Clearcoat Glass LCD + Braided Sleeved Tubes + Comb Clips
    {
      const g = new THREE.Group();
      const lcd = makeCanvasTexture(512, 512, () => {});
      aioLcdTex = lcd.tex;
      aioLcdCtx = lcd.ctx;
      drawAioLcd(36, false);

      // Copper cold plate base
      const coldPlate = new THREE.Mesh(
        new THREE.CylinderGeometry(0.28, 0.3, 0.05, 32),
        new THREE.MeshStandardMaterial({ color: 0xd97706, metalness: 0.95, roughness: 0.15 })
      );
      coldPlate.rotation.x = Math.PI / 2;
      coldPlate.position.z = -0.11;
      g.add(coldPlate);

      // Chamfered CNC Aluminum Pump Body
      const pumpBody = new THREE.Mesh(
        new THREE.CylinderGeometry(0.36, 0.38, 0.22, 48),
        new THREE.MeshPhysicalMaterial({
          color: 0x111824,
          metalness: 0.88,
          roughness: 0.2,
          clearcoat: 0.65,
          bumpMap: texs.brushed,
          bumpScale: 0.005,
        })
      );
      pumpBody.rotation.x = Math.PI / 2;
      g.add(pumpBody);

      // Glowing Cyan Infinity-Mirror Bezel Ring
      const bezelRing = new THREE.Mesh(
        new THREE.TorusGeometry(0.34, 0.022, 16, 48),
        new THREE.MeshStandardMaterial({
          color: 0x22d3ee,
          emissive: 0x00e5ff,
          emissiveIntensity: 1.15,
          metalness: 0.8,
          roughness: 0.15,
        })
      );
      bezelRing.position.z = 0.11;
      g.add(bezelRing);

      // High-res OLED LCD screen face
      const lcdFace = new THREE.Mesh(
        new THREE.CircleGeometry(0.325, 48),
        new THREE.MeshBasicMaterial({ map: aioLcdTex })
      );
      lcdFace.position.z = 0.118;
      g.add(lcdFace);

      // Knurled 90° Rotary Metallic Fittings
      const fittingMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.95, roughness: 0.18 });
      [0.09, -0.07].forEach((fy) => {
        const fit = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.052, 0.14, 16), fittingMat);
        fit.rotation.z = Math.PI / 2;
        fit.position.set(0.35, fy, 0.02);
        g.add(fit);
      });

      // Braided liquid coolant hoses curving up to radiator + metallic tube comb clamp
      const tubeMat = new THREE.MeshPhysicalMaterial({
        color: 0x1e293b,
        roughness: 0.45,
        metalness: 0.45,
        bumpMap: texs.carbon,
        bumpScale: 0.01,
      });
      const curve1 = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.36, 0.09, 0.03),
        new THREE.Vector3(0.7, 0.42, 0.28),
        new THREE.Vector3(0.78, 0.9, 0.06),
      ]);
      const curve2 = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.36, -0.07, 0.03),
        new THREE.Vector3(0.82, 0.3, 0.32),
        new THREE.Vector3(0.96, 0.9, 0.03),
      ]);
      g.add(new THREE.Mesh(new THREE.TubeGeometry(curve1, 28, 0.045, 12, false), tubeMat));
      g.add(new THREE.Mesh(new THREE.TubeGeometry(curve2, 28, 0.045, 12, false), tubeMat));

      // CNC Tube Comb holding both hoses parallel
      const tubeComb = new THREE.Mesh(createBeveledBoxGeo(0.24, 0.09, 0.12, 0.015, 1), fittingMat);
      tubeComb.position.set(0.76, 0.42, 0.29);
      tubeComb.rotation.z = -0.35;
      g.add(tubeComb);

      registerComponentMeshTree(byId.cpu_cooler, g, [-0.35, 0.45, -0.25]);
    }

    // 5. Quad DDR5-6400 Trident-Style RGB Memory Kit (4x16GB)
    {
      const g = new THREE.Group();
      const spreaderMat = new THREE.MeshPhysicalMaterial({
        color: 0x1e293b,
        metalness: 0.9,
        roughness: 0.18,
        clearcoat: 0.6,
        bumpMap: texs.brushed,
        bumpScale: 0.004,
      });
      const rgbMat = new THREE.MeshStandardMaterial({
        color: 0x38bdf8,
        emissive: 0x00e5ff,
        emissiveIntensity: 1.35,
        roughness: 0.1,
      });
      const latchMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.9, roughness: 0.2 });

      for (let i = 0; i < 4; i++) {
        const xPos = i * 0.1;
        const stick = new THREE.Mesh(createBeveledBoxGeo(0.052, 0.74, 0.16, 0.008, 1), spreaderMat);
        stick.position.x = xPos;
        addBevelEdgeHighlight(stick, 0x38bdf8, 0.25);
        g.add(stick);

        // Crystalline RGB Top Lightbar
        const lightBar = new THREE.Mesh(createBeveledBoxGeo(0.036, 0.72, 0.048, 0.006, 1), rgbMat);
        lightBar.position.set(xPos, 0, 0.088);
        g.add(lightBar);

        // Top & Bottom DIMM Slot Retention Latches
        const topLatch = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.05, 0.18), latchMat);
        topLatch.position.set(xPos, 0.4, 0);
        g.add(topLatch);
        const botLatch = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.05, 0.18), latchMat);
        botLatch.position.set(xPos, -0.4, 0);
        g.add(botLatch);
      }
      registerComponentMeshTree(byId.ram_modules, g, [0.18, 0.46, -0.3]);
    }

    // 6. NVIDIA GeForce RTX 5090 Founders Edition (Die-Cast Frame, 36 Fin Array, Copper Heatpipes, Hourglass X Spine, Dual 11-Blade Fans)
    {
      const g = new THREE.Group();

      // Gunmetal Die-Cast Outer Perimeter Frame
      const frameMat = new THREE.MeshPhysicalMaterial({
        color: 0x283240,
        metalness: 0.9,
        roughness: 0.2,
        clearcoat: 0.55,
        bumpMap: texs.brushed,
        bumpScale: 0.006,
      });
      const mainShroud = new THREE.Mesh(createBeveledBoxGeo(2.04, 0.82, 0.36, 0.035, 3), frameMat);
      addBevelEdgeHighlight(mainShroud, 0xe2e8f0, 0.32);
      g.add(mainShroud);

      // Exposed High-Density Aluminum Fin-Stack (32 vertical fins visible along top/front/flow-through)
      const finMat = new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.95, roughness: 0.18 });
      const finGeo = new THREE.BoxGeometry(0.016, 0.85, 0.39);
      for (let i = -15; i <= 15; i++) {
        if (Math.abs(i) < 3) continue; // Center badge area
        const fin = new THREE.Mesh(finGeo, finMat);
        fin.position.x = i * 0.058;
        g.add(fin);
      }

      // 4 Exposed Copper Heatpipes running horizontally across top & bottom of fin array
      const copperMat = new THREE.MeshStandardMaterial({ color: 0xea580c, metalness: 0.95, roughness: 0.15 });
      [0.32, 0.22, -0.22, -0.32].forEach((hy) => {
        const pipe = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.024, 1.92, 14), copperMat);
        pipe.rotation.z = Math.PI / 2;
        pipe.position.set(0, hy, 0.18);
        g.add(pipe);
      });

      // Sculpted Titanium Hourglass "X" Spine + Perimeter Trim Rails
      const xSpineMat = new THREE.MeshPhysicalMaterial({
        color: 0x0f172a,
        metalness: 0.94,
        roughness: 0.16,
        clearcoat: 0.75,
      });
      const bar1 = new THREE.Mesh(createBeveledBoxGeo(0.28, 0.84, 0.4, 0.02, 2), xSpineMat);
      bar1.rotation.z = 0.48;
      addBevelEdgeHighlight(bar1, 0x38bdf8, 0.28);
      g.add(bar1);

      const bar2 = new THREE.Mesh(createBeveledBoxGeo(0.28, 0.84, 0.4, 0.02, 2), xSpineMat);
      bar2.rotation.z = -0.48;
      addBevelEdgeHighlight(bar2, 0x38bdf8, 0.28);
      g.add(bar2);

      // Top & Bottom Titanium Frame Rails
      const topRail = new THREE.Mesh(createBeveledBoxGeo(2.06, 0.09, 0.4, 0.015, 2), xSpineMat);
      topRail.position.y = 0.39;
      g.add(topRail);
      const botRail = new THREE.Mesh(createBeveledBoxGeo(2.06, 0.09, 0.4, 0.015, 2), xSpineMat);
      botRail.position.y = -0.39;
      g.add(botRail);

      // Illuminated Center "RTX 5090" Diamond Plate & Top "GEFORCE RTX" Edge LED
      const { tex: rtxTex } = makeCanvasTexture(256, 80, (ctx) => {
        ctx.fillStyle = "#0b111a";
        ctx.fillRect(0, 0, 256, 80);
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 4;
        ctx.strokeRect(3, 3, 250, 74);
        ctx.fillStyle = "#ffffff";
        ctx.font = "bold 36px sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("RTX 5090", 128, 42);
      });
      const rtxPlate = new THREE.Mesh(
        createBeveledBoxGeo(0.68, 0.2, 0.04, 0.008, 1),
        new THREE.MeshBasicMaterial({ map: rtxTex })
      );
      rtxPlate.position.set(0, 0.0, 0.21);
      g.add(rtxPlate);

      // Dual 11-Blade Swept Axial Flow-Through Fans
      const leftFan = createDetailedFanUnit(0.33, 11, 0xff6b3d, 0x1e293b, false);
      leftFan.position.set(-0.6, 0, 0.195);
      g.add(leftFan);

      const rightFan = createDetailedFanUnit(0.33, 11, 0xff6b3d, 0x1e293b, false);
      rightFan.position.set(0.6, 0, 0.195);
      g.add(rightFan);

      // Gold PCIe 5.0 x16 Edge Connector Fingers + Stainless Rear I/O Bracket
      const goldEdge = new THREE.Mesh(
        new THREE.BoxGeometry(0.85, 0.07, 0.04),
        new THREE.MeshStandardMaterial({ color: 0xf59e0b, metalness: 0.95, roughness: 0.12 })
      );
      goldEdge.position.set(-0.2, -0.44, -0.12);
      g.add(goldEdge);

      const ioBracket = new THREE.Mesh(
        createBeveledBoxGeo(0.06, 0.92, 0.38, 0.01, 1),
        new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.92, roughness: 0.2 })
      );
      ioBracket.position.set(-1.04, -0.02, 0);
      g.add(ioBracket);

      // Braided 12V-2x6 600W Power Cable curving down to PSU shroud
      const pwrCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.05, 0.42, 0.05),
        new THREE.Vector3(0.28, 0.56, 0.22),
        new THREE.Vector3(0.55, -0.15, 0.26),
        new THREE.Vector3(0.35, -0.68, -0.1),
      ]);
      const pwrCable = new THREE.Mesh(
        new THREE.TubeGeometry(pwrCurve, 24, 0.042, 10, false),
        new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5, metalness: 0.4 })
      );
      g.add(pwrCable);

      registerComponentMeshTree(byId.gpu_rtx5090, g, [-0.25, -0.38, 0.12]);
    }

    // 7. Triple 120mm Side Intake Fan Array (Beveled Frames + Infinity Side Mirrors + 9 Swept Blades)
    {
      const g = new THREE.Group();
      for (let i = -1; i <= 1; i++) {
        const f = createDetailedFanUnit(0.41, 9, 0x22d3ee, 0x0f172a, true);
        f.position.set(0, i * 0.92, 0);
        g.add(f);
      }
      registerComponentMeshTree(byId.intake_fans, g, [1.2, 0.0, -0.1]);
    }

    // 8. Samsung 990 PRO Gen5 NVMe SSD with CNC Chamfered Aluminum Heatsink & LED Bar
    {
      const g = new THREE.Group();
      const ssdSink = new THREE.Mesh(
        createBeveledBoxGeo(0.62, 0.19, 0.1, 0.016, 2),
        new THREE.MeshPhysicalMaterial({
          color: 0x334155,
          metalness: 0.9,
          roughness: 0.18,
          clearcoat: 0.5,
          bumpMap: texs.brushed,
          bumpScale: 0.005,
        })
      );
      addBevelEdgeHighlight(ssdSink, 0x00ff9d, 0.35);
      g.add(ssdSink);

      // Glowing Status Accent Strip on NVMe Armor
      const ledStrip = new THREE.Mesh(
        new THREE.BoxGeometry(0.48, 0.025, 0.11),
        new THREE.MeshBasicMaterial({ color: 0x00ff9d })
      );
      ledStrip.position.y = 0.04;
      g.add(ledStrip);

      registerComponentMeshTree(byId.nvme_drive, g, [-0.28, 0.02, -0.35]);
    }

    // 9. 1300W ATX 3.1 Titanium PSU with Honeycomb Grille & Gold Wattage Plate
    {
      const g = new THREE.Group();
      const psuBody = new THREE.Mesh(
        createBeveledBoxGeo(1.18, 0.64, 0.96, 0.03, 2),
        new THREE.MeshPhysicalMaterial({
          color: 0x121822,
          metalness: 0.82,
          roughness: 0.28,
          clearcoat: 0.35,
          bumpMap: texs.meshPerf,
          bumpScale: 0.006,
        })
      );
      addBevelEdgeHighlight(psuBody, 0xfbbf24, 0.25);
      g.add(psuBody);

      const { tex: psuTex } = makeCanvasTexture(256, 96, (ctx) => {
        ctx.fillStyle = "#0b0f17";
        ctx.fillRect(0, 0, 256, 96);
        ctx.strokeStyle = "#f59e0b";
        ctx.lineWidth = 4;
        ctx.strokeRect(4, 4, 248, 88);
        ctx.fillStyle = "#fbbf24";
        ctx.font = "bold 34px monospace";
        ctx.textAlign = "center";
        ctx.fillText("1300W ATX 3.1", 128, 42);
        ctx.fillStyle = "#94a3b8";
        ctx.font = "bold 20px monospace";
        ctx.fillText("80+ TITANIUM", 128, 72);
      });
      const psuPlate = new THREE.Mesh(
        new THREE.PlaneGeometry(0.86, 0.32),
        new THREE.MeshBasicMaterial({ map: psuTex })
      );
      psuPlate.position.set(0, 0, 0.49);
      g.add(psuPlate);

      registerComponentMeshTree(byId.psu_unit, g, [-1.05, -1.12, -0.15]);
    }

    // 10. Multi-Fin CNC Aluminum VRM Thermal Armor + Copper Heatpipe Bridge
    {
      const g = new THREE.Group();
      const vrmMat = new THREE.MeshPhysicalMaterial({
        color: 0x475569,
        metalness: 0.92,
        roughness: 0.18,
        clearcoat: 0.5,
        bumpMap: texs.brushed,
        bumpScale: 0.005,
      });

      // Vertical VRM block with 12 individual machined fins
      const baseBlock = new THREE.Mesh(createBeveledBoxGeo(0.26, 0.86, 0.22, 0.02, 2), vrmMat);
      addBevelEdgeHighlight(baseBlock, 0x38bdf8, 0.28);
      g.add(baseBlock);

      const finGeo = new THREE.BoxGeometry(0.3, 0.025, 0.25);
      for (let i = -5; i <= 5; i++) {
        const fin = new THREE.Mesh(finGeo, vrmMat);
        fin.position.y = i * 0.07;
        g.add(fin);
      }

      // Upper Horizontal VRM Heatsink + Copper Heatpipe joining them
      const topVrm = new THREE.Mesh(createBeveledBoxGeo(0.76, 0.22, 0.22, 0.02, 2), vrmMat);
      topVrm.position.set(0.54, 0.46, 0);
      addBevelEdgeHighlight(topVrm, 0x38bdf8, 0.28);
      g.add(topVrm);

      const hpCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.0, -0.35, 0.12),
        new THREE.Vector3(0.0, 0.46, 0.12),
        new THREE.Vector3(0.84, 0.46, 0.12),
      ]);
      const heatpipe = new THREE.Mesh(
        new THREE.TubeGeometry(hpCurve, 20, 0.032, 10, false),
        new THREE.MeshStandardMaterial({ color: 0xea580c, metalness: 0.95, roughness: 0.14 })
      );
      g.add(heatpipe);

      registerComponentMeshTree(byId.vrm_heatsink, g, [-1.18, 0.48, -0.3]);
    }
  }

  function buildJetEngine3D(modelSpec) {
    const byId = Object.fromEntries(modelSpec.components.map((c) => [c.id, c]));
    const texs = ensurePBRTextures();

    // 1. Titanium Wide-Chord Intake Fan (24 3D Twisted Airfoil Blades + Spiral Nose Spinner + Containment Shroud)
    {
      const g = new THREE.Group();
      const f = createDetailedFanUnit(1.06, 24, 0x22d3ee, 0x94a3b8, false);
      f.rotation.y = Math.PI / 2;
      g.add(f);

      // Machined Titanium Fan Containment Ring
      const shroud = new THREE.Mesh(
        new THREE.CylinderGeometry(1.1, 1.08, 0.36, 48, 1, true),
        new THREE.MeshPhysicalMaterial({
          color: 0x334155,
          metalness: 0.92,
          roughness: 0.18,
          side: THREE.DoubleSide,
          bumpMap: texs.brushed,
          bumpScale: 0.006,
        })
      );
      shroud.rotation.z = Math.PI / 2;
      g.add(shroud);

      // Aerodynamic Nose Cone Spinner with Chrome Tip
      const cone = new THREE.Mesh(
        new THREE.ConeGeometry(0.3, 0.72, 32),
        new THREE.MeshPhysicalMaterial({
          color: 0x0f172a,
          metalness: 0.9,
          roughness: 0.14,
          clearcoat: 0.9,
        })
      );
      cone.rotation.z = Math.PI / 2;
      cone.position.x = -0.34;
      g.add(cone);

      const spinnerRing = new THREE.Mesh(
        new THREE.TorusGeometry(0.22, 0.018, 12, 32),
        new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
      );
      spinnerRing.rotation.y = Math.PI / 2;
      spinnerRing.position.x = -0.15;
      g.add(spinnerRing);

      registerComponentMeshTree(byId.intake_fan, g, [-1.35, 0.1, 0]);
    }

    // 2. TF-02 Aerodynamic Composite Nacelle Cowling (Lathe Curved Profile + Cutaway Inspection Window + Structural Ribs)
    {
      const g = new THREE.Group();

      // Curved aerodynamic profile points for LatheGeometry
      const lathePts = [
        new THREE.Vector2(1.12, -1.15),
        new THREE.Vector2(1.22, -0.85),
        new THREE.Vector2(1.26, -0.2),
        new THREE.Vector2(1.22, 0.55),
        new THREE.Vector2(1.1, 1.15),
      ];
      // Cutaway 265° arc so internal compressor & combustion stages remain visible through a clean cutaway window
      const cowlGeo = new THREE.LatheGeometry(lathePts, 48, 0.45, Math.PI * 1.52);
      const cowlMat = new THREE.MeshPhysicalMaterial({
        color: 0x1e293b,
        metalness: 0.82,
        roughness: 0.26,
        clearcoat: 0.55,
        map: texs.carbon,
        bumpMap: texs.carbon,
        bumpScale: 0.008,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.82,
      });
      const outer = new THREE.Mesh(cowlGeo, cowlMat);
      outer.rotation.z = -Math.PI / 2;
      addBevelEdgeHighlight(outer, 0x38bdf8, 0.25);
      g.add(outer);

      // Polished Titanium Intake Lip Ring & 4 Structural Circumferential Ribs
      const ribMat = new THREE.MeshPhysicalMaterial({
        color: 0xcbd5e1,
        metalness: 0.95,
        roughness: 0.14,
        clearcoat: 0.7,
      });
      [-1.14, -0.45, 0.35, 1.12].forEach((rx, idx) => {
        const radius = idx === 0 ? 1.14 : idx === 3 ? 1.1 : 1.24;
        const rib = new THREE.Mesh(new THREE.TorusGeometry(radius, idx === 0 ? 0.055 : 0.025, 16, 48), ribMat);
        rib.rotation.y = Math.PI / 2;
        rib.position.x = rx;
        g.add(rib);
      });

      registerComponentMeshTree(byId.nacelle_casing, g, [-0.55, 0.1, 0]);
    }

    // 3. Low-Pressure Compressor (4 Axial Booster Stages + Central Titanium Drive Shaft + Stator Struts)
    {
      const g = new THREE.Group();
      const shaft = new THREE.Mesh(
        new THREE.CylinderGeometry(0.18, 0.18, 0.95, 24),
        new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.95, roughness: 0.15 })
      );
      shaft.rotation.z = Math.PI / 2;
      shaft.position.x = 0.25;
      g.add(shaft);

      for (let i = 0; i < 4; i++) {
        const ring = createDetailedFanUnit(0.78 - i * 0.045, 18, 0x38bdf8, 0x64748b, false);
        ring.rotation.y = Math.PI / 2;
        ring.position.x = i * 0.18;
        g.add(ring);
      }
      registerComponentMeshTree(byId.lpc_compressor, g, [-0.85, 0.1, 0]);
    }

    // 4. High-Pressure Compressor (6 Dense Axial Stages + Stainless Bleed-Air Manifold Pipes)
    {
      const g = new THREE.Group();
      for (let i = 0; i < 6; i++) {
        const ring = createDetailedFanUnit(0.6 - i * 0.018, 22, 0x60a5fa, 0xcbd5e1, false);
        ring.rotation.y = Math.PI / 2;
        ring.position.x = i * 0.11;
        g.add(ring);
      }

      // External High-Pressure Bleed Air Manifold Tubes wrapping around the compressor core
      const pipeMat = new THREE.MeshStandardMaterial({ color: 0xd97706, metalness: 0.92, roughness: 0.18 });
      [1, -1].forEach((side) => {
        const curve = new THREE.CatmullRomCurve3([
          new THREE.Vector3(-0.05, 0.55 * side, 0.25),
          new THREE.Vector3(0.28, 0.64 * side, 0.35),
          new THREE.Vector3(0.58, 0.58 * side, 0.22),
        ]);
        g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 18, 0.032, 10, false), pipeMat));
      });

      registerComponentMeshTree(byId.hpc_compressor, g, [-0.2, 0.1, 0]);
    }

    // 5. Annular Combustion Chamber (Perforated Inconel Liner, 16 Fuel Atomizer Nozzles, Fuel Rail & 1,890°C Plasma Core)
    {
      const g = new THREE.Group();

      // Perforated Gold-Inconel Outer Liner
      const outerGold = new THREE.Mesh(
        new THREE.CylinderGeometry(0.69, 0.73, 0.74, 36, 1, true),
        new THREE.MeshPhysicalMaterial({
          color: 0xd97706,
          metalness: 0.88,
          roughness: 0.22,
          map: texs.meshPerf,
          bumpMap: texs.meshPerf,
          bumpScale: 0.01,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.85,
        })
      );
      outerGold.rotation.z = Math.PI / 2;
      g.add(outerGold);

      // Toroidal Fuel Manifold Ring + 16 Fuel Injector Nozzles
      const fuelRail = new THREE.Mesh(
        new THREE.TorusGeometry(0.74, 0.032, 14, 36),
        new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.95, roughness: 0.15 })
      );
      fuelRail.rotation.y = Math.PI / 2;
      fuelRail.position.x = -0.28;
      g.add(fuelRail);

      const nozzleGeo = new THREE.CylinderGeometry(0.022, 0.032, 0.18, 10);
      const nozzleMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.95, roughness: 0.15 });
      for (let i = 0; i < 16; i++) {
        const a = (i / 16) * Math.PI * 2;
        const nz = new THREE.Mesh(nozzleGeo, nozzleMat);
        nz.rotation.z = Math.PI / 2;
        nz.position.set(-0.22, Math.cos(a) * 0.62, Math.sin(a) * 0.62);
        g.add(nz);
      }

      // Multi-Layered 1,890°C Volumetric Combustion Plasma Rings
      [-0.12, 0.04, 0.18].forEach((fx, idx) => {
        const flameRing = new THREE.Mesh(
          new THREE.TorusGeometry(0.52 - idx * 0.03, 0.12, 18, 36),
          new THREE.MeshStandardMaterial({
            color: idx === 1 ? 0xfef08a : 0xff5a1f,
            emissive: idx === 1 ? 0xff9500 : 0xff3b00,
            emissiveIntensity: 2.1,
            roughness: 0.15,
          })
        );
        flameRing.rotation.y = Math.PI / 2;
        flameRing.position.x = fx;
        g.add(flameRing);
      });

      registerComponentMeshTree(byId.combustion_chamber, g, [0.42, 0.1, 0]);
    }

    // 6. High-Pressure Single-Crystal Turbine Rotor (3 Stages with Thermal Rim Glow)
    {
      const g = new THREE.Group();
      for (let i = 0; i < 3; i++) {
        const ring = createDetailedFanUnit(0.64 + i * 0.035, 24, 0xf97316, 0x9a3412, false);
        ring.rotation.y = Math.PI / 2;
        ring.position.x = i * 0.15;
        g.add(ring);
      }
      registerComponentMeshTree(byId.hpt_turbine, g, [0.95, 0.1, 0]);
    }

    // 7. Variable-Geometry Exhaust Nozzle (16 Turkey-Feather Actuator Flaps + Glowing Inconel Exhaust Cone)
    {
      const g = new THREE.Group();
      const cone = new THREE.Mesh(
        new THREE.CylinderGeometry(0.72, 0.44, 0.92, 36, 1, true),
        new THREE.MeshPhysicalMaterial({
          color: 0x334155,
          metalness: 0.88,
          roughness: 0.24,
          bumpMap: texs.brushed,
          bumpScale: 0.008,
          side: THREE.DoubleSide,
        })
      );
      cone.rotation.z = Math.PI / 2;
      g.add(cone);

      // 16 External Variable Actuator Nozzle Flaps ("Turkey Feathers")
      const flapMat = new THREE.MeshStandardMaterial({ color: 0x475569, metalness: 0.92, roughness: 0.22 });
      for (let i = 0; i < 16; i++) {
        const a = (i / 16) * Math.PI * 2;
        const flap = new THREE.Mesh(createBeveledBoxGeo(0.84, 0.03, 0.14, 0.006, 1), flapMat);
        flap.position.set(0, Math.cos(a) * 0.59, Math.sin(a) * 0.59);
        flap.rotation.x = a;
        flap.rotation.z = -0.28;
        g.add(flap);
      }

      // Glowing Afterburner / Core Exhaust Centerbody Plug
      const corePlug = new THREE.Mesh(
        new THREE.ConeGeometry(0.32, 0.95, 32),
        new THREE.MeshStandardMaterial({
          color: 0xff6b3d,
          emissive: 0xea580c,
          emissiveIntensity: 1.25,
          metalness: 0.7,
          roughness: 0.25,
        })
      );
      corePlug.rotation.z = -Math.PI / 2;
      corePlug.position.x = 0.24;
      g.add(corePlug);

      registerComponentMeshTree(byId.exhaust_nozzle, g, [1.58, 0.1, 0]);
    }

    // 8. Reinforced Telemetry Test Stand (Steel I-Beams, A-Frame Struts, Hydraulic Dampers & Hazard Stripes)
    {
      const g = new THREE.Group();
      const standMat = new THREE.MeshPhysicalMaterial({
        color: 0x263140,
        metalness: 0.8,
        roughness: 0.3,
        bumpMap: texs.brushed,
        bumpScale: 0.005,
      });

      const basePlatform = new THREE.Mesh(createBeveledBoxGeo(2.85, 0.12, 1.45, 0.02, 2), standMat);
      basePlatform.position.y = -0.38;
      addBevelEdgeHighlight(basePlatform, 0x38bdf8, 0.25);
      g.add(basePlatform);

      // 4 Diagonal A-Frame Structural Struts + Hydraulic Load Cells
      const strutGeo = new THREE.CylinderGeometry(0.055, 0.065, 0.92, 16);
      [
        [-0.75, 0.42, 0.22],
        [-0.75, -0.42, -0.22],
        [0.75, 0.42, 0.22],
        [0.75, -0.42, -0.22],
      ].forEach(([sx, sz, tilt]) => {
        const strut = new THREE.Mesh(strutGeo, standMat);
        strut.position.set(sx, 0.02, sz);
        strut.rotation.x = tilt;
        g.add(strut);
      });

      // Cradle Yoke saddles supporting engine core
      const saddleGeo = new THREE.TorusGeometry(0.78, 0.055, 14, 32, Math.PI);
      const saddleMat = new THREE.MeshStandardMaterial({ color: 0xf59e0b, metalness: 0.85, roughness: 0.25 });
      [-0.75, 0.75].forEach((sx) => {
        const saddle = new THREE.Mesh(saddleGeo, saddleMat);
        saddle.rotation.y = Math.PI / 2;
        saddle.rotation.x = Math.PI;
        saddle.position.set(sx, 0.82, 0);
        g.add(saddle);
      });

      registerComponentMeshTree(byId.engine_stand, g, [0.1, -1.0, 0]);
    }
  }

  // ==========================================================================
  // Reactor V2 — Blender-sculpt grade helpers (procedural PBR, bevels, helices)
  // ==========================================================================
  let reactorTex = null;

  function ensureReactorTextures() {
    if (reactorTex) return reactorTex;
    const rnd = (() => {
      let s = 20261122;
      return () => {
        s = (s * 16807) % 2147483647;
        return (s - 1) / 2147483646;
      };
    })();

    // Machined dark charcoal anodized gunmetal: fine anisotropic scratches + pits
    const machined = makeCanvasTexture(
      512,
      512,
      (ctx, w, h) => {
        ctx.fillStyle = "#262d35";
        ctx.fillRect(0, 0, w, h);
        for (let i = 0; i < 9000; i++) {
          const x = rnd() * w;
          const y = rnd() * h;
          const l = rnd() * 28 + 4;
          ctx.strokeStyle = `rgba(175,195,214,${rnd() * 0.065 + 0.01})`;
          ctx.lineWidth = rnd() * 1.1 + 0.2;
          ctx.beginPath();
          ctx.moveTo(x, y);
          ctx.lineTo(x + l, y + (rnd() - 0.5) * 2.4);
          ctx.stroke();
        }
        for (let i = 0; i < 2600; i++) {
          ctx.fillStyle = `rgba(0,0,0,${rnd() * 0.18})`;
          ctx.fillRect(rnd() * w, rnd() * h, rnd() * 3 + 1, rnd() * 3 + 1);
        }
      },
      2,
      2
    ).tex;

    // Weathered cave-forged iron: deep dark steel + rich rust bloom + hammer gouges
    const rust = makeCanvasTexture(
      512,
      512,
      (ctx, w, h) => {
        ctx.fillStyle = "#232931";
        ctx.fillRect(0, 0, w, h);
        for (let i = 0; i < 85; i++) {
          const x = rnd() * w;
          const y = rnd() * h;
          const r = rnd() * 48 + 12;
          const g = ctx.createRadialGradient(x, y, 0, x, y, r);
          g.addColorStop(0, `rgba(156,74,24,${rnd() * 0.42 + 0.12})`);
          g.addColorStop(1, "rgba(156,74,24,0)");
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(x, y, r, 0, Math.PI * 2);
          ctx.fill();
        }
        for (let i = 0; i < 6500; i++) {
          const x = rnd() * w;
          const y = rnd() * h;
          ctx.strokeStyle = `rgba(185,198,214,${rnd() * 0.065 + 0.01})`;
          ctx.lineWidth = rnd() * 1.4 + 0.2;
          ctx.beginPath();
          ctx.moveTo(x, y);
          ctx.lineTo(x + (rnd() - 0.5) * 26, y + (rnd() - 0.5) * 26);
          ctx.stroke();
        }
        for (let i = 0; i < 3500; i++) {
          ctx.fillStyle = `rgba(0,0,0,${rnd() * 0.22})`;
          ctx.fillRect(rnd() * w, rnd() * h, rnd() * 4 + 1, rnd() * 4 + 1);
        }
      },
      2,
      2
    ).tex;

    // Knurled grip ridges
    const knurl = makeCanvasTexture(
      64,
      64,
      (ctx, w, h) => {
        ctx.fillStyle = "#4a4f57";
        ctx.fillRect(0, 0, w, h);
        ctx.fillStyle = "#c2c8d0";
        for (let x = 0; x < w; x += 4) ctx.fillRect(x, 0, 2, h);
      },
      36,
      1
    ).tex;

    // Cloth-braided cable weave (tinted per cable by material color)
    const braid = makeCanvasTexture(
      64,
      64,
      (ctx, w, h) => {
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, w, h);
        ctx.strokeStyle = "rgba(0,0,0,0.5)";
        ctx.lineWidth = 3;
        for (let i = -h; i < w + h; i += 10) {
          ctx.beginPath();
          ctx.moveTo(i, 0);
          ctx.lineTo(i + h, h);
          ctx.stroke();
        }
      },
      46,
      3
    ).tex;

    // Soft radial glare used for additive bloom sprites
    const glow = makeCanvasTexture(256, 256, (ctx, w, h) => {
      const g = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
      g.addColorStop(0, "rgba(255,255,255,1)");
      g.addColorStop(0.22, "rgba(255,255,255,0.55)");
      g.addColorStop(0.55, "rgba(255,255,255,0.14)");
      g.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }).tex;

    reactorTex = { machined, rust, knurl, braid, glow };
    return reactorTex;
  }

  function makeGlowSprite(color, size, opacity) {
    const rt = ensureReactorTextures();
    const sp = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: rt.glow,
        color,
        transparent: true,
        opacity,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    sp.scale.set(size, size, 1);
    return sp;
  }

  function roundedRectShape(w, h, r) {
    const s = new THREE.Shape();
    const x = -w / 2;
    const y = -h / 2;
    s.moveTo(x + r, y);
    s.lineTo(x + w - r, y);
    s.quadraticCurveTo(x + w, y, x + w, y + r);
    s.lineTo(x + w, y + h - r);
    s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    s.lineTo(x + r, y + h);
    s.quadraticCurveTo(x, y + h, x, y + h - r);
    s.lineTo(x, y + r);
    s.quadraticCurveTo(x, y, x + r, y);
    return s;
  }

  function transformPoints(pts, ang, cx, cy) {
    const c = Math.cos(ang);
    const s = Math.sin(ang);
    return pts.map((p) => new THREE.Vector2(p.x * c - p.y * s + cx, p.x * s + p.y * c + cy));
  }

  // Curved kidney slot (stadium bent along an arc), as polygon points
  function arcSlotPoints(R, hw, halfAngle, centerAngle, seg) {
    const pts = [];
    const a = halfAngle;
    for (let i = 0; i <= seg; i++) {
      const t = -a + (2 * a * i) / seg + centerAngle;
      pts.push(new THREE.Vector2(Math.cos(t) * (R + hw), Math.sin(t) * (R + hw)));
    }
    const cEnd = new THREE.Vector2(Math.cos(a + centerAngle) * R, Math.sin(a + centerAngle) * R);
    for (let i = 1; i < 10; i++) {
      const phi = a + centerAngle + (Math.PI * i) / 10;
      pts.push(new THREE.Vector2(cEnd.x + Math.cos(phi) * hw, cEnd.y + Math.sin(phi) * hw));
    }
    for (let i = 0; i <= seg; i++) {
      const t = a - (2 * a * i) / seg + centerAngle;
      pts.push(new THREE.Vector2(Math.cos(t) * (R - hw), Math.sin(t) * (R - hw)));
    }
    const cStart = new THREE.Vector2(Math.cos(-a + centerAngle) * R, Math.sin(-a + centerAngle) * R);
    for (let i = 1; i < 10; i++) {
      const phi = -a + centerAngle + Math.PI + (Math.PI * i) / 10;
      pts.push(new THREE.Vector2(cStart.x + Math.cos(phi) * hw, cStart.y + Math.sin(phi) * hw));
    }
    return pts;
  }

  // Equilateral triangle pointing DOWN (▽) with rounded corners (counter-clockwise polygon)
  function roundedTrianglePoints(Rin, rc, segs) {
    const pts = [];
    for (let i = 0; i < 3; i++) {
      const av = ((30 + i * 120) * Math.PI) / 180;
      const cx = Math.cos(av) * Rin;
      const cy = Math.sin(av) * Rin;
      for (let s = 0; s <= segs; s++) {
        const ang = av - Math.PI / 3 + ((2 * Math.PI) / 3) * (s / segs);
        pts.push(new THREE.Vector2(cx + Math.cos(ang) * rc, cy + Math.sin(ang) * rc));
      }
    }
    return pts;
  }

  // Beveled hex bolt head (axis = +Z)
  function createHexBolt(radius, height, mat) {
    const hex = new THREE.Shape();
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2;
      const x = Math.cos(a) * radius;
      const y = Math.sin(a) * radius;
      if (i === 0) hex.moveTo(x, y);
      else hex.lineTo(x, y);
    }
    hex.closePath();
    const geo = new THREE.ExtrudeGeometry(hex, {
      depth: height,
      bevelEnabled: true,
      bevelSegments: 2,
      bevelSize: radius * 0.1,
      bevelThickness: radius * 0.12,
      steps: 1,
    });
    geo.center();
    return new THREE.Mesh(geo, mat);
  }

  // ==========================================================================
  // MARK VI — New-Element Reactor (Iron Man 2 lab prototype), 5 stackable layers
  // ==========================================================================
  function buildMark6NewElementReactor3D(modelSpec) {
    const byId = Object.fromEntries(modelSpec.components.map((c) => [c.id, c]));
    const texs = ensurePBRTextures();
    const rt = ensureReactorTextures();

    const gunmetalMat = new THREE.MeshPhysicalMaterial({
      color: 0x73808e,
      map: rt.machined,
      bumpMap: rt.machined,
      bumpScale: 0.016,
      metalness: 0.86,
      roughness: 0.36,
      clearcoat: 0.25,
      clearcoatRoughness: 0.38,
    });
    const steelMat = new THREE.MeshPhysicalMaterial({
      color: 0x8f9dad,
      metalness: 0.94,
      roughness: 0.2,
      clearcoat: 0.65,
      clearcoatRoughness: 0.22,
      bumpMap: texs.brushed,
      bumpScale: 0.008,
    });
    const chromeMat = new THREE.MeshPhysicalMaterial({
      color: 0xdbe4ee,
      metalness: 1.0,
      roughness: 0.07,
      clearcoat: 1.0,
      clearcoatRoughness: 0.05,
    });
    const blackMat = new THREE.MeshStandardMaterial({ color: 0x05070a, metalness: 0.5, roughness: 0.6 });

    // ---- Layer 2 of 5: Slotted gunmetal bezel (true through-cut kidney slots, bevelled body, locking ears)
    {
      const g = new THREE.Group();

      const bezelShape = new THREE.Shape();
      bezelShape.absarc(0, 0, 1.32, 0, Math.PI * 2, false);
      const win = new THREE.Path();
      win.absarc(0, 0, 1.0, 0, Math.PI * 2, true);
      bezelShape.holes.push(win);
      [90, 210, 330].forEach((deg) => {
        bezelShape.holes.push(new THREE.Path(arcSlotPoints(1.16, 0.038, 0.21, (deg * Math.PI) / 180, 18).reverse()));
      });

      const bezelGeo = new THREE.ExtrudeGeometry(bezelShape, {
        depth: 0.2,
        bevelEnabled: true,
        bevelSegments: 4,
        steps: 1,
        bevelSize: 0.024,
        bevelThickness: 0.028,
        curveSegments: 96,
      });
      bezelGeo.center();
      const bezelMesh = new THREE.Mesh(bezelGeo, gunmetalMat);
      addBevelEdgeHighlight(bezelMesh, 0x94a3b8, 0.22, 32);
      g.add(bezelMesh);

      // Dark backing recessed collars behind each kidney slot so they read crisply as deep machined vents
      [90, 210, 330].forEach((deg) => {
        const slotPts = arcSlotPoints(1.16, 0.036, 0.2, (deg * Math.PI) / 180, 18);
        const slotBack = new THREE.Mesh(new THREE.ShapeGeometry(new THREE.Shape(slotPts)), blackMat);
        slotBack.position.z = -0.05;
        g.add(slotBack);
      });

      // Raised outer perimeter lip ring (keeps the 3 kidney slots at R=1.16 100% open & sharp)
      const outerLipShape = new THREE.Shape();
      outerLipShape.absarc(0, 0, 1.32, 0, Math.PI * 2, false);
      const outerLipHole = new THREE.Path();
      outerLipHole.absarc(0, 0, 1.245, 0, Math.PI * 2, true);
      outerLipShape.holes.push(outerLipHole);
      const outerLipMesh = new THREE.Mesh(
        new THREE.ExtrudeGeometry(outerLipShape, {
          depth: 0.018,
          bevelEnabled: true,
          bevelSegments: 2,
          bevelSize: 0.008,
          bevelThickness: 0.008,
          curveSegments: 96,
        }),
        gunmetalMat
      );
      outerLipMesh.position.z = 0.115;
      g.add(outerLipMesh);

      // Chamfered inner reflector ring framing the sapphire glass window
      const edgeRing = new THREE.Mesh(new THREE.TorusGeometry(1.005, 0.024, 20, 128), steelMat);
      edgeRing.position.z = 0.112;
      g.add(edgeRing);

      // 3 countersunk hex bolts between the slots
      [30, 150, 270].forEach((deg) => {
        const a = (deg * Math.PI) / 180;
        const bolt = createHexBolt(0.05, 0.035, steelMat);
        bolt.position.set(Math.cos(a) * 1.15, Math.sin(a) * 1.15, 0.14);
        g.add(bolt);
      });

      // Locking ears (left has a round pin hole, right an oval notch)
      [
        { deg: 196, round: true },
        { deg: 344, round: false },
      ].forEach((e) => {
        const rad = (e.deg * Math.PI) / 180;
        const earShape = roundedRectShape(0.2, 0.34, 0.05);
        if (e.round) {
          const h = new THREE.Path();
          h.absarc(0.02, -0.05, 0.04, 0, Math.PI * 2, true);
          earShape.holes.push(h);
        } else {
          earShape.holes.push(new THREE.Path(roundedRectShape(0.05, 0.14, 0.022).getPoints(6)));
        }
        const earGeo = new THREE.ExtrudeGeometry(earShape, {
          depth: 0.15,
          bevelEnabled: true,
          bevelSegments: 3,
          bevelSize: 0.018,
          bevelThickness: 0.02,
        });
        earGeo.center();
        const ear = new THREE.Mesh(earGeo, gunmetalMat);
        ear.position.set(Math.cos(rad) * 1.4, Math.sin(rad) * 1.4, -0.02);
        ear.rotation.z = rad;
        addBevelEdgeHighlight(ear, 0xcbd5e1, 0.28);
        g.add(ear);
      });

      registerComponentMeshTree(byId.outer_bezel, g, [0, 0.1, 0]);
    }

    // ---- Layer 4 of 5: Tri-radial trapezoid bridge clamps (brushed steel, window cut-outs) + vertex guide rails
    {
      const g = new THREE.Group();

      const trapShape = new THREE.Shape();
      trapShape.moveTo(-0.27, 0.0);
      trapShape.lineTo(0.27, 0.0);
      trapShape.lineTo(0.42, 0.64);
      trapShape.lineTo(-0.42, 0.64);
      trapShape.closePath();
      const winHole = new THREE.Path();
      winHole.moveTo(-0.16, 0.11);
      winHole.lineTo(-0.27, 0.53);
      winHole.lineTo(0.27, 0.53);
      winHole.lineTo(0.16, 0.11);
      winHole.closePath();
      trapShape.holes.push(winHole);

      const trapGeo = new THREE.ExtrudeGeometry(trapShape, {
        depth: 0.08,
        bevelEnabled: true,
        bevelSegments: 3,
        steps: 1,
        bevelSize: 0.014,
        bevelThickness: 0.014,
      });

      [0, 120, 240].forEach((rotDeg) => {
        const bridgeGrp = new THREE.Group();
        bridgeGrp.rotation.z = (rotDeg * Math.PI) / 180;

        const mesh = new THREE.Mesh(trapGeo, steelMat);
        mesh.position.set(0, 0.36, -0.04);
        addBevelEdgeHighlight(mesh, 0xffffff, 0.45, 30);
        bridgeGrp.add(mesh);

        [-0.3, 0.3].forEach((bx) => {
          const bolt = createHexBolt(0.03, 0.03, gunmetalMat);
          bolt.position.set(bx, 0.93, 0.045);
          bridgeGrp.add(bolt);
        });

        g.add(bridgeGrp);
      });

      // Vertex guide rails (twin rails from each triangle corner to the bezel)
      [30, 150, 270].forEach((deg) => {
        const strutGrp = new THREE.Group();
        strutGrp.rotation.z = (deg * Math.PI) / 180 - Math.PI / 2;
        [-0.036, 0.036].forEach((xOff) => {
          const rail = new THREE.Mesh(createBeveledBoxGeo(0.03, 0.42, 0.08, 0.006, 2), steelMat);
          rail.position.set(xOff, 0.79, 0.0);
          strutGrp.add(rail);
        });
        g.add(strutGrp);
      });

      registerComponentMeshTree(byId.trapezoid_bridges, g, [0, 0.1, 0.04]);
    }

    // ---- Layer 3 of 5: Cobalt-sapphire crystal chamber with a faceted triangular well
    {
      const g = new THREE.Group();

      const { tex: sapphireTex } = makeCanvasTexture(512, 512, (ctx, w, h) => {
        const cx = w / 2;
        const cy = h / 2;
        const bg = ctx.createRadialGradient(cx, cy, 24, cx, cy, 250);
        bg.addColorStop(0, "#0b78d6");
        bg.addColorStop(0.42, "#04408f");
        bg.addColorStop(0.76, "#022354");
        bg.addColorStop(1, "#010c1f");
        ctx.fillStyle = bg;
        ctx.beginPath();
        ctx.arc(cx, cy, 250, 0, Math.PI * 2);
        ctx.fill();
        // crystalline fracture facets & deep caustic streaks
        for (let i = 0; i < 42; i++) {
          const a = (i / 42) * Math.PI * 2 + (i % 3) * 0.07;
          const r0 = 86 + (i % 5) * 18;
          ctx.strokeStyle = `rgba(56,189,248,${0.09 + (i % 4) * 0.04})`;
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0);
          ctx.lineTo(cx + Math.cos(a + 0.45) * (r0 + 125), cy + Math.sin(a + 0.45) * (r0 + 125));
          ctx.stroke();
        }
      });

      const floorDisc = new THREE.Mesh(
        new THREE.CircleGeometry(0.99, 128),
        new THREE.MeshPhysicalMaterial({
          map: sapphireTex,
          color: 0x0c63b8,
          emissive: 0x043270,
          emissiveIntensity: 0.72,
          metalness: 0.2,
          roughness: 0.14,
          clearcoat: 1.0,
        })
      );
      floorDisc.position.z = -0.03;
      g.add(floorDisc);

      // Outer cylindrical crystal wall
      const wall = new THREE.Mesh(
        new THREE.CylinderGeometry(0.99, 0.99, 0.1, 128, 1, true),
        new THREE.MeshPhysicalMaterial({
          color: 0x052e6b,
          emissive: 0x02214f,
          emissiveIntensity: 0.55,
          metalness: 0.2,
          roughness: 0.2,
          side: THREE.DoubleSide,
        })
      );
      wall.rotation.x = Math.PI / 2;
      wall.position.z = 0.01;
      g.add(wall);

      // Faceted triangular frustum well (wide at front, narrow at back)
      const wellMat = new THREE.MeshPhysicalMaterial({
        color: 0x0a5ea8,
        emissive: 0x064c8f,
        emissiveIntensity: 0.85,
        transparent: true,
        opacity: 0.82,
        roughness: 0.08,
        metalness: 0.2,
        clearcoat: 1.0,
        flatShading: true,
        side: THREE.DoubleSide,
      });
      const well = new THREE.Mesh(new THREE.CylinderGeometry(0.66, 0.38, 0.14, 3, 1, true), wellMat);
      well.rotation.x = Math.PI / 2;
      well.position.z = 0.0;
      addBevelEdgeHighlight(well, 0x38bdf8, 0.65, 20);
      g.add(well);

      // Deep dark-sapphire recessed triangular well floor so the hollow center reads with high contrast
      const floorTri = new THREE.Mesh(
        new THREE.ShapeGeometry(new THREE.Shape(roundedTrianglePoints(0.24, 0.03, 8))),
        new THREE.MeshBasicMaterial({ color: 0x052b5e })
      );
      floorTri.position.z = -0.065;
      g.add(floorTri);

      // Caustic light blooms under the three triangle sides
      [90, 210, 330].forEach((deg) => {
        const a = (deg * Math.PI) / 180;
        const sp = makeGlowSprite(0x28b8ff, 0.68, 0.45);
        sp.position.set(Math.cos(a) * 0.48, Math.sin(a) * 0.48, 0.02);
        g.add(sp);
      });

      // Crystal-clear optical sapphire cover lens (low haze so deep cobalt & bridges shine cleanly)
      const lens = new THREE.Mesh(
        new THREE.CircleGeometry(0.995, 128),
        new THREE.MeshPhysicalMaterial({
          color: 0x38bdf8,
          transparent: true,
          opacity: 0.045,
          roughness: 0.02,
          metalness: 0.08,
          clearcoat: 1.0,
        })
      );
      lens.position.z = 0.075;
      g.add(lens);

      registerComponentMeshTree(byId.blue_chamber, g, [0, 0.1, -0.04]);
    }

    // ---- Layer 5 of 5 (top): the ▽ new-element core — hollow white-hot rounded triangle ring, micro-comb, dark mechanical Y-shutter
    {
      const g = new THREE.Group();

      const triShape = new THREE.Shape(roundedTrianglePoints(0.5, 0.08, 10));
      triShape.holes.push(new THREE.Path(roundedTrianglePoints(0.28, 0.042, 8).reverse()));
      const triGeo = new THREE.ExtrudeGeometry(triShape, {
        depth: 0.07,
        bevelEnabled: true,
        bevelSegments: 4,
        steps: 1,
        bevelSize: 0.016,
        bevelThickness: 0.018,
      });
      triGeo.center();
      const triMesh = new THREE.Mesh(
        triGeo,
        new THREE.MeshStandardMaterial({
          color: 0xffffff,
          emissive: 0x9ef4ff,
          emissiveIntensity: 3.2,
          roughness: 0.06,
        })
      );
      g.add(triMesh);

      // Cyan halo rim behind the white band
      const haloShape = new THREE.Shape(roundedTrianglePoints(0.56, 0.1, 10));
      haloShape.holes.push(new THREE.Path(roundedTrianglePoints(0.26, 0.04, 8).reverse()));
      const halo = new THREE.Mesh(
        new THREE.ShapeGeometry(haloShape),
        new THREE.MeshBasicMaterial({ color: 0x00c8ff, transparent: true, opacity: 0.45, depthWrite: false })
      );
      halo.position.z = -0.05;
      g.add(halo);

      // Micro-comb serrations along the inner/outer beveled edges of the triangle
      const toothGeo = new THREE.BoxGeometry(0.018, 0.032, 0.028);
      const toothMat = new THREE.MeshStandardMaterial({ color: 0x0f172a, metalness: 0.9, roughness: 0.25 });
      [0, 120, 240].forEach((deg) => {
        const edgeGrp = new THREE.Group();
        edgeGrp.rotation.z = (deg * Math.PI) / 180;
        for (let t = -8; t <= 8; t++) {
          const tooth = new THREE.Mesh(toothGeo, toothMat);
          tooth.position.set(t * 0.038, 0.35, 0.044);
          edgeGrp.add(tooth);
        }
        g.add(edgeGrp);
      });

      // Recessed dark-cobalt central pocket + crisp dark-steel Y-shutter & iris hub
      const pocket = new THREE.Mesh(
        new THREE.ShapeGeometry(new THREE.Shape(roundedTrianglePoints(0.24, 0.032, 8))),
        new THREE.MeshStandardMaterial({
          color: 0x062040,
          emissive: 0x043063,
          emissiveIntensity: 0.55,
          metalness: 0.65,
          roughness: 0.25,
        })
      );
      pocket.position.z = -0.015;
      g.add(pocket);

      const yShutter = new THREE.Group();
      yShutter.position.z = 0.024;
      [30, 150, 270].forEach((deg) => {
        const rad = (deg * Math.PI) / 180;
        const blade = new THREE.Mesh(createBeveledBoxGeo(0.22, 0.028, 0.024, 0.004, 1), gunmetalMat);
        blade.position.set(Math.cos(rad) * 0.1, Math.sin(rad) * 0.1, 0);
        blade.rotation.z = rad;
        yShutter.add(blade);
      });
      const irisRing = new THREE.Mesh(new THREE.TorusGeometry(0.07, 0.012, 12, 32), steelMat);
      yShutter.add(irisRing);
      const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.032, 0.042, 20), gunmetalMat);
      hub.rotation.x = Math.PI / 2;
      yShutter.add(hub);
      g.add(yShutter);
      rotatingNodes.push({ mesh: yShutter, axis: "z", speedFactor: 0.12 });

      // Additive bloom glare placed around the 3 glowing triangle edges (preserves the crisp hollow center!)
      const bloomBig = makeGlowSprite(0x22b8ff, 2.5, 0.34);
      bloomBig.position.z = -0.065;
      g.add(bloomBig);
      [90, 210, 330].forEach((deg) => {
        const a = (deg * Math.PI) / 180;
        const edgeBloom = makeGlowSprite(0xbef6ff, 0.82, 0.36);
        edgeBloom.position.set(Math.cos(a) * 0.24, Math.sin(a) * 0.24, 0.025);
        g.add(edgeBloom);
      });

      registerComponentMeshTree(byId.new_element_triangle, g, [0, 0.1, 0.07]);
    }

    // ---- Layer 1 of 5 (bottom): lab vice, chrome micrometer barrel, sensor pod, swivel neck + tripod
    {
      const g = new THREE.Group();

      // Vice body + jaws
      const jawBody = new THREE.Mesh(createBeveledBoxGeo(0.8, 0.3, 0.36, 0.03, 3), gunmetalMat);
      jawBody.position.set(0, -1.2, 0);
      addBevelEdgeHighlight(jawBody, 0xcbd5e1, 0.3);
      g.add(jawBody);
      [-0.26, 0.26].forEach((jx) => {
        const claw = new THREE.Mesh(createBeveledBoxGeo(0.16, 0.34, 0.44, 0.02, 3), steelMat);
        claw.position.set(jx, -1.14, 0.0);
        g.add(claw);
        const bolt = createHexBolt(0.04, 0.04, chromeMat);
        bolt.position.set(jx, -1.2, 0.23);
        g.add(bolt);
      });

      // Chrome micrometer barrel (lathe) with knurled thimble
      const barrel = new THREE.Group();
      const prof = [
        [0, -0.4],
        [0.17, -0.4],
        [0.17, -0.34],
        [0.22, -0.34],
        [0.22, -0.1],
        [0.236, -0.1],
        [0.236, -0.04],
        [0.22, -0.04],
        [0.22, 0.16],
        [0.22, 0.3],
        [0.18, 0.34],
        [0.18, 0.4],
        [0, 0.4],
      ].map((p) => new THREE.Vector2(p[0], p[1]));
      barrel.add(new THREE.Mesh(new THREE.LatheGeometry(prof, 64), chromeMat));
      const knurl = new THREE.Mesh(
        new THREE.CylinderGeometry(0.232, 0.232, 0.13, 64, 1, false),
        new THREE.MeshStandardMaterial({ color: 0x1b2028, map: rt.knurl, bumpMap: rt.knurl, bumpScale: 0.5, metalness: 0.7, roughness: 0.5 })
      );
      knurl.position.y = 0.23;
      barrel.add(knurl);
      barrel.rotation.z = Math.PI / 2;
      barrel.position.set(-0.62, -1.3, 0);
      g.add(barrel);

      // Sensor pod + cyan status LED
      const pod = new THREE.Mesh(createBeveledBoxGeo(0.46, 0.22, 0.28, 0.025, 3), gunmetalMat);
      pod.position.set(0.52, -1.25, 0);
      g.add(pod);
      const led = new THREE.Mesh(new THREE.SphereGeometry(0.03, 20, 20), new THREE.MeshBasicMaterial({ color: 0x00f0ff }));
      led.position.set(0.62, -1.25, 0.15);
      g.add(led);
      const ledGlow = makeGlowSprite(0x00e5ff, 0.3, 0.7);
      ledGlow.position.set(0.62, -1.25, 0.16);
      g.add(ledGlow);

      // Swivel neck + tripod
      const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.22, 0.44, 32), gunmetalMat);
      neck.position.set(0, -1.5, 0);
      g.add(neck);
      for (let i = 0; i < 3; i++) {
        const lg = new THREE.Group();
        lg.position.set(0, -1.68, 0);
        lg.rotation.y = (i / 3) * Math.PI * 2;
        const leg = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.075, 0.6, 20), steelMat);
        leg.position.set(0.17, -0.2, 0);
        leg.rotation.z = 0.5;
        lg.add(leg);
        const foot = new THREE.Mesh(new THREE.SphereGeometry(0.075, 20, 20), blackMat);
        foot.position.set(0.34, -0.47, 0);
        lg.add(foot);
        g.add(lg);
      }

      registerComponentMeshTree(byId.lab_clamp_stand, g, [0, 0.1, -0.02]);
    }
  }

  // ==========================================================================
  // MARK I — Cave-built reactor (hand-wound helical copper coils, palladium core), 5 stackable layers
  // ==========================================================================
  function buildCaveMark1Reactor3D(modelSpec) {
    const byId = Object.fromEntries(modelSpec.components.map((c) => [c.id, c]));
    const texs = ensurePBRTextures();
    const rt = ensureReactorTextures();

    const ironMat = new THREE.MeshPhysicalMaterial({
      color: 0xa2b0be,
      map: rt.rust,
      bumpMap: rt.rust,
      bumpScale: 0.024,
      metalness: 0.82,
      roughness: 0.48,
      clearcoat: 0.12,
    });
    const brassMat = new THREE.MeshPhysicalMaterial({
      color: 0xd99b2a,
      metalness: 0.94,
      roughness: 0.24,
      clearcoat: 0.5,
      bumpMap: texs.brushed,
      bumpScale: 0.006,
    });
    const copperMat = new THREE.MeshPhysicalMaterial({
      color: 0xd8672a,
      emissive: 0x3a1204,
      emissiveIntensity: 0.14,
      metalness: 1.0,
      roughness: 0.2,
      clearcoat: 0.6,
      clearcoatRoughness: 0.15,
    });
    const solderMat = new THREE.MeshPhysicalMaterial({ color: 0xb6c2d0, metalness: 0.9, roughness: 0.32 });
    const ceramicMat = new THREE.MeshStandardMaterial({ color: 0x161b24, metalness: 0.2, roughness: 0.65 });

    // ---- Layer 5 of 5 (top): palladium core in a brass cathode cup (12 hand-soldered pins, perforated mesh)
    {
      const g = new THREE.Group();

      const cupProfile = [
        [0.0, -0.03],
        [0.4, -0.03],
        [0.47, 0.0],
        [0.5, 0.05],
        [0.5, 0.12],
        [0.46, 0.14],
        [0.43, 0.12],
        [0.42, 0.07],
        [0.3, 0.05],
        [0.0, 0.05],
      ].map((p) => new THREE.Vector2(p[0], p[1]));
      const cup = new THREE.Mesh(new THREE.LatheGeometry(cupProfile, 72), brassMat);
      cup.rotation.x = Math.PI / 2;
      g.add(cup);

      const meshDisc = new THREE.Mesh(
        new THREE.CircleGeometry(0.3, 64),
        new THREE.MeshStandardMaterial({
          color: 0x38bdf8,
          emissive: 0x0ea5e9,
          emissiveIntensity: 1.65,
          metalness: 0.45,
          roughness: 0.25,
          map: texs.meshPerf,
          bumpMap: texs.meshPerf,
          bumpScale: 0.02,
        })
      );
      meshDisc.position.z = 0.053;
      g.add(meshDisc);

      // Glowing palladium ion ring + core glare
      const pdRing = new THREE.Mesh(
        new THREE.TorusGeometry(0.2, 0.028, 20, 72),
        new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0x7fe9ff, emissiveIntensity: 3.4 })
      );
      pdRing.position.z = 0.085;
      g.add(pdRing);
      const pdGlow = makeGlowSprite(0x56d8ff, 1.15, 0.65);
      pdGlow.position.z = 0.1;
      g.add(pdGlow);

      // 12 radial electrode pins with ball tips and solder blobs on the rim
      const pinGeo = new THREE.CylinderGeometry(0.011, 0.016, 0.24, 12);
      const tipGeo = new THREE.SphereGeometry(0.024, 14, 14);
      const blobGeo = new THREE.SphereGeometry(0.03, 12, 12);
      for (let i = 0; i < 12; i++) {
        const a = (i / 12) * Math.PI * 2;
        const pin = new THREE.Mesh(pinGeo, brassMat);
        pin.position.set(Math.cos(a) * 0.3, Math.sin(a) * 0.3, 0.105);
        pin.rotation.z = a - Math.PI / 2;
        g.add(pin);
        const tip = new THREE.Mesh(tipGeo, brassMat);
        tip.position.set(Math.cos(a) * 0.42, Math.sin(a) * 0.42, 0.105);
        g.add(tip);
        const blob = new THREE.Mesh(blobGeo, solderMat);
        blob.scale.set(1, 1, 0.7);
        blob.position.set(Math.cos(a) * 0.475, Math.sin(a) * 0.475, 0.135);
        g.add(blob);
      }

      // 6 hex bolts around the cup collar
      for (let i = 0; i < 6; i++) {
        const a = ((i + 0.5) / 6) * Math.PI * 2;
        const bolt = createHexBolt(0.04, 0.045, solderMat);
        bolt.position.set(Math.cos(a) * 0.585, Math.sin(a) * 0.585, 0.09);
        g.add(bolt);
      }

      registerComponentMeshTree(byId.palladium_core, g, [0, 0.0, 0.1]);
    }

    // ---- Layer 4 of 5: 10 hand-wound helical copper solenoids + jumper wire ring
    {
      const g = new THREE.Group();
      const flangeGeo = new THREE.CylinderGeometry(0.205, 0.205, 0.022, 36);
      const bandGeo = new THREE.TorusGeometry(0.19, 0.012, 10, 40);
      const coreGeo = new THREE.CylinderGeometry(0.14, 0.14, 0.34, 28);
      const blobGeo = new THREE.SphereGeometry(0.036, 14, 14);

      for (let i = 0; i < 10; i++) {
        const a = (i / 10) * Math.PI * 2;
        const station = new THREE.Group();
        station.position.set(Math.cos(a) * 0.94, Math.sin(a) * 0.94, 0.0);
        station.rotation.z = a + Math.PI / 2;

        const core = new THREE.Mesh(coreGeo, ceramicMat);
        core.rotation.z = Math.PI / 2;
        station.add(core);

        // True helical winding (slightly irregular — wound by hand)
        const turns = 11;
        const N = turns * 22;
        const pts = [];
        for (let k = 0; k <= N; k++) {
          const t = k / N;
          const ang = t * turns * Math.PI * 2;
          const r = 0.172 + 0.006 * Math.sin(t * 37 + i) + 0.003 * Math.sin(t * 91 + i * 2);
          const x = (t - 0.5) * 0.3 + 0.004 * Math.sin(t * 53 + i * 1.7);
          pts.push(new THREE.Vector3(x, Math.cos(ang) * r, Math.sin(ang) * r));
        }
        const tubeGeo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), N, 0.0135, 7, false);
        tubeGeo.userData.noEdges = true;
        station.add(new THREE.Mesh(tubeGeo, copperMat));

        [-0.17, 0.17].forEach((fx) => {
          const fl = new THREE.Mesh(flangeGeo, brassMat);
          fl.rotation.z = Math.PI / 2;
          fl.position.x = fx;
          station.add(fl);
        });
        [-0.07, 0.07].forEach((bx) => {
          const band = new THREE.Mesh(bandGeo, ironMat);
          band.rotation.y = Math.PI / 2;
          band.position.x = bx;
          station.add(band);
        });
        [-0.17, 0.17].forEach((sx) => {
          const blob = new THREE.Mesh(blobGeo, solderMat);
          blob.scale.set(1, 0.8, 0.8);
          blob.position.set(sx, -0.19, 0.0);
          station.add(blob);
        });

        g.add(station);
      }

      // Hand-bent jumper wire snaking between the coil packs (closed loop with organic ripple)
      const jPts = [];
      for (let i = 0; i < 60; i++) {
        const a = (i / 60) * Math.PI * 2;
        const r = 0.68 + 0.025 * Math.sin(a * 10) + 0.012 * Math.sin(a * 23);
        jPts.push(new THREE.Vector3(Math.cos(a) * r, Math.sin(a) * r, 0.06 + 0.07 * Math.sin(a * 10)));
      }
      const jumperGeo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(jPts, true), 240, 0.02, 8, true);
      jumperGeo.userData.noEdges = true;
      g.add(new THREE.Mesh(jumperGeo, copperMat));

      registerComponentMeshTree(byId.handwound_coils, g, [0, 0.0, 0.04]);
    }

    // ---- Layer 3 of 5: frosted Perspex ionisation ring with plasma core and bloom between the coils
    {
      const g = new THREE.Group();
      const perspex = new THREE.Mesh(
        new THREE.TorusGeometry(0.94, 0.17, 40, 128),
        new THREE.MeshPhysicalMaterial({
          color: 0xbae6fd,
          emissive: 0x0a84d1,
          emissiveIntensity: 0.7,
          transparent: true,
          opacity: 0.44,
          roughness: 0.14,
          metalness: 0.06,
          clearcoat: 1.0,
          clearcoatRoughness: 0.08,
        })
      );
      g.add(perspex);

      const plasma = new THREE.Mesh(
        new THREE.TorusGeometry(0.94, 0.09, 28, 128),
        new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0x7fe9ff, emissiveIntensity: 3.0, roughness: 0.1 })
      );
      g.add(plasma);

      for (let i = 0; i < 10; i++) {
        const a = ((i + 0.5) / 10) * Math.PI * 2;
        const sp = makeGlowSprite(0x6fe3ff, 0.72, 0.55);
        sp.position.set(Math.cos(a) * 0.94, Math.sin(a) * 0.94, 0.05);
        g.add(sp);
      }

      rotatingNodes.push({ mesh: g, axis: "z", speedFactor: 0.12 });
      registerComponentMeshTree(byId.perspex_plasma_ring, g, [0, 0.0, 0.0]);
    }

    // ---- Layer 2 of 5: missile-scrap iron ring (true through-cut vent slots, rust, hex bolts, brackets)
    {
      const g = new THREE.Group();

      const ringShape = new THREE.Shape();
      ringShape.absarc(0, 0, 1.38, 0, Math.PI * 2, false);
      const inner = new THREE.Path();
      inner.absarc(0, 0, 1.12, 0, Math.PI * 2, true);
      ringShape.holes.push(inner);
      const slotBase = roundedRectShape(0.13, 0.075, 0.03).getPoints(6);
      for (let i = 0; i < 10; i++) {
        const a = ((i + 0.5) / 10) * Math.PI * 2;
        ringShape.holes.push(new THREE.Path(transformPoints(slotBase, a + Math.PI / 2, Math.cos(a) * 1.25, Math.sin(a) * 1.25)));
      }
      const ringGeo = new THREE.ExtrudeGeometry(ringShape, {
        depth: 0.13,
        bevelEnabled: true,
        bevelSegments: 3,
        steps: 1,
        bevelSize: 0.022,
        bevelThickness: 0.026,
        curveSegments: 96,
      });
      ringGeo.center();
      const ring = new THREE.Mesh(ringGeo, ironMat);
      addBevelEdgeHighlight(ring, 0xb8c2d0, 0.2, 32);
      g.add(ring);

      // Hammered outer lip
      const lip = new THREE.Mesh(new THREE.TorusGeometry(1.385, 0.03, 16, 128), ironMat);
      g.add(lip);

      // 10 hex bolts (aligned with the coil positions)
      for (let i = 0; i < 10; i++) {
        const a = (i / 10) * Math.PI * 2;
        const bolt = createHexBolt(0.05, 0.05, solderMat);
        bolt.position.set(Math.cos(a) * 1.25, Math.sin(a) * 1.25, 0.1);
        bolt.rotation.z = a;
        g.add(bolt);
      }

      // 3 mounting brackets
      [90, 210, 330].forEach((deg) => {
        const a = (deg * Math.PI) / 180;
        const br = new THREE.Mesh(createBeveledBoxGeo(0.26, 0.34, 0.12, 0.02, 2), ironMat);
        br.position.set(Math.cos(a) * 1.48, Math.sin(a) * 1.48, 0.0);
        br.rotation.z = a - Math.PI / 2;
        addBevelEdgeHighlight(br, 0xe0a93a, 0.35);
        g.add(br);
      });

      registerComponentMeshTree(byId.scrap_housing, g, [0, 0.0, -0.06]);
    }

    // ---- Layer 1 of 5 (bottom): electromagnet baseplate — spiral copper winding, plaque, terminals, braided leads
    {
      const g = new THREE.Group();

      const plate = new THREE.Mesh(new THREE.CylinderGeometry(1.2, 1.24, 0.12, 96), ironMat);
      plate.rotation.x = Math.PI / 2;
      g.add(plate);

      const rim = new THREE.Mesh(new THREE.TorusGeometry(1.22, 0.05, 20, 128), ironMat);
      rim.position.z = 0.04;
      g.add(rim);

      // Flat spiral electromagnet winding
      const sPts = [];
      const sTurns = 7;
      const SN = sTurns * 44;
      for (let k = 0; k <= SN; k++) {
        const t = k / SN;
        const ang = t * sTurns * Math.PI * 2;
        const r = 0.46 + t * 0.56;
        sPts.push(new THREE.Vector3(Math.cos(ang) * r, Math.sin(ang) * r, 0.085));
      }
      const spiralGeo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(sPts), SN, 0.03, 8, false);
      spiralGeo.userData.noEdges = true;
      g.add(new THREE.Mesh(spiralGeo, copperMat));

      // Brass engraved plaque
      const { tex: plaqueTex } = makeCanvasTexture(512, 512, (ctx, w, h) => {
        const gr = ctx.createRadialGradient(256, 256, 20, 256, 256, 250);
        gr.addColorStop(0, "#c58a2c");
        gr.addColorStop(1, "#7a4d12");
        ctx.fillStyle = gr;
        ctx.fillRect(0, 0, w, h);
        ctx.strokeStyle = "rgba(255,230,160,0.7)";
        ctx.lineWidth = 5;
        ctx.beginPath();
        ctx.arc(256, 256, 236, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillStyle = "#2b1805";
        ctx.font = "bold 30px monospace";
        ctx.textAlign = "center";
        ctx.fillText("PROOF THAT", 256, 222);
        ctx.fillText("TONY STARK", 256, 262);
        ctx.fillText("HAS A HEART", 256, 302);
      });
      const plaque = new THREE.Mesh(
        new THREE.CircleGeometry(0.4, 64),
        new THREE.MeshPhysicalMaterial({ map: plaqueTex, metalness: 0.9, roughness: 0.3, clearcoat: 0.4 })
      );
      plaque.position.z = 0.07;
      g.add(plaque);

      // Terminal posts with nuts
      [-0.3, 0.3].forEach((px, idx) => {
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.16, 20), brassMat);
        post.rotation.x = Math.PI / 2;
        post.position.set(px, -0.98, 0.1);
        g.add(post);
        const nut = createHexBolt(0.075, 0.05, idx === 0 ? brassMat : solderMat);
        nut.position.set(px, -0.98, 0.17);
        g.add(nut);
      });

      // Cloth-braided leads (red / black)
      const redCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(-0.3, -0.98, 0.12),
        new THREE.Vector3(-0.42, -1.3, 0.1),
        new THREE.Vector3(-0.6, -1.55, 0.04),
        new THREE.Vector3(-0.35, -1.78, -0.08),
      ]);
      const blackCurve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(0.3, -0.98, 0.12),
        new THREE.Vector3(0.46, -1.34, 0.08),
        new THREE.Vector3(0.62, -1.58, 0.0),
        new THREE.Vector3(0.3, -1.8, -0.1),
      ]);
      const redGeo = new THREE.TubeGeometry(redCurve, 48, 0.05, 12, false);
      const blackGeo = new THREE.TubeGeometry(blackCurve, 48, 0.05, 12, false);
      redGeo.userData.noEdges = true;
      blackGeo.userData.noEdges = true;
      g.add(new THREE.Mesh(redGeo, new THREE.MeshStandardMaterial({ color: 0xb91c1c, map: rt.braid, bumpMap: rt.braid, bumpScale: 0.6, roughness: 0.82, metalness: 0.05 })));
      g.add(new THREE.Mesh(blackGeo, new THREE.MeshStandardMaterial({ color: 0x1f2937, map: rt.braid, bumpMap: rt.braid, bumpScale: 0.6, roughness: 0.82, metalness: 0.05 })));

      // 3 welded chest-mount brackets
      [90, 210, 330].forEach((deg) => {
        const a = (deg * Math.PI) / 180;
        const br = new THREE.Mesh(createBeveledBoxGeo(0.24, 0.34, 0.12, 0.02, 2), ironMat);
        br.position.set(Math.cos(a) * 1.36, Math.sin(a) * 1.36, -0.02);
        br.rotation.z = a - Math.PI / 2;
        g.add(br);
      });

      registerComponentMeshTree(byId.harness_wires, g, [0, 0.0, -0.22]);
    }
  }

  function buildCustomAssembly3D(modelSpec) {
    const texs = ensurePBRTextures();
    modelSpec.components.forEach((comp) => {
      const p = comp.primitive || {};
      const shape = p.shape || "box";
      const sz = p.size || [0.6, 0.6, 0.6];
      const pos = p.pos || [0, 0, 0];
      const color = p.color || 0x22d3ee;

      const grp = new THREE.Group();
      const mat = new THREE.MeshPhysicalMaterial({
        color,
        emissive: color,
        emissiveIntensity: 0.18,
        metalness: 0.78,
        roughness: 0.24,
        clearcoat: 0.6,
        bumpMap: texs.brushed,
        bumpScale: 0.005,
      });

      if (shape === "cylinder" && comp.id.startsWith("rotor_")) {
        // High-detail Brushless Drone Motor + 3-Blade Propeller Assembly
        const motorBell = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.16, 0.14, 24), mat);
        grp.add(motorBell);
        const propGroup = new THREE.Group();
        propGroup.position.y = 0.08;
        const bladeGeo = createBeveledBoxGeo(sz[0] * 1.15, 0.018, 0.075, 0.004, 1);
        for (let b = 0; b < 3; b++) {
          const pivot = new THREE.Group();
          const blade = new THREE.Mesh(bladeGeo, mat);
          blade.position.x = sz[0] * 0.55;
          blade.rotation.x = 0.25;
          pivot.add(blade);
          pivot.rotation.y = (b / 3) * Math.PI * 2;
          propGroup.add(pivot);
        }
        grp.add(propGroup);
        rotatingNodes.push({ mesh: propGroup, axis: "y", speedFactor: 1.6 });
      } else {
        let geo;
        if (shape === "cylinder") geo = new THREE.CylinderGeometry(sz[0], sz[0], sz[1], 32);
        else if (shape === "torus") geo = new THREE.TorusGeometry(sz[0], sz[1], 20, 48);
        else if (shape === "sphere") geo = new THREE.SphereGeometry(sz[0], 32, 32);
        else if (shape === "cone") geo = new THREE.ConeGeometry(sz[0], sz[1], 32);
        else geo = createBeveledBoxGeo(sz[0], sz[1], sz[2], 0.03, 2);

        const mainMesh = new THREE.Mesh(geo, mat);
        addBevelEdgeHighlight(mainMesh, 0x38bdf8, 0.3);
        grp.add(mainMesh);

        if (shape === "cylinder" || shape === "torus") {
          rotatingNodes.push({ mesh: grp, axis: "y", speedFactor: 0.45 });
        }
      }

      registerComponentMeshTree(comp, grp, pos);
    });
  }

  function rebuildActiveModel3D(modelSpec) {
    if (!modelRootGroup) return;
    while (modelRootGroup.children.length > 0) {
      modelRootGroup.remove(modelRootGroup.children[0]);
    }
    componentEntries = {};
    rotatingNodes = [];
    aioLcdTex = null;
    aioLcdCtx = null;
    lastLcdTemp = -1;

    if (modelSpec.id === "gaming_pc") {
      buildGamingPC3D(modelSpec);
    } else if (modelSpec.id === "jet_engine") {
      buildJetEngine3D(modelSpec);
    } else if (modelSpec.id === "mark6_reactor") {
      buildMark6NewElementReactor3D(modelSpec);
    } else if (modelSpec.id === "cave_reactor") {
      buildCaveMark1Reactor3D(modelSpec);
    } else {
      buildCustomAssembly3D(modelSpec);
    }

    // Add glowing vertical centerline alignment guide & internal core PointLight for stacked reactor models
    verticalAxisGuide = null;
    if (REACTOR_MODELS.indexOf(modelSpec.id) >= 0) {
      const coreLight = new THREE.PointLight(0x38bdf8, 4.2, 5.5);
      coreLight.position.set(0, 0.05, 0.25);
      modelRootGroup.add(coreLight);

      const axisGrp = new THREE.Group();
      const axisPts = [new THREE.Vector3(0, 0.05, -1.95), new THREE.Vector3(0, 0.05, 1.95)];
      const axisGeo = new THREE.BufferGeometry().setFromPoints(axisPts);
      const axisLine = new THREE.Line(
        axisGeo,
        new THREE.LineDashedMaterial({
          color: 0x22d3ee,
          dashSize: 0.08,
          gapSize: 0.05,
          transparent: true,
          opacity: 0.72,
        })
      );
      axisLine.computeLineDistances();
      axisGrp.add(axisLine);

      // Small glowing cyan reference rings along the vertical stack axis
      const nodeGeo = new THREE.RingGeometry(0.05, 0.075, 24);
      const nodeMat = new THREE.MeshBasicMaterial({ color: 0x00ff9d, side: THREE.DoubleSide, transparent: true, opacity: 0.75 });
      [-1.62, -0.78, 0.05, 0.88, 1.68].forEach((zPos) => {
        const ring = new THREE.Mesh(nodeGeo, nodeMat);
        ring.position.set(0, 0.05, zPos);
        axisGrp.add(ring);
      });
      axisGrp.visible = false;
      modelRootGroup.add(axisGrp);
      verticalAxisGuide = axisGrp;
    }

    rebuildAirflowStreams(modelSpec.id);
    startBuildStepReveal(modelSpec.build_steps || []);
  }

  function rebuildAirflowStreams(modelId) {
    if (!airflowGroup) return;
    while (airflowGroup.children.length > 0) {
      airflowGroup.remove(airflowGroup.children[0]);
    }
    airflowParticles = [];

    const streamCount = 14;
    for (let i = 0; i < streamCount; i++) {
      const yOff = ((i % 7) - 3) * 0.28;
      const zOff = (Math.floor(i / 7) - 0.5) * 0.38;
      let pts;
      if (modelId === "jet_engine") {
        pts = [
          new THREE.Vector3(-2.3, yOff * 0.9, zOff),
          new THREE.Vector3(-1.1, yOff * 0.65, zOff * 0.8),
          new THREE.Vector3(0.4, yOff * 0.45, zOff * 0.5),
          new THREE.Vector3(2.3, yOff * 0.55, zOff * 0.6),
        ];
      } else {
        pts = [
          new THREE.Vector3(1.9, yOff - 0.35, zOff),
          new THREE.Vector3(0.75, yOff - 0.25, zOff + 0.12),
          new THREE.Vector3(-0.3, yOff + 0.35, zOff + 0.08),
          new THREE.Vector3(-0.45, 1.85, zOff * 0.7),
        ];
      }
      const curve = new THREE.CatmullRomCurve3(pts);
      const isWarm = i % 2 === 1;
      const lineMat = new THREE.LineBasicMaterial({
        color: isWarm ? 0xff5a1f : 0x22d3ee,
        transparent: true,
        opacity: 0.45,
      });
      const lineGeo = new THREE.BufferGeometry().setFromPoints(curve.getPoints(32));
      airflowGroup.add(new THREE.Line(lineGeo, lineMat));

      const pMesh = new THREE.Mesh(
        new THREE.SphereGeometry(0.042, 8, 8),
        new THREE.MeshBasicMaterial({ color: isWarm ? 0xff6b3d : 0x67e8f9 })
      );
      airflowGroup.add(pMesh);
      airflowParticles.push({ mesh: pMesh, curve, t: (i * 0.13) % 1, speed: 0.35 + (i % 3) * 0.12 });
    }
  }

  function buildHolographicHand3D() {
    const grp = new THREE.Group();
    const jointGeo = new THREE.SphereGeometry(0.036, 10, 10);
    const jointMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.85 });
    const boneMat = new THREE.LineBasicMaterial({ color: 0x22d3ee, transparent: true, opacity: 0.75 });

    // 5 fingers base layout (x, y) around wrist
    const wrist = new THREE.Vector3(0, -0.55, 0);
    const fingerRoots = [
      { bx: -0.28, by: -0.25, len: 0.22, angle: 0.55 }, // Thumb
      { bx: -0.15, by: 0.05, len: 0.28, angle: 0.14 },  // Index
      { bx: -0.02, by: 0.09, len: 0.31, angle: 0.02 },  // Middle
      { bx: 0.11, by: 0.06, len: 0.28, angle: -0.1 },   // Ring
      { bx: 0.23, by: -0.02, len: 0.22, angle: -0.24 }, // Pinky
    ];

    handJoints = [];
    const wristMesh = new THREE.Mesh(jointGeo, jointMat);
    wristMesh.position.copy(wrist);
    grp.add(wristMesh);

    fingerRoots.forEach((f, fIdx) => {
      const chain = [];
      let prev = wrist.clone();
      for (let seg = 0; seg < 4; seg++) {
        const jMesh = new THREE.Mesh(jointGeo, jointMat);
        const restPos = new THREE.Vector3(
          f.bx - Math.sin(f.angle) * seg * f.len * 0.5,
          f.by + seg * f.len,
          seg * 0.04
        );
        jMesh.position.copy(restPos);
        grp.add(jMesh);
        chain.push({ mesh: jMesh, restPos, fIdx, seg });

        const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints([prev, restPos]), boneMat);
        jMesh.userData.boneLine = line;
        jMesh.userData.prevPos = prev.clone();
        grp.add(line);
        prev = restPos.clone();
      }
      handJoints.push(chain);
    });

    // Glowing Amber Pinch Sphere (between thumb & index tip)
    handPinchSphere = new THREE.Mesh(
      new THREE.SphereGeometry(0.14, 20, 20),
      new THREE.MeshBasicMaterial({ color: 0xfbbf24, transparent: true, opacity: 0.65 })
    );
    grp.add(handPinchSphere);

    grp.position.set(-2.1, -0.15, 1.55);
    return grp;
  }

  function startBuildStepReveal(steps) {
    if (buildTimer) clearInterval(buildTimer);
    buildStepsRevealCount = 1;
    renderBuildCard();
    buildTimer = setInterval(() => {
      if (buildStepsRevealCount < steps.length) {
        buildStepsRevealCount++;
        renderBuildCard();
      } else {
        clearInterval(buildTimer);
        buildTimer = null;
      }
    }, 180);
  }

  function renderBuildCard() {
    if (!studioState) return;
    const spec = studioState.model_spec || {};
    const steps = studioState.build_steps || [];
    const titleEl = document.getElementById("h3d-build-title");
    const primEl = document.getElementById("h3d-build-prims");
    const listEl = document.getElementById("h3d-build-list");
    const statusEl = document.getElementById("h3d-build-status");
    const tempEl = document.getElementById("h3d-build-temp-summary");

    if (titleEl) titleEl.textContent = `${(spec.title || "แบบจำลอง 3 มิติ").split("·")[0].trim()} · ${spec.parts_count || steps.length} ชิ้น`;
    if (primEl) primEl.textContent = `${spec.primitives_count || 32} โครงสร้าง`;
    if (statusEl) {
      statusEl.textContent = studioState.exploded
        ? "กำลังแยกชิ้นส่วน..."
        : studioState.airflow_active
        ? "จำลองทิศทางลมทำงาน"
        : studioState.power_level >= 85
        ? "เดินเครื่องเต็มกำลัง 100%"
        : "พร้อมใช้งาน...";
    }
    if (tempEl) {
      if (studioState.active_model === "jet_engine") {
        tempEl.textContent = `แกนกลาง ${studioState.cpu_temp_c}° · ไอเสีย ${studioState.gpu_temp_c}°`;
      } else if (studioState.active_model === "mark6_reactor" || studioState.active_model === "cave_reactor") {
        tempEl.textContent = `แกนกลาง ${studioState.cpu_temp_c}° · ขดลวด ${studioState.gpu_temp_c}°`;
      } else if (spec.is_custom) {
        tempEl.textContent = `แกนกลาง ${studioState.cpu_temp_c}° · สูงสุด ${studioState.gpu_temp_c}°`;
      } else {
        tempEl.textContent = `CPU ${studioState.cpu_temp_c}° · GPU ${studioState.gpu_temp_c}°`;
      }
    }
    if (!listEl) return;

    listEl.innerHTML = steps
      .map((step, i) => {
        const done = i < buildStepsRevealCount;
        return `<div class="h3d-build-step ${done ? "is-done" : ""}">
          <span class="h3d-build-check">${done ? "✓" : "○"}</span>
          <span>${step}</span>
        </div>`;
      })
      .join("");
  }

  function applyStateToUI(state) {
    if (!state) return;
    const prevModelId = studioState ? studioState.active_model : null;
    studioState = state;
    const modelSpec = state.model_spec;

    if (modelSpec && (prevModelId !== modelSpec.id || !componentEntries[modelSpec.components[0]?.id])) {
      rebuildActiveModel3D(modelSpec);
    }

    targetExplode = state.exploded ? 1.0 : 0.0;

    // Update top tabs & toggle states
    document.querySelectorAll(".h3d-tab-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.model === state.active_model);
    });

    const gestureBtn = document.getElementById("h3d-gesture-pill");
    if (gestureBtn) gestureBtn.classList.toggle("is-active", !!state.gesture_active);
    if (handGroup) handGroup.visible = !!state.gesture_active;

    const btnExplode = document.getElementById("h3d-btn-explode");
    const btnPower = document.getElementById("h3d-btn-power");
    const btnAirflow = document.getElementById("h3d-btn-airflow");
    const btnXray = document.getElementById("h3d-btn-xray");
    if (btnExplode) btnExplode.classList.toggle("is-active", !!state.exploded);
    if (btnPower) btnPower.classList.toggle("is-active", state.power_level >= 85);
    if (btnAirflow) btnAirflow.classList.toggle("is-active", !!state.airflow_active);
    if (btnXray) btnXray.classList.toggle("is-active", !!state.xray_active);

    // Center badge style
    const centerPill = document.getElementById("h3d-center-pill");
    const centerText = document.getElementById("h3d-center-pill-text");
    if (centerPill && centerText) {
      centerText.textContent = state.center_badge || "สร้างในรูปแบบ 3 มิติ";
      centerPill.classList.remove("mode-power", "mode-airflow", "mode-inspect");
      if (state.mode === "airflow") centerPill.classList.add("mode-airflow");
      else if (state.power_level >= 85 && state.mode === "full_power") centerPill.classList.add("mode-power");
      else if (state.mode === "inspect" && state.selected_component) centerPill.classList.add("mode-inspect");
    }

    const heatPill = document.getElementById("h3d-heat-pill");
    if (heatPill) heatPill.classList.toggle("h3d-hidden", !state.heat_active);

    const extremeBanner = document.getElementById("h3d-extreme-temp");
    if (extremeBanner) {
      const showCombustionTemp =
        state.active_model === "jet_engine" &&
        (state.selected_component === "combustion_chamber" || state.power_level >= 85);
      extremeBanner.classList.toggle("h3d-hidden", !showCombustionTemp);
    }

    if (airflowGroup) airflowGroup.visible = !!state.airflow_active;

    // Materials & X-ray outline switching per component
    Object.entries(componentEntries).forEach(([cid, entry]) => {
      const isSelected = state.selected_component === cid;
      const useXray = !!state.xray_active && !isSelected;

      entry.meshes.forEach((m) => {
        if (isSelected && (state.heat_active || cid === "gpu_rtx5090" || cid === "combustion_chamber")) {
          m.material = entry.heatMats.get(m.uuid);
        } else if (useXray) {
          m.material = entry.xrayMats.get(m.uuid);
        } else if (state.heat_active && (cid === "gpu_rtx5090" || cid === "combustion_chamber" || cid === "hpt_turbine")) {
          m.material = entry.heatMats.get(m.uuid);
        } else {
          m.material = entry.originalMats.get(m.uuid);
        }
      });

      if (entry.xrayEdgeLines) {
        entry.xrayEdgeLines.forEach((line) => {
          line.visible = useXray;
        });
      }
      if (entry.sprites) {
        entry.sprites.forEach((sp) => {
          sp.visible = !useXray;
        });
      }
    });

    const isHighLoad =
      state.power_level >= 85 ||
      state.mode === "full_power" ||
      state.mode === "airflow" ||
      !!state.heat_active;

    // Update LCD temperature on AIO Cooler
    drawAioLcd(state.cpu_temp_c || 36, isHighLoad);

    // Update parts panel list
    const partsList = document.getElementById("h3d-parts-list");
    const partsCount = document.getElementById("h3d-parts-count");
    if (partsList && modelSpec) {
      if (partsCount) partsCount.textContent = String(modelSpec.components.length);
      partsList.innerHTML = modelSpec.components
        .map((c) => {
          const temp = isHighLoad ? c.load_temp_c : c.base_temp_c;
          const active = state.selected_component === c.id ? "is-selected" : "";
          return `<button class="h3d-part-item ${active}" onclick="window.sendHologram3DCommand('${c.id}')">
            <span>${c.badge}</span>
            <span style="font-family:var(--h3d-font-mono);opacity:0.75;">${temp}°</span>
          </button>`;
        })
        .join("");
    }

    // Update bottom info card (Thai-first)
    const sel = state.selected_component_data;
    const catEl = document.getElementById("h3d-info-cat");
    const tempEl = document.getElementById("h3d-info-temp");
    const descEl = document.getElementById("h3d-info-desc");
    const specsEl = document.getElementById("h3d-info-specs");

    const modeLabelsTh = {
      overview: "มุมมองรวม",
      exploded: "แยกชิ้นส่วน",
      full_power: "เต็มกำลัง 100%",
      airflow: "ทิศทางลมและความร้อน",
      inspect: "ตรวจสอบชิ้นส่วน",
      build: "สร้างโมเดลใหม่",
    };

    if (sel) {
      const curTemp = isHighLoad ? sel.load_temp_c : sel.base_temp_c;
      if (catEl) catEl.textContent = `${sel.category} · ${sel.thai_name || sel.name}`;
      if (tempEl) tempEl.textContent = `${curTemp}°C · ${isHighLoad ? "โหมดโหลดความร้อน" : `โหลด ${state.power_level}%`}`;
      if (descEl) descEl.textContent = sel.description_th || sel.description_en;
      if (specsEl) {
        specsEl.innerHTML = Object.entries(sel.specs || {})
          .map(([k, v]) => `<span class="h3d-spec-tag">${k}: ${v}</span>`)
          .join("");
      }
    } else if (modelSpec) {
      const modeTh = modeLabelsTh[state.mode] || "โหมดมาตรฐาน";
      if (catEl) catEl.textContent = `${modelSpec.title} · ${modeTh}`;
      if (tempEl) {
        if (state.active_model === "jet_engine") {
          tempEl.textContent = `แกนกลาง ${state.cpu_temp_c}°C · ไอเสีย ${state.gpu_temp_c}°C`;
        } else if (state.active_model === "mark6_reactor" || state.active_model === "cave_reactor") {
          tempEl.textContent = `แกนกลาง ${state.cpu_temp_c}°C · ขดลวด ${state.gpu_temp_c}°C`;
        } else if (modelSpec.is_custom) {
          tempEl.textContent = `แกนกลาง ${state.cpu_temp_c}°C · สูงสุด ${state.gpu_temp_c}°C`;
        } else {
          tempEl.textContent = `CPU ${state.cpu_temp_c}°C · GPU ${state.gpu_temp_c}°C`;
        }
      }
      if (descEl) descEl.textContent = state.last_reply_th || state.last_reply || modelSpec.subtitle;
      if (specsEl) specsEl.innerHTML = "";
    }

    renderBuildCard();
  }

  function update2DOverlays() {
    if (!camera || !renderer || !studioState) return;
    const stage = document.getElementById("h3d-stage");
    const svg = document.getElementById("h3d-leader-svg");
    const calloutLayer = document.getElementById("h3d-callout-layer");
    const thermalLayer = document.getElementById("h3d-thermal-layer");
    const bracketEl = document.getElementById("h3d-target-brackets");
    if (!stage || !svg || !calloutLayer || !thermalLayer) return;

    const w = stage.clientWidth;
    const h = stage.clientHeight;
    if (!w || !h) return;

    // 1. Leader lines ONLY when studioState.exploded is active OR a specific component is selected
    const showAllExploded = !!studioState.exploded && explodeProgress > 0.15;
    let svgHtml = "";
    let calloutsHtml = "";

    const worldPos = new THREE.Vector3();
    const boxTmp = new THREE.Box3();
    const isReactorStack = REACTOR_MODELS.indexOf(studioState.active_model) >= 0 && !!studioState.exploded;
    const calloutItems = [];

    Object.entries(componentEntries).forEach(([cid, entry]) => {
      boxTmp.setFromObject(entry.group);
      if (!boxTmp.isEmpty()) {
        boxTmp.getCenter(worldPos);
      } else {
        entry.group.getWorldPosition(worldPos);
      }
      const proj = worldPos.clone().project(camera);
      const sx = (proj.x * 0.5 + 0.5) * w;
      const sy = (-proj.y * 0.5 + 0.5) * h;

      // Selected component target brackets
      if (studioState.selected_component === cid && bracketEl) {
        bracketEl.classList.remove("h3d-hidden");
        const bw = cid === "gpu_rtx5090" ? 260 : 170;
        const bh = cid === "gpu_rtx5090" ? 130 : 120;
        bracketEl.style.left = `${sx - bw / 2}px`;
        bracketEl.style.top = `${sy - bh / 2}px`;
        bracketEl.style.width = `${bw}px`;
        bracketEl.style.height = `${bh}px`;
      }

      if (showAllExploded || studioState.selected_component === cid) {
        calloutItems.push({ cid, entry, sx, sy });
      }
    });

    if (isReactorStack) {
      calloutItems.sort((a, b) => a.sy - b.sy);
    }

    calloutItems.forEach(({ cid, entry, sx, sy }, idx) => {
      const isLeft = isReactorStack ? idx % 2 === 1 : idx % 2 === 0;
      const maxCalloutX = w > 1024 ? w - 340 : w - 135;
      const lx = isReactorStack
        ? Math.max(185, Math.min(maxCalloutX, sx + (isLeft ? -280 : 280)))
        : Math.max(125, Math.min(maxCalloutX, sx + (isLeft ? -115 : 115)));
      const ly = isReactorStack
        ? Math.max(66, Math.min(h - 172, sy))
        : Math.max(55, Math.min(h - 175, sy - 38 + ((idx % 3) - 1) * 18));

      svgHtml += `
        <line x1="${sx.toFixed(1)}" y1="${sy.toFixed(1)}" x2="${lx.toFixed(1)}" y2="${ly.toFixed(1)}"
          stroke="rgba(255,255,255,0.72)" stroke-width="1.35" />
        <circle cx="${sx.toFixed(1)}" cy="${sy.toFixed(1)}" r="4" fill="#ffffff" />
      `;
      const selClass = studioState.selected_component === cid ? "is-selected" : "";
      calloutsHtml += `<div class="h3d-callout-chip ${selClass}" style="left:${lx.toFixed(1)}px;top:${ly.toFixed(1)}px;" onclick="window.sendHologram3DCommand('${cid}')">${entry.spec.badge}</div>`;
    });

    if (!studioState.selected_component && bracketEl) {
      bracketEl.classList.add("h3d-hidden");
    }
    svg.innerHTML = svgHtml;
    calloutLayer.innerHTML = calloutsHtml;

    // 2. ป้ายอุณหภูมิลอยตามตำแหน่ง 3 มิติ (ภาษาไทย)
    let thermalHtml = "";
    if (studioState.power_level >= 75 || studioState.heat_active || studioState.airflow_active) {
      const thermalMap = [
        { cid: "gpu_rtx5090", label: `การ์ดจอ ${studioState.gpu_temp_c}°`, hot: true, dy: -36 },
        { cid: "top_radiator", label: `น้ำหล่อเย็น ${studioState.coolant_temp_c}°`, hot: false, dy: -22 },
        { cid: "ram_modules", label: `แรม ${studioState.ram_temp_c}°`, hot: false, dy: -24 },
        { cid: "psu_unit", label: `พาวเวอร์ ${studioState.psu_temp_c}°`, hot: false, dy: 28 },
        { cid: "vrm_heatsink", label: `ภาคจ่ายไฟ ${studioState.vrm_temp_c}°`, hot: true, dy: -26 },
        { cid: "combustion_chamber", label: `ห้องเผาไหม้ ${studioState.cpu_temp_c}°`, hot: true, dy: -34 },
      ];
      thermalMap.forEach((tm) => {
        const entry = componentEntries[tm.cid];
        if (!entry) return;
        entry.group.getWorldPosition(worldPos);
        const proj = worldPos.clone().project(camera);
        const sx = (proj.x * 0.5 + 0.5) * w;
        const sy = (-proj.y * 0.5 + 0.5) * h + tm.dy;
        thermalHtml += `<div class="h3d-thermal-badge ${tm.hot ? "is-hot" : "is-cool"}" style="left:${sx.toFixed(1)}px;top:${sy.toFixed(1)}px;">${tm.label}</div>`;
      });
    }
    thermalLayer.innerHTML = thermalHtml;
  }

  function animateLoop() {
    if (!isOpen || !renderer || !scene || !camera) return;
    animFrameId = requestAnimationFrame(animateLoop);

    const t = performance.now() * 0.001;

    // Smooth exploded spring interpolation
    explodeProgress += (targetExplode - explodeProgress) * 0.085;
    Object.values(componentEntries).forEach((entry) => {
      const target = entry.basePos.clone().addScaledVector(entry.explodeVec, explodeProgress);
      entry.group.position.lerp(target, 0.14);
    });

    updateModelPose(false);

    // Subtle slow turntable rotation on the floor CAD ring
    if (turntableGroup) {
      turntableGroup.rotation.y = t * 0.08;
    }

    // Spin fans & turbines proportional to power level
    const rpmScale = studioState ? 0.035 + (studioState.power_level / 100) * 0.19 : 0.06;
    rotatingNodes.forEach((rn) => {
      rn.mesh.rotation[rn.axis] += rpmScale * rn.speedFactor;
    });

    // Animate 3D airflow particles
    if (airflowGroup && airflowGroup.visible) {
      airflowParticles.forEach((p) => {
        p.t = (p.t + 0.014 * p.speed) % 1;
        const pt = p.curve.getPoint(p.t);
        p.mesh.position.copy(pt);
      });
    }

    // Animate 3D Articulated Holographic Hand
    if (handGroup && handGroup.visible) {
      const targetX = -2.2 + handPointerNDC.x * 1.1;
      const targetY = -0.25 + handPointerNDC.y * 0.8 + Math.sin(t * 2.1) * 0.04;
      handGroup.position.x += (targetX - handGroup.position.x) * 0.12;
      handGroup.position.y += (targetY - handGroup.position.y) * 0.12;
      handGroup.rotation.y = 0.28 + handPointerNDC.x * 0.18;

      const curl = handIsDragging ? 0.72 : (studioState && studioState.exploded ? 0.1 : 0.28);
      const wristPos = new THREE.Vector3(0, -0.55, 0);
      handJoints.forEach((chain) => {
        let prevJointPos = wristPos;
        chain.forEach((node) => {
          const zCurl = node.seg * curl * 0.14;
          const yCurl = node.seg * curl * -0.06;
          node.mesh.position.set(node.restPos.x, node.restPos.y + yCurl, node.restPos.z + zCurl);
          if (node.mesh.userData.boneLine) {
            node.mesh.userData.boneLine.geometry.setFromPoints([prevJointPos, node.mesh.position]);
          }
          prevJointPos = node.mesh.position;
        });
      });

      if (handPinchSphere) {
        const activePinch = handIsDragging || (studioState && (studioState.exploded || !!studioState.selected_component));
        handPinchSphere.visible = activePinch;
        const pulse = 1 + Math.sin(t * 6) * 0.12;
        handPinchSphere.scale.set(pulse, pulse, pulse);
        handPinchSphere.position.set(-0.22, 0.35, 0.25);
      }
    }

    if (controls) controls.update();
    renderer.render(scene, camera);
    update2DOverlays();
  }

  async function refreshState() {
    try {
      const resp = await fetch(`${API_BASE}/state`);
      if (!resp.ok) return;
      const st = await resp.json();
      applyStateToUI(st);
    } catch (e) {
      console.warn("[Hologram3D] State fetch warning:", e);
    }
  }

  window.sendHologram3DCommand = async function (command, modelId = null) {
    ensureModalDOM();
    try {
      const resp = await fetch(`${API_BASE}/command`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ command, model_id: modelId }),
      });
      if (!resp.ok) return null;
      const data = await resp.json();
      if (data.state) applyStateToUI(data.state);
      return data;
    } catch (e) {
      console.error("[Hologram3D] Command error:", e);
      return null;
    }
  };

  window.submitH3DInput = async function () {
    const inp = document.getElementById("h3d-command-input");
    if (!inp) return;
    const val = inp.value.trim();
    if (!val) return;
    inp.value = "";
    if (/^(?:ปิดโฮโลแกรม|ปิดห้อง|ปิด\s*3\s*มิติ|ปิด\s*3d|ปิดหน้าต่าง|ออก)$/i.test(val)) {
      window.toggleHologram3DStudio(false);
      return;
    }
    await window.sendHologram3DCommand(val);
  };

  window.toggleH3DExplode = function () {
    const nextCmd = studioState && studioState.exploded ? "ประกอบกลับ" : "แยกชิ้นส่วน";
    window.sendHologram3DCommand(nextCmd);
  };

  window.toggleH3DGesture = function () {
    window.sendHologram3DCommand("สลับมือโฮโลแกรม");
  };

  window.isHologram3DStudioOpen = function () {
    return isOpen;
  };

  window.toggleH3DBuildModal = function (force) {
    const m = document.getElementById("h3d-build-modal");
    if (!m) return;
    if (typeof force === "boolean") {
      m.classList.toggle("h3d-hidden", !force);
    } else {
      m.classList.toggle("h3d-hidden");
    }
  };

  window.submitH3DBuild = async function () {
    const inp = document.getElementById("h3d-build-prompt");
    if (!inp) return;
    const prompt = inp.value.trim();
    if (!prompt) return;
    window.toggleH3DBuildModal(false);
    try {
      const resp = await fetch(`${API_BASE}/build`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ prompt }),
      });
      if (resp.ok) {
        const data = await resp.json();
        if (data.state) applyStateToUI(data.state);
      }
    } catch (e) {
      console.error("[Hologram3D] Build error:", e);
    }
  };

  window.toggleHologram3DStudio = async function (force) {
    ensureModalDOM();
    const modal = document.getElementById("hologram-3d-modal");
    if (!modal) return;

    const shouldOpen = typeof force === "boolean" ? force : modal.classList.contains("h3d-hidden");
    if (shouldOpen) {
      modal.classList.remove("h3d-hidden");
      isOpen = true;
      initThreeScene();
      handleResize();
      await refreshState();
      if (!animFrameId) animateLoop();
    } else {
      modal.classList.add("h3d-hidden");
      isOpen = false;
      if (animFrameId) {
        cancelAnimationFrame(animFrameId);
        animFrameId = null;
      }
    }
  };

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && isOpen) {
      window.toggleHologram3DStudio(false);
    }
  });

  async function captureStudioPreviewToServer(snapName) {
    if (!renderer || !scene || !camera || !studioState) return;
    handleResize();

    // Advance interpolation & rotation deterministically (works even if rAF is throttled)
    explodeProgress = targetExplode;
    updateModelPose(true);
    Object.values(componentEntries).forEach((entry) => {
      const target = entry.basePos.clone().addScaledVector(entry.explodeVec, explodeProgress);
      entry.group.position.copy(target);
    });
    if (controls) controls.update();
    renderer.render(scene, camera);

    const W = 1280;
    const H = 820;
    const out = document.createElement("canvas");
    out.width = W;
    out.height = H;
    const ctx = out.getContext("2d");

    // 1. Studio radial dark background + subtle cyan engineering grid
    const bgGrad = ctx.createRadialGradient(W * 0.5, H * 0.45, 40, W * 0.5, H * 0.45, W * 0.65);
    bgGrad.addColorStop(0, "#0a141b");
    bgGrad.addColorStop(0.68, "#05080b");
    bgGrad.addColorStop(1, "#020406");
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);

    ctx.strokeStyle = "rgba(34, 211, 238, 0.038)";
    ctx.lineWidth = 1;
    for (let x = 0; x < W; x += 48) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, H);
      ctx.stroke();
    }
    for (let y = 0; y < H; y += 48) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
      ctx.stroke();
    }

    // 2. Draw live WebGL 3D Render
    ctx.drawImage(renderer.domElement, 0, 53, W, H - 53);

    // 3. Draw Leader Lines & Thai Callout Chips when exploded
    if (studioState.exploded) {
      const isReactorStack = REACTOR_MODELS.indexOf(studioState.active_model) >= 0;
      const worldPos = new THREE.Vector3();
      const boxTmp = new THREE.Box3();
      ctx.font = "600 11px 'Noto Sans Thai', sans-serif";
      const items = Object.entries(componentEntries).map(([, entry]) => {
        boxTmp.setFromObject(entry.group);
        if (!boxTmp.isEmpty()) {
          boxTmp.getCenter(worldPos);
        } else {
          entry.group.getWorldPosition(worldPos);
        }
        const proj = worldPos.clone().project(camera);
        return {
          entry,
          sx: (proj.x * 0.5 + 0.5) * W,
          sy: 53 + (-proj.y * 0.5 + 0.5) * (H - 53),
        };
      });
      if (isReactorStack) {
        items.sort((a, b) => a.sy - b.sy);
      }
      items.forEach(({ entry, sx, sy }, idx) => {
        const isLeft = isReactorStack ? idx % 2 === 1 : idx % 2 === 0;
        const lx = isReactorStack
          ? Math.max(190, Math.min(W - 350, sx + (isLeft ? -285 : 285)))
          : Math.max(150, Math.min(W - 320, sx + (isLeft ? -135 : 135)));
        const ly = isReactorStack
          ? Math.max(76, Math.min(H - 175, sy))
          : Math.max(95, Math.min(H - 210, sy - 28 + ((idx % 3) - 1) * 22));

        ctx.strokeStyle = "rgba(255,255,255,0.75)";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.lineTo(lx, ly);
        ctx.stroke();

        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(sx, sy, 4, 0, Math.PI * 2);
        ctx.fill();

        const label = entry.spec.badge;
        const tw = ctx.measureText(label).width + 20;
        ctx.fillStyle = "rgba(8, 13, 19, 0.9)";
        ctx.strokeStyle = "rgba(0, 255, 157, 0.45)";
        ctx.lineWidth = 1.2;
        ctx.fillRect(lx - tw / 2, ly - 13, tw, 26);
        ctx.strokeRect(lx - tw / 2, ly - 13, tw, 26);
        ctx.fillStyle = "#f8fafc";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(label, lx, ly);
      });
    }

    // 4. Topbar HUD
    ctx.fillStyle = "rgba(6, 10, 14, 0.92)";
    ctx.fillRect(0, 0, W, 52);
    ctx.strokeStyle = "rgba(255,255,255,0.1)";
    ctx.beginPath();
    ctx.moveTo(0, 52);
    ctx.lineTo(W, 52);
    ctx.stroke();

    // Model tabs on top-left
    const tabs = [
      { id: "gaming_pc", label: "คอม RTX 5090" },
      { id: "jet_engine", label: "เครื่องเจ็ท TF-02" },
      { id: "mark6_reactor", label: "เตาอาร์คธาตุใหม่" },
      { id: "cave_reactor", label: "เตาอาร์ครุ่นถ้ำ" },
    ];
    let tx = 86;
    ctx.font = "600 11px 'Noto Sans Thai', sans-serif";
    tabs.forEach((t) => {
      const wTab = ctx.measureText(t.label).width + 20;
      const active = studioState.active_model === t.id;
      ctx.fillStyle = active ? "rgba(0, 255, 157, 0.16)" : "rgba(15, 21, 29, 0.85)";
      ctx.strokeStyle = active ? "rgba(0, 255, 157, 0.5)" : "rgba(255,255,255,0.1)";
      ctx.fillRect(tx, 12, wTab, 28);
      ctx.strokeRect(tx, 12, wTab, 28);
      ctx.fillStyle = active ? "#00ff9d" : "#93a1b1";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(t.label, tx + wTab / 2, 26);
      tx += wTab + 6;
    });

    // Center badge pill
    const badgeTxt = `● ${studioState.center_badge || "สร้างในรูปแบบ 3 มิติ"}`;
    const bw = ctx.measureText(badgeTxt).width + 30;
    ctx.fillStyle = "rgba(10, 18, 22, 0.92)";
    ctx.strokeStyle = "rgba(16, 185, 129, 0.55)";
    ctx.fillRect(W / 2 - bw / 2, 11, bw, 30);
    ctx.strokeRect(W / 2 - bw / 2, 11, bw, 30);
    ctx.fillStyle = "#00ff9d";
    ctx.fillText(badgeTxt, W / 2, 26);

    // 5. Right-hand Parts Panel ("รายการชิ้นส่วน")
    const spec = studioState.model_spec || { components: [], build_steps: [] };
    const px = W - 242;
    const py = 74;
    const pw = 222;
    const ph = 38 + spec.components.length * 32;
    ctx.fillStyle = "rgba(12, 17, 23, 0.88)";
    ctx.strokeStyle = "rgba(255,255,255,0.1)";
    ctx.fillRect(px, py, pw, ph);
    ctx.strokeRect(px, py, pw, ph);
    ctx.fillStyle = "#93a1b1";
    ctx.textAlign = "left";
    ctx.fillText("รายการชิ้นส่วน", px + 14, py + 20);
    ctx.textAlign = "right";
    ctx.fillText(String(spec.components.length), px + pw - 14, py + 20);

    spec.components.forEach((c, i) => {
      const cy = py + 36 + i * 31;
      ctx.fillStyle = "rgba(255,255,255,0.04)";
      ctx.fillRect(px + 10, cy, pw - 20, 26);
      ctx.fillStyle = "#e2e8f0";
      ctx.textAlign = "left";
      ctx.fillText(c.badge, px + 18, cy + 13);
      ctx.fillStyle = "#94a3b8";
      ctx.textAlign = "right";
      ctx.fillText(`${c.base_temp_c}°`, px + pw - 18, cy + 13);
    });

    // 6. Bottom-left Build Card & Bottom-center Info Card
    const bx = 22;
    const by = H - 225;
    ctx.fillStyle = "rgba(12, 17, 23, 0.88)";
    ctx.strokeStyle = "rgba(255,255,255,0.1)";
    ctx.fillRect(bx, by, 272, 200);
    ctx.strokeRect(bx, by, 272, 200);
    ctx.fillStyle = "#00ff9d";
    ctx.textAlign = "left";
    ctx.fillText(`${(spec.title || "").split("·")[0].trim()} · ${spec.parts_count} ชิ้น`, bx + 14, by + 20);
    ctx.textAlign = "right";
    ctx.fillText(`${spec.primitives_count} โครงสร้าง`, bx + 258, by + 20);

    (spec.build_steps || []).slice(0, 5).forEach((st, i) => {
      ctx.fillStyle = "#d1fae5";
      ctx.textAlign = "left";
      ctx.fillText(`✓ ${st.slice(0, 32)}`, bx + 14, by + 48 + i * 24);
    });
    ctx.fillStyle = "#22d3ee";
    ctx.fillText(studioState.exploded ? "กำลังแยกชิ้นส่วน..." : "พร้อมใช้งาน...", bx + 14, by + 182);
    ctx.textAlign = "right";
    ctx.fillText(`แกนกลาง ${studioState.cpu_temp_c}° · ขดลวด ${studioState.gpu_temp_c}°`, bx + 258, by + 182);

    // Bottom-center Info Card
    const ix = 320;
    const iy = H - 140;
    const iw = 640;
    ctx.fillStyle = "rgba(14, 20, 27, 0.94)";
    ctx.strokeStyle = "rgba(255,255,255,0.12)";
    ctx.fillRect(ix, iy, iw, 114);
    ctx.strokeRect(ix, iy, iw, 114);
    ctx.fillStyle = "#00ff9d";
    ctx.textAlign = "left";
    ctx.font = "700 12px 'Noto Sans Thai', sans-serif";
    ctx.fillText(`${spec.title} · ${studioState.exploded ? "แยกชิ้นส่วน" : "มุมมองรวม"}`, ix + 18, iy + 26);
    ctx.fillStyle = "#fbbf24";
    ctx.textAlign = "right";
    ctx.fillText(`แกนกลาง ${studioState.cpu_temp_c}°C · ขดลวด ${studioState.gpu_temp_c}°C`, ix + iw - 18, iy + 26);
    ctx.fillStyle = "#f3f6fa";
    ctx.textAlign = "left";
    ctx.font = "500 13px 'Noto Sans Thai', sans-serif";
    ctx.fillText(studioState.last_reply_th || spec.subtitle || "", ix + 18, iy + 56);
    ctx.fillStyle = "#93a1b1";
    ctx.font = "400 12px 'Noto Sans Thai', sans-serif";
    ctx.fillText(spec.subtitle || "", ix + 18, iy + 84);

    await fetch(`${API_BASE}/save_preview`, {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ name: snapName, image: out.toDataURL("image/png") }),
    });
  }

  // Auto-open 3D Hologram Studio if ?h3d=<model> or ?studio=1 is present in URL
  function checkUrlAutoOpen() {
    try {
      const params = new URLSearchParams(window.location.search);
      const h3dModel = params.get("h3d") || params.get("model");
      const cmdParam = params.get("cmd");
      const snapParam = params.get("snap");
      const openStudio = params.get("studio") === "1" || !!h3dModel || !!snapParam;
      if (openStudio) {
        setTimeout(async () => {
          await window.toggleHologram3DStudio(true);
          if (h3dModel) {
            await window.sendHologram3DCommand(h3dModel, h3dModel);
          }
          if (cmdParam) {
            await window.sendHologram3DCommand(cmdParam);
          }
          if (snapParam) {
            setTimeout(() => {
              captureStudioPreviewToServer(snapParam);
            }, 600);
          }
        }, 200);
      }
    } catch (_) {}
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", checkUrlAutoOpen);
  } else {
    checkUrlAutoOpen();
  }
})();
