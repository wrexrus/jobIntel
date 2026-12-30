import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import type { Trend } from "./api"

export default function PostingChart({trends}: {trends: Trend[]}) {
  const day = (iso: string) => new Date(iso).toLocaleDateString("en-US", {month: "short", day: "numeric", timeZone: "UTC"})
  return <ResponsiveContainer width="100%" height={230}>
    <AreaChart data={trends} margin={{top: 15, right: 16, left: -18, bottom: 0}}>
      <defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#315ed4" stopOpacity=".28"/>
        <stop offset="100%" stopColor="#315ed4" stopOpacity=".01"/>
      </linearGradient></defs>
      <CartesianGrid vertical={false} strokeDasharray="4 5" stroke="#dce5e6"/>
      <XAxis dataKey="posted_date" tickFormatter={day} minTickGap={24} tickMargin={9} axisLine={false} tickLine={false}/>
      <YAxis allowDecimals={false} axisLine={false} tickLine={false}/>
      <Tooltip labelFormatter={value => day(String(value))} contentStyle={{borderRadius:8,border:"1px solid #d6deea"}}/>
      <Area type="linear" dataKey="jobs" name="Postings" stroke="#305ed5" strokeWidth={2.4} dot={trends.length === 1}
        fill="url(#fill)" isAnimationActive={false}/>
    </AreaChart>
  </ResponsiveContainer>
}
