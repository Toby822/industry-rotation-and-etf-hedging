// Exercise the script in the generated historical dashboard with a minimal DOM.
const fs = require("node:fs"), assert = require("node:assert/strict")
const page = fs.readFileSync("historical/dashboard.html","utf8")
class Element {
  children = []
  value = ""
  append(...items) { this.children.push(...items) }
  replaceChildren(...items) { this.children = items }
  setAttribute(k,v) { this[k] = String(v) }
}
const elements = new Map(Array.from(page.matchAll(/ id="([^"]+)"/g),m=>[m[1],new Element()]))
const get = key => elements.get(key)
get("universe").value = "49"
get("rate").value = "5"
const api = new Function("document",page.split("<script>")[1].split("</script>")[0] +
  "\nreturn {records,portfolio}")({getElementById:get,createElement:()=>new Element(),createElementNS:()=>new Element()})
const cells = (key,i) => get(key).children[i].children.map(c=>c.textContent)
function choose(key,value) {
  get(key).value = value
  get(key).onchange()
}
assert.equal(get("cursor").max,492)
assert.equal(Number.parseFloat(cells("summary",0)[3]).toFixed(1),"22.6")
assert.equal(Number.parseFloat(cells("summary",1)[3]).toFixed(1),"18.8")
choose("universe","30")
assert.equal(get("cursor").max,384)
choose("universe","23")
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
