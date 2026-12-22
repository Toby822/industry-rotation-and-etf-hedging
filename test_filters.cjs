// Exercise the actual embedded script with a minimal table. No browser required.
const assert = require("node:assert/strict")
const {execFileSync} = require("node:child_process")
const script = execFileSync("python", ["-c", "import report;print(report.FILTER_SCRIPT)"],
                            {cwd: __dirname, encoding: "utf8"})
class Control {
  selectedIndex = 0
  checked = false
  value = ""
  children = []
  append(...items) { this.children.push(...items) }
  setAttribute(key, value) { this[key] = value }
  addEventListener(key, fn) { this[key] = fn }
  focus() { this.focused = true }
}
const makeRow = (...values) => ({cells: values.map(textContent => ({textContent}))})
const rows = [makeRow("Solar", "1"), makeRow("solar power", "10"), makeRow("1", "3")]
let controls
const table = {
  tHead: {rows: [makeRow("Industry", "Rank")]}, tBodies: [{rows}],
  getAttribute: () => "Industry ranks",
  parentElement: {before: element => controls = element}
}
const document = {
  querySelectorAll: selector => selector === "details" ? [{querySelector: () => table}] : [],
  createElement: () => new Control()
}
new Function("document", script)(document)
const [column, input, match, reset, count] = controls.children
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
column.selectedIndex = 1
column.change()
assert.deepEqual(visible(), [true, false, false])
reset.click()
assert.equal(count.textContent, "3 of 3 rows")
assert.ok(input.focused && reset.disabled && !exact.checked && column.selectedIndex === 0)
