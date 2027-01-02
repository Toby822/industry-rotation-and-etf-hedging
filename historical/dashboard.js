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
function saveCsv(filename, fields, rows) {
  const field = value => '"' + String(value).replaceAll('"','""') + '"'
  const csv = [fields,...rows].map(r=>r.map(field).join(",")).join("\r\n") + "\r\n"
  const url = URL.createObjectURL(new Blob([csv], {type:"text/csv;charset=utf-8"}))
  const link = document.createElement("a")
  link.href = url
  link.download = filename
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
}
function render() {
  const key = byId("universe").value
  const from = byId("first").value, to = byId("last").value
  const rate = byId("rate"), bps = Number(rate.value)
  const rows = records[key].filter(r=>r[0].slice(0,4) >= from && r[0].slice(0,4) <= to)
  byId("save").onclick = null
  byId("comparison").hidden = true
  if (!rows.length || !rate.value.trim() || !Number.isFinite(bps) || bps < 0 || bps > 100) {
    byId("sample").textContent = !rows.length ? "Select the first year on or before the last." : "Enter 0 to 100 bps."
    return
  }
  byId("comparison").hidden = false
  const names = [key === "23" ? "Equal weight" : "Classifier","Difference"]
  const series = [1,3].map(offset=>portfolio(rows,offset,bps))
  byId("sample").textContent = rows.length + " entries · " + bps + " bps per side before holding returns"
  const body = byId("summary")
  body.replaceChildren()
  series.forEach((s,i)=>row(body,[names[i],s.path.at(-1).toFixed(2),pct(s.cagr),
    s.vol === null ? "—" : pct(s.vol),pct(s.drawdown),s.turnover.toFixed(2)+"×"]))
  byId("tails").hidden = key === "23"
  if (key !== "23") renderTails(rows)
  const costs = byId("costs")
  costs.replaceChildren()
  series.forEach((s,j)=>{
    const free = portfolio(rows,1+2*j,0).path.at(-1)
    const fees = rows.map((r,i)=>s.path[i]*bps*r[2+2*j]/10000)
    const largest = Math.max(...fees), paid = sum(fees)
    const gap = free-s.path.at(-1)
    row(costs,[names[j],free.toFixed(2),paid.toFixed(2),(gap-paid).toFixed(2),gap.toFixed(2),
      largest ? rows[fees.indexOf(largest)][0]+" · "+largest.toFixed(2) : "—"])
  })
  byId("save").onclick = () => saveCsv("rotation-" + key + "-" + from + "-" + to + ".csv",
    ["source","assets","entry","portfolio","bps_per_side","opening","gross_return","turnover","cost","net_return","closing"],
    rows.flatMap((r,i)=>series.map((s,j)=>{
      const turnover = r[2+2*j]
      return [key === "23" ? "etfs.csv.gz" : "industries.csv.gz",key,r[0],names[j],bps,
        s.path[i],r[1+2*j],turnover,s.path[i]*bps*turnover/10000,s.returns[i],s.path[i+1]]
    })))
  const plot = byId("plot")
  plot.replaceChildren()
  const maximum = Math.max(...series.flatMap(s=>s.path))
  byId("legend").textContent = "Solid teal · " + names[0] + "   /   Dashed orange · Difference   /   Scale 0 to " + maximum.toFixed(2)
  const x = i => 800*i/rows.length
  series.forEach((s,j)=>svg(plot,"polyline",{points:s.path.map((v,i)=>x(i)+","+(216-212*v/maximum)).join(" "),
    stroke:j ? "#b14914" : "#006858",fill:"none","stroke-dasharray":j?"7 4":"none",
    "stroke-width":2,"vector-effect":"non-scaling-stroke"}))
  const line = svg(plot,"line",{y1:0,y2:220,stroke:"#142d42","stroke-width":2})
  byId("horizon").onchange = () => renderWindows(rows,series,names[0])
  byId("horizon").onchange()
  const inspectDepth = drawdowns(series,rows,names)
  const cursor = byId("cursor")
  cursor.max = rows.length
  cursor.value = rows.length
  cursor.oninput = () => {
    const i = Number(cursor.value)
    inspectDepth(i)
    line.setAttribute("x1",x(i))
    line.setAttribute("x2",x(i))
    const label = i ? "Entry " + rows[i-1][0] : "Start"
    byId("reading").textContent = [label,...series.map((s,j)=>names[j]+" "+s.path[i].toFixed(2))].join(" · ")
    const hits = i && rows[i-1][5]
    byId("month-hits").textContent = hits ? "Entry "+rows[i-1][0]+" · Top / bottom counts · Classifier "+
      hits[1]+" / "+hits[2]+" · Rank forecast "+hits[3]+" / "+hits[4] : ""
    cursor.setAttribute("aria-valuetext",byId("reading").textContent)
  }
  cursor.oninput()
  byId("metric").onchange = () => calendar(rows,series,names,cursor)
  byId("metric").onchange()
}
function resetWindow() {
  const years = [...new Set(records[byId("universe").value].map(r=>r[0].slice(0,4)))]
  for (const name of ["first","last"]) {
    const select = byId(name)
    select.replaceChildren()
    for (const year of years) {
      const option = document.createElement("option")
      option.value = option.textContent = year
      select.append(option)
    }
    select.value = name === "first" ? years[0] : years.at(-1)
  }
  render()
}
byId("universe").onchange = resetWindow
byId("first").onchange = byId("last").onchange = render
byId("rate").oninput = render
byId("reset").onclick = () => {
  byId("rate").value = "5"
  resetWindow()
}
resetWindow()

