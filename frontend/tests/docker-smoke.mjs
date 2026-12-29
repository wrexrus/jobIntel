import { chromium, expect } from "@playwright/test"

const origin = "http://127.0.0.1:8090"
const browser = await chromium.launch({channel: process.env.PW_CHANNEL || "msedge"})
try {
  const page = await browser.newPage()
  const errors = []
  page.on("pageerror", e => errors.push(e.message))
  page.on("request", r => {
    if (new URL(r.url()).origin !== origin) errors.push(r.url())
  })
  const read = async path => {
    const response = await page.request.get(origin + "/api/v1/" + path)
    expect(response.status(), path).toBe(200)
    return response.json()
  }
  expect((await read("health")).status).toBe("ok")
  expect((await read("ready")).status).toBe("ready")
  const overview = await read("overview")
  const click = name => page.getByRole("button", {name,exact:true}).click()
  await page.goto(origin)
  const total = page.locator(".cards strong").first()
  await expect(total).toHaveText(overview.total_jobs.toLocaleString("en-US"))
  await expect(page.locator(".recharts-surface").first()).toBeVisible()
  await click("Deduplicated")
  await expect(total).toHaveText(overview.deduplicated_jobs.toLocaleString("en-US"))
  await click("All postings")
  await click("Job search")
  await page.getByLabel("Exact skill").fill("Python")
  const jobs = await read("jobs?skill=Python")
  await click("Search jobs")
  await expect(page.getByRole("status")).toHaveText(jobs.total_jobs.toLocaleString("en-US") + " matching jobs")
  if (jobs.has_next) {
    await click("Next")
    await expect(page.getByText("Page 2 of " + jobs.total_pages, {exact:true})).toBeVisible()
  }
  await click("Semantic search")
  const phrase = "protecting networks from cyber threats"
  const ranked = await read("jobs/semantic?q=" + encodeURIComponent(phrase))
  await page.getByLabel("Describe the work you want").fill(phrase)
  await click("Find similar jobs")
  await expect(page.locator("article h3").first()).toHaveText(ranked.items[0].job_title)
  console.log("Semantic", ranked.items[0].job_title)
  await click("Skill combinations")
  const [pair] = await read("skill-combinations?limit=1")
  await expect(page.locator(".pair").first()).toContainText(pair.skill_a_name + " + " + pair.skill_b_name)
  await click("Resume match")
  const fixture = await browser.newPage()
  await fixture.setContent("<h1>Data Engineer</h1><p>synthetic@example.org</p><p>Building data pipelines in Python and SQL with Apache Airflow, Spark and AWS.</p>")
  const buffer = await fixture.pdf()
  await fixture.close()
  const input = page.getByLabel("Resume PDF")
  await input.setInputFiles({name:"sample.pdf",mimeType:"application/pdf",buffer})
  const result = page.waitForResponse(r => r.url().endsWith("/jobs/resume") && r.request().method() === "POST")
  await click("Match jobs")
  const response = await result
  expect(response.status()).toBe(200)
  expect(response.headers()["cache-control"]).toBe("no-store")
  const matches = await response.json()
  expect(matches.skills).toEqual(expect.arrayContaining(["Python","SQL","Apache Airflow"]))
  expect(JSON.stringify(matches)).not.toContain("synthetic@example.org")
  await expect(page.locator("article")).toHaveCount(10)
  await expect(page.locator("article").first()).toContainText(matches.items[0].job_title)
  const expected = new Map()
  for (const job of matches.items) {
    const shared = job.skills.filter(s => matches.skills.includes(s))
    const missing = job.skills.filter(s => !matches.skills.includes(s))
    expect(job.shared_skills).toEqual(shared)
    expect(job.missing_skills).toEqual(missing)
    for (const skill of missing) {
      if (!expected.has(skill)) expected.set(skill, [])
      expected.get(skill).push(job.job_id)
    }
  }
  const top = [...expected].sort((a,b) => b[1].length - a[1].length).slice(0,5)
  expect(matches.recommendations.map(r => [r.skill, r.job_ids])).toEqual(top)
  await expect(page.locator(".practice li")).toHaveCount(top.length)
  for (const [i, rec] of matches.recommendations.entries()) {
    await expect(page.locator(".practice li").nth(i)).toContainText(rec.practice)
  }
  if (top.length) {
    await page.locator(".job-links a").first().click()
    await expect(page.locator("article:target")).toHaveAttribute("id","match-" + top[0][1][0])
  }
  console.log("Learning priorities", top.map(([skill,ids]) => [skill,ids.length]))
  console.log("Resume suggestions", matches.items.slice(0,3).map(j => j.job_title))
  await page.setViewportSize({width:320,height:780})
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
  await click("Clear")
  await expect(page.locator("article")).toHaveCount(0)
  await expect(input).toHaveValue("")
  await expect(page.locator(".practice")).toHaveCount(0)
  expect(errors).toEqual([])
  console.log("Live dashboard passed", overview.total_jobs, jobs.total_jobs, pair.jobs)
} finally {
  await browser.close()
}
