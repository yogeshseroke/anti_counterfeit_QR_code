import io
import json
import base64
from PIL import Image
import web_app
from cdp_engine import create_anti_counterfeit_qr
from simulator import simulate_genuine_scan, simulate_counterfeit_reprint

def run_tests():
    last_status = None
    last_headers = None

    def start_response(status, headers):
        nonlocal last_status, last_headers
        last_status = status
        last_headers = headers

    # 1. Health check
    body = b"".join(web_app.app({"REQUEST_METHOD": "GET", "PATH_INFO": "/healthz"}, start_response))
    assert last_status == "200 OK", f"Expected 200 OK, got {last_status}"
    data = json.loads(body.decode())
    assert data.get("status") == "healthy"
    print("[PASS] GET /healthz returned healthy")

    # 2. HTML index check
    body = b"".join(web_app.app({"REQUEST_METHOD": "GET", "PATH_INFO": "/"}, start_response))
    assert last_status == "200 OK"
    html = body.decode("utf-8")
    assert 'capture="environment"' in html, "Missing capture='environment' in HTML"
    assert "mobileCameraInput" in html, "Missing mobileCameraInput in HTML"
    assert "Open Camera & Scan QR" in html, "Missing Open Camera button text"
    assert "dropZone" in html, "Missing dropZone in HTML"
    assert "verdict-genuine" in html, "Missing verdict-genuine CSS"
    assert "verdict-counterfeit" in html, "Missing verdict-counterfeit CSS"
    print("[PASS] GET / contains mobile camera button and responsive UI")

    # 3. Product Registry API
    body = b"".join(web_app.app({"REQUEST_METHOD": "GET", "PATH_INFO": "/api/products"}, start_response))
    assert last_status == "200 OK"
    products = json.loads(body.decode())
    assert isinstance(products, list)
    print(f"[PASS] GET /api/products returned {len(products)} products")

    # 4. Generate QR API
    post_payload = json.dumps({
        "serial_no": "TEST-RENDER-001",
        "payload": "https://brand-auth.com/verify?id=TEST-RENDER-001",
        "product_name": "Render Test Vaccine",
        "brand_name": "Cloud Labs",
        "batch_no": "BATCH-RENDER",
        "exp_date": "2030-01-01",
        "mrp": "Rs. 999.00",
        "cdp_ratio": 0.32,
        "box_size": 12
    }).encode("utf-8")

    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/generate",
        "CONTENT_LENGTH": str(len(post_payload)),
        "wsgi.input": io.BytesIO(post_payload)
    }
    body = b"".join(web_app.app(environ, start_response))
    assert last_status == "200 OK"
    gen_data = json.loads(body.decode())
    assert gen_data.get("status") == "SUCCESS"
    assert "qr_image" in gen_data
    print("[PASS] POST /api/generate successfully registered product and generated QR")

    # 5. Verify API with genuine image (via tempfile cleanup testing)
    qr_img, _ = create_anti_counterfeit_qr("https://brand-auth.com/verify?id=TEST-RENDER-001", "TEST-RENDER-001")
    gen_scan = simulate_genuine_scan(qr_img)
    buf = io.BytesIO()
    gen_scan.save(buf, format="PNG")
    b64_str = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    verify_payload = json.dumps({"image_b64": b64_str}).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/verify",
        "CONTENT_LENGTH": str(len(verify_payload)),
        "wsgi.input": io.BytesIO(verify_payload)
    }
    body = b"".join(web_app.app(environ, start_response))
    assert last_status == "200 OK"
    ver_data = json.loads(body.decode())
    assert ver_data.get("status") == "GENUINE", f"Expected GENUINE, got {ver_data.get('status')}"
    assert "authenticity_score" in ver_data
    print(f"[PASS] POST /api/verify authenticated genuine scan with score: {ver_data['authenticity_score']}%")

    # 6. Verify API with counterfeit reprint
    fake_reprint = simulate_counterfeit_reprint(qr_img)
    buf2 = io.BytesIO()
    fake_reprint.save(buf2, format="PNG")
    b64_fake = "data:image/png;base64," + base64.b64encode(buf2.getvalue()).decode()

    verify_fake_payload = json.dumps({"image_b64": b64_fake}).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/verify",
        "CONTENT_LENGTH": str(len(verify_fake_payload)),
        "wsgi.input": io.BytesIO(verify_fake_payload)
    }
    body = b"".join(web_app.app(environ, start_response))
    assert last_status == "200 OK"
    ver_fake = json.loads(body.decode())
    assert ver_fake.get("status") == "COUNTERFEIT", f"Expected COUNTERFEIT, got {ver_fake.get('status')}"
    print(f"[PASS] POST /api/verify correctly detected counterfeit reprint: {ver_fake.get('verdict')}")

    # 7. Company simulation test
    co_payload = json.dumps({"type": "genuine", "company_id": "APEX-PHARMA-2026"}).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/company/simulate",
        "CONTENT_LENGTH": str(len(co_payload)),
        "wsgi.input": io.BytesIO(co_payload)
    }
    body = b"".join(web_app.app(environ, start_response))
    assert last_status == "200 OK"
    co_data = json.loads(body.decode())
    assert co_data.get("status") == "GENUINE"
    print(f"[PASS] POST /api/company/simulate verified company QR: {co_data.get('verdict')}")

    print("\nALL WEB & RENDER INTEGRATION TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    run_tests()
