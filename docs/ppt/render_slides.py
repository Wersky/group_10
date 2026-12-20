# -*- coding: utf-8 -*-
"""用本机 PowerPoint（后台、不开窗口）把 PPT 逐页导出成 PNG，用来检查排版。

运行：python docs/ppt/render_slides.py [输出目录] [--pdf]
带 --pdf 时顺便在 pptx 旁边导出同名 PDF（交作业用）。
只会在启动前没有 PowerPoint 进程、且没有其他打开的演示文稿时才退出 PowerPoint，不影响已打开的文件。
"""
import os
import subprocess
import sys
from pathlib import Path

import win32com.client

HERE = Path(__file__).resolve().parent
PPTX = HERE / "第10组_ThingSpeak_答辩PPT.pptx"
_ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]  # 位置参数与 --pdf 分开
OUT = Path(_ARGS[0]).resolve() if _ARGS else Path(os.environ["TEMP"]) / "ppt_render"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    was_running = "POWERPNT.EXE" in subprocess.run(["tasklist"], capture_output=True).stdout.decode("gbk", "ignore").upper()
    app = win32com.client.DispatchEx("PowerPoint.Application")
    if "Microsoft" not in app.Path and "Microsoft" not in (app.Name or ""):
        raise SystemExit(f"拿到的不是 Microsoft PowerPoint：{app.Name} {app.Path}")
    pres = app.Presentations.Open(str(PPTX), ReadOnly=True, Untitled=False, WithWindow=False)
    try:
        for i in range(1, pres.Slides.Count + 1):
            pres.Slides(i).Export(str(OUT / f"slide-{i:02d}.png"), "PNG", 1600, 900)
        if "--pdf" in sys.argv:
            pres.SaveAs(str(PPTX.with_suffix(".pdf")), 32)  # ppSaveAsPDF
        print(pres.Slides.Count, "页 ->", OUT, "|", app.Name, app.Version)
    finally:
        pres.Close()
        if not was_running and app.Presentations.Count == 0:
            app.Quit()


if __name__ == "__main__":
    main()
