"""Test 24 (v6.3.0): the printed A4 evidence PDF is rendered and READ, not just produced (poppler: pdfinfo / pdftotext / pdftoppm).
Guards a real defect found on first render: the modal <dialog> was top-layer + vertically centred, so page 1 started mid-paragraph (title, ID, date lost),
and the table broke words mid-letter ("Inspecti/on"). Synthetic data only."""
import subprocess, shutil, re, sys, os
from datetime import datetime, timezone
from common import app, check, OUT
for tool in ("pdfinfo", "pdftotext", "pdftoppm"):
    if not shutil.which(tool): print("SKIP poppler-utils missing: " + tool); sys.exit(0)
start = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
pdf = OUT / "render-check.pdf"
with app(viewport=(412, 915), mock=False) as p:
    p.on("dialog", lambda d: d.accept())
    p.evaluate("""async start=>{for(let d=0;d<4;d++){const rows=Array.from({length:140},(_,i)=>({t:start+d*86400000+i*1000,lat:51.50+i*.00011,lon:-2.70,acc:4,speed:42,n:50,vRms:d<2?.3:.8,vPp:i===70?7:1,jerkMax:i===70?90:5,gx:0,gy:0,gz:9.8,rollRms:1,pitchRms:1,touched:false,roadName:'Synthetic Way'}));await RR.put(100+d,rows[0].t,rows);}}""", start)
    p.click('nav button[data-p=roads]'); p.wait_for_function("document.querySelector('#roads-hits')?.options.length>1"); p.evaluate("document.querySelector('#roads-more').open=true"); p.select_option('#roads-hits', index=1)
    p.locator('#roads-map').scroll_into_view_if_needed(); p.wait_for_timeout(400); p.locator('#roads-map').click()
    p.get_by_role('button', name='Report this defect').click(); p.wait_for_selector('#report-sheet')
    p.evaluate("document.getElementById('highway-report').scrollTop = 800")            # a user prints after scrolling down to the Print button
    p.emulate_media(media='print'); p.pdf(path=str(pdf), prefer_css_page_size=True); p.emulate_media(media='screen')
    ref = p.evaluate("RoadStore.all('reports').then(a=>a[0].payload.id)"); private_id = p.evaluate("RoadStore.all('reports').then(a=>a[0].payload.defectId)")
    check(not p.errors, "no JS errors while generating: " + str(p.errors))
info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
check("A4" in info, "page size is A4")
pages = int(re.search(r"Pages:\s+(\d+)", info).group(1)); check(1 <= pages <= 3, f"{pages} page(s) (not blank, not runaway)")
txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
flat = " ".join(txt.split())
first = [l.strip() for l in txt.split("\n") if l.strip()][:3]
check(first[0].upper().startswith("HIGHWAY MAINTENANCE") and first[1] == "Individual highway defect report", f"page 1 STARTS with the kicker and title, not mid-paragraph: {first[:2]}")
check(ref in flat, f"random report reference {ref} printed")
check(private_id not in flat, "the private defect id (hash of an exact time) is not printed")
for needle in ("Bristol City Council", "Method and limitations", "Integrity", "no certified roughness calibration", "liability have not been established", "origin and authenticity require independent verification"):
    check(needle in flat, f"printed text contains: {needle}")
check(re.search(r"20\d\d-\d\d-\d\d", flat) is not None, "a generation/observation date is printed")
check(re.search(r"\b\d{1,2}:\d{2}\b", flat) is None and re.search(r"\b1\d{12}\b", flat) is None, "no clock time or epoch timestamp is printed")
check("Recorded measurements" not in flat and "peak-to-peak" not in flat and re.search(r"(?<!vehicle )\bspeed\b(?!-\s?adjusted)", flat.lower()) is None, "no measurement table, peak values or speed are printed")
for word in ("Inspection", "coordinates", "Section", "northbound", "Condition"):   # whole words must survive in the extracted text
    check(re.search(r"\b" + word + r"\b", flat) is not None, f"table word intact: {word}")
p1 = subprocess.run(["pdftotext", "-f", "1", "-l", "1", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
check(("Inspection" not in p1) or ("Synthetic Way" in p1), "the table header is not stranded at the bottom of page 1 away from its row")
cells = [l for l in txt.split("\n") if re.search(r"\b(Inspecti|northboun|Scor|coordin)\s*$", l)]
check(not cells, f"no table word is cut mid-word at a line end: {cells[:2]}")
ppm = subprocess.run(["pdftoppm", "-r", "40", "-gray", str(pdf), str(OUT / "render-check")], capture_output=True)
import glob
for f in sorted(glob.glob(str(OUT / "render-check-*.pgm"))):
    data = open(f, "rb").read(); body = data.split(b"\n", 3)[3]; ink = sum(1 for b in body if b < 250) / len(body)
    check(0.01 < ink < 0.6, f"{os.path.basename(f)}: ink coverage {ink:.3f} (not blank, not solid)")