const policies = ["Previous delta","Gamma update","Forest fitted on SPY","Gamma · 5 shares"]
const rmse = values => Math.sqrt(sum(values.map(v=>v*v))/values.length)
function renderHedges() {
  const ticker = byId("ticker").value, phase = byId("phase").value
  const cases = records.hedges[ticker].filter(r=>phase === "all" || r[1] === Number(phase))
  populateSignals(cases)
  byId("minimum").oninput = () => {
    showVolume(cases)
    byId("signal").onchange()
  }
  byId("minimum").oninput()
  byId("order").onchange = () => inspectPaths(ticker,phase,cases)
  byId("order").onchange()
  const n = cases.length
  byId("coverage").textContent = cases[0][0]+" to "+cases.at(-1)[0]+" signals · "+n + " paths · " + sum(cases.map(r=>r[2])) + " of " + (5*n) +
    " decisions used previous delta because the afternoon update was unavailable."
  const errors = byId("errors"), body = byId("policies")
  errors.replaceChildren()
  body.replaceChildren()
  const results = cases[0][3].map((_,i)=>cases.map(r=>r[3][i]))
  const scale = Math.max(...results.map(rmse),Number.EPSILON)
  results.forEach((values,i)=>{
    const name = policies[i], score = rmse(values)
    const label = document.createElement("strong")
    label.textContent = name + " · " + score.toFixed(2)
    const track = document.createElement("div"), bar = document.createElement("span")
    track.className = "bar"
    bar.setAttribute("style","width:"+pct(score/scale))
    track.append(bar)
    errors.append(label,track)
    const gaps = values.map((v,k)=>Math.abs(v)-Math.abs(results[0][k]))
    row(body,[name,(sum(values)/n).toFixed(2),(sum(values.map(Math.abs))/n).toFixed(2),
      i ? pct(gaps.filter(g=>g<0).length/n) : "—",i ? gaps.filter(g=>g===0).length : "—"])
  })
}
byId("ticker").onchange = byId("phase").onchange = renderHedges
renderHedges()

function inspectPaths(ticker,phase,cases) {
  const mode = byId("order").value
  const change = r => Math.abs(r[3][1])-Math.abs(r[3][0])
  const include = r => mode==="fallback" ? r[2]>0 : mode==="better" ? change(r)<0 :
    mode==="worse" ? change(r)>0 : true
  const score = r => mode==="better" || mode==="worse" ? Math.abs(change(r)) : Math.abs(r[3][1])
  const ranked = cases.filter(include).sort((a,b)=>score(b)-score(a))
  const top = ranked.slice(0,10)
  const squared = rows => sum(rows.map(r=>r[3][1]**2))
  const total = squared(cases)
  const contribution = total ? pct(squared(top)/total) : "—"
  byId("impact").textContent = ticker+" · Showing "+top.length+" of "+ranked.length+
    " matches · Share of gamma squared error across all "+cases.length+" selected paths "+contribution
  const body = byId("paths")
  body.replaceChildren()
  top.forEach(r=>row(body,[r[0],r[1],r[3][0].toFixed(2),r[3][1].toFixed(2),change(r).toFixed(2),r[2]]))
  const save = byId("save-paths")
  save.disabled = !ranked.length
  save.textContent = "Download "+ranked.length+" matching paths (CSV)"
  const fields = ["ticker","origin","phase","fallbacks","delta_bp","update_bp","forest_bp","limit_bp"]
  save.onclick = () => saveCsv("hedges-"+ticker+"-"+phase+"-"+mode+".csv",
    [...fields,"absolute_error_change_bp"],ranked.map(r=>[ticker,r[0],r[1],r[2],...r[3],change(r)]))
}

