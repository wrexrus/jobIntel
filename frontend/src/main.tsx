import { Assistant } from "./Assistant"
import { Resume } from "./Resume"
import { lazy, Suspense, useEffect, useState } from "react"
import { createRoot } from "react-dom/client"
import { ArrowUpRight, BriefcaseBusiness, Building2, CalendarDays, Clock3, Database, MapPin, ChevronRight, Code2, RefreshCw, Search, Network, FileText, MessagesSquare, LayoutDashboard } from "lucide-react"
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
  return <section><div className="line"><h2>{title === "Top companies" ? <Building2/> : <MapPin/>}{title}</h2><small>Jobs</small></div>
    {rows.map(([name, count], i) => <div className="row" key={name}>
      <span className="rank">{String(i+1).padStart(2,"0")}</span><span>{name}</span><b>{number.format(count)}</b>
    </div>)}
    {!rows.length && <p>No results</p>}
  </section>
}

function Reports({ data, openSkill }: { data: Market; openSkill: (name: string) => void }) {
  const [days, setDays] = useState(0)
  const { skills } = data
  const end = Date.parse(data.trends.at(-1)?.posted_date ?? "")
  const trends = days ? data.trends.filter(t => end - Date.parse(t.posted_date) < days * 86400000) : data.trends
  const peak = trends.reduce<Market["trends"][number] | undefined>((best, point) => !best || point.jobs > best.jobs ? point : best, undefined)
  const last = trends.at(-1)?.posted_date
  return <>
    <div className="cards">{cards.map(({name, icon: Icon}, i) =>
      <section key={name}><div className="tile"><Icon size={20}/></div>
        {name}<strong>{number.format(data.totals[i])}</strong>
      </section>)}</div>
    <div className="charts">
      <section>
        <div className="line"><h2>Daily postings</h2>
          <div className="period" role="group" aria-label="Chart range">
            {[7,30,0].map(n => <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>{n ? n + "D" : "All"}</button>)}
          </div>
        </div>
        {peak && last && <div className="peak"><CalendarDays size={14}/>{day(trends[0].posted_date)} &ndash; {day(last)}, {last.slice(0,4)}
          <span>Peak <b>{number.format(peak.jobs)}</b> on {day(peak.posted_date)}</span></div>}
        {last ? <Suspense fallback={<p>Loading chart...</p>}><PostingChart trends={trends}/></Suspense> : <p>No observed posting dates</p>}
      </section>
      <section><div className="line"><h2>Top skills</h2><small>Jobs &nbsp; / &nbsp; Share</small></div>
        {skills.map(s => <button className="skill" key={s.skill_name}
          onClick={() => openSkill(s.skill_name)} aria-label={`View jobs for ${s.skill_name}, ${s.jobs} postings, ${s.demand_pct.toFixed(2)}%`}>
          <span>{s.skill_name}</span><div className="track"><div style={{width: (100 * s.jobs / Math.max(1, skills[0].jobs)) + "%"}}/></div>
          <span className="count">{number.format(s.jobs)}</span><b>{s.demand_pct.toFixed(2)}%</b><ArrowUpRight size={15}/>
        </button>)}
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
  const [initialSkill, setInitialSkill] = useState("")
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
  useEffect(() => {document.title = views[view] + " | JobIntel"}, [view])
  const refresh = () => setRevision(v => v + 1)
  return <>
    <header>
      <div className="brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path fill="currentColor" d="M1 17h8v13H1zM12 10h8v20h-8zM23 2h8v28h-8z"/></svg>JobIntel</div>
      <nav aria-label="Dashboard">{views.map((name,i) => {
        const Icon = [LayoutDashboard, Search, Network, FileText, MessagesSquare][i]
        return <button key={name} aria-label={name} aria-current={view === i ? "page" : undefined} onClick={() => {
          if (view !== i) {setPage(1); setSemantic(false); setInitialSkill(""); setView(i); window.scrollTo(0,0)}
        }}><Icon size={18}/>{name}</button>
      })}</nav>
      <div className="source"><small><Database size={15}/>Arbeitnow</small><small><Clock3 size={15}/>Daily at 9 AM IST</small></div>
    </header>
    <main>
      <div className="bar"><div>{view < 3 ? "Market data" : "Career tools"}<ChevronRight size={14}/><b>{views[view]}</b></div>
        {view < 3 && <button onClick={refresh}><RefreshCw size={14}/> Refresh</button>}
      </div>
      <div className="wrap">
      <div className="line intro"><div><h1>{views[view]}</h1>
        <p>Arbeitnow &middot; {view >= 3 || semantic || unique ? "One posting per matching content group" : "All collected postings, including older listings"}</p></div>
        {view < 3 && !semantic && <div className="switch">
          <button aria-pressed={!unique} onClick={() => {if (unique) setPage(1); setUnique(false)}}>All postings</button>
          <button aria-pressed={unique} onClick={() => {if (!unique) setPage(1); setUnique(true)}}>Deduplicated</button>
        </div>}
      </div>
      {view === 1 && <div className="switch modes">
        <button aria-pressed={!semantic} onClick={() => {setPage(1); setSemantic(false)}}>Keyword search</button>
        <button aria-pressed={semantic} onClick={() => {setInitialSkill(""); setSemantic(true)}}>Semantic search</button>
      </div>}
      {view === 4 ? <Assistant/> : view === 3 ? <Resume/> : semantic ? <SemanticSearch revision={revision}/> : view !== 0 ? <Explorer initialSkill={initialSkill} page={page} setPage={setPage} key={view} jobs={view === 1} unique={unique} revision={revision}/> : failed ? <section role="alert">Reports unavailable. Check the local API and database.
        <button onClick={refresh}>Try again</button></section>
        : data ? <Reports data={data} openSkill={name => {
            setInitialSkill(name)
            setPage(1)
            setView(1)
            window.scrollTo(0, 0)
          }}/> : <section role="status">Loading market data…</section>}
      {view < 3 && <footer>Observed UTC posting dates only · Skill percentages use all postings in the selected mode. {view === 0 && "Bars compare job counts to the leading skill."}</footer>}
      </div>
    </main>
  </>
}

createRoot(document.getElementById("root")!).render(<Dashboard/>)

