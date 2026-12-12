#!/usr/bin/env node
/* Gate verification for the Could I Be Next? STORE build (www/index.html).
   Drives the real file in chrome-headless-shell and proves:
   Ch1-end Continue is gated, Buy is inert in a plain browser, Not Now
   closes, a (simulated) purchase lets the very same tap through,
   Continue-restore into Ch2+ is gated, replay of Ch2+ is gated, and
   the goChapter/startScript net holds. Zero JS errors required. */
"use strict";
const { launch, CDP, openPage, evaluate, sleep } = require("/home/hatch/workspace/your_files/could-i-be-next/build/cdp.js");
const fs = require("fs");

const FILE = process.env.HOME + "/workspace/your_files/games-store/couldibenext-build/www/index.html";
const URL = "file://" + FILE;
const PROFILE = "/tmp/cibn-gate-profile";
fs.rmSync(PROFILE, { recursive: true, force: true });

const results = [];
function check(name, ok, extra) {
  results.push({ name, ok: !!ok, extra: extra || "" });
  console.log((ok ? "PASS" : "FAIL") + "  " + name + (extra ? "  — " + extra : ""));
}

async function main() {
  const { proc, wsUrl } = await launch(PROFILE);
  const cdp = new CDP(wsUrl);
  await cdp.connect();
  const { sessionId, errors } = await openPage(cdp, URL);
  const ev = (expr) => evaluate(cdp, sessionId, expr);
  await sleep(600);

  check("T1 title loads", await ev(`document.body.innerText.indexOf('COULD I BE NEXT') >= 0`));

  // T2: render the End of Chapter 1 card and tap Continue -> paywall, still ch1
  await ev(`S = freshState(); S.screen = 'end'; showTitle = false; render(); true`);
  await sleep(200);
  check("T2a end card shows Continue to Ch2", await ev(`!!document.querySelector('[data-xact="ch1end"]')`));
  await ev(`document.querySelector('[data-xact="ch1end"]').click(); true`);
  await sleep(200);
  check("T2b paywall opened", await ev(`document.getElementById('cibn-paywall').style.display === 'flex'`));
  check("T2c still in chapter 1", await ev(`S.chapter === 1`));

  // T3: Buy in a plain browser is inert
  await ev(`document.getElementById('cibn-buy').click(); true`);
  await sleep(300);
  check("T3a buy reports unavailable in browser", await ev(`document.getElementById('cibn-status').textContent.indexOf('not available') >= 0`));
  check("T3b still locked", await ev(`localStorage.getItem('cibn_unlocked') !== 'true'`));

  // T4: Not Now closes the paywall
  await ev(`document.getElementById('cibn-notnow').click(); true`);
  await sleep(150);
  check("T4 paywall closed", await ev(`document.getElementById('cibn-paywall').style.display === 'none'`));

  // T5: simulate the purchase entitlement, re-tap the same Continue -> Ch2 begins
  await ev(`localStorage.setItem('cibn_unlocked', 'true'); true`);
  await ev(`document.querySelector('[data-xact="ch1end"]').click(); true`);
  await sleep(300);
  check("T5 unlocked tap reaches chapter 2", await ev(`S.chapter === 2`), await ev(`'chapter=' + S.chapter + ' screen=' + S.screen`));

  // T6: Continue-restore into a later chapter is gated while locked.
  // Seed a REAL chapter-3 save by playing the game's own transitions
  // (unlocked), then reload so the title renders from that save.
  await ev(`localStorage.setItem('cibn_unlocked', 'true'); S = freshState(); S.screen = 'end'; showTitle = false; render(); true`);
  await sleep(200);
  await ev(`document.querySelector('[data-xact="ch1end"]').click(); true`);
  await sleep(300);
  await ev(`goChapter(3); true`);
  await sleep(200);
  check("T6a real ch3 save seeded", await ev(`loadSave() && loadSave().chapter === 3`));
  await cdp.send("Page.navigate", { url: URL }, sessionId);
  await sleep(800);
  await ev(`localStorage.removeItem('cibn_unlocked'); true`);
  check("T6b title offers Continue", await ev(`!!document.querySelector('[data-act="continue"]')`));
  await ev(`document.querySelector('[data-act="continue"]').click(); true`);
  await sleep(200);
  check("T6c restore gated by paywall", await ev(`document.getElementById('cibn-paywall').style.display === 'flex' && showTitle === true`));
  await ev(`localStorage.setItem('cibn_unlocked', 'true'); document.getElementById('cibn-notnow').click(); true`);
  await sleep(150);
  await ev(`document.querySelector('[data-act="continue"]').click(); true`);
  await sleep(300);
  check("T6d after unlock, Continue restores ch3", await ev(`S.chapter === 3`), await ev(`'chapter=' + S.chapter`));

  // T7: replay of a later chapter from the final end card is gated
  await ev(`localStorage.removeItem('cibn_unlocked'); S = freshState(); S.finished = true; S.chapter = 6; S.screen = 'end'; showTitle = false; render(); true`);
  await sleep(200);
  check("T7a final end card renders replay buttons", await ev(`!!document.querySelector('[data-xact="replay"][data-ch="3"]')`));
  await ev(`document.querySelector('[data-xact="replay"][data-ch="3"]').click(); true`);
  await sleep(200);
  check("T7b replay gated by paywall", await ev(`document.getElementById('cibn-paywall').style.display === 'flex'`));
  await ev(`document.getElementById('cibn-notnow').click(); true`);

  // T8: defense-in-depth net — direct goChapter(4) while locked
  await ev(`S = freshState(); showTitle = false; render(); true`);
  await sleep(150);
  await ev(`goChapter(4); true`);
  await sleep(150);
  check("T8a goChapter(4) blocked, paywall open", await ev(`S.chapter === 1 && document.getElementById('cibn-paywall').style.display === 'flex'`));
  const scriptBefore = await ev(`S.script || ''`);
  await ev(`startScript('ch3_open'); true`);
  await sleep(150);
  check("T8b startScript suppressed once", await ev(`(S.script || '') === ${JSON.stringify(scriptBefore)} && S.screen !== 'xstory'`));

  const jsErrors = (errors || []).filter(e => /error/i.test(e));
  check("T9 zero JS errors", jsErrors.length === 0, jsErrors.slice(0, 3).join(" | "));

  const failed = results.filter(r => !r.ok);
  console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
  try { proc.kill("SIGKILL"); } catch (e) {}
  process.exit(failed.length ? 1 : 0);
}
main().catch(e => { console.error("DRIVER ERROR", e); process.exit(2); });
