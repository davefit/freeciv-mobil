"""Spielt den Start wie auf dem iPhone durch: Wizard, erste Stadt, Runden, Abbruch, Laden."""
import asyncio, sys
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
FEHLER = []


async def bereit(g):
    await g.wait_for_selector("#n_ui:not([hidden])", timeout=90000, state="attached")
    await g.wait_for_timeout(2500)


async def partie(engine, geraet, volk, name):
    c = await engine.new_context(**geraet)
    g = await c.new_page()
    g.on("pageerror", lambda e: FEHLER.append(f"{name}: {e}"))
    try:
        await g.goto(BASE + "/")
        await g.tap("#neu")
        await g.locator("#vg button", has_text=volk).first.tap()
        await g.tap("#vor")
        await g.locator("[data-k=karte] button", has_text="Klein").tap()
        await g.tap("#vor")
        await g.locator("[data-k=gegner] button", has_text="2").tap()
        await g.screenshot(path=f"bild-{name}-1.png")
        await g.tap("#vor")
        await bereit(g)
        await g.screenshot(path=f"bild-{name}-2.png")
        if await g.locator("button[data-tu=los]").count():
            await g.tap("button[data-tu=los]")
        await g.wait_for_timeout(500)
        await g.tap("#n_akt button[data-b=build_city]")
        await g.wait_for_selector(".n_werte", timeout=15000)
        await g.screenshot(path=f"bild-{name}-3.png")
        await g.tap(".n_kopf button")
        for _ in range(3):
            runde = await g.evaluate("game_info.turn")
            await g.evaluate("document.querySelector('.n_schleier').click()")
            await g.tap("#n_ende" if await g.locator("#n_ende:not([hidden])").count() else "#n_weiter")
            await g.wait_for_function("r => game_info.turn > r", arg=runde, timeout=30000)
            await g.wait_for_timeout(600)
        await g.evaluate("ws.close()")
        await g.wait_for_timeout(3000)
        await bereit(g)
        stand = await g.evaluate("({runde: game_info.turn, volk: nations[client.conn.playing.nation].rule_name,"
                                 " staedte: Object.values(cities).filter(c => c.owner == client.conn.playing.playerno).length})")
        assert stand["runde"] == 4 and stand["staedte"] >= 1, stand
        await g.evaluate("$(window).unbind('beforeunload')")
        await g.goto(BASE + "/")
        await g.locator("#l a").first.tap()
        await bereit(g)
        await g.screenshot(path=f"bild-{name}-4.png")
        print("OK", name, stand)
    except Exception:
        print("HAENGT", name, repr((await g.inner_text("body"))[:300]))
        await g.screenshot(path=f"bild-{name}-fehler.png")
        raise
    finally:
        await c.close()


async def main():
    async with async_playwright() as p:
        for art, geraet, volk in ((p.webkit, "iPhone 13", "Japaner"), (p.webkit, "iPhone SE", "Wikinger"), (p.chromium, "Pixel 5", "Römer")):
            b = await art.launch()
            await partie(b, p.devices[geraet], volk, geraet.replace(" ", ""))
            await b.close()
    assert not FEHLER, FEHLER

asyncio.run(main())
