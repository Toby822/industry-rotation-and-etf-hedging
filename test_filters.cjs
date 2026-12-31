// Exercise the actual embedded script with a minimal table. No browser required.
const assert = require("node:assert/strict")
const {execFileSync} = require("node:child_process")
const script = execFileSync("python", ["-c", "import report;print(report.FILTER_SCRIPT)"],
                            {cwd: __dirname, encoding: "utf8"})
class Control {
  replaceChildren(...items) { this.children = items }
  selectedIndex = 0
  validity = {badInput:false}
  checked = false
  value = ""
  children = []
  append(...items) { this.children.push(...items) }
  setAttribute(key, value) { this[key] = value }
  addEventListener(key, fn) { this[key] = fn }
  click() { captured = this.download }
  remove() {}
  focus() { this.focused = true }
}
const makeRow = (...values) => ({cells: values.map((textContent, cellIndex) => ({textContent, cellIndex, hasAttribute: () => cellIndex === 1}))})
const rows = [makeRow("Solar", "1"), makeRow("solar power", "10"), makeRow("1", "3")]
let controls
const table = {
  tHead: {rows: [makeRow("Industry", "Rank")]}, tBodies: [{rows}],
  getAttribute: () => "Industry ranks",
  parentElement: {before: element => controls = element}
}
const section = {id: "picks", querySelector: () => ({textContent: "Synthetic example"})}
let captured, blob
const document = {
  body: new Control(),
  querySelectorAll: selector => selector === "details" ? [{querySelector: () => table, closest: () => section}] : [],
  createElement: () => new Control()
}
new Function("document", "URL", "setTimeout", "Blob", script)(
  document, {createObjectURL(file) { blob = file; return "blob:test" }, revokeObjectURL() {}},
  fn => fn(), class { constructor(parts) { this.data = parts.join("") } })
const [column, input, match, metric, minimum, maximum, reset, count, save] = controls.children
const exact = match.children[0]
const visible = () => rows.map(row => !row.hidden)
assert.equal(count.textContent, "3 of 3 rows")
input.value = "1"
input.input()
assert.deepEqual(visible(), [true, true, true])
column.selectedIndex = 2
column.change()
assert.deepEqual(visible(), [true, true, false])
exact.checked = true
exact.change()
assert.deepEqual(visible(), [true, false, false])
input.value = " SOLAR "
input.input()
assert.equal(count.textContent, "0 of 3 rows")
assert.ok(save.disabled)
column.selectedIndex = 1
column.change()
assert.deepEqual(visible(), [true, false, false])
reset.click()
assert.equal(count.textContent, "3 of 3 rows")
assert.ok(input.focused && reset.disabled && !exact.checked && column.selectedIndex === 0)
input.value = "solar"
input.input()
rows.reverse() // Same DOM rows in a new sort order.
assert.ok(!save.disabled)
save.click()
assert.equal(captured, "picks-visible-rows.json")
const snapshot = JSON.parse(blob.data)
assert.deepEqual(snapshot.display_rows, [["solar power", "10"], ["Solar", "1"]])
assert.deepEqual(snapshot.columns, ["Industry", "Rank"])
assert.deepEqual(snapshot.filter, {column: null, query: "solar", exact: false})
assert.equal(snapshot.source, "Synthetic example")
assert.equal(snapshot.table, "Industry ranks")

