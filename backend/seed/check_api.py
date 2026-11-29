"""Quick API validation script."""
import httpx

r = httpx.post("http://127.0.0.1:8000/api/v1/runs", params={"period": "2026-11"}, timeout=60)
print("POST /runs:", r.status_code)
if r.status_code in (200, 201):
    data = r.json()
    print("  total_transactions:", data["total_transactions"])
    print("  matched_count:", data["matched_count"])
    print("  unresolved_count:", data["unresolved_count"])
    print("  reconciliation_pct:", data["reconciliation_pct"])

    r2 = httpx.get("http://127.0.0.1:8000/api/v1/exceptions", timeout=10)
    excs = r2.json()
    print("  exceptions returned:", len(excs))

    r3 = httpx.get("http://127.0.0.1:8000/api/v1/data/sources", timeout=10)
    for src in r3.json():
        print(f"  {src['source']}: {src['valid_rows']} rows")
else:
    print("ERROR:", r.text[:500])
