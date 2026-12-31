const workflow = "https://api.github.com/repos/kybeka/usi-mensa-bot-webhook/actions/workflows/send-channel.yml/dispatches";
const desk = "https://www.desk.usi.ch/en/node/1837";
const academy = "https://www.arc.usi.ch/en/practical-information/academic-calendar";

function dates(text, year) {
  const match = text.trim().match(/^(\d{1,2})(?:\s*[-–—]\s*(\d{1,2}))?\s*([A-Za-z]+)$/);
  if (!match) throw Error("Invalid closure date");
  const [, first, last = first, month] = match;
  const m = "January February March April May June July August September October November December".split(" ").indexOf(month);
  if (m < 0 || +first > +last) throw Error("Invalid closure range");
  const result = [];
  for (let day = +first; day <= +last; day++) {
    const d = new Date(Date.UTC(+year, m, day));
    if (d.getUTCMonth() !== m) throw Error("Invalid day");
    result.push(d.toISOString().slice(0, 10));
  }
  return result;
}

export function closures(usi, arc, today) {
  const a = [], b = [];
  for (const [, section] of usi.matchAll(/USI offices closed\*?<\/strong>([\s\S]*?)<\/div>/gi)) {
    for (const [, day, year] of section.matchAll(/>\s*(\d[^<>:]*?)\s+(\d{4})\s*:/g)) {
      a.push(...dates(day, year));
    }
  }
  const table = arc.match(/Admin\w+ office closure<\/p>([\s\S]*?)<\/table>/i);
  for (const row of (table?.[1] ?? "").split(/<\/tr>/i)) {
    const cells = row.split(/<br\s*\/?>|<\/td>/i)
      .map(s => s.replace(/<[^>]+>/g, "").trim()).filter(Boolean);
    const year = cells.pop();
    if (!/^\d{4}$/.test(year)) break;
    for (const entry of cells) b.push(...dates(entry, year));
  }
  for (const days of [a, b]) {
    if (new Set(days).size < 5 || !days.some(day => day >= today)) throw Error("Incomplete calendar");
  }
  return [...new Set([...a, ...b])].sort();
}

async function read(url) {
  const r = await fetch(url, { headers: { "Accept-Language": "en" }, signal: AbortSignal.timeout(10000) });
  if (!r.ok) throw Error(url + " returned " + r.status);
  return (await r.text()).replace(/&nbsp;/g, " ");
}

async function refresh(env, now) {
  const [usi, arc] = await Promise.all([read(desk), read(academy)]);
  const days = closures(usi, arc, now.toISOString().slice(0, 10));
  await env.CALENDAR.put("closures", JSON.stringify(days));
}

async function dispatch(env) {
  const r = await fetch(workflow, {
    method: "POST",
    headers: {
      Authorization: "Bearer " + env.GITHUB_TOKEN,
      "User-Agent": "usi-mensa-scheduler",
      "Content-Type": "application/json",
      "X-GitHub-Api-Version": "2026-03-10",
    },
    body: JSON.stringify({ ref: "main", inputs: { delivery_mode: "live" } }),
  });
  if (!r.ok) throw Error("GitHub dispatch failed " + r.status);
}

export default {
  async scheduled({ scheduledTime }, env, ctx) {
    const now = new Date(scheduledTime);
    // Refresh on the first weekday trigger. Only the 11:00 Zurich trigger sends.
    if (now.getUTCHours() === 9) ctx.waitUntil(refresh(env, now));
    const hour = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/Zurich", hour: "2-digit", hourCycle: "h23",
    }).format(scheduledTime);
    if (hour !== "11") return;
    await dispatch(env);
  },

  async fetch(request, env) {
    if (new URL(request.url).pathname !== "/closures") return new Response("USI Mensa scheduler is running.");
    const data = await env.CALENDAR.get("closures");
    if (!data) return new Response("Calendar unavailable", { status: 503 });
    return new Response(data, { headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=3600" } });
  },
};
