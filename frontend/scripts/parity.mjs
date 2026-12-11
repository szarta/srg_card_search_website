// Compare lib/cardIndex.js (over a local static build) with a live FastAPI
// backend. Usage: node scripts/parity.mjs [out_dir] [api_base]
import { readFile } from "node:fs/promises";
import path from "node:path";

const OUT = path.resolve(process.argv[2] || "../static_build/out");
const API = process.argv[3] || "https://get-diced.com";
const realFetch = globalThis.fetch;
globalThis.fetch = async (url, opts) => {
  if (typeof url === "string" && url.startsWith("/")) {
    try {
      const body = await readFile(path.join(OUT, url));
      return new Response(body, { status: 200 });
    } catch { return new Response("", { status: 404 }); }
  }
  return realFetch(url, opts);
};
const ci = await import("../src/lib/cardIndex.js");

const QUERIES = [
  "", "q=lead", "q=CHOKE", "q=tag", "q=finish&limit=100", "q=zzzznotacard",
  "card_type=MainDeckCard&limit=100", "card_type=MainDeckCard&deck_card_number_min=1&deck_card_number_max=27&limit=100&offset=100",
  "card_type=MainDeckCard&atk_type=Strike&play_order=Finish&limit=100",
  "atk_type=Grapple&limit=100", "play_order=Lead&q=pin&limit=100",
  "card_type=MainDeckCard&deck_card_number_min=5&deck_card_number_max=5&limit=100",
  "card_type=SingleCompetitorCard&limit=100", "card_type=SingleCompetitorCard&power=8&limit=100",
  "power=9&power_op=gt&limit=100", "agility=5&agility_op=lt&strike=6&strike_op=ne&limit=100",
  "division=Hardcore&limit=100", "division=Hardcore,Women%27s&limit=100",
  "card_type=TornadoCompetitorCard&limit=100", "card_type=TrioCompetitorCard&limit=100",
  "card_type=EntranceCard&limit=100", "card_type=SpectacleCard&limit=100", "card_type=CrowdMeterCard&limit=100",
  "has_requirements=any&limit=100", "has_requirements=none&limit=100&offset=6700", "has_requirements=strike&limit=100",
  "sort_order=desc&limit=100", "q=the&sort_order=desc&limit=100&offset=300",
  "is_banned=true&limit=100", "card_type=Bogus", "limit=100&offset=6800",
];

let fail = 0;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
for (const qs of QUERIES) {
  const mine = await ci.searchCards(new URLSearchParams(qs));
  const r = await realFetch(`${API}/cards?${qs}`);
  const prod = await r.json();
  const ids = (x) => x.items.map((c) => c.db_uuid);
  let ok = mine.total_count === prod.total_count && same(ids(mine), ids(prod));
  let note = "";
  if (ok) {
    // field-by-field on every returned item
    for (let i = 0; i < prod.items.length; i++) {
      for (const k of Object.keys(prod.items[i])) {
        if (!same(prod.items[i][k], mine.items[i][k])) {
          ok = false; note = `${prod.items[i].name}.${k}: prod=${JSON.stringify(prod.items[i][k])} mine=${JSON.stringify(mine.items[i][k])}`; break;
        }
      }
      if (!ok) break;
    }
  } else {
    // ties in the sort key are DB-order in prod; compare as sets before failing
    const sameSet = same([...ids(mine)].sort(), [...ids(prod)].sort());
    note = `total mine=${mine.total_count} prod=${prod.total_count}${sameSet ? " (same set, order differs)" : ""}`;
  }
  if (!ok) fail++;
  console.log(`${ok ? "ok  " : "FAIL"} /cards?${qs} (${prod.total_count}) ${note}`);
}

async function post(p, body) {
  const r = await realFetch(`${API}${p}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
const sortRows = (rows) => rows.map((x) => JSON.stringify(x)).sort();
const names = ["Lead By Example", "  american double punch ", "Not A Real Card", "MUTA LOCK", "trick or treat", "Lift By The Skull!!"];
{
  const mine = await ci.cardsByNames(names), prod = await post("/cards/by-names", { names });
  const ok = same(mine.unmatched, prod.unmatched) && same(sortRows(mine.rows), sortRows(prod.rows));
  if (!ok) fail++;
  console.log(`${ok ? "ok  " : "FAIL"} by-names rows=${prod.rows.length} unmatched=${JSON.stringify(prod.unmatched)}`);
  if (!ok) console.log(" mine:", mine.rows.map((r) => r.name), mine.unmatched);
}
{
  const all = (await ci.searchCards("limit=100000")).items;
  const pick = [all[0], all[1500], all[3000], all[6000], ...all.filter((c) => c.card_type === "SingleCompetitorCard").slice(0, 3)].map((c) => c.db_uuid);
  const uuids = [...pick, "0".repeat(32), pick[0]];
  const mine = await ci.cardsByUuids(uuids), prod = await post("/cards/by-uuids", { uuids });
  const sortRel = (rows) => rows.map((r) => ({ ...r, related_cards: sortRows(r.related_cards), related_finishes: sortRows(r.related_finishes) }));
  const ok = same(mine.missing, prod.missing) && same(sortRel(mine.rows), sortRel(prod.rows));
  if (!ok) fail++;
  console.log(`${ok ? "ok  " : "FAIL"} by-uuids rows=${prod.rows.length} missing=${prod.missing.length}`);
  if (!ok) for (let i = 0; i < prod.rows.length; i++) for (const k of Object.keys(prod.rows[i])) if (!same(sortRel([prod.rows[i]])[0][k], sortRel([mine.rows[i]])[0][k])) { console.log("  ", prod.rows[i].name, k); }
}
console.log(fail ? `${fail} FAILED` : "all match");
process.exit(fail ? 1 : 0);
