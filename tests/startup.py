"""Open cold Chrome profiles concurrently, then interrupt and retry one load."""
import asyncio
from playwright.async_api import async_playwright

ORIGIN = 'http://127.0.0.1:38180/'
PAGES = [
    ('home', '.progress'), ('stimulus/drive-pattern', '#driveLab[data-state=ready]'),
    ('practice/seq-arb','#sequenceLab[data-state=ready]'),
    ('project/axigpio','#gpioLab[data-state=ready]'),
    ('practice/seq-id','#sequenceLab[data-state=ready]'),
    ('project/ram','#ramView .ramSelect'),
]


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome')
        try:
            pages = await asyncio.gather(*(browser.new_page() for _ in PAGES))
            errors = []
            async def open_page(page, route, selector):
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.on('requestfailed', lambda req: errors.append((req.url,req.failure)))
                page.on('response', lambda r: errors.append((r.url,r.status)) if r.status>=400 else None)
                await page.goto(ORIGIN+'#/'+route)
                await page.locator(selector).first.wait_for(timeout=10000)
                assert await page.locator('#main').get_attribute('data-route') == route

            for attempt in range(3):
                await asyncio.gather(*(open_page(page, *case) for page,case in zip(pages,PAGES)))
                assert not errors, errors
                print('PASS concurrent launch',attempt+1,'x',len(pages),'separate browser contexts')
                await asyncio.gather(*(page.goto('about:blank') for page in pages))

            retry = await browser.new_page()
            await retry.route('**/api/library',lambda r:r.abort(),times=1)
            await retry.goto(ORIGIN+'#/stimulus/drive-pattern')
            await retry.locator('#reloadCourse').click(timeout=6000)
            await retry.locator('#driveLab[data-state=ready]').wait_for(timeout=6000)
            print('PASS failure notice and retry kept requested route')
        finally:
            await browser.close()


if __name__=='__main__':
    asyncio.run(main())
