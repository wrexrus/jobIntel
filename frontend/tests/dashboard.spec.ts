import { expect, test, type Page } from "@playwright/test"

const reports = {
  overview: {total_jobs: 21, total_companies: 3, total_skills: 2,
    deduplicated_jobs: 19, deduplicated_companies: 3, deduplicated_skills: 2},
  trends: [{posted_date:"2026-12-01", jobs:12},{posted_date:"2026-12-12", jobs:9}],
  skills: [{skill_name:"Python",jobs:10,demand_pct:47.62}],
  companies: [{company_name:"International Software Engineering Services",jobs:5}],
  locations: [{location:"Berlin",jobs:5}],
  "skill-combinations": [{skill_a_name:"Python",skill_b_name:"SQL",jobs:5,demand_pct:23.81}],
}

test.beforeEach(async ({page}) => {
  await page.route("**/api/v1/**", route => {
    const url = new URL(route.request().url())
    const name = url.pathname.split("/").pop()!
    const q = url.searchParams
    const n = Number(q.get("page"))
    const empty = q.get("search") === "missing"
    const job = {job_id:n,job_title:"Engineer " + n,company_name:"Demo",location:"Berlin",
      posted_date:"2026-12-01",skills:["C++","Python"],is_remote:true,description_preview:"Build data products."}
    const json = name === "assistant" ? {answer:"Learn Python.",sources:[job]} : name === "jobs" ? {
      items: empty ? [] : [job], page:n, total_jobs:empty ? 0 : 21, total_pages:empty ? 0 : 2,
      has_next:!empty && n === 1,has_previous:n > 1,
    } : reports[name as keyof typeof reports]
    return route.fulfill({json, headers:{"Access-Control-Allow-Origin":"*"}})
  })
  await page.goto("/")
})

const click = (page: Page, name: string) => page.getByRole("button",{name,exact:true}).click()

