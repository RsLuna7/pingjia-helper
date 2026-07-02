# -*- coding: utf-8 -*-
"""等登录探针：打开评教系统，等用户在浏览器里登录。

检测到任务列表（tbody 里出现「评价」）后自动退出（登录态已存入 profile），
全程不需要用户碰终端。最多等 10 分钟。
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = ("https://ddpj-sztu-edu-cn-s.webvpn.sztu.edu.cn:8118/"
       "index.html?v=3.41.0#/my-task/main/UnFinished")
PROFILE = (Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
           / "PingjiaHelper" / "profile")

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(PROFILE), channel="msedge", headless=False,
        viewport={"width": 1280, "height": 800})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    try:
        page.goto(URL, wait_until="domcontentloaded", timeout=60000)
    except Exception:
        pass
    print("请在弹出的浏览器里登录，登录后停在任务列表即可，无需其他操作...",
          flush=True)
    for i in range(300):  # 300 x 2s = 10 分钟
        page.wait_for_timeout(2000)
        try:
            if page.locator("tbody").get_by_text(
                    "评价", exact=True).first.is_visible():
                print("LOGIN_OK：已看到任务列表，登录态已保存。", flush=True)
                ctx.close()
                sys.exit(0)
        except Exception:
            continue
    print("LOGIN_TIMEOUT：10 分钟内未看到任务列表。", flush=True)
    ctx.close()
    sys.exit(1)
