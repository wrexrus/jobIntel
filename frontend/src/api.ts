export const base = import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000/api/v1"

type Overview = Record<`${"total" | "deduplicated"}_${"jobs" | "companies" | "skills"}`, number>
export type Trend = { posted_date: string; jobs: number }
type Skill = { skill_name: string; jobs: number; demand_pct: number }

export async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(base + path, { signal })
  if (response.status === 422) throw new Error("Check the filters and try again.")
  if (!response.ok) throw new Error("Report unavailable")
  return response.json()
}

export async function loadMarket(unique: boolean, signal: AbortSignal) {
  const mode = "?deduplicated=" + unique
  const [overview, trends, skills, companies, locations] = await Promise.all([
    get<Overview>("/overview", signal),
    get<Trend[]>("/trends" + mode, signal),
    get<Skill[]>("/skills" + mode + "&limit=6", signal),
    get<{company_name: string; jobs: number}[]>("/companies" + mode + "&limit=5", signal),
    get<{location: string; jobs: number}[]>("/locations" + mode + "&limit=5", signal),
  ])
  const prefix = unique ? "deduplicated" : "total"
  return {
    totals: [overview[`${prefix}_jobs`], overview[`${prefix}_companies`], overview[`${prefix}_skills`]],
    trends, skills, companies, locations,
  }
}