// The band preview must restore the report setting after testing a different threshold.
function previewBox(selector, dataset, start) {
  const input = new Control()
  input.defaultValue = input.value = start
  const fields = {input, ".window-paths":new Control(), ".ask":Object.assign(new Control(),{value:"3.2",defaultValue:"3.2"}),
    ".bid":Object.assign(new Control(),{value:"5.1",defaultValue:"5.1"}), ".gap-limit":Object.assign(new Control(),{value:"0"}), ".gap-result":new Control(), ".apply-gap":new Control(), ".save-band":new Control(), tbody:new Control(), ".capital": new Control(), ".save-window":new Control(), ".first": Object.assign(new Control(),{options:[{textContent:"Jan"},{textContent:"Feb"}]}), ".last": new Control(), ".stock": new Control(), ".option": new Control(), button: new Control(), output: new Control()}
  for (const field of [fields[".capital"], fields[".stock"], fields[".option"]]) field.defaultValue = field.value = "0"
  for (const key of [".lost-edge",".edge-rows",".edge-count"]) fields[key] = new Control()
  fields[".save-funding"] = new Control()
  fields[".fund-slip"] = Object.assign(new Control(), {value:"0",defaultValue:"0"})
  fields[".earlier"] = new Control()
  fields[".later"] = new Control()
  fields[".restore-window"] = fields.button
  const box = {dataset, closest:()=>section, hidden:true, querySelector: key => fields[key]}
  new Function("document","URL","setTimeout","Blob",script)(
    {...document, createElementNS:()=>new Control(), querySelectorAll: key => key === selector ? [box] : []},
    {createObjectURL(file){blob=file;return "blob:hedge"},revokeObjectURL(){}},
    fn=>fn(),class {constructor(parts){this.data=parts.join("")}})
  assert.equal(box.hidden, false)
  return fields
}
const cases = [0, 1].map(band => ({band, positions:[40,50 - band*10,50 - band*10,50 - band*10,50 - band*10], rebalances:1-band, volume:100-band*20, max_gap:10*band,
  stock_notional:10000 - band * 2000, gross_pnl:10 - band}))
const bandBox = previewBox(".band-preview", {cases:JSON.stringify(cases), dividends:"[0,0,0,0,0,0]", closes:JSON.stringify(Array.from("ABCDEF", day=>[day,100]))}, "1")
assert.match(bandBox.output.textContent, /Net P&L \$9.00/)
bandBox.input.value = "0"
bandBox.input.input()
assert.match(bandBox.output.textContent, /Net P&L \$10.00/)
bandBox.button.click()
assert.equal(bandBox.input.value, "1")
assert.match(bandBox.output.textContent, /zero band \$-1.00/)

const trades = {"Rank":[[.2, 1], [-.1, 2]], "All industries":[[.1, 1], [0, 0]]}
const feeBox = previewBox(".fee-preview", {periods:JSON.stringify(trades)}, "0")
assert.match(feeBox.output.textContent, /Rank 8.000% \(-2.000 pp\)/)
feeBox.input.value = "12.5"
feeBox.input.input()
const net = 1.2 * .99875 * .9 * .9975 - 1
const gap = net - (1.1 * .99875 - 1)
assert.ok(feeBox.output.textContent.includes((100 * net).toFixed(3) + "% (" + (100 * gap).toFixed(3) + " pp)"))
for (const bad of ["", "-1", "5000", "NaN"]) {
  feeBox.input.value = bad
  feeBox.input.input()
  assert.match(feeBox.output.textContent, /Enter a rate/)
}
feeBox.button.click()
assert.match(feeBox.output.textContent, /Rank 8.000%/)

const pickFields = {".overlaps":new Control(), ".save-picks":new Control(), select:new Control(), input:new Control(), output:new Control(), button:new Control()}
pickFields.input.defaultValue = "1"
pickFields.select.options = [{Rank:["A","B"],Top:["B","A"],Spread:["A","B"]},
  {Rank:["C"],Top:["C"],Spread:["C"]}].map(ranked => ({dataset:{ties:"{}",ranked:JSON.stringify(ranked)}}))
const pickBox = {closest:()=>section, querySelector: key => pickFields[key]}
new Function("document", "URL", "setTimeout", "Blob", script)(
  {...document,querySelectorAll:key => key === ".picks-preview" ? [pickBox] : []},
  {createObjectURL(file) {blob=file; return "blob:selection"}, revokeObjectURL(){}}, fn=>fn(), class {constructor(parts){this.data=parts.join("")}})
assert.equal(pickFields['.overlaps'].children.length,3)
assert.match(pickFields.output.textContent, /Shared by all · None/)
pickFields.input.value = "2"
pickFields.input.input()
assert.match(pickFields.output.textContent, /Shared by all · A, B/)
pickFields.select.selectedIndex = 1
pickFields.select.change()
assert.equal(pickFields.input.max, 1)
assert.match(pickFields.output.textContent, /Shared by all · C/)

