import { chromium, expect } from "@playwright/test"

const origin = "http://127.0.0.1:8090"
const browser = await chromium.launch({channel: process.env.PW_CHANNEL || "msedge"})
try {
  const page = await browser.newPage()
  await page.goto(origin)
  const click = name => page.getByRole("button",{name, exact:true}).click()
  await click("Career assistant")
  await click("Which jobs mention Python and SQL?")
  const pending = page.waitForResponse(r => r.url().endsWith("/assistant"), {timeout:100000})
  await click("Ask")
  const response = await pending
  const data = await response.json()
  console.log(response.status(), data.answer || data.error)
  expect(response.status()).toBe(200)
  expect(response.headers()["cache-control"]).toBe("no-store")
  expect(data.provider).toBe("groq")
  await expect(page.locator(".reply")).toContainText(data.model)
  console.log(data.provider, data.model)
  expect(data.sources.length).toBeGreaterThan(0)
  await expect(page.locator(".reply article")).toHaveCount(data.sources.length)
  for (const job of data.sources) {
    expect(job.skills).toEqual(expect.arrayContaining(["Python","SQL"]))
    const report = await page.request.get(origin + "/api/v1/jobs", {params:{
      title:job.job_title,company:job.company_name,page_size:100,deduplicated:true,
    }})
    const {items} = await report.json()
    expect(items.find(item => item.job_id === job.job_id)).toEqual(job)
    await expect(page.locator(".reply")).toContainText("Job #" + job.job_id)
    console.log(job.job_id, job.job_title)
  }
  await page.getByLabel("Your question").fill("What salary can I earn?")
  await click("Ask")
  await expect(page.locator(".reply")).toContainText("cannot confirm")
  await expect(page.locator(".reply article")).toHaveCount(0)
  await click("Clear")
  await expect(page.locator(".reply")).toHaveCount(0)
} finally {
  await browser.close()
}
