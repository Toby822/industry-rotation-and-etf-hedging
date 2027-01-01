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