column.selectedIndex = 1
input.value = " Solar "
exact.checked = true
column.change()
assert.equal(count["data-filter"], " · Industry exact “Solar”")
assert.equal(count.textContent, "1 of 3 rows")
reset.click()
assert.equal(count["data-filter"], "")

bandBox[".stock"].value = "2.5"
bandBox[".option"].value = ".8"
bandBox[".stock"].input()
assert.match(bandBox.output.textContent, /Fees \$3.60.*Net P&L \$5.40.*zero band \$-0.50/)
for (const invalid of ["", "-1", "NaN", "Infinity"]) {
  bandBox[".option"].value = invalid
  bandBox[".option"].input()
  assert.match(bandBox.output.textContent, /non-negative/)
}
bandBox.button.click()
assert.match(bandBox.output.textContent, /Net P&L \$9.00/)


function diagnostic(title, name, columns) {
  const summary = Object.assign(new Control(), {textContent: title})
  return Object.assign(new Control(), {
    querySelector: () => summary,
    querySelectorAll: key => key === "table" ? [{getAttribute: () => name}] :
      columns.map(textContent => ({textContent})),
    scrollIntoView() { this.scrolled = true }
  })
}
Control.prototype.replaceChildren = function(...items) { this.children = items; this.selectedIndex = 0 }
const panels = [diagnostic("Daily cash", "Cash", ["Date"]),
                diagnostic("Persistence", "Selection history", ["Industry", "Longest run"])]
let finder
const group = {querySelectorAll: () => panels, querySelector: () => ({
  textContent:"Rotation", after: node => finder = node.children
})}
new Function("document", script)({createElement: () => new Control(),
  querySelectorAll: key => key === "main section" ? [group] : []})
const [find, choices, openTable, total] = finder
find.value = " longest   HISTORY "
find.input()
assert.equal(total.textContent, "1 of 2 tables")
assert.equal(choices.children[0].textContent, "Persistence")
find.keydown({key:"Enter"})
assert.ok(panels[1].open && panels[1].scrolled && !panels[0].open)
find.value = "unknown"
find.input()
assert.ok(openTable.disabled && choices.disabled)
find.value = ""
find.input()
assert.equal(choices.children.length, 2)
assert.ok(!openTable.disabled)


assert.ok(minimum.hidden)
metric.selectedIndex = 1
metric.change()
assert.ok(!maximum.hidden)
input.value = "Solar"
input.input()
minimum.value = "1"
maximum.value = "3"
maximum.input()
assert.equal(count.textContent, "1 of 3 rows")
assert.match(count["data-filter"], /Rank \[1, 3\]/)
save.click()
const filtered = JSON.parse(blob.data)
assert.deepEqual(filtered.display_rows, [["Solar", "1"]])
assert.deepEqual(filtered.filter.range, {index:1, column:"Rank", min:1, max:3})
maximum.value = "0"
maximum.input()
assert.ok(save.disabled)
assert.match(count.textContent, /Check the numeric range/)
reset.click()
assert.ok(maximum.hidden && maximum.value === "" && visible().every(Boolean))
const parseMeasure = new Function("document", script + "\nreturn measurement")({querySelectorAll: () => []})
assert.equal(parseMeasure("-1,024.3%"), -1024.3)
assert.equal(parseMeasure("2.01×"), 2.01)
assert.equal(parseMeasure("—"), null)


feeBox.input.value = "100"
feeBox[".first"].selectedIndex = 1
feeBox[".first"].change()
assert.match(feeBox.output.textContent, /Rank -10.900% \(-9.900 pp\)/)
assert.match(feeBox.output.textContent, /All industries -1.000%/)
feeBox[".last"].selectedIndex = 0
feeBox[".last"].change()
assert.match(feeBox.output.textContent, /Choose a last entry/)
feeBox.button.click()
assert.equal(feeBox[".last"].selectedIndex, 1)
assert.equal(feeBox[".first"].selectedIndex, 0)
assert.match(feeBox.output.textContent, /Rank 8.000%/)

