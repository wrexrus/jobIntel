import { useEffect, useRef, useState } from "react"
import { ArrowUpRight, MessagesSquare } from "lucide-react"
import { base } from "./api"
import type { Job } from "./Explorer"

type Answer = {provider: "groq" | null; model: string | null; answer: string; sources: Job[]}
const examples = [
  "What skills should I learn for data engineering?",
  "Which jobs mention Python and SQL?",
  "How can I prepare for a React developer role?",
]

export function Assistant() {
  const [question, setQuestion] = useState("")
  const [reply, setReply] = useState<Answer>()
  const [asked, setAsked] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [])

  function reset() {
    pending.current?.abort()
    setBusy(false)
    setReply(undefined)
    setError("")
    setQuestion("")
    setAsked("")
  }

  async function ask() {
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    setAsked(question.trim())
    setReply(undefined)
    setError("")
    try {
      const response = await fetch(base + "/assistant", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body: JSON.stringify({question:question.trim()}), signal:controller.signal, cache:"no-store",
      })
      const data = await response.json()
      if (!controller.signal.aborted) {
        if (response.ok) setReply(data)
        else setError(data.error?.message || "Unable to answer. Try again.")
      }
    } catch {
      if (!controller.signal.aborted) setError("Could not reach the assistant. Check the local services.")
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return <>
    <section className="filters assistant">
      <h2><MessagesSquare size={21}/> Ask about the job market</h2>
      <p>Groq Free uses GPT-OSS 20B. Your question and public fields from up to four jobs go to Groq. Leave out personal details.</p>
      <div className="examples">{examples.map(q =>
        <button key={q} disabled={busy} onClick={() => setQuestion(q)}>{q}</button>)}</div>
      <form onSubmit={e => {e.preventDefault(); void ask()}}>
        <label>Your question
          <textarea value={question} onChange={e => setQuestion(e.target.value)} disabled={busy}
            maxLength={400} rows={3} placeholder="Ask about a role, skill or career path"/>
        </label>
        <div className="line"><small>{question.length} / 400</small>
          <div className="actions">
            <button type="button" onClick={reset}>{busy ? "Cancel" : "Clear"}</button>
            <button className="primary" disabled={busy || question.trim().length < 3}>Ask <ArrowUpRight size={16}/></button>
          </div>
        </div>
      </form>
      {busy && <p role="status">Searching jobs and drafting an answer with Groq...</p>}
      {error && <p role="alert">{error}</p>}
    </section>
    {reply && <section aria-live="polite" className="reply">
      <small>{reply.provider ? "Groq" + " / " + reply.model : "No supported answer"}</small>
      <h2>{asked}</h2>
      <p>{reply.answer}</p>
      {reply.sources.length > 0 && <>
        <h2>Supporting postings</h2>
        <small>AI answers can be inaccurate. Check the listings below. Openings may have closed.</small>
        {reply.sources.map(job => <article key={job.job_id}>
          <h3>{job.job_title}</h3>
          <b>{job.company_name}</b> &middot; {job.location || "Location unknown"} &middot; {job.posted_date}
          <small>Job #{job.job_id}</small>
          <p>{job.description_preview}</p>
          {job.skills.map(skill => <span className="tag" key={skill}>{skill}</span>)}
        </article>)}
      </>}
    </section>}
  </>
}
