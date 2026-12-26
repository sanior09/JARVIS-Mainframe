"""
Unit tests for Universal AR Market Scanner (backend + Flask API routes).
"""

import base64
import io
import json
from types import SimpleNamespace

from flask import Flask
from PIL import Image

from jarvis_core.perception.market_scanner import (
    build_scan_composite,
    compute_trimmed_price_range,
    evaluate_deal,
    extract_prices_in_thb,
    scan_item,
    scan_wide_tray,
)
from jarvis_core.web_v2_blueprint import register_subsystems_v2_routes


def _make_b64_jpeg(color=(30, 60, 90), size=(320, 240)) -> str:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def test_build_scan_composite_multi_angle():
    imgs = [Image.new("RGB", (400, 300), c) for c in ((20, 30, 40), (60, 80, 100), (120, 40, 40))]
    comp = build_scan_composite(imgs)
    assert comp.size == (400 * 3, 300)


def test_extract_prices_and_outlier_trimming():
    text = "Used listings: $190, $220, $240, US$215, $999999 spam, $1 screw, ฿7,200"
    prices = extract_prices_in_thb(text)
    assert len(prices) >= 5
    lo, mid, hi = compute_trimmed_price_range(prices)
    # Trimmed median must sit cleanly near ~$210-$220 (~7,200-7,600 THB), ignoring $999,999 spam
    assert 6000 <= mid <= 8500
    assert lo <= mid <= hi


def test_evaluate_deal_verdicts():
    # Great deal: asking $5 vs resale $200-$240 (like the Ruhla Chronograph in the clip!)
    buy = evaluate_deal(asking_price=5, resale_low=200, resale_high=240, original_score=95, condition_score=78, currency="USD")
    assert buy["verdict"] == "BUY"
    assert buy["estimated_profit"] == 215.0
    assert buy["roi_percent"] == 4300.0

    # Overpriced -> PASS
    over = evaluate_deal(asking_price=300, resale_low=200, resale_high=240, original_score=95, condition_score=85, currency="USD")
    assert over["verdict"] == "PASS"

    # Low authenticity -> PASS even if cheap
    fake = evaluate_deal(asking_price=5, resale_low=200, resale_high=240, original_score=25, condition_score=90, currency="USD")
    assert fake["verdict"] == "PASS"

    # No asking price -> CHECK
    no_ask = evaluate_deal(asking_price=None, resale_low=200, resale_high=240, original_score=90, condition_score=80, currency="USD")
    assert no_ask["verdict"] == "CHECK"


def test_scan_item_pipeline_uses_live_web_prices():
    fake_json = {
        "item_name": "Ruhla Chronograph 1970s",
        "category": "Watch",
        "origin_era": "East Germany 1970s",
        "search_query": "Ruhla Chronograph 1970s",
        "box_2d": [200, 250, 800, 750],
        "shape": "circle",
        "contour_2d": [],
        "original_score": 92,
        "condition_score": 78,
        "authenticity_cues": [{"label": "Logo & font", "note": "Period correct print", "status": "ok"}],
        "condition_cues": [{"label": "Case wear", "note": "Minor bezel scratches", "status": "warn"}],
        "ai_estimated_usd_low": 150,
        "ai_estimated_usd_high": 200,
        "summary_th": "นาฬิกาโครโนกราฟวินเทจ Ruhla สภาพภายนอกดีครับ",
    }

    class _FakeVision:
        def generate_content(self, payload):
            return SimpleNamespace(text=json.dumps(fake_json, ensure_ascii=False))

    def _fake_search(q):
        return [
            {"title": "Ruhla Chronograph Vintage - eBay", "body": "Sold for $210 in good condition", "href": "https://ebay.com/item/1"},
            {"title": "Ruhla 1970s - Chrono24", "body": "Listed at $240 USD used", "href": "https://chrono24.com/item/2"},
            {"title": "Ruhla Vintage Watch", "body": "Price $200 USD", "href": "https://example.com/item/3"},
        ]

    res = scan_item(
        images_b64=[_make_b64_jpeg(), _make_b64_jpeg((90, 40, 40))],
        asking_price=5,
        currency="USD",
        vision_model=_FakeVision(),
        search_fn=_fake_search,
    )
    assert res["ok"] is True
    assert res["image_width"] == 320
    assert res["image_height"] == 240
    assert res["primary_box"]["shape"] == "circle"
    assert res["primary_box"]["w_pct"] == 50.0
    assert res["primary_box"]["h_pct"] == 60.0
    assert res["item"]["angles_scanned"] == 2
    assert res["market"]["price_source"] == "live_global_web"
    assert res["market"]["sample_count"] == 3
    assert res["deal"]["verdict"] == "BUY"
    assert 200 <= res["deal"]["resale_mid"] <= 240


