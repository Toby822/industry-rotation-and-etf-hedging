const byId = id => document.getElementById(id)
const pct = v => (100*v).toFixed(2) + "%"
const sum = xs => xs.reduce((a,b) => a+b, 0)
function row(parent, values) {
  const tr = document.createElement("tr")
  for (const value of values) {
    const cell = document.createElement("td")
    cell.textContent = String(value)
    tr.append(cell)
  }
  parent.append(tr)
}
function portfolio(rows, offset, bps) {
  const path = [100], returns = []
  let peak = 100, drawdown = 0, turnover = 0
  for (const r of rows) {
    const factor = (1+r[offset]) * (1-bps*r[offset+1]/10000)
    turnover += r[offset+1]
    returns.push(factor-1)
    const value = path.at(-1) * factor
    path.push(value)
    peak = Math.max(peak, value)
    drawdown = Math.min(drawdown, value/peak-1)
  }
  const n = rows.length, mean = sum(returns)/n
  const vol = n > 1 ? Math.sqrt(12*sum(returns.map(x=>(x-mean)**2))/(n-1)) : null
  return {path, returns, vol, drawdown, cagr:(path.at(-1)/100)**(12/n)-1, turnover:12*turnover/n}
}
function svg(parent, tag, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg",tag)
  for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v)
  parent.append(node)
  return node
}
function render() {
  const key = byId("universe").value
  const rows = records[key], bps = 5
  const names = [key === "23" ? "Equal weight" : "Classifier","Difference"]
  const series = [1,3].map(offset=>portfolio(rows,offset,bps))
  byId("sample").textContent = rows.length + " entries · " + bps + " bps per side before holding returns"
  const body = byId("summary")
  body.replaceChildren()
  series.forEach((s,i)=>row(body,[names[i],s.path.at(-1).toFixed(2),pct(s.cagr),
    s.vol === null ? "—" : pct(s.vol),pct(s.drawdown),s.turnover.toFixed(2)+"×"]))
  const plot = byId("plot")
  plot.replaceChildren()
  const maximum = Math.max(...series.flatMap(s=>s.path))
  byId("legend").textContent = "Solid teal · " + names[0] + "   /   Dashed orange · Difference   /   Scale 0 to " + maximum.toFixed(2)
  const x = i => 800*i/rows.length
  series.forEach((s,j)=>svg(plot,"polyline",{points:s.path.map((v,i)=>x(i)+","+(216-212*v/maximum)).join(" "),
    stroke:j ? "#b14914" : "#006858",fill:"none","stroke-dasharray":j?"7 4":"none",
    "stroke-width":2,"vector-effect":"non-scaling-stroke"}))
  const line = svg(plot,"line",{y1:0,y2:220,stroke:"#142d42","stroke-width":2})
  const cursor = byId("cursor")
  cursor.max = rows.length
  cursor.value = rows.length
  cursor.oninput = () => {
    const i = Number(cursor.value)
    line.setAttribute("x1",x(i))
    line.setAttribute("x2",x(i))
    const label = i ? "Entry " + rows[i-1][0] : "Start"
    byId("reading").textContent = [label,...series.map((s,j)=>names[j]+" "+s.path[i].toFixed(2))].join(" · ")
    cursor.setAttribute("aria-valuetext",byId("reading").textContent)
  }
  cursor.oninput()
}
byId("universe").onchange = render
render()
