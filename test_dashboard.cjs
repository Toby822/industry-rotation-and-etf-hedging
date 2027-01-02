// Exercise the script in the generated historical dashboard with a minimal DOM.
const fs = require("node:fs"), assert = require("node:assert/strict")
const page = fs.readFileSync("historical/dashboard.html","utf8")
let download, file
class Element {
  click() { download = this.download }
  remove() {}
  focus() {}
  children = []
  value = ""
  append(...items) { this.children.push(...items) }
  replaceChildren(...items) { this.children = items }
  setAttribute(k,v) { this[k] = String(v) }
}
const elements = new Map(Array.from(page.matchAll(/ id="([^"]+)"/g),m=>[m[1],new Element()]))
const get = key => elements.get(key)
get("universe").value = "49"
get("horizon").value = "12"
get("metric").value = "gap"
get("rate").value = "5"
get("minimum").value = "5"
get("order").value = "worst"
get("ticker").value = "QQQ"
get("phase").value = "all"
const api = new Function("document","URL","setTimeout",page.split("<script>")[1].split("</script>")[0] +
  "\nreturn {records,portfolio,activity,episode,rolling,matchSignals}")({body:new Element(),getElementById:get,createElement:()=>new Element(),createElementNS:()=>new Element()},
    {createObjectURL(blob){file = blob;return "blob:test"},revokeObjectURL(){}},fn=>fn())
const cells = (key,i) => get(key).children[i].children.map(c=>c.textContent)
function choose(key,value) {
  get(key).value = value
  get(key).onchange()
}
assert.equal(get("cursor").max,492)
assert.equal(Number.parseFloat(cells("summary",0)[3]).toFixed(1),"22.6")
assert.equal(Number.parseFloat(cells("summary",1)[3]).toFixed(1),"18.8")
assert.match(get("counts").children[0].textContent,/3.04 top.*2.89 bottom.*440 of 492/)
assert.match(get("counts").children[2].textContent,/2.26 top.*2.08 bottom.*382 of 492/)
choose("universe","30")
assert.match(get("counts").children[0].textContent,/1.59 top.*1.33 bottom.*236 of 384/)
assert.match(get("counts").children[2].textContent,/1.48 top.*1.09 bottom/)
get("cursor").value = 1
get("cursor").oninput()
assert.match(get("month-hits").textContent,/1940-01-02.*Classifier 3 \/ 1.*Rank forecast 3 \/ 0/)
choose("last","1940")
assert.match(get("counts").children[0].textContent,/of 12 months/)
get("reset").onclick()
assert.equal(get("cursor").max,384)
choose("universe","23")
assert(get("tails").hidden)
assert.equal(get("month-hits").textContent,"")
assert.equal(get("cursor").max,192)
assert.equal(cells("summary",0)[2],"9.27%")
assert.equal(cells("summary",1)[2],"7.55%")
get("cursor").value = 0
get("cursor").oninput()
assert.equal(get("reading").textContent,"Start · Equal weight 100.00 · Difference 100.00")
assert.equal(get("plot").children.length,3)

choose("first","2025")
assert.equal(get("cursor").max,12)
choose("last","2024")
assert(get("comparison").hidden)
choose("last","2025")
function rate(v) {
  get("rate").value = v
  get("rate").oninput()
}
for (const v of ["", "-1", "101","NaN"]) {
  rate(v)
  assert(get("comparison").hidden)
}
rate("12.5")
const lastYear = api.records["23"].slice(-12)
const expected = lastYear.reduce((w,r)=>w*(1+r[3])*(1-.00125*r[4]),100)
assert.equal(cells("summary",1)[1],expected.toFixed(2))
assert(!get("comparison").hidden)
get("reset").onclick()
assert.equal(cells("summary",1)[2],"7.55%")
assert.equal(get("cursor").max,192)

assert.deepEqual(cells("costs",1).slice(1,5),["354.20","17.32","16.66","33.97"])
assert.deepEqual(cells("costs",0).slice(1,5),["414.58","0.59","0.66","1.25"])
rate("0")
assert.deepEqual(cells("costs",1).slice(2),["0.00","0.00","0.00","—"])
choose("first","2025")
rate("12.5")
const fees = lastYear.map((r,i)=>api.portfolio(lastYear,3,12.5).path[i]*r[4]*.00125)
assert.equal(cells("costs",1)[2],fees.reduce((a,b)=>a+b,0).toFixed(2))
assert(cells("costs",1)[5].startsWith(lastYear[fees.indexOf(Math.max(...fees))][0]))
get("reset").onclick()

const crash = api.episode([100,100,75,90,100,99])
assert.deepEqual([crash.peak,crash.trough,crash.recovery,crash.worst],[1,2,4,-.25])
assert.equal(api.episode([100,80,99]).recovery,-1)
assert.equal(api.episode([100,101]).worst,0)
assert.equal(get("underwater").children.length,3)
get("cursor").value = 0
get("cursor").oninput()
assert.match(get("dip").textContent,/Start · Equal weight 0.00% · Difference 0.00%/)
assert.equal(get("underwater").children[2].x1,"0")

assert.equal(get("calendar").children.length,16)
choose("first","2025")
const compounded = k=>lastYear.reduce((v,r)=>v*(1+r[k])*(1-.0005*r[k+1]),1)
assert.equal(parseFloat(cells("calendar",0)[13]),Number(((compounded(3)-compounded(1))*100).toFixed(2)))
choose("metric","strategy")
assert.equal(parseFloat(cells("calendar",0)[13]),Number(((compounded(3)-1)*100).toFixed(2)))
get("calendar").children[0].children[12].children[0].onclick()
assert.equal(get("cursor").value,12)
assert(get("reading").textContent.includes(lastYear.at(-1)[0]))
get("reset").onclick()

assert.match(get("rolling-note").textContent,/of 181 windows/)
choose("horizon","60")
assert.match(get("rolling-note").textContent,/of 133 windows/)
choose("first","2025")
assert.equal(get("windows").children.length,0)
choose("horizon","12")
assert.equal(cells("windows",1)[1],lastYear[0][0])
assert.equal(cells("windows",1)[2],lastYear.at(-1)[0])
assert.equal(cells("windows",1)[4],cells("summary",1)[2])
const spans = api.rolling([{path:[100,110,99]},{path:[100,95,105]}],1)
assert.equal(spans[0].start,0)
assert(Math.abs(spans[1].gap-(105/95-.9))<1e-12)
get("reset").onclick()

assert.deepEqual(api.matchSignals([["a"],["b"]],[["b"],["c"]]),[[["b"],["b"]]])
assert.match(get("paired").textContent,/326 common dates.*QQQ 661/)
assert.deepEqual(cells("paired-errors",1).slice(1,3),["52.25","54.81"])
get("save-pairs").onclick()
assert.equal(download,"matched-hedges.csv")
file.text().then(csv=>{
  const lines = csv.trim().split("\r\n")
  assert.equal(lines.length,327)
  assert.equal(lines[1].split(",").length,13)
  assert(lines.at(-1).includes("2021-04-28"))
}).catch(err=>{console.error(err);process.exitCode=1})

choose("ticker","QQQ")
assert.equal(get("signal").children.length,987)
choose("signal","2020-01-02")
assert.deepEqual(cells("trace",0),["1","53","52","0","53","-1"])
assert.deepEqual(cells("trace",1),["2","53","48","-5","48","0"])
assert.match(get("trace-note").textContent,/14 shares traded in 2 orders/)
get("minimum").value = "1"
get("minimum").oninput()
assert.match(get("trace-note").textContent,/17 shares traded in 4 orders/)
get("five").onclick()
choose("phase","1")
assert.notEqual(get("signal").value,"2020-01-02")
assert.match(get("trace-note").textContent,/Schedule 1/)
choose("phase","all")

async function checkRotationExport() {
  choose("first","2025")
  rate("7.5")
  get("save").onclick()
  assert.equal(download,"rotation-23-2025-2025.csv")
  const lines = (await file.text()).trim().split("\r\n")
  assert.equal(lines.length,25)
  const fields = lines[2].slice(1,-1).split('","')
  assert.equal(fields[2],lastYear[0][0])
  assert.equal(fields[3],"Difference")
  const [, , , , bps, opening, gross, turnover, cost, net, closing] = fields.map(Number)
  assert.equal(bps,7.5)
  assert.equal(opening,100)
  assert.equal(turnover,lastYear[0][4])
  assert(Math.abs((opening-cost)*(1+gross)-closing)<1e-10)
  assert(Math.abs(opening*(1+net)-closing)<1e-10)
  rate("")
  assert.equal(get("save").onclick,null)
  get("reset").onclick()
}
checkRotationExport().catch(err=>{console.error(err);process.exitCode=1})

assert.deepEqual(api.activity([50,52,54,55,50],5),[10,2])
assert.deepEqual(api.activity([50,52,54,55,50],1),[10,4])
assert.match(get("volume").textContent,/19980 of 23284 shares.*14.19%/)
assert.match(get("band-error").textContent,/39.9642/)
get("minimum").value = "100"
get("minimum").oninput()
assert.match(get("volume").textContent,/0 of 23284 shares/)
assert.match(get("band-error").textContent,/unavailable/)
get("five").onclick()
assert.match(get("volume").textContent,/19980 of 23284/)
const scores = () => get("errors").children.filter((_,i)=>i%2===0).map(el=>Number(el.textContent.split(" · ").at(-1)))
assert.deepEqual(scores(),[51.19,39.90,41.30,39.96])
assert.match(get("coverage").textContent,/987 paths · 35 of 4935/)
assert(Number(cells("policies",1)[1])<0)
for (const [ticker,expected] of [["QQQ",5],["SPY",3]]) {
  choose("ticker",ticker)
  let improved = 0
  for (let phase=0; phase<5; phase++) {
    choose("phase",String(phase))
    if (scores()[1]<scores()[0]) improved++
  }
  assert.equal(improved,expected)
  choose("phase","all")
}
assert.equal(get("policies").children.length,4)
assert.match(get("volume").textContent,/6173 of 7338/)
assert.deepEqual(scores(),[62.73,52.25,51.18,51.79])
assert.match(get("coverage").textContent,/326 paths · 10 of 1630/)

async function checkPathExport() {
  for (const ticker of ["SPY","QQQ"]) {
    choose("ticker",ticker)
    choose("phase","0")
    choose("order","worst")
    const selected = api.records.hedges[ticker].filter(r=>r[1]===0)
    const sorted = selected.slice().sort((a,b)=>b[3][1]**2-a[3][1]**2)
    assert.equal(cells("paths",0)[0],sorted[0][0])
    const squares = rows=>rows.reduce((s,r)=>s+r[3][1]**2,0)
    assert(get("impact").textContent.endsWith((100*squares(sorted.slice(0,10))/squares(selected)).toFixed(2)+"%"))
    get("save-paths").onclick()
    assert.equal(download,"hedges-"+ticker+"-0-worst.csv")
    const lines = (await file.text()).trim().split("\r\n")
    assert.equal(lines.length,selected.length+1)
    assert(lines[0].includes("forest_bp") && lines[0].includes("limit_bp"))
    assert.equal(lines[1].split(",").length,9)
    assert(lines[1].includes(sorted[0][0]))
    choose("order","better")
    assert(Number(cells("paths",0)[4])<0)
    choose("order","worse")
    assert(Number(cells("paths",0)[4])>0)
    choose("order","fallback")
    assert.equal(get("paths").children.length,Math.min(10,selected.filter(r=>r[2]>0).length))
    choose("phase","all")
  }
}
checkPathExport().catch(err=>{console.error(err);process.exitCode=1})