const funding = previewBox(".funding", {loans: JSON.stringify({
  band:{net:20, volume:[1,1,2], cash:[-365,-730], loans:[["Thu",365,1],["Fri",730,3]]}
})}, "10")
assert.match(funding.output.textContent, /interest \$0.70 · net \$19.30/)
const cash = funding[".capital"]
cash.value = "365"
cash.input()
assert.match(funding.output.textContent, /interest \$0.30 · net \$19.70/)
cash.value = "1000"
cash.input()
assert.match(funding.output.textContent, /interest \$0.00 · net \$20.00/)
cash.value = "-1"
cash.input()
assert.match(funding.output.textContent, /non-negative/)
funding.button.click()
assert.match(funding.output.textContent, /net \$19.30/)

const trailSelect = new Control(), trailBody = new Control()
trailSelect.options = [{0:[1,2,3]}, {1:[2,1,3]}].map(ranks => ({dataset:{ranks:JSON.stringify(ranks)}}))
const trail = {dataset:{dates:'["Jan","Feb"]', slots:"1"},
  querySelector:key => key === "select" ? trailSelect : trailBody}
new Function("document",script)({querySelectorAll:key => key === ".trail" ? [trail] : [],
  createElement:()=>new Control()})
const trailCells = i => trailBody.children[i].children.map(c => c.textContent)
assert.deepEqual(trailCells(0), ["Jan","1 · In","2","3"])
assert.deepEqual(trailCells(1), ["Feb","—","—","—"])
trailSelect.selectedIndex = 1
trailSelect.change()
assert.deepEqual(trailCells(1), ["Feb","2","1 · In","3"])
assert.deepEqual(trailCells(0), ["Jan","—","—","—"])

pickFields.select.selectedIndex = 0
pickFields.select.options[0].textContent = "2025-01-02"
pickFields.select.options[0].dataset.ranked = JSON.stringify({Rank:["A, B","C"],Top:["C","A, B"]})
pickFields.select.change()
pickFields.input.value = "2"
pickFields.input.input()
pickFields[".save-picks"].click()
assert.equal(captured, "selection-preview.json")
const pickFile = JSON.parse(blob.data)
assert.deepEqual(pickFile.preview, {entry:"2025-01-02", positions_per_rule:2, weight_per_asset:.5,
  holdings:{Rank:["A, B","C"],Top:["C","A, B"]}, shared:["A, B","C"]})
assert.equal(pickFile.report_source, "Synthetic example")

const fill = i => bandBox.tbody.children[i].children.map(cell=>cell.textContent)
bandBox[".stock"].value = "2.5"
bandBox[".option"].value = ".8"
bandBox[".stock"].input()
assert.deepEqual(fill(0).slice(0,5), ["A","40","40","Buy 40","1.8000"])
assert.deepEqual(fill(1).slice(0,5), ["B","50","40","Hold","0.0000"])
assert.deepEqual(fill(5).slice(0,5), ["F","0","0","Sell 40","1.8000"])
bandBox.input.value = "0"
bandBox.input.input()
assert.equal(fill(1)[3],"Buy 10")
bandBox[".stock"].value = ""
bandBox[".stock"].input()
assert.equal(bandBox.tbody.children.length, 0)

{
  const {select, input, output} = pickFields
  assert.match(output.textContent, /First entry/)
  select.options[1] = {textContent:"Feb",dataset:{ties:"{}",ranked:JSON.stringify({Rank:["C","D","B"],Top:["C","D","B"]})}}
  select.selectedIndex = 1
  select.change()
  input.value = "2"
  input.input()
  assert.match(output.textContent, /Vs 2025-01-02 at the same size/)
  assert.match(output.textContent, /Rank · kept 1\/2 · in D · out A, B/)
  input.value = "3"
  input.input()
  assert.match(output.textContent, /fewer than 3/)
  assert.doesNotMatch(output.textContent, /kept/)
}