for (const width of [320,390,768,1024,1440]) {
  test("dashboard fits " + width + "px", async ({page}) => {
    await page.setViewportSize({width,height:850})
    for (const [name,selector] of [["Market overview",".recharts-surface"],["Job search","article"],["Skill combinations",".pair"],["Resume match",".resume"],["Career assistant","textarea"]]) {
      await click(page,name)
      await expect(page.locator(selector).first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      const clipped = await page.locator("button,input,select,section,nav").evaluateAll(nodes =>
        nodes.filter(el => {
          const box = el.getBoundingClientRect()
          return box.left < -1 || box.right > innerWidth + 1 || el.scrollWidth > el.clientWidth + 1
        }).map(el => el.outerHTML.slice(0,80)))
      expect(clipped).toEqual([])
    }
  })
}

test("counting mode changes totals", async ({page}) => {
  await expect(page.locator(".cards strong").first()).toHaveText("21")
  await click(page,"Deduplicated")
  await expect(page.locator(".cards strong").first()).toHaveText("19")
})

test("encoded skill survives pagination and mode resets page", async ({page}) => {
  await click(page,"Job search")
  await page.getByLabel("Exact skill").fill("C++")
  await page.getByLabel("Remote status").selectOption("true")
  await click(page,"Search jobs")
  const pending = page.waitForRequest(r => r.url().includes("page=2"))
  await click(page,"Next")
  const query = new URL((await pending).url()).searchParams
  expect(query.get("skill")).toBe("C++")
  expect(query.get("remote")).toBe("true")
  await expect(page.getByText("Engineer 2")).toBeVisible()
  await expect(page.getByRole("button",{name:"Next"})).toBeDisabled()
  await click(page,"Deduplicated")
  await expect(page.getByText("Engineer 1")).toBeVisible()
})

test("reversed dates, empty search and reset", async ({page}) => {
  await click(page,"Job search")
  await page.getByLabel("Posted from").fill("2026-12-20")
  await page.getByLabel("Posted through").fill("2026-12-01")
  await click(page,"Search jobs")
  await expect(page.getByRole("alert")).toContainText("Start date")
  await click(page,"Clear")
  await page.getByLabel("Title or company").fill("missing")
  await click(page,"Search jobs")
  await expect(page.getByText(/No jobs on this page/)).toBeVisible()
  await click(page,"Clear")
  await expect(page.getByText("Engineer 1")).toBeVisible()
})

test("skill threshold reaches API", async ({page}) => {
  await click(page,"Skill combinations")
  await page.getByLabel("Exact skill").fill("SQL")
  await page.getByLabel("Minimum jobs").fill("5")
  const pending = page.waitForRequest(r => r.url().includes("min_jobs=5"))
  await click(page,"Apply filters")
  expect(new URL((await pending).url()).searchParams.get("skill")).toBe("SQL")
  await expect(page.locator(".pair")).toContainText("Python + SQL")
})

test("failed request can be retried", async ({page}) => {
  await page.route("**/api/v1/jobs?**", route => route.fulfill({status:503}), {times:1})
  await click(page,"Job search")
  await expect(page.getByRole("alert")).toContainText("Could not load")
  await click(page,"Try again")
  await expect(page.getByText("Engineer 1")).toBeVisible()
})

test("assistant shows evidence and clears it", async ({page}) => {
  await click(page,"Career assistant")
  await expect(page.getByRole("button",{name:"Ask",exact:true})).toBeDisabled()
  await click(page,"Which jobs mention Python and SQL?")
  await click(page,"Ask")
  await expect(page.getByText("Learn Python.")).toBeVisible()
  await expect(page.locator(".reply article")).toContainText("Demo")
  await click(page,"Clear")
  await expect(page.locator(".reply")).toHaveCount(0)
})

for (const status of [429,503]) {
  test("assistant recovers after HTTP " + status, async ({page}) => {
    await click(page,"Career assistant")
    await expect(page.getByRole("combobox")).toHaveCount(0)
    await click(page,"Which jobs mention Python and SQL?")
    const message = status === 429 ? "Groq quota reached." : "Groq timed out."
    await page.route("**/api/v1/assistant", route => route.fulfill({
      status, json:{error:{message}}, headers:{"Access-Control-Allow-Origin":"*"}
    }), {times:1})
    await click(page,"Ask")
    await expect(page.getByRole("alert")).toHaveText(message)
    await expect(page.locator(".reply")).toHaveCount(0)
    await expect(page.getByLabel("Your question")).toHaveValue("Which jobs mention Python and SQL?")
    await click(page,"Ask")
    await expect(page.getByText("Learn Python.")).toBeVisible()
    await expect(page.getByRole("alert")).toHaveCount(0)
  })
}

test("top skill opens filtered jobs and resets cleanly", async ({page}) => {
  await click(page,"Deduplicated")
  await expect(page.locator(".cards strong").first()).toHaveText("19")
  const pending = page.waitForRequest(r => r.url().includes("/jobs?"))
  await page.getByRole("button",{name:/View jobs for Python/}).click()
  const params = new URL((await pending).url()).searchParams
  expect(params.get("skill")).toBe("Python")
  expect(params.get("deduplicated")).toBe("true")
  expect(params.get("page")).toBe("1")
  await expect(page.getByLabel("Exact skill")).toHaveValue("Python")
  await click(page,"Clear")
  await expect(page.getByLabel("Exact skill")).toHaveValue("")
})

test("chart range changes the peak without filtering overview totals", async ({page}) => {
  await expect(page.locator(".peak b")).toHaveText("12")
  await click(page, "7D")
  await expect(page.locator(".peak b")).toHaveText("9")
  await expect(page.locator(".cards strong").first()).toHaveText("21")
  await click(page, "30D")
  await expect(page.locator(".peak b")).toHaveText("12")
  await click(page, "All")
  await expect(page.locator(".peak b")).toHaveText("12")
})
