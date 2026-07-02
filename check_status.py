# -*- coding: utf-8 -*-
"""状态探针：用已保存的登录态打开任务列表，截图后退出。只看不点。"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = ("https://ddpj-sztu-edu-cn-s.webvpn.sztu.edu.cn:8118/"
       "index.html?v=3.41.0#/my-task/main/UnFinished")
PROFILE = (Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
           / "PingjiaHelper" / "profile")

wait_ms = int(sys.argv[1]) if len(sys.argv) > 1 else 15000
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="msedge", headless=False,
        viewport={"width": 1280, "height": 800})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    try:
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
    except Exception as e:
        print(f"goto: {e}")
    page.wait_for_timeout(wait_ms)
    page.screenshot(path="status.png", full_page=True)
    Path("status.html").write_text(page.content(), encoding="utf-8")
    print("url now:", page.url)
    print("title:", page.title())
    ctx.close()