{
  const pairs = pickFields[".overlaps"]
  const {select,input} = pickFields
  select.selectedIndex = 0
  select.change()
  assert.equal(pairs.children.length, 1)
  const row = pairs.children[0]
  assert.equal(row.children[0].value, 0)
  assert.equal(row.children[1].textContent, "Rank only · A, B")
  assert.equal(row.children[2].textContent, "Top only · C")
  input.value = "2"
  input.input()
  assert.equal(pairs.children[0].children.length, 1)
  assert.equal(pairs.children[0].children[0].value, 2)
}

pickFields.select.options[0].dataset.ties = JSON.stringify({Rank:[[0,2]]})
pickFields.select.change()
assert.match(pickFields.output.textContent,/exact tie for 1 of 2 candidates · alphabetical picks: A, B · tied outside: C/)
pickFields.input.value = "2"
pickFields.input.input()
assert.doesNotMatch(pickFields.output.textContent,/exact tie/)

{
  const cmp = previewBox(".band-preview", {cases:JSON.stringify(cases),
    closes:JSON.stringify([100,100,101,101,101,99].map((p,i)=>[i,p])),
    dividends:"[0,0,0.2,0,0,0.1]"}, "1")
  cmp[".stock"].value = "10"
  cmp[".stock"].input()
  const edge = i => cmp.tbody.children[i].children.slice(5).map(c=>c.textContent)
  assert.deepEqual(edge(1), ["0","0.0000","1.0000","1.0000"])
  assert.deepEqual(edge(2), ["-10","-12.0000","0.0000","-12.0000"])
  assert.deepEqual(edge(5), ["-10","19.0000","0.9900","19.9900"])
}

{
  const data = JSON.parse(execFileSync("python", ["-c", `
import hedge, report, json, html, re
page = report.band_explorer(list(hedge.example()), 5, 1, .65)
print(json.dumps({k:html.unescape(v) for k,v in re.findall(r'data-([a-z]+)="([^"]+)"',page)}))
`], {cwd:__dirname,encoding:"utf8"}))
  const panel = previewBox(".band-preview", data, "5")
  panel[".stock"].value = "3.25"
  panel[".option"].value = ".88"
  for (let i=0; i<=100; i++) {
    panel.input.value = String(i)
    panel.input.input()
    panel[".save-band"].click()
    assert.equal(captured,"hedge-preview.json")
    const s = JSON.parse(blob.data)
    assert.equal(s.band,i)
    assert.equal(s.fills.length,6)
    assert.equal(s.option_fee,.88)
    assert.equal(s.stock_bps,3.25)
    const sum = key => s.fills.reduce((a,f)=>a+f[key],0)
    assert.equal(sum("trade"),0)
    assert(Math.abs(sum("fees") - s.fees) < 1e-8)
    assert(Math.abs(sum("daily_edge") - s.change_vs_zero) < 1e-8)
  }
  panel[".option"].value = ""
  panel[".option"].input()
  assert(panel[".save-band"].disabled)
  captured = null
  panel[".save-band"].click()
  assert.equal(captured,null)
}

{
  const options = [[0,10000],[5,8000],[4,8000],[4,8000],[6,7000]].map(([max_gap,stock_notional],band)=>
    ({...cases[0],band,max_gap,stock_notional}))
  const cmp = previewBox(".band-preview", {cases:JSON.stringify(options),dividends:"[0,0,0,0,0,0]",
    closes:JSON.stringify(Array.from("ABCDEF", day=>[day,100]))}, "1")
  assert.match(cmp[".gap-result"].textContent,/1 eligible band · band 0 /)
  cmp[".gap-limit"].value="5"
  cmp[".gap-limit"].input()
  assert.match(cmp[".gap-result"].textContent,/4 eligible bands · band 2 .*2000.00 less/)
  assert.equal(cmp.input.value,"1")
  cmp[".apply-gap"].click()
  assert.equal(cmp.input.value,"2")
  assert(cmp.input.focused)
  cmp[".gap-limit"].value="6"
  cmp[".gap-limit"].input()
  assert.match(cmp[".gap-result"].textContent,/band 4 reached/)
}

