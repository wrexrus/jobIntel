import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import type { Trend } from "./api"

export default function PostingChart({trends}: {trends: Trend[]}) {
  const day = (iso: string) => new Date(iso).toLocaleDateString("en-US", {month: "short", day: "numeric", timeZone: "UTC"})
  return <ResponsiveContainer width="100%" height={255}>
    <AreaChart data={trends} margin={{top: 15, right: 16, left: -14, bottom: 0}}>
      <defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#0b9584" stopOpacity=".28"/>
        <stop offset="100%" stopColor="#0b9584" stopOpacity=".01"/>
      </linearGradient></defs>
      <CartesianGrid vertical={false} strokeDasharray="4 5" stroke="#dce5e6"/>
      <XAxis dataKey="posted_date" tickFormatter={day} minTickGap={24} tickMargin={9} axisLine={false} tickLine={false}/>
      <YAxis allowDecimals={false} axisLine={false} tickLine={false}/>
      <Tooltip />
      <Area type="linear" dataKey="jobs" name="Postings" stroke="#078779" strokeWidth={3}
        fill="url(#fill)" isAnimationActive={false}/>
    </AreaChart>
  </ResponsiveContainer>
}
