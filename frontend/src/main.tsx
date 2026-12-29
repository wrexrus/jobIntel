import { Assistant } from "./Assistant"
import { Resume } from "./Resume"
import { lazy, Suspense, useEffect, useState } from "react"
import { createRoot } from "react-dom/client"
import { BriefcaseBusiness, Building2, CalendarDays, ChartNoAxesColumnIncreasing, Code2, RefreshCw, Search, Network, FileText, MessagesSquare, LayoutDashboard } from "lucide-react"
import { loadMarket } from "./api"
import { Explorer, SemanticSearch } from "./Explorer"
import "./style.css"

const PostingChart = lazy(() => import("./PostingChart"))

type Market = Awaited<ReturnType<typeof loadMarket>>
const number = new Intl.NumberFormat("en-US")
const date = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" })
const day = (iso: string) => date.format(new Date(iso))
const cards = [
  { name: "Job postings", icon: BriefcaseBusiness },
  { name: "Companies", icon: Building2 },
  { name: "Recognized skills", icon: Code2 },
]

function Ranking({ title, rows }: { title: string; rows: [string, number][] }) {
  return <section><div className="line"><h2>{title}</h2><small>Jobs</small></div>
    {rows.map(([name, count], i) => <div className="row" key={name}>
      <span className="rank">0{i + 1}</span><span>{name}</span><b>{number.format(count)}</b>
    </div>)}
    {!rows.length && <p>No results</p>}
  </section>
}

function Reports({ data }: { data: Market }) {
  const { trends, skills } = data
  const last = trends.at(-1)?.posted_date
  return <>
    <div className="cards">{cards.map(({name, icon: Icon}, i) =>
      <section key={name}><div className="tile"><Icon size={22}/></div>
        {name}<strong>{number.format(data.totals[i])}</strong>
      </section>)}</div>
    <div className="charts">
      <section>
        <div className="line"><h2>Daily postings</h2>
          {last && <small><CalendarDays size={15}/> {day(trends[0].posted_date)} – {day(last)}, {last.slice(0,4)}</small>}
        </div>
        {last ? <Suspense fallback={<p>Loading chart...</p>}><PostingChart trends={trends}/></Suspense> : <p>No observed posting dates</p>}
      </section>
      <section><div className="line"><h2>Top skills</h2><small>Jobs / share</small></div>
        {skills.map(s => <div className="skill" key={s.skill_name} title={s.jobs + " postings"}>
          <span>{s.skill_name}</span><div className="track"><div style={{width: (100 * s.jobs / Math.max(1, skills[0].jobs)) + "%"}}/></div>
          <span className="count">{number.format(s.jobs)}</span><b>{s.demand_pct.toFixed(2)}%</b>
        </div>)}
        {!skills.length && <p>No recognized skills</p>}
      </section>
    </div>
    <div className="lists">
      <Ranking title="Top companies" rows={data.companies.map(c => [c.company_name,c.jobs])}/>
      <Ranking title="Top locations" rows={data.locations.map(l => [l.location,l.jobs])}/>
    </div>
  </>
}

function Dashboard() {
  const views = ["Market overview", "Job search", "Skill combinations", "Resume match", "Career assistant"]
  const [semantic, setSemantic] = useState(false)
  const [view, setView] = useState(0)
  const [page, setPage] = useState(1)
  const [unique, setUnique] = useState(false)
  const [revision, setRevision] = useState(0)
  const [data, setData] = useState<Market>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    setData(undefined)
    setFailed(false)
    loadMarket(unique, controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result)
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [unique, revision])
  const refresh = () => setRevision(v => v + 1)
  return <>
    <header><div className="line wrap">
      <div className="brand"><ChartNoAxesColumnIncreasing/>JobIntel</div>
      <nav aria-label="Dashboard">{views.map((name,i) => {
        const Icon = [LayoutDashboard, Search, Network, FileText, MessagesSquare][i]
        return <button key={name} aria-current={view === i ? "page" : undefined} onClick={() => {if (view !== i) {setPage(1); setSemantic(false)}; setView(i)}}><Icon size={17}/>{name}</button>})}</nav>
      {view < 3 && <button onClick={refresh}><RefreshCw size={15}/> Refresh</button>}
    </div></header>
    <main className="wrap">
      <div className="line intro"><h1>{views[view]}</h1>
        {view < 3 && !semantic && <div className="switch">
          <button aria-pressed={!unique} onClick={() => {if (unique) setPage(1); setUnique(false)}}>All postings</button>
          <button aria-pressed={unique} onClick={() => {if (!unique) setPage(1); setUnique(true)}}>Deduplicated</button>
        </div>}
      </div>
      <p>Arbeitnow · {view >= 3 || semantic || unique ? "One posting per matching content group" : "All collected postings, including older listings"}</p>
      {view === 1 && <div className="switch modes">
        <button aria-pressed={!semantic} onClick={() => {setPage(1); setSemantic(false)}}>Keyword search</button>
        <button aria-pressed={semantic} onClick={() => setSemantic(true)}>Semantic search</button>
      </div>}
      {view === 4 ? <Assistant/> : view === 3 ? <Resume/> : semantic ? <SemanticSearch revision={revision}/> : view !== 0 ? <Explorer page={page} setPage={setPage} key={view} jobs={view === 1} unique={unique} revision={revision}/> : failed ? <section role="alert">Reports unavailable. Check the local API and database.
        <button onClick={refresh}>Try again</button></section>
        : data ? <Reports data={data}/> : <section role="status">Loading market data…</section>}
      {view < 3 && <footer>Observed UTC posting dates only · Skill percentages use all postings in the selected mode. {view === 0 && "Bars compare job counts to the leading skill."}</footer>}
    </main>
  </>
}

createRoot(document.getElementById("root")!).render(<Dashboard/>)

