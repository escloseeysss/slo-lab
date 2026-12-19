import { chromium } from 'playwright-core';
import { readFile } from 'node:fs/promises';

const file = new URL('../grafana/dashboards/slo-overview.json', import.meta.url);
const dashboard = JSON.parse(await readFile(file, 'utf8'));
const browser = await chromium.launch({channel: 'chrome', headless: true});
try {
  const page = await browser.newPage({ viewport: {width: 1540, height: 940} });
  const errors = [];
  page.on('response', r => {
    if (r.url().includes('/api/ds/query') && !r.ok()) errors.push(r.status());
  });
  const url = 'http://127.0.0.1:3000/d/slo-overview/checkout-availability-slo';
  await page.goto(url + '?from=now-2m&to=now&theme=dark&kiosk=tv');
  for (const { title } of dashboard.panels) {
    await page.getByText(title, {exact: true}).first().waitFor({timeout: 30000});
  }
  await page.waitForFunction(() => document.querySelectorAll('canvas').length >= 4
    && !document.body.innerText.includes('No data'));
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({path: 'incident.png', fullPage: true, animations: 'disabled'});
  if (errors.length) throw Error('Grafana query requests failed: ' + errors.join(', '));
} finally {
  await browser.close();
}
