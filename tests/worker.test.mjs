import assert from "node:assert/strict";
import test from "node:test";
import worker, { closures } from "../worker.mjs";

const desk = `<strong>Holidays (no courses)</strong><p>4 January 2027: Break</p></div>
  <strong>USI offices closed*</strong></li></ul><p>25 December 2026: Christmas</p>
  <p>1 January 2027: New Year<br />6 January 2027: Epiphany</p></div>
  <strong>USI offices closed*</strong><br>25May 2028: Ascension<br>15 August 2028: Holiday</div>`;
const academy = `<table><tr><td><p>Administtative office closure</p></td><td></td>
  <td><p>8 December<br>28 – 31 December</p></td><td><p>2026</p></td></tr>
  <tr><td></td><td></td><td><p>1 January</p></td><td><p>2027</p></td></tr></table>`;

test("uses both dated office lists and excludes teaching breaks", () => {
  assert.deepEqual(closures(desk, academy, "2026-12-31"), [
    "2026-12-08", "2026-12-25", "2026-12-28", "2026-12-29", "2026-12-30",
    "2026-12-31", "2027-01-01", "2027-01-06", "2028-05-25", "2028-08-15",
  ]);
  assert.throws(() => closures(desk, academy.replace("31 December", "32 December"), "2026-12-31"));
  assert.throws(() => closures(desk, academy, "2027-01-02"));
});

test("refreshes once and dispatches once at 11 Zurich in both seasons", async t => {
  let hour;
  const sends = [], writes = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (options.method === "POST") {
      sends.push(hour);
      return new Response(null, { status: 204 });
    }
    return new Response(url.includes("desk.") ? desk : academy);
  });
  const env = { CALENDAR: { put: (key, data) => writes.push([hour, key, JSON.parse(data)]) } };
  for (hour of ["06-01T09", "06-01T10", "12-31T09", "12-31T10"]) {
    const pending = [];
    await worker.scheduled({ scheduledTime: Date.parse("2026-" + hour + ":00Z") }, env,
      { waitUntil: p => pending.push(p) });
    await Promise.all(pending);
  }
  assert.deepEqual(sends, ["06-01T09", "12-31T10"]);
  assert.deepEqual(writes.map(([time]) => time), ["06-01T09", "12-31T09"]);
  assert.ok(writes[0][2].includes("2026-12-30"));
});

test("a blocked calendar preserves stored dates and cannot prevent dispatch", async t => {
  let sent = false;
  t.mock.method(globalThis, "fetch", async (url, options) => {
    if (options.method === "POST") sent = true;
    return new Response(null, { status: sent ? 204 : 403 });
  });
  const env = { CALENDAR: { put: () => assert.fail(), get: () => '["2026-12-31"]' } };
  const pending = [];
  await worker.scheduled({ scheduledTime: Date.parse("2026-06-01T09:00Z") }, env,
    { waitUntil: p => pending.push(p) });
  await assert.rejects(pending[0], /403/);
  assert.ok(sent);
  sent = false;
  const response = await worker.fetch(new Request("https://example.org/closures"), env);
  assert.deepEqual(await response.json(), ["2026-12-31"]);
  assert.equal(sent, false);
});