function activity(targets,minimum,record) {
  let held = targets[0], shares = 0, trades = 0
  for (const next of targets.slice(1)) {
    const trade = Math.abs(next-held) >= minimum ? next-held : 0
    if (record) record(held,next,trade,held+trade)
    held += trade
    shares += Math.abs(trade)
    if (trade) trades++
  }
  return [shares,trades]
}
function showVolume(cases) {
  const minimum = Number(byId("minimum").value)
  const totals = k => cases.reduce(([shares,trades],r)=>{
    const [volume,orders] = activity(r[4],k)
    return [shares+volume,trades+orders]
  },[0,0])
  const [base,count] = totals(1), [volume,orders] = totals(minimum)
  const saved = base ? pct(1-volume/base) : "—"
  byId("volume").textContent = "Minimum "+minimum+" · "+volume+" of "+base+" shares · "+
    saved+" volume saved · "+orders+" of "+count+" orders"
  byId("band-error").textContent = minimum===5 || minimum===1 ?
    "Recorded RMSE "+rmse(cases.map(r=>r[3][minimum===5?3:1])).toFixed(4)+" bps" :
    "RMSE unavailable. Only the one-share and five-share policies have recorded outcomes."
}
byId("five").onclick = () => {
  byId("minimum").value = "5"
  byId("minimum").oninput()
}

function renderTails(rows) {
  const counts = byId("counts"), slots = rows[0][5][0]
  counts.replaceChildren()
  byId("groups").textContent = slots+" holdings per month · Top and bottom "+slots+" by realised return"
  for (const [name,k] of [["Classifier",1],["Rank forecast",3]]) {
    const top = sum(rows.map(r=>r[5][k]))/rows.length
    const bottom = sum(rows.map(r=>r[5][k+1]))/rows.length
    const both = rows.filter(r=>r[5][k] && r[5][k+1]).length
    const label = document.createElement("strong")
    label.textContent = name+" · "+top.toFixed(2)+" top · "+(slots-top-bottom).toFixed(2)+
      " middle · "+bottom.toFixed(2)+" bottom · Both extremes in "+both+" of "+rows.length+" months"
    const mix = document.createElement("div")
    mix.className = "mix"
    mix.setAttribute("aria-hidden","true")
    for (const v of [top,slots-top-bottom,bottom]) {
      const part = document.createElement("span")
      part.setAttribute("style","flex:"+Math.max(0,v))
      mix.append(part)
    }
    counts.append(label,mix)
  }
}

function episode(path) {
  let high = 0, peak = 0, trough = 0, worst = 0
  const depths = path.map((wealth,i)=>{
    if (wealth >= path[high]) high = i
    const depth = wealth/path[high]-1
    if (depth < worst) {
      worst = depth
      peak = high
      trough = i
    }
    return depth
  })
  const recovery = path.findIndex((v,i)=>i>trough && v>=path[peak])
  return {depths,peak,trough,recovery,worst}
}

function drawdowns(series,rows,names) {
  const plot = byId("underwater"), body = byId("episodes")
  plot.replaceChildren()
  body.replaceChildren()
  const dips = series.map(s=>episode(s.path))
  const floor = Math.min(-0.01,...dips.map(d=>d.worst))
  const date = i => i ? rows[i-1][0] : "Start"
  byId("depth").textContent = "From 0% to "+pct(floor)+" · Solid "+names[0]+" · Dashed "+names[1]
  const x = i => 800*i/rows.length
  dips.forEach(({depths,peak,trough,recovery,worst},j)=>{
    svg(plot,"polyline",{points:depths.map((d,i)=>x(i)+","+(4+212*d/floor)).join(" "),
      stroke:j?"#b14914":"#006858",fill:"none","stroke-width":2,
      "stroke-dasharray":j?"7 4":"none","vector-effect":"non-scaling-stroke"})
    row(body,worst ? [names[j],date(peak),date(trough),recovery<0?"Open":date(recovery),
      (recovery<0?rows.length:recovery)-peak] : [names[j],"—","—","—",0])
  })
  const marker = svg(plot,"line",{y1:0,y2:220,stroke:"#142d42","stroke-width":2})
  return i=>{
    marker.setAttribute("x1",x(i))
    marker.setAttribute("x2",x(i))
    byId("dip").textContent = [date(i),...dips.map((d,j)=>names[j]+" "+pct(d.depths[i]))].join(" · ")
  }
}

