# -*- coding: utf-8 -*-
"""模拟页冒烟测试：结构能被通用选择器找到。"""
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", headless=True)
    pg = b.new_page()
    pg.goto("file:///D:/News/pingjia-helper/mock_site/mock.html")
    rows = pg.locator("tbody tr").count()
    pg.locator("tbody span.eval").first.click()
    groups = pg.locator("form .ant-radio-group").count()
    tags = pg.locator("form div[class*='index__content'] span").count()
    boxes = pg.locator("form textarea").count()
    print(f"rows={rows} groups={groups} tags={tags} textareas={boxes}")
    assert rows == 2 and groups == 4 and tags == 7 and boxes == 1
    print("smoke test OK")
    b.close()
