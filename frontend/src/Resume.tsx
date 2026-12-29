import { useEffect, useRef, useState } from "react"
import { FileText } from "lucide-react"
import { base } from "./api"
import type { Job } from "./Explorer"

type Matches = {
  skills: string[]
  items: (Job & {shared_skills: string[]; missing_skills: string[]})[]
  recommendations: {skill: string; job_ids: number[]; practice: string}[]
}

export function Resume() {
  const [matches, setMatches] = useState<Matches>()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const request = useRef<AbortController | null>(null)
  useEffect(() => () => request.current?.abort(), [])

  function clear() {
    request.current?.abort()
    setBusy(false)
    setError("")
    setMatches(undefined)
  }

  async function match(file: File) {
    clear()
    if (file.size > 5 * 1024 * 1024) return setError("PDF exceeds 5 MB.")
    if (!file.name.toLowerCase().endsWith(".pdf")) return setError("Choose a PDF file.")
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    try {
      const response = await fetch(base + "/jobs/resume", {
        method: "POST", body: file, signal: controller.signal,
        headers: {"Content-Type":"application/pdf"}, cache: "no-store",
      })
      const data = await response.json()
      if (controller.signal.aborted) return
      if (response.ok) setMatches(data)
      else setError(data.error?.message || "Unable to match this resume.")
    } catch {
      if (!controller.signal.aborted) setError("Matching failed. Check the local API and try again.")
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return <>
    <section className="filters resume">
      <h2><FileText size={21}/> Find jobs using your resume</h2>
      <p>Choose a PDF with selectable text. Up to 5 MB, 10 pages and 4,000 words.</p>
      <form onReset={clear} onSubmit={event => {
        event.preventDefault()
        const file = new FormData(event.currentTarget).get("resume")
        if (file instanceof File) void match(file)
      }}>
        <label>Resume PDF<input type="file" required name="resume" accept=".pdf,application/pdf" onChange={clear}/></label>
        <div className="actions">
          <button className="primary" disabled={busy}>Match jobs</button>
          <button type="reset">Clear</button>
        </div>
      </form>
      <small>Processed locally. JobIntel does not save your PDF or add your resume to the job index.</small>
      {error && <div role="alert">{error}</div>}
      {busy && <p role="status">Reading your PDF and comparing jobs...</p>}
    </section>
    {matches && <section aria-live="polite">
      <h2>Skills found in your resume</h2>
      {matches.skills.map(s => <span key={s} className="tag">{s}</span>)}
      {!matches.skills.length && <p>No listed skills recognized. Matches use your resume text.</p>}
      <h2 className="suggestions">What to learn next</h2>
      <p>These skills appear in your matches but were not detected in your resume. If you already use one, add a project example. A mention can be optional.</p>
      <ol className="practice">
        {matches.recommendations.map(rec => <li key={rec.skill}>
          <div className="line"><b>{rec.skill}</b><small>{rec.job_ids.length} of {matches.items.length} jobs</small></div>
          <p>{rec.practice}</p>
          <div className="job-links">See jobs {rec.job_ids.map(id => {
            const index = matches.items.findIndex(job => job.job_id === id)
            return <a href={"#match-" + id} key={id} aria-label={rec.skill + " in job " + (index + 1)}>{index+1}</a>
          })}</div>
        </li>)}
      </ol>
      {!matches.recommendations.length && <p>{matches.items.some(job => job.skills.length)
        ? "All recognized skills in these jobs appear in your resume."
        : "No recognized job skills available to compare."}</p>}
      <h2 className="suggestions">{matches.items.length} job suggestions</h2>
      <small>Ranked by text similarity and skill overlap. Listings may have closed.</small>
      {matches.items.map((job,i) => {
        const shared = job.shared_skills
        return <article id={"match-" + job.job_id} key={job.job_id} tabIndex={-1}>
          <div className="line"><h3>{i + 1}. {job.job_title}</h3><time>{job.posted_date}</time></div>
          <b>{job.company_name}</b> &middot; {job.location || "Location unknown"}{job.is_remote && " / Remote"}
          <p>{job.description_preview}</p>
          {shared.length > 0 && <div>Shared skills {shared.map(s => <span key={s} className="tag">{s}</span>)}</div>}
          {job.missing_skills.length > 0 && <div>Not found in resume {job.missing_skills.map(s =>
            <span key={s} className="tag gap">{s}</span>)}</div>}
          {!job.skills.length && <small>No recognized skills in this listing.</small>}
        </article>
      })}
    </section>}
  </>
}
