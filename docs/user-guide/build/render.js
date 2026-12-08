// Print an HTML file to an A4 PDF with the locally installed Chrome. Usage: node render.js in.html out.pdf
const { chromium } = require("playwright-core")
const { pathToFileURL } = require("url")
const CHROME = process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe"
;(async () => {
  const [input, output] = process.argv.slice(2)
  const browser = await chromium.launch({ executablePath: CHROME })
  const page = await browser.newPage()
  await page.goto(pathToFileURL(input).href, { waitUntil: "load" })
  await page.pdf({
    path: output, format: "A4", printBackground: true, preferCSSPageSize: true,
    displayHeaderFooter: true,
    headerTemplate: "<span></span>",
    footerTemplate: `<div style="width:100%;font-size:8px;color:#94a3b8;padding:0 15mm;display:flex;justify-content:space-between;font-family:Segoe UI,Arial">
      <span>StockPulse user guide · paper trading only, not investment advice</span>
      <span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>`,
  })
  await browser.close()
})().catch((e) => { console.error(e); process.exit(1) })
