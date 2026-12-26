"""
jarvis_core/perception/market_scanner.py
─────────────────────────────────────────────────────────────────────────────
Universal AR Market Scanner & Resale Valuation Engine for J.A.R.V.I.S.

Supports ANY physical item scanned via Webcam or Mobile Camera (1–3 angles):
1. Stitches multi-angle shots (Front / Back / Detail) into a single labeled
   contact sheet to cut Vision API token usage by ~3x.
2. Uses the verified active Gemini Vision fallback chain (gemini-2.5-flash first)
   to identify the item, inspect visible external authenticity & condition cues.
3. Queries live global web listings (DuckDuckGo across global resale/retail
   sources) to derive a trimmed market resale range (P25–P75) in THB or USD.
4. Calculates Asking vs. Resale profit/ROI and outputs an honest BUY / CHECK /
   PASS verdict (never guaranteeing internal authenticity from external photos).
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageOps

from jarvis_core.perception.fast_screen_qa import (
    _get_fast_vision_model_chain,
    _load_gemini_model_by_name,
)

logger = logging.getLogger("MarketScanner")

# Transparent approximate FX rates to THB (used only for cross-currency market normalization)
FX_TO_THB: Dict[str, float] = {
    "THB": 1.0,
    "USD": 34.5,
    "EUR": 37.5,
    "GBP": 43.5,
    "JPY": 0.23,
}


def decode_base64_image(data_url_or_b64: str) -> Image.Image:
    """
    Decodes a raw base64 string or `data:image/...;base64,...` URL to an upright
    RGB PIL Image (automatically applies EXIF Orientation so mobile portrait
    photos match screen coordinates 1:1).
    """
    raw = (data_url_or_b64 or "").strip()
    if "," in raw and raw.lower().startswith("data:image"):
        raw = raw.split(",", 1)[1]
    img_bytes = base64.b64decode(raw)
    img = Image.open(io.BytesIO(img_bytes))
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def build_scan_composite(
    images: Sequence[Image.Image],
    labels: Optional[Sequence[str]] = None,
    tile_width: int = 640,
) -> Image.Image:
    """
    Normalizes 1..3 camera angles into a single crisp composite image so Gemini
    inspects every angle in a single API call without wasting quota.
    """
    if not images:
        raise ValueError("At least one image is required for market scan.")

    resized: List[Image.Image] = []
    for img in images[:3]:
        rgb = img.convert("RGB")
        if rgb.width > tile_width:
            ratio = tile_width / float(rgb.width)
            rgb = rgb.resize((tile_width, max(1, int(rgb.height * ratio))), Image.Resampling.LANCZOS)
        resized.append(rgb)

    if len(resized) == 1:
        return resized[0]

    w = max(im.width for im in resized)
    h = max(im.height for im in resized)
    canvas = Image.new("RGB", (w * len(resized), h), (10, 14, 22))
    draw = ImageDraw.Draw(canvas)
    default_labels = ["ANGLE 1: FRONT", "ANGLE 2: BACK", "ANGLE 3: DETAIL"]
    for idx, im in enumerate(resized):
        x0 = idx * w + (w - im.width) // 2
        y0 = (h - im.height) // 2
        canvas.paste(im, (x0, y0))
        lbl = (labels[idx] if labels and idx < len(labels) else default_labels[idx])[:26]
        draw.rectangle([idx * w + 6, 6, idx * w + 175, 28], fill=(0, 0, 0))
        draw.text((idx * w + 12, 11), lbl, fill=(0, 229, 255))
    return canvas


def extract_prices_in_thb(text: str) -> List[float]:
    """
    Extracts plausible product prices from global web snippets and normalizes
    them into THB for median/IQR aggregation.
    """
    if not text:
        return []
    found_thb: List[float] = []

    patterns: List[Tuple[str, str]] = [
        (r"(?:US\$|\$)\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)", "USD"),
        (r"(?<!\$)\b(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)\s*(?:USD|dollars?)\b", "USD"),
        (r"(?:฿|THB)\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)", "THB"),
        (r"(?<!฿)\b(\d{1,3}(?:,\d{3})+|\d+)\s*(?:บาท|THB)\b", "THB"),
        (r"€\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)", "EUR"),
        (r"£\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)", "GBP"),
    ]
    used_spans: List[Tuple[int, int]] = []
    for pat, cur in patterns:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            s, e = m.span(1)
            if any(not (e <= us or s >= ue) for us, ue in used_spans):
                continue
            try:
                val = float(m.group(1).replace(",", ""))
            except ValueError:
                continue
            # Filter out tiny noise (<$1 / <30 THB) and absurd numbers (>20M THB)
            thb = val * FX_TO_THB[cur]
            if 30.0 <= thb <= 20_000_000.0:
                used_spans.append((s, e))
                found_thb.append(thb)
    return found_thb


def compute_trimmed_price_range(prices_thb: Sequence[float]) -> Optional[Tuple[float, float, float]]:
    """
    Computes robust (low_p25, median, high_p75) in THB after removing extreme
    outliers so stray $1 parts or $99,999 spam listings never distort valuation.
    """
    vals = sorted(float(x) for x in prices_thb if x > 0)
    if not vals:
        return None
    if len(vals) == 1:
        v = vals[0]
        return (round(v * 0.85, 2), round(v, 2), round(v * 1.15, 2))
    if len(vals) == 2:
        mid = (vals[0] + vals[1]) / 2.0
        return (round(vals[0], 2), round(mid, 2), round(vals[1], 2))

    # Trim top & bottom 15% when >= 5 samples
    if len(vals) >= 5:
        cut = max(1, int(len(vals) * 0.15))
        vals = vals[cut:-cut] or vals

    n = len(vals)
    p25 = vals[max(0, int((n - 1) * 0.25))]
    p50 = vals[n // 2] if n % 2 == 1 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0
    p75 = vals[min(n - 1, int((n - 1) * 0.75))]
    if p75 <= p25:
        p25, p75 = p50 * 0.85, p50 * 1.15
    return (round(p25, 2), round(p50, 2), round(p75, 2))


def lookup_global_market_prices(
    search_query: str,
    currency: str = "THB",
    search_fn: Optional[Callable[[str], List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """
    Searches global internet listings for real resale/market prices and returns
    normalized range + verifiable source links.
    """
    cur = currency.upper() if currency and currency.upper() in ("THB", "USD") else "THB"
    q = (search_query or "").strip()
    if not q:
        return {"found": False, "sources": [], "sample_count": 0, "currency": cur}

    queries = [
        f"{q} price used OR resale OR ebay OR chrono24 OR amazon",
        f"{q} ราคา มือสอง OR ราคากลาง",
    ]

    raw_results: List[Dict[str, Any]] = []
    if search_fn is not None:
        raw_results = list(search_fn(queries[0]) or [])
    else:
        try:
            from duckduckgo_search import DDGS

            with DDGS() as ddgs:
                for q_str in queries:
                    try:
                        hits = list(ddgs.text(q_str, max_results=6))
                        raw_results.extend(hits)
                    except Exception as inner_e:
                        logger.debug(f"[MARKET SCAN] DDGS query failed ({q_str}): {inner_e}")
                    if len(raw_results) >= 8:
                        break
        except Exception as e:
            logger.warning(f"[MARKET SCAN] Global web search unavailable: {e}")

    prices_thb: List[float] = []
    sources: List[Dict[str, str]] = []
    seen_urls = set()

    for r in raw_results:
        title = str(r.get("title", "")).strip()
        body = str(r.get("body", "")).strip()
        href = str(r.get("href", "")).strip()
        extracted = extract_prices_in_thb(f"{title} {body}")
        if extracted:
            prices_thb.extend(extracted)
        if href and href not in seen_urls and len(sources) < 5:
            seen_urls.add(href)
            sources.append(
                {
                    "title": title[:90] or href[:60],
                    "url": href,
                    "snippet": body[:140],
                }
            )

    trimmed = compute_trimmed_price_range(prices_thb)
    if not trimmed:
        return {
            "found": False,
            "currency": cur,
            "sample_count": 0,
            "sources": sources,
        }

    low_thb, mid_thb, high_thb = trimmed
    divisor = FX_TO_THB[cur]
    return {
        "found": True,
        "currency": cur,
        "resale_low": round(low_thb / divisor, 2),
        "resale_mid": round(mid_thb / divisor, 2),
        "resale_high": round(high_thb / divisor, 2),
        "sample_count": len(prices_thb),
        "sources": sources,
    }


def evaluate_deal(
    asking_price: Optional[float],
    resale_low: Optional[float],
    resale_high: Optional[float],
    original_score: Optional[int],
    condition_score: Optional[int],
    currency: str = "THB",
) -> Dict[str, Any]:
    """
    Computes expected profit, ROI%, and BUY / CHECK / PASS verdict honestly.
    """
    cur = currency.upper() if currency and currency.upper() in ("THB", "USD") else "THB"
    if resale_low is None or resale_high is None or resale_high <= 0:
        return {
            "verdict": "CHECK",
            "verdict_reason_th": "ยังไม่มีราคากลางเพียงพอ กรุณาตรวจสอบลิงก์อ้างอิงเพิ่มเติมครับ",
            "asking_price": asking_price,
            "resale_low": resale_low,
            "resale_mid": None,
            "resale_high": resale_high,
            "estimated_profit": None,
            "roi_percent": None,
            "currency": cur,
        }

    mid = round((resale_low + resale_high) / 2.0, 2)
    orig = original_score if original_score is not None else 70
    cond = condition_score if condition_score is not None else 70

    if asking_price is None or asking_price <= 0:
        return {
            "verdict": "CHECK",
            "verdict_reason_th": "ใส่ราคาที่ผู้ขายตั้ง (ASKING) เพื่อคำนวณกำไรและป้าย BUY / PASS ครับ",
            "asking_price": None,
            "resale_low": round(resale_low, 2),
            "resale_mid": mid,
            "resale_high": round(resale_high, 2),
            "estimated_profit": None,
            "roi_percent": None,
            "currency": cur,
        }

    profit = round(mid - asking_price, 2)
    roi = round((profit / asking_price) * 100.0, 1)

    if orig < 40:
        verdict = "PASS"
        reason = f"ความน่าเชื่อถือของแท้จากภายนอกต่ำ ({orig}%) เสี่ยงเป็นของปลอม/ไม่ตรงรุ่นครับ"
    elif asking_price > resale_high or profit < 0:
        verdict = "PASS"
        reason = f"ราคาตั้งขายสูงกว่าราคากลาง (ขาดทุนประมาณ {abs(profit):,.0f} {cur})"
    elif (asking_price <= resale_low * 0.9 or roi >= 35.0) and orig >= 65 and cond >= 45:
        verdict = "BUY"
        reason = f"ราคาต่ำกว่าตลาดมาก คาดการณ์ส่วนต่าง +{profit:,.0f} {cur} (ROI +{roi}%)"
    else:
        verdict = "CHECK"
        reason = f"ราคาใกล้เคียงตลาด (ส่วนต่างประมาณ +{profit:,.0f} {cur} / ROI +{roi}%) แนะนำตรวจรายละเอียดจริงเพิ่มครับ"

    return {
        "verdict": verdict,
        "verdict_reason_th": reason,
        "asking_price": round(asking_price, 2),
        "resale_low": round(resale_low, 2),
        "resale_mid": mid,
        "resale_high": round(resale_high, 2),
        "estimated_profit": profit,
        "roi_percent": roi,
        "currency": cur,
    }


_VALID_SHAPES = {"circle", "oval", "rect", "rounded_rect", "capsule", "polygon"}


def _normalize_shape_and_box(
    box: Any,
    raw_shape: Any,
    raw_contour: Any,
    label_str: str,
) -> Optional[Dict[str, Any]]:
    """
    Validates normalized 0-1000 `box_2d` [ymin, xmin, ymax, xmax], infers/validates
    `shape`, and converts optional `contour_2d` [y, x] points to percentage [x_pct, y_pct].
    """
    if not isinstance(box, list) or len(box) != 4:
        return None
    try:
        ymin, xmin, ymax, xmax = [max(0, min(1000, int(round(float(v))))) for v in box]
    except Exception:
        return None
    if xmax <= xmin or ymax <= ymin:
        return None

    cx = round((xmin + xmax) / 20.0, 2)
    cy = round((ymin + ymax) / 20.0, 2)
    w_pct = round(max(4.0, (xmax - xmin) / 10.0), 2)
    h_pct = round(max(4.0, (ymax - ymin) / 10.0), 2)

    shape = str(raw_shape or "").strip().lower()
    if shape not in _VALID_SHAPES:
        lbl_low = (label_str or "").lower()
        if any(k in lbl_low for k in ("coin", "watch", "ring", "cap", "disc", "plate", "ball", "เหรียญ", "นาฬิกา")):
            shape = "circle"
        elif any(k in lbl_low for k in ("card", "box", "book", "deck", "keyboard", "กล่อง", "ไพ่", "หนังสือ")):
            shape = "rect"
        elif any(k in lbl_low for k in ("bottle", "can", "pen", "marker", "tube", "ขวด", "กระป๋อง", "ปากกา")):
            shape = "capsule"
        else:
            shape = "rounded_rect"

    contour_pct: List[List[float]] = []
    if shape == "polygon" and isinstance(raw_contour, list) and len(raw_contour) >= 4:
        y_lo = max(0, ymin - 25)
        y_hi = min(1000, ymax + 25)
        x_lo = max(0, xmin - 25)
        x_hi = min(1000, xmax + 25)
        for pt in raw_contour[:16]:
            if isinstance(pt, list) and len(pt) == 2:
                try:
                    py = max(y_lo, min(y_hi, float(pt[0])))
                    px = max(x_lo, min(x_hi, float(pt[1])))
                    contour_pct.append([round(px / 10.0, 2), round(py / 10.0, 2)])
                except Exception:
                    continue
        if len(contour_pct) >= 4:
            xs = [p[0] for p in contour_pct]
            ys = [p[1] for p in contour_pct]
            if (max(xs) - min(xs)) < w_pct * 0.4 or (max(ys) - min(ys)) < h_pct * 0.4:
                contour_pct = []
        else:
            contour_pct = []

    if shape == "polygon" and not contour_pct:
        shape = "capsule" if (h_pct / max(w_pct, 1.0) > 1.7 or w_pct / max(h_pct, 1.0) > 1.7) else "rounded_rect"

    return {
        "shape": shape,
        "contour_pct": contour_pct,
        "box_2d": [ymin, xmin, ymax, xmax],
        "left_pct": round(xmin / 10.0, 2),
        "top_pct": round(ymin / 10.0, 2),
        "w_pct": w_pct,
        "h_pct": h_pct,
        "cx_pct": cx,
        "cy_pct": cy,
    }


def _parse_json_block(raw_text: str) -> Dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def scan_item(
    images_b64: Sequence[str],
    asking_price: Optional[float] = None,
    currency: str = "THB",
    user_hint: str = "",
    angle_labels: Optional[Sequence[str]] = None,
    vision_model: Optional[Any] = None,
    search_fn: Optional[Callable[[str], List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """
    End-to-end Universal AR Market Scan pipeline:
    Images (1..3 angles) -> Composite -> Gemini Vision JSON -> Global Web Price Lookup -> Deal Verdict.
    """
    t0 = time.perf_counter()
    cur = currency.upper() if currency and currency.upper() in ("THB", "USD") else "THB"

    if not images_b64:
        return {"ok": False, "error": "กรุณาถ่ายหรืออัปโหลดภาพอย่างน้อย 1 มุมก่อนสแกนครับท่าน"}

    try:
        pil_images = [decode_base64_image(b) for b in images_b64[:3]]
        composite = build_scan_composite(pil_images, labels=angle_labels)
    except Exception as e:
        return {"ok": False, "error": f"ไม่สามารถอ่านไฟล์ภาพได้: {e}"}

    hint_line = f"\nUser hint / item note: {user_hint.strip()}" if user_hint and user_hint.strip() else ""
    prompt = (
        "You are J.A.R.V.I.S. Universal Market Scanner analyzing 1-3 camera angles of ANY physical product or collectible.\n"
        "Inspect ONLY what is actually visible in the image(s). NEVER invent serial numbers or guarantee internal authenticity."
        f"{hint_line}\n\n"
        "Respond ONLY with a single valid JSON object (no markdown fences, no commentary) using this exact schema:\n"
        "{\n"
        '  "item_name": "Exact brand + model name (or best concise description if unbranded)",\n'
        '  "category": "Category (e.g. Watch, Smartphone, GPU, Camera, Sneakers, Guitar, Collectible, Book)",\n'
        '  "origin_era": "Origin/year/generation if visible, else empty string",\n'
        '  "search_query": "Clean English global resale search query (brand + model + key spec)",\n'
        '  "box_2d": [ymin, xmin, ymax, xmax] (0-1000 normalized bounding box tightly hugging the item in the FIRST/LEFT image ONLY),\n'
        '  "shape": "circle" | "oval" | "rect" | "rounded_rect" | "capsule" | "polygon",\n'
        '  "contour_2d": ONLY when shape is "polygon", 6-12 clockwise [y, x] points (0-1000 normalized inside the FIRST image) tightly tracing the silhouette (else []),\n'
        '  "original_score": 0-100 integer representing external visual authenticity confidence,\n'
        '  "condition_score": 0-100 integer representing visible physical condition,\n'
        '  "authenticity_cues": [{"label": "short cue", "note": "what is visible", "status": "ok"|"warn"}],\n'
        '  "condition_cues": [{"label": "short cue", "note": "wear/cleanliness visible", "status": "ok"|"warn"}],\n'
        '  "ai_estimated_usd_low": number (conservative global used market low in USD, 0 if unknown),\n'
        '  "ai_estimated_usd_high": number (global used market high in USD, 0 if unknown),\n'
        '  "summary_th": "สรุปภาษาไทยกระชับ 1-2 ประโยคเกี่ยวกับของชิ้นนี้และสภาพที่เห็นจริง"\n'
        "}"
    )

    vision_data: Optional[Dict[str, Any]] = None
    used_model = "injected"
    last_err: Optional[Exception] = None

    if vision_model is not None:
        try:
            resp = vision_model.generate_content([prompt, composite])
            vision_data = _parse_json_block(getattr(resp, "text", "") or "")
        except Exception as e:
            last_err = e
    else:
        for candidate in _get_fast_vision_model_chain():
            try:
                m = _load_gemini_model_by_name(candidate)
                if m is None:
                    continue
                resp = m.generate_content([prompt, composite], request_options={"timeout": 15})
                parsed = _parse_json_block(getattr(resp, "text", "") or "")
                if parsed and parsed.get("item_name"):
                    vision_data = parsed
                    used_model = candidate
                    break
            except Exception as e:
                last_err = e
                logger.warning(f"[MARKET SCAN] {candidate} failed ({type(e).__name__}), trying next...")

    if not vision_data:
        return {
            "ok": False,
            "error": f"ไม่สามารถวิเคราะห์ภาพวัตถุได้ในขณะนี้: {last_err}",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    item_name = str(vision_data.get("item_name", "Unknown Item")).strip()
    search_query = str(vision_data.get("search_query", "") or item_name).strip()

    def _clamp_pct(v: Any) -> Optional[int]:
        try:
            return max(0, min(100, int(round(float(v)))))
        except Exception:
            return None

    orig_score = _clamp_pct(vision_data.get("original_score"))
    cond_score = _clamp_pct(vision_data.get("condition_score"))

    # Live Global Web Market Lookup
    market = lookup_global_market_prices(search_query=search_query, currency=cur, search_fn=search_fn)

    if market.get("found"):
        resale_low = market["resale_low"]
        resale_high = market["resale_high"]
        price_source = "live_global_web"
    else:
        # Honest fallback to AI reference estimate if live listings returned no parseable prices
        try:
            ai_lo_usd = float(vision_data.get("ai_estimated_usd_low") or 0)
            ai_hi_usd = float(vision_data.get("ai_estimated_usd_high") or 0)
        except Exception:
            ai_lo_usd, ai_hi_usd = 0.0, 0.0
        if ai_lo_usd > 0 and ai_hi_usd >= ai_lo_usd:
            mult = FX_TO_THB["USD"] / FX_TO_THB[cur]
            resale_low = round(ai_lo_usd * mult, 2)
            resale_high = round(ai_hi_usd * mult, 2)
            price_source = "ai_reference_estimate"
        else:
            resale_low, resale_high = None, None
            price_source = "unavailable"

    deal = evaluate_deal(
        asking_price=asking_price,
        resale_low=resale_low,
        resale_high=resale_high,
        original_score=orig_score,
        condition_score=cond_score,
        currency=cur,
    )

    primary_box = _normalize_shape_and_box(
        vision_data.get("box_2d"),
        vision_data.get("shape"),
        vision_data.get("contour_2d"),
        item_name,
    )

    return {
        "ok": True,
        "image_width": pil_images[0].width,
        "image_height": pil_images[0].height,
        "primary_box": primary_box,
        "item": {
            "name": item_name,
            "category": str(vision_data.get("category", "General")).strip(),
            "origin_era": str(vision_data.get("origin_era", "")).strip(),
            "search_query": search_query,
            "summary_th": str(vision_data.get("summary_th", "")).strip(),
            "angles_scanned": len(pil_images),
        },
        "inspection": {
            "original_score": orig_score,
            "condition_score": cond_score,
            "authenticity_cues": list(vision_data.get("authenticity_cues") or [])[:4],
            "condition_cues": list(vision_data.get("condition_cues") or [])[:4],
            "disclaimer_th": "ประเมินเบื้องต้นจากภาพภายนอกเท่านั้น ไม่สามารถยืนยันกลไกภายในหรือความแท้ 100% แทนผู้เชี่ยวชาญได้ครับ",
        },
        "market": {
            "price_source": price_source,
            "sample_count": market.get("sample_count", 0),
            "sources": market.get("sources", []),
            "fx_note": "อัตราแลกเปลี่ยนโดยประมาณ (1 USD ≈ 34.5 THB)",
        },
        "deal": deal,
        "model": used_model,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def scan_wide_tray(
    image_b64: str,
    currency: str = "THB",
    vision_model: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Wide-angle multi-item scan (Freeze-Frame Tray Mode):
    Detects visible items in a wide shot with normalized 0-1000 bounding boxes,
    estimates an approximate market price tag for EACH item so a circle + price
    badge can be drawn around every object on the frozen photo, and flags the
    most interesting/valuable item as `best_pick_id` (`CHECK THIS ONE`).
    """
    t0 = time.perf_counter()
    cur = currency.upper() if currency and currency.upper() in ("THB", "USD") else "THB"
    if not image_b64:
        return {"ok": False, "error": "image is required"}
    try:
        img = decode_base64_image(image_b64)
        max_dim = max(img.width, img.height)
        if max_dim > 1024:
            ratio = 1024 / float(max_dim)
            img = img.resize(
                (max(1, int(round(img.width * ratio))), max(1, int(round(img.height * ratio)))),
                Image.Resampling.LANCZOS,
            )
    except Exception as e:
        return {"ok": False, "error": f"ไม่สามารถอ่านภาพได้: {e}"}

    prompt = (
        "You are J.A.R.V.I.S. Wide-Angle Market Scanner inspecting a table, shelf, or tray of items.\n"
        "Detect up to 15 distinct visible items/products in the image. For EACH item, return:\n"
        "- tight `box_2d` [ymin, xmin, ymax, xmax] in 0-1000 normalized coordinates tightly hugging the item edges\n"
        "- `shape`: the TRUE geometric silhouette of the item — choose ONLY one of:\n"
        '  * "circle" (round coins, watch dials, rings, round lids, plates, balls)\n'
        '  * "oval" (oval objects, computer mouse, sunglasses case)\n'
        '  * "rect" (sharp rectangular boxes, card decks, books, credit cards, keyboards)\n'
        '  * "rounded_rect" (lighters, smartphones, AirPods cases, power banks, wallets)\n'
        '  * "capsule" (cylindrical cans, pens, markers, tubes)\n'
        '  * "polygon" (bottles with narrow neck, guitars, sneakers, headphones, cameras, keys, irregular shapes)\n'
        "- `contour_2d`: ONLY when `shape` is \"polygon\", provide 6 to 12 clockwise [y, x] points (0-1000 normalized) tightly tracing the item's outer silhouette (for a bottle: cap top-left, cap top-right, neck-right, shoulder-right, base-right, base-left, shoulder-left, neck-left). Omit or [] for simple shapes.\n"
        "- `est_usd`: conservative approximate retail or used market value in USD (decimals allowed, e.g. 0.4 for bottled water, 0 if impossible to guess)\n"
        "- `interest_score`: 0-100 indicating how interesting/collectible/valuable it is\n"
        "Pick the ONE most interesting or potentially valuable item (`best_pick_id`).\n"
        "Respond ONLY with a valid JSON object (no markdown fences):\n"
        "{\n"
        '  "scene_category": "e.g. watches / gadgets / collectibles",\n'
        '  "best_pick_id": 1,\n'
        '  "best_pick_reason_th": "เหตุผลสั้นๆ 1 ประโยคว่าทำไมชิ้นนี้น่าส่องใกล้",\n'
        '  "items": [\n'
        '    {"id": 1, "label": "short item name", "box_2d": [ymin, xmin, ymax, xmax], "shape": "rect", "contour_2d": [], "est_usd": 5, "interest_score": 0-100}\n'
        "  ]\n"
        "}"
    )

    parsed: Optional[Dict[str, Any]] = None
    used_model = "injected"
    last_err: Optional[Exception] = None

    if vision_model is not None:
        try:
            resp = vision_model.generate_content([prompt, img])
            parsed = _parse_json_block(getattr(resp, "text", "") or "")
        except Exception as e:
            last_err = e
    else:
        for candidate in _get_fast_vision_model_chain():
            try:
                m = _load_gemini_model_by_name(candidate)
                if m is None:
                    continue
                resp = m.generate_content([prompt, img], request_options={"timeout": 14})
                data = _parse_json_block(getattr(resp, "text", "") or "")
                if isinstance(data, dict) and isinstance(data.get("items"), list):
                    parsed = data
                    used_model = candidate
                    break
            except Exception as e:
                last_err = e
                logger.warning(f"[WIDE SCAN] {candidate} failed ({type(e).__name__}), trying next...")

    if not parsed:
        return {
            "ok": False,
            "error": f"สแกนภาพมุมกว้างไม่สำเร็จ: {last_err}",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    clean_items: List[Dict[str, Any]] = []
    sym = "$" if cur == "USD" else "฿"
    mult = 1.0 if cur == "USD" else FX_TO_THB["USD"]

    for idx, it in enumerate(parsed.get("items") or [], start=1):
        label_str = str(it.get("label", f"Item #{idx}"))[:48]
        geom = _normalize_shape_and_box(
            it.get("box_2d"),
            it.get("shape"),
            it.get("contour_2d"),
            label_str,
        )
        if not geom:
            continue

        try:
            est_usd = max(0.0, float(it.get("est_usd") or 0.0))
        except Exception:
            est_usd = 0.0
        if est_usd > 0:
            est_local = max(1, int(round(est_usd * mult)))
            if cur == "USD" and est_usd < 1.0:
                price_label = f"~${est_usd:.2f}"
            else:
                price_label = f"~{sym}{est_local:,}"
        else:
            est_local = None
            price_label = "?"

        clean_items.append(
            {
                "id": int(it.get("id", idx)),
                "label": label_str,
                **geom,
                "est_usd": round(est_usd, 2) if est_usd > 0 else None,
                "est_price": est_local,
                "price_label": price_label,
                "interest_score": max(0, min(100, int(round(float(it.get("interest_score", 50)))))),
            }
        )

    best_id = parsed.get("best_pick_id")
    if clean_items and not any(it["id"] == best_id for it in clean_items):
        best_id = max(clean_items, key=lambda x: x["interest_score"])["id"]

    return {
        "ok": True,
        "currency": cur,
        "image_width": img.width,
        "image_height": img.height,
        "scene_category": str(parsed.get("scene_category", "items")),
        "count": len(clean_items),
        "best_pick_id": best_id,
        "best_pick_reason_th": str(parsed.get("best_pick_reason_th", "")).strip(),
        "items": clean_items,
        "disclaimer_th": "ราคาบนภาพถาดเป็นการประเมินเบื้องต้น แตะที่ชิ้นที่สนใจเพื่อสแกนเช็กราคาเว็บโลกจริง",
        "model": used_model,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