def test_market_scan_api_recalculate_route():
    app = Flask(__name__)
    register_subsystems_v2_routes(app)
    client = app.test_client()

    r = client.post(
        "/api/v2/market_scan/recalculate",
        json={
            "asking_price": 1500,
            "resale_low": 6500,
            "resale_high": 8500,
            "original_score": 90,
            "condition_score": 80,
            "currency": "THB",
        },
    )
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["deal"]["verdict"] == "BUY"
    assert body["deal"]["estimated_profit"] == 6000.0


def test_scan_wide_tray_returns_pins_and_best_pick():
    fake_tray = {
        "scene_category": "everyday carry",
        "best_pick_id": 2,
        "best_pick_reason_th": "เรือนที่ 2 มีหน้าปัดโครโนกราฟวินเทจน่าสนใจที่สุด",
        "items": [
            {"id": 1, "label": "Playing Card Box", "shape": "rect", "box_2d": [100, 100, 300, 300], "est_usd": 5, "interest_score": 40},
            {"id": 2, "label": "Ruhla Chronograph", "shape": "circle", "box_2d": [400, 450, 650, 700], "est_usd": 220, "interest_score": 95},
            {
                "id": 3,
                "label": "Singha Water Bottle",
                "shape": "polygon",
                "box_2d": [100, 500, 750, 880],
                "contour_2d": [[100, 620], [100, 760], [220, 860], [750, 860], [750, 520], [220, 520]],
                "est_usd": 0.4,
                "interest_score": 10,
            },
        ],
    }

    class _FakeVision:
        def generate_content(self, payload):
            return SimpleNamespace(text=json.dumps(fake_tray, ensure_ascii=False))

    out_thb = scan_wide_tray(_make_b64_jpeg(), currency="THB", vision_model=_FakeVision())
    assert out_thb["ok"] is True
    assert out_thb["currency"] == "THB"
    assert out_thb["count"] == 3
    assert out_thb["best_pick_id"] == 2
    assert out_thb["disclaimer_th"]
    assert out_thb["items"][0]["shape"] == "rect"
    item2 = out_thb["items"][1]
    assert item2["shape"] == "circle"
    assert item2["cx_pct"] == 57.5
    assert item2["cy_pct"] == 52.5
    assert item2["left_pct"] == 45.0
    assert item2["top_pct"] == 40.0
    assert item2["w_pct"] == 25.0
    assert item2["h_pct"] == 25.0
    assert item2["est_usd"] == 220.0
    assert item2["est_price"] == 7590
    assert item2["price_label"] == "~฿7,590"
    item3 = out_thb["items"][2]
    assert item3["shape"] == "polygon"
    assert len(item3["contour_pct"]) == 6
    assert item3["est_price"] == 14
    assert item3["price_label"] == "~฿14"

    out_usd = scan_wide_tray(_make_b64_jpeg(), currency="USD", vision_model=_FakeVision())
    assert out_usd["ok"] is True
    assert out_usd["currency"] == "USD"
    assert out_usd["image_width"] == 320
    assert out_usd["image_height"] == 240
    assert out_usd["items"][1]["est_price"] == 220
    assert out_usd["items"][1]["price_label"] == "~$220"
    assert out_usd["items"][2]["price_label"] == "~$0.40"


def test_decode_base64_image_applies_exif_orientation():
    # Simulate an iPhone portrait photo stored sideways (400x200) with EXIF Orientation=6 (90° CW)
    raw_img = Image.new("RGB", (400, 200), (10, 20, 30))
    exif = raw_img.getexif()
    exif[274] = 6  # Orientation tag: Rotate 90 CW
    buf = io.BytesIO()
    raw_img.save(buf, format="JPEG", exif=exif.tobytes())
    b64 = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    from jarvis_core.perception.market_scanner import decode_base64_image

    upright = decode_base64_image(b64)
    assert upright.size == (200, 400)
