import { useEffect, useState } from "react"
import { Search, ChevronLeft, ChevronRight } from "lucide-react"
import { get } from "./api"

type Pair = { skill_a_name: string; skill_b_name: string; jobs: number; demand_pct: number }
export type Job = {
  job_id: number; job_title: string; company_name: string; location: string | null
  posted_date: string; is_remote: boolean; skills: string[]; description_preview: string
}
type Page = {
  items: Job[]; page: number; total_pages: number; total_jobs: number
  has_previous: boolean; has_next: boolean
}

function Results({path, move}: {path: string; move: (page: number) => void}) {
  const semantic = path.startsWith("/jobs/semantic?")
  const [data, setData] = useState<Page | Pair[]>()
  const [error, setError] = useState("")
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const request = new AbortController()
    get<Page | Pair[]>(path, request.signal).then(value => {
      if (!request.signal.aborted) setData(value)
    }).catch(err => {
      if (!request.signal.aborted) setError(err.message === "Check the filters and try again."
        ? err.message : semantic ? "Semantic search unavailable. Try keyword search." : "Could not load results. Check the local API.")
    })
    return () => request.abort()
  }, [path, retry])

  if (error) return <div role="alert">{error}<button onClick={() => {
    setError("")
    setRetry(n => n + 1)
  }}>Try again</button></div>
  if (!data) return <div role="status">Loading results...</div>
  if (Array.isArray(data)) return <>
    <h2>Skills mentioned together</h2>
    <p>Share of all postings in the selected counting mode</p>
    {!data.length && <div role="status">No pairs found. Try a lower minimum or another skill.</div>}
    {data.map(pair => <div className="row pair" key={JSON.stringify([pair.skill_a_name,pair.skill_b_name])}>
      <span>{pair.skill_a_name} + {pair.skill_b_name}</span>
      <b>{pair.jobs.toLocaleString()} jobs</b><span>{pair.demand_pct.toFixed(2)}%</span>
    </div>)}
  </>

  return <>
    <div className="line">
      <h2 role="status">{data.total_jobs.toLocaleString()} {semantic ? "ranked results" : "matching jobs"}</h2>
      {!semantic && data.total_pages > 0 && <small>Page {data.page} of {data.total_pages}</small>}
    </div>
    {!data.items.length && <p>No jobs on this page. Try another search.</p>}
    {data.items.map(job => <article key={job.job_id}>
      <div className="line"><h3>{job.job_title}</h3><time>{job.posted_date}</time></div>
      <b>{job.company_name}</b> &middot; {job.location || "Location unknown"}{job.is_remote && " / Remote"}
      <p>{job.description_preview}</p>
      {job.skills.map(skill => <span className="tag" key={skill}>{skill}</span>)}
    </article>)}
    {(data.has_previous || data.has_next) && <div className="line pager">
      <button disabled={!data.has_previous} onClick={() => move(data.page - 1)}><ChevronLeft size={16}/>Previous</button>
      <button disabled={!data.has_next} onClick={() => move(data.page + 1)}>Next<ChevronRight size={16}/></button>
    </div>}
  </>
}

export function Explorer({jobs, unique, revision, page, setPage, initialSkill}: {initialSkill: string; page: number; setPage: (page: number) => void; jobs: boolean; unique: boolean; revision: number}) {
  const [skill, setSkill] = useState(initialSkill)
  const [filters, setFilters] = useState(() => initialSkill ? new URLSearchParams({skill: initialSkill}).toString() : "")
  const [invalid, setInvalid] = useState(false)
  const params = new URLSearchParams(filters)
  params.set("deduplicated", String(unique))
  if (jobs) params.set("page", String(page))
  const path = (jobs ? "/jobs?" : "/skill-combinations?") + params
  return <>
    <section className="filters">
      <form onReset={() => {setSkill(""); setInvalid(false); setFilters(""); setPage(1)}} onSubmit={event => {
        event.preventDefault()
        const query = new URLSearchParams()
        new FormData(event.currentTarget).forEach((value,key) => {
          const text = String(value).trim()
          if (text) query.set(key,text)
        })
        const start = query.get("start_date"), end = query.get("end_date")
        if (start && end && start > end) {setInvalid(true); return}
        setInvalid(false)
        const [sort,order] = query.get("sort")!.split(":")
        query.delete("sort")
        query.set("sort_by",sort)
        query.set("order",order)
        setFilters(query.toString())
        setPage(1)
      }}>
        {jobs && <>
          <label>Title or company<input name="search" maxLength={150} placeholder="e.g. Data engineer"/></label>
          <label>Location<input name="location" maxLength={150} placeholder="Any location"/></label>
          <label>Remote status<select name="remote"><option value="">Any</option><option value="true">Remote</option><option value="false">Non-remote</option></select></label>
        </>}
        <label>Exact skill<input name="skill" value={skill} onChange={e => setSkill(e.target.value)} maxLength={jobs ? 150 : 100} placeholder="e.g. Python"/></label>
        {jobs ? <>
          <label>Posted from<input name="start_date" type="date"/></label>
          <label>Posted through<input name="end_date" type="date"/></label>
        </> : <label>Minimum jobs<input type="number" name="min_jobs" min="1" placeholder="1"/></label>}
        <label>Sort by<select name="sort">
          {jobs ? <>
            <option value="posted_date:desc">Newest first</option><option value="posted_date:asc">Oldest first</option>
            <option value="job_title:asc">Title A-Z</option><option value="company_name:asc">Company A-Z</option>
          </> : <>
            <option value="jobs:desc">Most jobs</option><option value="jobs:asc">Fewest jobs</option>
            <option value="skill_a_name:asc">First skill A-Z</option>
          </>}
        </select></label>
        <label>{jobs ? "Jobs per page" : "Show top"}<select name={jobs ? "page_size" : "limit"} defaultValue={jobs ? 20 : 10}>
          {[10,20,50,100].map(n => <option key={n}>{n}</option>)}
        </select></label>
        <div className="actions"><button className="primary"><Search size={16}/>{jobs ? "Search jobs" : "Apply filters"}</button>
          <button type="reset">Clear</button></div>
      </form>
      {invalid && <div role="alert">Start date must be on or before the end date.</div>}
    </section>
    <section id="results" aria-live="polite">
      <Results key={path + ":" + revision} path={path} move={n => {
        setPage(n)
        document.getElementById("results")?.scrollIntoView()
      }}/>
    </section>
  </>
}


export function SemanticSearch({revision}: {revision: number}) {
  const [query, setQuery] = useState("")
  return <>
    <section className="filters">
      <form className="meaning" onSubmit={event => {
        event.preventDefault()
        setQuery(String(new FormData(event.currentTarget).get("q")).trim())
      }}>
        <label>Describe the work you want
          <input name="q" required pattern=".*\S.*" maxLength={300} placeholder="e.g. Protecting networks from cyber threats"/>
        </label>
        <button className="primary"><Search size={16}/>Find similar jobs</button>
      </form>
      <small>Up to 10 jobs ranked by meaning, title and skills from the latest indexed groups.</small>
    </section>
    {query && <section aria-live="polite">
      <Results key={query + ":" + revision} path={"/jobs/semantic?" + new URLSearchParams({q:query})} move={() => {}}/>
    </section>}
  </>
}
