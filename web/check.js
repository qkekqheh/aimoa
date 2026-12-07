// 파이썬이 만든 기대 결과와 web/engine.js의 결과를 비교한다. scripts/check_web.py가 부른다.
const fs = require("fs");
const path = require("path");
const rules = JSON.parse(fs.readFileSync(path.join(__dirname, "rules.json"), "utf8"));
const engine = require("./engine.js").create(rules);
const cases = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));

let bad = 0;
for (const c of cases) {
  let got;
  try {
    got = engine.runText(c.tool, c.args, c.base_url);
  } catch (e) {
    got = { text: "예외: " + (e && e.stack || e), failed: null };
  }
  if (got.text === c.text && got.failed === c.failed) continue;
  bad += 1;
  if (bad > 8) continue;
  console.log(`\n✗ ${c.tool} ${JSON.stringify(c.args)} base_url=${c.base_url}`);
  if (got.failed !== c.failed) console.log(`  failed: 기대 ${c.failed}, 실제 ${got.failed}`);
  const a = c.text.split("\n"), b = String(got.text).split("\n");
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    if (a[i] !== b[i]) {
      console.log(`  ${i + 1}번째 줄\n   기대: ${JSON.stringify(a[i])}\n   실제: ${JSON.stringify(b[i])}`);
      break;
    }
  }
}
console.log(bad === 0 ? `✓ ${cases.length}건 모두 파이썬 결과와 같습니다.` : `\n✗ ${cases.length}건 가운데 ${bad}건이 다릅니다.`);
process.exit(bad === 0 ? 0 : 1);
