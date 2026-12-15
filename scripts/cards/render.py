"""Rebuild the 1200 × 630 social cards with Playwright, Chromium and Inter (400/700)."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parent
with sync_playwright() as pw:
    binary=os.environ.get("CHROMIUM", "/tmp/chromium" if Path("/tmp/chromium").exists() else None)
    browser=pw.chromium.launch(executable_path=binary)
    page=browser.new_page(viewport={"width":1200,"height":630},device_scale_factor=1)
    for key in ["strike-watch","porter"]:
        page.goto((root/"card.html").as_uri()+"?variant="+key+"#"+key)
        page.evaluate("document.fonts.ready")
        for element in page.locator("header,section:visible h1 span:visible,p:visible").all():
            rect=element.bounding_box()
            assert 50<=rect["x"] and rect["x"]+rect["width"]<700 and rect["y"]>50 and rect["y"]+rect["height"]<580,(element.text_content(),rect)
        page.screenshot(path=root.parent.parent/"web"/(key+".png"))
    browser.close()