{
  const costRow = () => feeBox.tbody.children[0].children.slice(0,6).map(c => c.textContent)
  feeBox.input.value = "100"
  feeBox.input.input()
  assert.deepEqual(costRow(), ["Rank","108.0000","104.7816","3.3760","-0.1576","3.2184"])
  feeBox[".first"].selectedIndex = 1
  feeBox[".first"].change()
  assert.deepEqual(costRow(), ["Rank","90.0000","89.1000","1.0000","-0.1000","0.9000"])
  feeBox.input.value = ""
  feeBox.input.input()
  assert.equal(feeBox.tbody.children.length,0)
  feeBox.button.click()
}

{
  const rate = new Function(script.slice(script.indexOf("function windowLedger"),script.indexOf('for (const box of document.querySelectorAll(".fee-preview"))')) + "return breakEvenRate")()
  assert.equal(rate([[0,0]]),"0.000")
  assert.equal(rate([[.25,2]]),"2000.000")
  assert.equal(rate([[-1,1]]),"Loss at zero cost")
  assert.equal(rate([[1,1]]),"≥ 5000")
  const bps = Number(rate(trades.Rank))
  assert(Math.abs(1.2 * (1 - bps / 10000) * .9 * (1 - bps / 5000) - 1) < 2e-7)
  assert.equal(feeBox.tbody.children[0].children.at(-1).textContent, bps.toFixed(3))
}

{
  feeBox[".first"].selectedIndex = 1
  feeBox.input.value = "25"
  feeBox.input.input()
  feeBox[".save-window"].click()
  assert.equal(captured, "rotation-window.json")
  const file = JSON.parse(blob.data)
  assert.equal(file.report_source, "Synthetic example")
  assert.equal(file.cost_bps_per_side,25)
  assert.equal(file.portfolios.Rank.length,1)
  const [period] = file.portfolios.Rank
  assert.equal(period.entry,"Feb")
  assert.equal(period.turnover,1)
  assert.equal(period.fee,.25)
  assert.equal(period.closing,99.75*.9)
  feeBox[".last"].selectedIndex = 0
  feeBox[".last"].change()
  assert(feeBox[".save-window"].disabled)
  captured = null
  feeBox[".save-window"].click()
  assert.equal(captured,null)
  feeBox.button.click()
}

{
  const interval = i => funding.tbody.children[i].children.map(cell => cell.textContent)
  assert.deepEqual(interval(1), ["band","Fri","3","730.0000","730.0000","0.6000"])
  cash.value = "365"
  cash.input()
  assert.deepEqual(interval(0).slice(-2),["0.0000","0.0000"])
  assert.deepEqual(interval(1).slice(-2),["365.0000","0.3000"])
  funding.input.value = ""
  funding.input.input()
  assert.equal(funding.tbody.children.length,0)
  funding.button.click()
  assert.equal(funding.tbody.children.length,2)
}

{
  const quotes = previewBox(".premiums", {results:'{"lag":10,"gamma":-7}'}, "0")
  const ask = quotes[".ask"], bid = quotes[".bid"]
  ask.value = "3.30"
  ask.input()
  assert.match(quotes.output.textContent,/lag net \$0.00 · gamma net \$-17.00/)
  bid.value = "5.20"
  bid.input()
  assert.match(quotes.output.textContent,/lag net \$10.00/)
  for (const bad of ["", "-2", "1e308"]) {
    ask.value = bad
    ask.input()
    assert.match(quotes.output.textContent,/non-negative/)
  }
  quotes.button.click()
  assert.equal(ask.value,"3.2")
  assert.equal(bid.value,"5.1")
}

