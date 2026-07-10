import httpx, time, os, pathlib, sys
sys.path.insert(0, ".")
BASE = "http://localhost:8080"

r = httpx.post(f"{BASE}/auth/token", data={"username":"admin","password":"Admin@123"}, timeout=10)
H = {"Authorization": f"Bearer {r.json()['access_token']}"}
projs = httpx.get(f"{BASE}/projects/list", headers=H, timeout=10).json()

print(f"Regenerating {len(projs)} projects...")
for p in projs:
    pid = p["project_id"]
    fp  = p["file_path"]
    if not os.path.exists(fp): print(f"  SKIP {pid}"); continue
    r2 = httpx.post(f"{BASE}/report/trigger", headers=H,
        json={"project_id":pid,"file_path":fp}, timeout=10)
    if r2.status_code != 202: print(f"  FAIL {pid}"); continue
    job_id = r2.json()["job_id"]
    print(f"  {pid}", end="", flush=True)
    for _ in range(60):
        sr = httpx.get(f"{BASE}/report/status/{job_id}", headers=H, timeout=5)
        st = sr.json().get("status","")
        print(".", end="", flush=True)
        if st in ("completed","failed"): break
        time.sleep(3)

    # Verify PPTX has the new slides
    pptx_path = pathlib.Path(f"vector_store/outputs/{pid}/presentation.pptx")
    if pptx_path.exists():
        from pptx import Presentation
        prs = Presentation(str(pptx_path))
        slides_count = len(prs.slides)
        slide_titles = []
        for s in prs.slides:
            for sh in s.shapes:
                if sh.has_text_frame:
                    t = sh.text_frame.text.strip()[:30]
                    if t: slide_titles.append(t); break
        print(f" {st} | {slides_count} slides")
        for i, title in enumerate(slide_titles, 1):
            print(f"    Slide {i:2d}: {title}")
    else:
        print(f" {st} | NO PPTX")

# Portfolio synthesis
print("\nGenerating portfolio synthesis...")
rp = httpx.get(f"{BASE}/report/portfolio/download", headers=H, timeout=30)
if rp.status_code == 200:
    port_path = pathlib.Path("vector_store/outputs/portfolio/portfolio_synthesis.pptx")
    if port_path.exists():
        from pptx import Presentation
        prs2 = Presentation(str(port_path))
        print(f"Portfolio: {len(prs2.slides)} slides")
        for i, s in enumerate(prs2.slides, 1):
            for sh in s.shapes:
                if sh.has_text_frame and sh.text_frame.text.strip():
                    print(f"  Slide {i:2d}: {sh.text_frame.text.strip()[:40]}")
                    break
print("\nDone!")