function calendar(rows,series,names,cursor) {
  const body = byId("calendar"), metric = byId("metric").value
  body.replaceChildren()
  const value = (a,b) => metric==="gap" ? b-a : metric==="base" ? a : b
  const label = metric==="gap" ? " pp" : "%"
  const format = v => (v>0?"+":"")+(100*v).toFixed(2)+label
  byId("month-key").textContent = "Comparator · "+names[0]+
    ". Teal is positive, orange negative. Annual gaps subtract compounded returns. Select a month to focus the chart slider."
  for (let start=0;start<rows.length;start+=12) {
    const tr = document.createElement("tr"), year = document.createElement("th")
    year.textContent = rows[start][0].slice(0,4)
    year.scope = "row"
    tr.append(year)
    for (let i=start;i<start+12;i++) {
      const v = value(...series.map(s=>s.returns[i]))
      const cell = document.createElement("td"), button = document.createElement("button")
      button.type = "button"
      button.textContent = format(v)
      button.setAttribute("aria-label",rows[i][0]+" "+button.textContent)
      const hue = v>0 ? "167" : "25"
      button.setAttribute("style","background:hsl("+hue+" 62% "+(97-Math.min(25,250*Math.abs(v)))+"%)")
      button.onclick = ()=>{
        cursor.value = i+1
        cursor.oninput()
        cursor.focus()
      }
      cell.append(button)
      tr.append(cell)
    }
    const total = document.createElement("td")
    total.textContent = format(value(...series.map(s=>s.path[start+12]/s.path[start]-1)))
    tr.append(total)
    body.append(tr)
  }
}

function rolling(series,months) {
  const samples = []
  for (let end=months;end<series[0].path.length;end++) {
    const [a,b] = series.map(s=>s.path[end]/s.path[end-months]-1)
    samples.push({start:end-months,last:end-1,a,b,gap:b-a})
  }
  return samples.sort((x,y)=>x.gap-y.gap)
}
function renderWindows(rows,series,name) {
  const body = byId("windows"), note = byId("rolling-note")
  body.replaceChildren()
  byId("base-label").textContent = name
  const samples = rolling(series,Number(byId("horizon").value)), n = samples.length
  if (!n) {
    note.textContent = "Select more entry years or shorten the holding period."
    return
  }
  const wins = samples.filter(r=>r.gap>0).length
  note.textContent = "Difference beat "+name+" in "+wins+" of "+n+" windows ("+pct(wins/n)+")."
  for (const [title,r] of [["Lowest",samples[0]],["Median",samples[Math.floor((n-1)/2)]],["Highest",samples.at(-1)]]) {
    row(body,[title,rows[r.start][0],rows[r.last][0],pct(r.a),pct(r.b),(r.gap*100).toFixed(2)+" pp"])
  }
}

function matchSignals(spy,qqq) {
  const other = new Map(qqq.map(r=>[r[0],r]))
  return spy.filter(r=>other.has(r[0])).map(r=>[r,other.get(r[0])])
}

function pairedErrors() {
  const {SPY,QQQ} = records.hedges
  const pairs = matchSignals(SPY,QQQ)
  const save = byId("save-pairs")
  save.disabled = !pairs.length
  if (!pairs.length) {
    byId("paired").textContent = "No shared signal dates."
    return
  }
  byId("paired").textContent = pairs.length+" common dates · "+pairs[0][0][0]+" to "+pairs.at(-1)[0][0]+
    " · Excluded SPY "+(SPY.length-pairs.length)+" and QQQ "+(QQQ.length-pairs.length)
  policies.forEach((name,k)=>{
    const errors = [0,1].map(j=>rmse(pairs.map(pair=>pair[j][3][k])).toFixed(2))
    const both = pairs.filter(pair=>pair.every(r=>Math.abs(r[3][k])<Math.abs(r[3][0])))
    row(byId("paired-errors"),[name,...errors,k ? pct(both.length/pairs.length) : "—"])
  })
  const fields = ["phase","fallbacks","delta_bp","update_bp","forest_bp","limit_bp"]
  save.onclick = ()=>saveCsv("matched-hedges.csv",
    ["origin",...["SPY","QQQ"].flatMap(t=>fields.map(f=>t+"_"+f))],
    pairs.map(pair=>[pair[0][0],...pair.flatMap(r=>[r[1],r[2],...r[3]])]))
}
pairedErrors()

function populateSignals(cases) {
  const select = byId("signal"), previous = select.value
  select.replaceChildren()
  for (const [date] of cases) {
    const option = document.createElement("option")
    option.value = option.textContent = date
    select.append(option)
  }
  select.value = cases.some(r=>r[0]===previous) ? previous : cases[0][0]
  select.onchange = ()=>{
    const [date,phase,fallbacks,,targets] = cases.find(r=>r[0]===select.value)
    const body = byId("trace")
    body.replaceChildren()
    const [shares,trades] = activity(targets,Number(byId("minimum").value),(before,target,trade,after)=>{
      row(body,[body.children.length+1,before,target,trade,after,target-after])
    })
    byId("trace-note").textContent = date+" · Schedule "+phase+" · Start "+targets[0]+
      " shares · "+shares+" shares traded in "+trades+" orders · "+fallbacks+" fallback decisions"
  }
}