// Net paths must use the same scale and redraw when changing dates and fees.
const chartBox = previewBox(".fee-preview", {periods:JSON.stringify(trades)}, "0")
const charts = chartBox[".window-paths"]
const line = i => charts.children[i].children[1].children[1].points
assert.equal(line(0), "0,75 120,5 240,47")
assert.equal(charts.children[0].children[2].textContent, "Low 100.00 · High 120.00")
assert.ok(Math.abs(Number(line(1).split(" ")[1].split(",")[1]) - 40) < 1e-10)
chartBox[".first"].selectedIndex = 1
chartBox[".first"].change()
assert.equal(line(1), "0,5 240,5")
chartBox.input.value = "100"
chartBox.input.input()
assert.equal(charts.children[0].children[0].textContent, "Rank · 89.10")
chartBox.input.value = ""
chartBox.input.input()
assert.equal(charts.children.length, 0)
const flat = previewBox(".fee-preview", {periods:'{"All industries":[[0,1]]}'}, "0")
assert.equal(flat[".window-paths"].children[0].children[1].children[1].points, "0,40 240,40")

// The peak can be starting capital. A new subwindow must forget earlier peaks.
{
  const drops = previewBox(".fee-preview", {periods:JSON.stringify({
    Rank:[[-.5,1],[1,0]], "All industries":[[0,1],[-.25,0]]
  })}, "0")
  const timing = i => drops[".window-paths"].children[i].children[3].textContent
  assert.equal(timing(0), "Max drawdown -50.00% · Start → Jan · Recovered Feb")
  assert.equal(timing(1), "Max drawdown -25.00% · Jan → Feb · Unrecovered")
  drops.input.value = "1"
  drops.input.input()
  assert.match(timing(0), /Unrecovered/)
  drops[".first"].selectedIndex = 1
  drops[".first"].change()
  assert.equal(timing(0), "No decline")
  assert.match(timing(1), /Start → Feb/)
}

{
  const view = previewBox(".fee-preview", {periods:JSON.stringify(trades)}, "10")
  const prev = view[".earlier"], next = view[".later"]
  assert.ok(prev.disabled && next.disabled)
  view[".last"].selectedIndex = 0
  view[".last"].change()
  assert.ok(prev.disabled && !next.disabled)
  next.click()
  assert.ok(!prev.disabled && next.disabled)
  view[".save-window"].click()
  const shifted = JSON.parse(blob.data)
  assert.equal(shifted.portfolios.Rank.length, 1)
  assert.equal(shifted.portfolios.Rank[0].entry, "Feb")
  assert.equal(shifted.portfolios.Rank[0].fee, .1)
  prev.click()
  assert.equal(view[".first"].selectedIndex, 0)
  assert.equal(view[".last"].selectedIndex, 0)
  view[".first"].selectedIndex = 1
  view[".first"].change()
  assert.ok(prev.disabled && next.disabled)
  view.button.click()
  assert.equal(view[".last"].selectedIndex, 1)
}

{
  const data = {loans:[["Fri", 3650, 3], ["Mon", 7300, 1]],volume:[1,1,2],cash:[-3650,-7300]}
  const rates = previewBox(".funding", {loans:JSON.stringify({
    lag:{net:5,...data}, gamma:{net:-1,...data}, band:{net:0,...data}
  })}, "0")
  const summary = () => rates.output.textContent
  assert.match(summary(), /lag .*break-even 10.000% annual/)
  assert.match(summary(), /gamma .*Loss before interest/)
  assert.match(summary(), /band .*break-even 0.000% annual/)
  rates[".capital"].value = "3650"
  rates[".capital"].input()
  rates.input.value = "50"
  rates.input.input()
  assert.match(summary(), /net \$0.00 · break-even 50.000% annual/)
  rates[".capital"].value = "7300"
  rates[".capital"].input()
  assert.match(summary(), /lag .*No borrowing/)
}

{
  const slip = previewBox(".slippage", {fills:'{"lag":{"shares":120,"net":1},"band":{"shares":0,"net":2}}'}, "1")
  assert.match(slip.output.textContent,/120 shares traded · extra \$1.20 · net \$-0.20/)
  assert.match(slip.output.textContent,/0 shares traded · extra \$0.00 · net \$2.00/)
  slip.input.value = "0.5"
  slip.input.input()
  assert.match(slip.output.textContent,/extra \$0.60 · net \$0.40/)
  slip.input.value = "-1"
  slip.input.input()
  assert.match(slip.output.textContent,/non-negative/)
  slip.button.click()
  assert.equal(slip.input.value, "1")
}

