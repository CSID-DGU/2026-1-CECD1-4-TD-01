"""슬라이드마다 1920×1080 미리보기 PNG를 만든다(헤드리스 Edge). 인자로 슬라이드 id를 주면 그것만."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
SL = HERE / "deck" / "project" / "slides"
PV = HERE / "preview"
PV.mkdir(exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
HEAD = ('<!doctype html><meta charset=utf-8><link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;700'
        '&family=Noto+Serif+KR:wght@600;700&display=swap" rel="stylesheet">'
        '<style>*{margin:0;box-sizing:border-box}.f{width:1920px;height:1080px;position:relative;overflow:hidden}'
        '.f>section{position:absolute;inset:0}aside{display:none}table{border-collapse:collapse}ul{padding-left:1.2em}</style>'
        '<div class=f>')
ids = sys.argv[1:] or [p.stem for p in sorted(SL.glob("*.html"))]
for sid in ids:
    html = PV / f"{sid}.html"
    html.write_text(HEAD + (SL / f"{sid}.html").read_text(encoding="utf-8") + "</div>", encoding="utf-8")
    png = PV / f"{sid}.png"
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080",
                    "--virtual-time-budget=6000", f"--screenshot={png}", html.as_uri()], capture_output=True, timeout=90)
    print(sid, png.exists())
