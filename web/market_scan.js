(() => {
  const video = document.getElementById("cam-video");
  const canvas = document.getElementById("snap-canvas");
  const frozenStage = document.getElementById("frozen-stage");
  const frozenFrame = document.getElementById("frozen-frame");
  const hudCard = document.getElementById("hud-card");
  const reticleStage = document.getElementById("reticle-stage");
  const captureToast = document.getElementById("capture-toast");
  const toastIcon = document.getElementById("toast-icon");
  const toastTitle = document.getElementById("toast-title");
  const toastSub = document.getElementById("toast-sub");
  const btnRetakeTop = document.getElementById("btn-retake-top");
  const btnRetakeMain = document.getElementById("btn-retake-main");

  const askingInput = document.getElementById("asking-input");
  const currencySelect = document.getElementById("currency-select");
  const hintInput = document.getElementById("hint-input");
  const reticleRing = document.getElementById("reticle-ring");
  const reticleCaption = document.getElementById("reticle-caption");
  const topBadge = document.getElementById("top-badge");
  const itemTitle = document.getElementById("item-title");
  const itemSub = document.getElementById("item-sub");
  const metricOrig = document.getElementById("metric-orig");
  const metricCond = document.getElementById("metric-cond");
  const metricResale = document.getElementById("metric-resale");
  const verdictPill = document.getElementById("verdict-pill");
  const profitBanner = document.getElementById("profit-banner");
  const profitText = document.getElementById("profit-text");
  const priceSourceTag = document.getElementById("price-source-tag");
  const detailsBox = document.getElementById("details-box");
  const cuesLeft = document.getElementById("cues-left");
  const cuesRight = document.getElementById("cues-right");
  const scanBtn = document.getElementById("btn-shutter-main");
  const tabSingle = document.getElementById("tab-single");
  const tabWide = document.getElementById("tab-wide");
  const wideSvgLayer = document.getElementById("wide-svg-layer");
  const widePinsLayer = document.getElementById("wide-pins-layer");
  const worthFloat = document.getElementById("worth-float");
  const fileUpload = document.getElementById("file-upload");
  let toastHideTimer = null;

  const ANGLE_LABELS = ["ANGLE 1: FRONT", "ANGLE 2: BACK", "ANGLE 3: PROFILE"];
  let capturedImages = [];
  let currentStream = null;
  let facingMode = "environment";
  let lastScanData = null;
  let autoTimers = [];
  let isFrozen = false;
  let activeMode = "inspect"; // 'inspect' | 'wide'

  function playRadarPing(freq = 880, dur = 0.09) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const ctx = new AC();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, ctx.currentTime);
      gain.gain.setValueAtTime(0.06, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + dur);
    } catch (_) {}
  }

  function showToast(title, sub, opts = {}) {
    if (!captureToast) return;
    if (toastHideTimer) {
      clearTimeout(toastHideTimer);
      toastHideTimer = null;
    }
    toastTitle.textContent = title;
    toastSub.textContent = sub || "";
    toastIcon.textContent = opts.error ? "!" : "✓";
    captureToast.classList.add("show");
    captureToast.classList.toggle("error", Boolean(opts.error));
    captureToast.classList.toggle("wide-pos", Boolean(opts.widePos));
    if (opts.autoHideMs) {
      toastHideTimer = setTimeout(() => hideToast(), opts.autoHideMs);
    }
  }

  function hideToast() {
    if (!captureToast) return;
    if (toastHideTimer) {
      clearTimeout(toastHideTimer);
      toastHideTimer = null;
    }
    captureToast.classList.remove("show", "error", "wide-pos");
  }
  if (captureToast) {
    captureToast.style.cursor = "pointer";
    captureToast.addEventListener("click", hideToast);
  }

  function freezePhoto(dataUrl, mode = "inspect") {
    if (!frozenStage || !frozenFrame) return;
    isFrozen = true;
    frozenFrame.src = dataUrl;
    frozenStage.classList.add("active");
    frozenStage.classList.toggle("cover-mode", mode === "inspect");
    if (btnRetakeTop) btnRetakeTop.classList.add("show");
    if (btnRetakeMain) btnRetakeMain.classList.add("show");
    if (mode === "wide") {
      if (hudCard) hudCard.classList.add("hidden");
      if (reticleStage) reticleStage.classList.add("hidden");
    } else {
      if (hudCard) hudCard.classList.remove("hidden");
      if (reticleStage) reticleStage.classList.remove("hidden");
    }
  }

  window.setScanMode = function setScanMode(mode) {
    activeMode = mode === "wide" ? "wide" : "inspect";
    window.unfreezeCamera(
      activeMode === "wide"
        ? "จัดเฟรมให้เห็นทั้งถาด แล้วกดปุ่ม 📸 กดถ่ายทั้งถาด"
        : "เล็งสินค้าให้อยู่ในวงกลม แล้วกดปุ่ม 📸 กดถ่ายสแกน"
    );
    if (activeMode === "wide") {
      if (hudCard) hudCard.classList.add("hidden");
      if (reticleStage) reticleStage.classList.add("hidden");
      if (scanBtn) {
        scanBtn.textContent = "📸 กดถ่ายทั้งถาด";
        scanBtn.style.background = "linear-gradient(135deg, #f59e0b, #fbbf24)";
      }
      if (tabWide) tabWide.style.borderColor = "#f59e0b";
      if (tabSingle) tabSingle.style.borderColor = "rgba(255,255,255,0.16)";
      topBadge.textContent = "โหมดถาด";
    } else {
      if (hudCard) hudCard.classList.remove("hidden");
      if (reticleStage) reticleStage.classList.remove("hidden");
      if (scanBtn) {
        scanBtn.textContent = "📸 กดถ่ายสแกน";
        scanBtn.style.background = "";
      }
      if (tabSingle) tabSingle.style.borderColor = "#22c55e";
      if (tabWide) tabWide.style.borderColor = "rgba(255,255,255,0.16)";
      topBadge.textContent = "ชิ้นเดียว";
    }
  };

  window.triggerActiveShutter = function triggerActiveShutter() {
    if (activeMode === "wide") {
      window.runWideTrayScan();
    } else {
      window.runMarketScan();
    }
  };

  window.unfreezeCamera = function unfreezeCamera(msg = null) {
    autoTimers.forEach((t) => clearTimeout(t));
    autoTimers = [];
    isFrozen = false;
    capturedImages = [];
    renderThumbs();
    if (frozenStage) frozenStage.classList.remove("active", "cover-mode");
    if (frozenFrame) frozenFrame.src = "";
    if (wideSvgLayer) wideSvgLayer.innerHTML = "";
    if (widePinsLayer) widePinsLayer.innerHTML = "";
    if (hudCard) hudCard.classList.toggle("hidden", activeMode === "wide");
    if (reticleStage) reticleStage.classList.toggle("hidden", activeMode === "wide");
    if (btnRetakeTop) btnRetakeTop.classList.remove("show");
    if (btnRetakeMain) btnRetakeMain.classList.remove("show");
    if (scanBtn) scanBtn.disabled = false;
    if (worthFloat) worthFloat.style.display = "none";
    reticleRing.classList.remove("scanning", "done");
    cuesLeft.innerHTML = "";
    cuesRight.innerHTML = "";
    hideToast();
    topBadge.textContent = activeMode === "wide" ? "โหมดถาด" : "LIVE";
    topBadge.className = "top-status-badge";
    reticleCaption.textContent =
      msg ||
      (activeMode === "wide"
        ? "จัดเฟรมให้เห็นทั้งถาด แล้วกดปุ่ม 📸 กดถ่ายทั้งถาด"
        : "เปิดกล้องสดแล้ว • กดปุ่ม 📸 กดถ่ายสแกน");
  };

  function authHeaders() {
    const headers = {
      "Content-Type": "application/json",
      "ngrok-skip-browser-warning": "true",
    };
    if (window.JARVIS_API_TOKEN) {
      headers["X-JARVIS-TOKEN"] = window.JARVIS_API_TOKEN;
    }
    return headers;
  }

  function currencySymbol(cur) {
    return cur === "USD" ? "$" : "฿";
  }

  function fmtMoney(val, cur) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "--";
    const num = Number(val);
    return `${currencySymbol(cur)}${Math.round(num).toLocaleString("en-US")}`;
  }

  async function initCamera() {
    if (currentStream) {
      currentStream.getTracks().forEach((t) => t.stop());
      currentStream = null;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      reticleCaption.textContent = "ไม่พบกล้อง Webcam — ใช้ปุ่ม 📁 อัปโหลดรูปแทนได้เลยครับ";
      return;
    }
    try {
      currentStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facingMode }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      video.srcObject = currentStream;
      reticleCaption.textContent = "กล้องพร้อมแล้ว • กด ⚡ ถ่ายชิ้นเดียว หรือ ⊞ ถ่ายทั้งถาด";
    } catch (err) {
      try {
        currentStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        video.srcObject = currentStream;
        reticleCaption.textContent = "กล้อง Webcam พร้อมแล้ว • กด ⚡ ถ่ายชิ้นเดียวได้เลย";
      } catch (e2) {
        reticleCaption.textContent = "เปิดกล้องไม่ได้ — ใช้ปุ่ม 📁 อัปโหลดภาพแทนได้ครับ";
      }
    }
  }

  function grabVideoFrame() {
    if (!video.videoWidth || !video.videoHeight) return null;
    const maxW = 1024;
    const scale = Math.min(1, maxW / video.videoWidth);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    const ctx = canvas.getContext("2d");
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.84);
  }

  function renderThumbs() {
    for (let i = 0; i < 3; i++) {
      const slot = document.getElementById(`slot-${i}`);
      if (!slot) continue;
      slot.innerHTML = "";
      if (capturedImages[i]) {
        const img = document.createElement("img");
        img.src = capturedImages[i];
        img.alt = `Angle ${i + 1}`;
        slot.appendChild(img);
      } else {
        slot.textContent = `มุม ${i + 1}`;
      }
    }
  }

  window.captureAngle = function captureAngle() {
    if (isFrozen) window.unfreezeCamera();
    const frame = grabVideoFrame();
    if (!frame) {
      reticleCaption.textContent = "ยังไม่พบภาพจากกล้อง กรุณาเปิดกล้องหรืออัปโหลดรูป";
      return;
    }
    if (capturedImages.length >= 3) capturedImages.shift();
    capturedImages.push(frame);
    renderThumbs();
    playRadarPing(860, 0.07);
    reticleCaption.textContent = `เก็บแล้ว ${capturedImages.length}/3 มุม • พลิกมุมเพิ่มหรือกด ⚡ ถ่ายชิ้นเดียว`;
  };

  window.clearAngles = function clearAngles() {
    window.unfreezeCamera("ล้างมุมแล้ว • พร้อมสแกนใหม่");
  };

  window.runAuto360Scan = function runAuto360Scan() {
    window.unfreezeCamera();
    reticleRing.classList.add("scanning");
    topBadge.textContent = "360° SCAN";

    const steps = [
      { delay: 0, msg: "กำลังถ่ายด้านหน้า (1/3)..." },
      { delay: 1900, msg: "พลิกด้านหลัง (2/3)..." },
      { delay: 3800, msg: "เอียงด้านข้าง (3/3)..." },
    ];
    steps.forEach((st, idx) => {
      const t = setTimeout(() => {
        reticleCaption.textContent = st.msg;
        const f = grabVideoFrame();
        if (f) {
          capturedImages.push(f);
          renderThumbs();
          playRadarPing(idx === 2 ? 1120 : 840, 0.08);
        }
        if (idx === steps.length - 1) {
          if (capturedImages.length > 0) {
            freezePhoto(capturedImages[capturedImages.length - 1], "inspect");
            showToast(
              "✓ ถ่ายครบ 3 มุมแล้ว! ยกกล้องออกได้เลย",
              "กำลังรวมภาพและค้นราคากลางทั่วโลก..."
            );
          }
          window.runMarketScan(true);
        }
      }, st.delay);
      autoTimers.push(t);
    });
  };

  // Mode A: Wide Tray Scan — freezes 1 photo, shows checkmark to lower camera,
  // draws circles around EVERY detected product + price tag on EVERY circle!
  window.runWideTrayScan = async function runWideTrayScan() {
    const f = grabVideoFrame() || (capturedImages.length > 0 ? capturedImages[capturedImages.length - 1] : null);
    if (!f) {
      reticleCaption.textContent = "กรุณาเปิดกล้องหรืออัปโหลดภาพถาดก่อนครับ";
      return;
    }

    if (scanBtn) scanBtn.disabled = true;
    if (wideSvgLayer) wideSvgLayer.innerHTML = "";
    if (widePinsLayer) widePinsLayer.innerHTML = "";
    freezePhoto(f, "wide");
    topBadge.textContent = "TRAY SCAN...";
    topBadge.className = "top-status-badge";
    playRadarPing(880, 0.08);
    showToast(
      "✓ ถ่ายทั้งถาดแล้ว! ยกกล้องออกได้เลย",
      "กำลังวาดกรอบตามรูปทรงสินค้าทุกชิ้นและติดป้ายราคา...",
      { widePos: true }
    );

    try {
      const resp = await fetch("/api/v2/market_scan/wide", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ image: f, currency: currencySelect.value }),
      });
      const data = await resp.json();
      if (!data.ok) {
        showToast("ตรวจจับสินค้าไม่สำเร็จ", data.error || "กด 📸 ถ่ายใหม่ เพื่อลองอีกครั้ง", {
          error: true,
          widePos: true,
        });
        return;
      }

      topBadge.textContent = `✓ พบ ${data.count} ชิ้น`;
      topBadge.className = "top-status-badge buy";
      playRadarPing(1180, 0.12);

      const svgNS = "http://www.w3.org/2000/svg";
      (data.items || []).forEach((it) => {
        const isBest = it.id === data.best_pick_id;
        const shape = it.shape || "rounded_rect";
        const hasPoly = shape === "polygon" && Array.isArray(it.contour_pct) && it.contour_pct.length >= 4;

        if (hasPoly && wideSvgLayer) {
          const poly = document.createElementNS(svgNS, "polygon");
          poly.setAttribute(
            "points",
            it.contour_pct.map((pt) => `${pt[0]},${pt[1]}`).join(" ")
          );
          poly.setAttribute("fill", isBest ? "rgba(245,158,11,0.12)" : "rgba(0,229,255,0.07)");
          poly.setAttribute("stroke", isBest ? "#f59e0b" : "#00e5ff");
          poly.setAttribute("stroke-width", isBest ? "0.8" : "0.65");
          poly.setAttribute("stroke-linejoin", "round");
          wideSvgLayer.appendChild(poly);
        }

        const circle = document.createElement("div");
        circle.className = `tray-circle shape-${hasPoly ? "polygon" : shape} ${isBest ? "best" : ""}`;
        circle.style.left = `${Math.max(1, Math.min(95, it.left_pct))}%`;
        circle.style.top = `${Math.max(1, Math.min(95, it.top_pct))}%`;
        circle.style.width = `${Math.max(5, Math.min(94, it.w_pct))}%`;
        circle.style.height = `${Math.max(5, Math.min(94, it.h_pct))}%`;
        circle.title = `${it.label || ""} (${it.price_label || "?"})`;

        const topStack = document.createElement("div");
        topStack.className = `tray-top-stack ${it.top_pct < 16 ? "inside-top" : ""}`;
        if (isBest) {
          const bestTag = document.createElement("div");
          bestTag.className = "tray-best-tag";
          bestTag.textContent = "★ น่าส่องสุด";
          topStack.appendChild(bestTag);
        }
        const priceTag = document.createElement("div");
        priceTag.className = "tray-price-tag";
        priceTag.textContent = it.price_label || "?";
        topStack.appendChild(priceTag);
        circle.appendChild(topStack);

        const nameTag = document.createElement("div");
        nameTag.className = "tray-item-name";
        nameTag.textContent = it.label || `Item #${it.id}`;
        circle.appendChild(nameTag);

        circle.addEventListener("click", () => {
          hintInput.value = it.label || "";
          window.setScanMode("inspect");
          reticleCaption.textContent = `เลือก "${it.label}" • จ่อใกล้แล้วกด 📸 กดถ่ายสแกน เพื่อเช็กราคาจริง`;
        });

        if (widePinsLayer) widePinsLayer.appendChild(circle);
      });

      showToast(
        `✓ สแกนเสร็จแล้ว! พบ ${data.count} ชิ้น`,
        data.best_pick_reason_th || data.disclaimer_th || "คลิกที่ชิ้นที่สนใจเพื่อส่องเจาะลึก",
        { widePos: true, autoHideMs: 2400 }
      );
    } catch (err) {
      showToast("เชื่อมต่อไม่สำเร็จ", err.message, { error: true, widePos: true });
    } finally {
      if (scanBtn) scanBtn.disabled = false;
    }
  };

  window.switchCamera = function switchCamera() {
    facingMode = facingMode === "environment" ? "user" : "environment";
    initCamera();
  };

  fileUpload.addEventListener("change", (ev) => {
    const file = ev.target.files && ev.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result);
      if (capturedImages.length >= 3) capturedImages.shift();
      capturedImages.push(dataUrl);
      renderThumbs();
      freezePhoto(dataUrl, "inspect");
      showToast("✓ อัปโหลดรูปแล้ว!", "กด ⚡ ถ่ายชิ้นเดียว เพื่อวิเคราะห์ หรือ ⊞ ถ่ายทั้งถาด เพื่อวงกลมทุกชิ้น");
      reticleCaption.textContent = `พร้อมสแกนรูปที่อัปโหลด (${capturedImages.length}/3 มุม)`;
    };
    reader.readAsDataURL(file);
    fileUpload.value = "";
  });

  function renderDeal(deal, market) {
    const cur = deal.currency || currencySelect.value || "THB";
    if (deal.resale_low != null && deal.resale_high != null) {
      metricResale.textContent = `${fmtMoney(deal.resale_low, cur)}–${fmtMoney(deal.resale_high, cur)}`;
      if (worthFloat && deal.resale_mid != null) {
        worthFloat.style.display = "block";
        worthFloat.textContent = `≈ ${fmtMoney(deal.resale_mid, cur)}`;
      }
    } else {
      metricResale.textContent = "ไม่พบราคา";
      if (worthFloat) worthFloat.style.display = "none";
    }

    const v = deal.verdict || "CHECK";
    verdictPill.textContent = v;
    verdictPill.className = `verdict-pill ${v}`;
    topBadge.textContent = v;
    topBadge.className = `top-status-badge ${v.toLowerCase()}`;

    profitBanner.style.display = "flex";
    profitBanner.className = `profit-banner ${v.toLowerCase()}`;
    if (deal.asking_price != null && deal.resale_mid != null) {
      const sign = deal.estimated_profit >= 0 ? "+" : "";
      profitText.textContent = `ตั้งขาย ${fmtMoney(deal.asking_price, cur)} • ราคากลาง ~${fmtMoney(deal.resale_mid, cur)} • ส่วนต่าง ${sign}${fmtMoney(deal.estimated_profit, cur)} (${sign}${deal.roi_percent}%)`;
    } else {
      profitText.textContent = deal.verdict_reason_th || "";
    }
    if (market) {
      priceSourceTag.textContent =
        market.price_source === "live_global_web"
          ? `🌐 เว็บโลกจริง (${market.sample_count} ราคา)`
          : market.price_source === "ai_reference_estimate"
          ? "🤖 ประเมินอ้างอิง AI"
          : "ไม่มีข้อมูลราคา";
    }
  }

  function renderCues(container, cues) {
    container.innerHTML = "";
    (cues || []).slice(0, 3).forEach((c) => {
      const div = document.createElement("div");
      div.className = `cue-chip ${c.status === "warn" ? "warn" : ""}`;
      const b = document.createElement("b");
      b.textContent = c.label || "Detail";
      const span = document.createElement("span");
      span.textContent = c.note || "";
      div.appendChild(b);
      div.appendChild(span);
      container.appendChild(div);
    });
  }

  function renderShapeItem(it, opts = {}) {
    const isSingle = Boolean(opts.isSingle);
    const isBest = Boolean(opts.isBest);
    const shape = it.shape || "rounded_rect";
    const hasPoly = shape === "polygon" && Array.isArray(it.contour_pct) && it.contour_pct.length >= 4;
    const strokeColor = opts.strokeColor || (isBest ? "#f59e0b" : "#00e5ff");
    const svgNS = "http://www.w3.org/2000/svg";

    if (hasPoly && wideSvgLayer) {
      const poly = document.createElementNS(svgNS, "polygon");
      poly.setAttribute("points", it.contour_pct.map((pt) => `${pt[0]},${pt[1]}`).join(" "));
      poly.setAttribute("fill", isBest ? "rgba(245,158,11,0.12)" : "rgba(0,229,255,0.06)");
      poly.setAttribute("stroke", strokeColor);
      poly.setAttribute("stroke-width", isBest || isSingle ? "0.8" : "0.65");
      poly.setAttribute("stroke-linejoin", "round");
      wideSvgLayer.appendChild(poly);
    }

    const box = document.createElement("div");
    box.className = `tray-circle shape-${hasPoly ? "polygon" : shape} ${isBest && !isSingle ? "best" : ""}`;
    box.style.left = `${Math.max(1, Math.min(95, it.left_pct))}%`;
    box.style.top = `${Math.max(1, Math.min(95, it.top_pct))}%`;
    box.style.width = `${Math.max(5, Math.min(94, it.w_pct))}%`;
    box.style.height = `${Math.max(5, Math.min(94, it.h_pct))}%`;
    if (!hasPoly && isSingle) {
      box.style.borderColor = strokeColor;
    }
    box.title = `${it.label || ""} (${it.price_label || "?"})`;

    const topStack = document.createElement("div");
    const topThreshold = isSingle ? 28 : 16;
    topStack.className = `tray-top-stack ${it.top_pct < topThreshold ? "inside-top" : ""}`;
    if (!isSingle && isBest) {
      const bestTag = document.createElement("div");
      bestTag.className = "tray-best-tag";
      bestTag.textContent = "★ น่าส่องสุด";
      topStack.appendChild(bestTag);
    }
    const priceTag = document.createElement("div");
    priceTag.className = "tray-price-tag";
    priceTag.style.borderColor = strokeColor;
    priceTag.textContent = it.price_label || "?";
    topStack.appendChild(priceTag);
    box.appendChild(topStack);

    const nameTag = document.createElement("div");
    nameTag.className = "tray-item-name";
    nameTag.textContent = it.label || `Item #${it.id}`;
    box.appendChild(nameTag);

    if (typeof opts.onClick === "function") {
      box.addEventListener("click", opts.onClick);
    }
    if (widePinsLayer) widePinsLayer.appendChild(box);
  }

  window.runMarketScan = async function runMarketScan(fromAuto360 = false) {
    if (wideSvgLayer) wideSvgLayer.innerHTML = "";
    if (widePinsLayer) widePinsLayer.innerHTML = "";
    let framesToSend = capturedImages.length > 0 ? [...capturedImages] : [];
    if (framesToSend.length === 0) {
      const f = grabVideoFrame();
      if (f) {
        framesToSend = [f];
        capturedImages = [f];
        renderThumbs();
      }
    }

    if (framesToSend.length === 0) {
      reticleCaption.textContent = "กรุณาเปิดกล้องหรืออัปโหลดภาพอย่างน้อย 1 รูปครับ";
      return;
    }

    // Freeze the FIRST/PRIMARY shot in contain mode (never cropped!) so the detected outline aligns 1:1!
    freezePhoto(framesToSend[0], "wide");
    if (hudCard) hudCard.classList.remove("hidden");
    if (reticleStage) reticleStage.classList.remove("hidden");
    if (!fromAuto360) {
      playRadarPing(920, 0.08);
      showToast(
        "✓ ถ่ายภาพแล้ว! ยกกล้องออกได้เลย",
        `กำลังวิเคราะห์ ${framesToSend.length} มุม และค้นราคากลางทั่วโลก...`
      );
    }

    scanBtn.disabled = true;
    reticleRing.classList.remove("done");
    reticleRing.classList.add("scanning");
    topBadge.textContent = "SCANNING...";
    topBadge.className = "top-status-badge";
    reticleCaption.textContent = `กำลังวิเคราะห์ ${framesToSend.length} มุม & ค้นราคากลางทั่วโลก...`;

    try {
      const resp = await fetch("/api/v2/market_scan/analyze", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          images: framesToSend,
          asking_price: askingInput.value !== "" ? Number(askingInput.value) : null,
          currency: currencySelect.value,
          hint: hintInput.value,
          angle_labels: ANGLE_LABELS.slice(0, framesToSend.length),
        }),
      });
      const data = await resp.json();
      if (!data.ok) {
        reticleCaption.textContent = data.error || "สแกนไม่สำเร็จ";
        topBadge.textContent = "ERROR";
        showToast("สแกนไม่สำเร็จ", data.error || "กด 📸 ถ่ายใหม่ เพื่อลองอีกครั้ง", { error: true });
        return;
      }

      lastScanData = data;
      itemTitle.textContent = data.item.name || "Unknown Item";
      itemSub.textContent = [data.item.category, data.item.origin_era].filter(Boolean).join(" • ") || `${data.item.angles_scanned} angle(s)`;

      metricOrig.textContent = data.inspection.original_score != null ? `${data.inspection.original_score}%` : "--%";
      metricCond.textContent = data.inspection.condition_score != null ? `${data.inspection.condition_score}%` : "--%";

      renderCues(cuesLeft, data.inspection.authenticity_cues);
      renderCues(cuesRight, data.inspection.condition_cues);
      renderDeal(data.deal, data.market);

      // Draw shape-matched outline directly around the scanned item on the frozen photo!
      if (wideSvgLayer) wideSvgLayer.innerHTML = "";
      if (widePinsLayer) widePinsLayer.innerHTML = "";
      if (data.primary_box) {
        const cur = data.deal.currency || currencySelect.value || "THB";
        const singleColor =
          data.deal.verdict === "BUY"
            ? "#22c55e"
            : data.deal.verdict === "PASS"
            ? "#ef4444"
            : "#00e5ff";
        renderShapeItem(
          {
            ...data.primary_box,
            id: "single",
            label: data.item.name || "Item",
            price_label: data.deal.resale_mid != null ? `≈ ${fmtMoney(data.deal.resale_mid, cur)}` : "?",
          },
          { isSingle: true, strokeColor: singleColor }
        );
        if (reticleStage) reticleStage.classList.add("hidden");
      }

      detailsBox.style.display = "block";
      detailsBox.innerHTML = "";
      const sumDiv = document.createElement("div");
      const bSum = document.createElement("b");
      bSum.textContent = "สรุป: ";
      sumDiv.appendChild(bSum);
      sumDiv.appendChild(document.createTextNode(`${data.item.summary_th || "-"} `));
      const metaSpan = document.createElement("span");
      metaSpan.style.opacity = "0.65";
      metaSpan.textContent = `(${data.model}, ${data.latency_ms} ms)`;
      sumDiv.appendChild(metaSpan);
      detailsBox.appendChild(sumDiv);

      const sources = data.market.sources || [];
      if (sources.length > 0) {
        const srcDiv = document.createElement("div");
        srcDiv.style.marginTop = "4px";
        const bSrc = document.createElement("b");
        bSrc.textContent = "แหล่งอ้างอิง: ";
        srcDiv.appendChild(bSrc);
        sources.forEach((s, idx) => {
          if (idx > 0) srcDiv.appendChild(document.createTextNode("  |  "));
          const a = document.createElement("a");
          const safeHref = /^https?:\/\//i.test(String(s.url || "")) ? String(s.url) : "#";
          a.href = safeHref;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = `🔗 ${s.title || safeHref}`;
          srcDiv.appendChild(a);
        });
        detailsBox.appendChild(srcDiv);
      }

      const discDiv = document.createElement("div");
      discDiv.className = "disclaimer";
      discDiv.textContent = `⚠️ ${data.inspection.disclaimer_th} • ${data.market.fx_note}`;
      detailsBox.appendChild(discDiv);

      playRadarPing(1200, 0.12);
      reticleRing.classList.add("done");
      showToast(
        "✓ สแกนเสร็จแล้ว!",
        `ยกกล้องออกได้เลย • ใช้เวลา ${(data.latency_ms / 1000).toFixed(1)} วิ • กด 📸 ถ่ายใหม่เพื่อสแกนชิ้นถัดไป`,
        { autoHideMs: 2400 }
      );
      reticleCaption.textContent = `✓ เสร็จสิ้น (${(data.latency_ms / 1000).toFixed(1)} วิ) • แก้ราคา ASKING เพื่อคำนวณใหม่ได้ทันที`;
    } catch (err) {
      reticleCaption.textContent = `เชื่อมต่อเซิร์ฟเวอร์ไม่สำเร็จ: ${err.message}`;
      topBadge.textContent = "OFFLINE";
      showToast("เชื่อมต่อเซิร์ฟเวอร์ไม่สำเร็จ", err.message, { error: true });
    } finally {
      scanBtn.disabled = false;
      reticleRing.classList.remove("scanning");
    }
  };

  let recalcTimer = null;
  async function liveRecalculate() {
    if (!lastScanData || !lastScanData.deal) return;
    const d = lastScanData.deal;
    if (d.resale_low == null || d.resale_high == null) return;
    try {
      const resp = await fetch("/api/v2/market_scan/recalculate", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          asking_price: askingInput.value !== "" ? Number(askingInput.value) : null,
          resale_low: d.resale_low,
          resale_high: d.resale_high,
          original_score: lastScanData.inspection.original_score,
          condition_score: lastScanData.inspection.condition_score,
          currency: d.currency,
        }),
      });
      const out = await resp.json();
      if (out.ok && out.deal) {
        lastScanData.deal = out.deal;
        renderDeal(out.deal, lastScanData.market);
      }
    } catch (_) {}
  }

  askingInput.addEventListener("input", () => {
    clearTimeout(recalcTimer);
    recalcTimer = setTimeout(liveRecalculate, 180);
  });

  initCamera();
})();