{
  // A positive balance absorbs part of the first purchase cost. Friday carries three nights.
  const trial = previewBox(".funding",{loans:JSON.stringify({
    band:{net:10,loans:[["Thu",0,1],["Fri",10,3]],cash:[.75,-10],volume:[100,20,80]}
  })},"365")
  const slip = trial[".fund-slip"]
  slip.value = "1"
  slip.input()
  assert.equal(trial.tbody.children[0].children[3].textContent, "0.2500")
  assert.equal(trial.tbody.children[1].children[3].textContent, "11.2000")
  assert.match(trial.output.textContent,/slippage \$2.00 · interest \$0.34 · net \$7.66/)
  trial[".capital"].value="12"
  trial[".capital"].input()
  assert.match(trial.output.textContent,/net \$8.00 · break-even No borrowing/)
  slip.value="-1"
  slip.input()
  assert.equal(trial.tbody.children.length,0)
  trial.button.click()
  assert.equal(slip.value,"0")
  assert.match(trial.output.textContent,/net \$9.70/)
}

{
  const save = funding[".save-funding"]
  funding[".fund-slip"].value = "0.5"
  funding[".fund-slip"].input()
  save.click()
  assert.equal(captured,"hedge-funding.json")
  const audit = JSON.parse(blob.data)
  assert.equal(audit.report_source,"Synthetic example")
  assert.equal(audit.annual_percent,10)
  assert.equal(audit.cents_per_share,0.5)
  const policy = audit.policies.band
  assert.equal(policy.total_slippage,.02)
  assert.equal(policy.exit_shares_traded,2)
  assert.equal(policy.intervals.length,2)
  assert.equal(policy.intervals[1].borrowed,730.01)
  assert.equal(policy.total_interest,policy.intervals.reduce((s,r)=>s+r.interest,0))
  assert.equal(policy.adjusted_net,20-.02-policy.total_interest)
  for (const bad of ["", "1e308"]) {
    funding.input.value = "1e308"
    funding[".fund-slip"].value=bad
    funding[".fund-slip"].input()
    assert(save.disabled)
    const before = blob
    save.click()
    assert.equal(blob,before)
  }
  funding.button.click()
  assert(!save.disabled)
}

{
  const view = previewBox(".fee-preview", {periods:JSON.stringify({
    Rank:[[.005,2],[.005,2]], Tie:[[0,1],[0,2]], "All industries":[[0,0],[0,.5]]
  })}, "100")
  const edges = view[".edge-rows"]
  assert.equal(edges.children.length,1)
  const cells = edges.children[0].children.map(c=>c.textContent)
  assert.deepEqual(cells,["Feb","Rank","0.5000","-1.0100","2.0000","0.5000"])
  view[".save-window"].click()
  const [loss] = JSON.parse(blob.data).lost_edges
  assert.equal(loss.entry,"Feb")
  assert(Math.abs(loss.netGap + .0101)<1e-12)
  view[".first"].selectedIndex = 1
  view[".first"].change()
  assert.equal(edges.children.length,0)
  view.input.value = ""
  view.input.input()
  assert(view[".lost-edge"].hidden)
  view.button.click()
  view.input.value = "0"
  view.input.input()
  assert.equal(edges.children.length,0)
}

{
  const floor = previewBox(".minimum", {orders:JSON.stringify({
    gamma:{net:5, charges:[2, .25, 1, 0]}, lag:{net:1,charges:[]}
  })}, "1")
  assert.match(floor.output.textContent, /2 of 4 orders affected · extra \$1.75 · net \$3.25/)
  assert.match(floor.output.textContent, /0 of 0 orders affected · extra \$0.00/)
  floor.input.value = "-1"
  floor.input.input()
  assert.match(floor.output.textContent, /non-negative/)
  floor.button.click()
  assert.match(floor.output.textContent, /0 of 4 orders affected · extra \$0.00 · net \$5.00/)
}
