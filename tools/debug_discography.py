"""Print what a headless browser sees on an artist's discography page (for debugging)."""
import sys
from playwright.sync_api import sync_playwright

artist = sys.argv[1] if len(sys.argv) > 1 else "3Z3yPo3SbczpDs4FpY9ixA"
with sync_playwright() as pw:
    b = pw.chromium.launch(headless=True)
    p = b.new_context(locale="en-US", viewport={"width": 1400, "height": 1000}).new_page()
    p.goto(f"https://open.spotify.com/artist/{artist}", wait_until="domcontentloaded", timeout=45000)
    p.wait_for_timeout(5000)
    for url in (f"/artist/{artist}/discography/all",):
        p.evaluate("(u) => { history.pushState({}, '', u); dispatchEvent(new PopStateEvent('popstate')); }", url)
        p.wait_for_timeout(8000)
        print("=== URL:", p.url, "| title:", p.title())
        print(p.evaluate("""() => ({
          main: !!document.querySelector('main'),
          album_links: document.querySelectorAll('a[href*="/album/"]').length,
          track_links: document.querySelectorAll('a[href*="/track/"]').length,
          main_album_links: document.querySelectorAll('main a[href*="/album/"]').length,
          sample: [...document.querySelectorAll('a[href*="/album/"]')].slice(0,5).map(a=>a.getAttribute('href')),
        })"""))
        print(p.inner_text("body")[:1500])
        p.screenshot(path=f"debug_{url.rsplit('/',1)[1]}.png")
    b.close()
