#!/usr/bin/env node
/* Store screenshot driver for the manor games.
   Usage: node shots.js <file-url> <outdir> <mode>
     mode "paywall"  — final shot = the unlock paywall (store builds)
     mode "endcard"  — final shot = the End of Chapter 1 card (pre-gate builds)
   Captures 5 scenes at iPhone 1290x2796 and iPad 2048x2732. */
"use strict";
const { launch, CDP, openPage, evaluate, sleep } = require("/home/hatch/workspace/your_files/could-i-be-next/build/cdp.js");
const fs = require("fs");
const path = require("path");

const URL = process.argv[2];
const OUT = process.argv[3];
const MODE = process.argv[4] || "paywall";
const MET = (process.argv[5] || "henry,widow,doctor,singer,hale,clara,judge,butler,maid,cook").split(",");
const CLUES = (process.argv[6] || "watch,letter,teacup,cufflink").split(",");
const ROOM = process.argv[7] || "study";
fs.mkdirSync(OUT, { recursive: true });

async function shoot(cdp, sessionId, name) {
  const r = await cdp.send("Page.captureScreenshot", { format: "png", fromSurface: true }, sessionId);
  fs.writeFileSync(path.join(OUT, name), Buffer.from(r.data, "base64"));
  console.log("shot", name);
}

async function runSize(tag, w, h, dsf) {
  const PROFILE = `/tmp/shots-${tag}-${Date.now()}`;
  const { proc, wsUrl } = await launch(PROFILE);
  const cdp = new CDP(wsUrl);
  await cdp.connect();
  const { sessionId, errors } = await openPage(cdp, URL);
  const ev = (expr) => evaluate(cdp, sessionId, expr);
  await cdp.send("Emulation.setDeviceMetricsOverride",
    { width: w, height: h, deviceScaleFactor: dsf, mobile: true }, sessionId);
  await cdp.send("Page.navigate", { url: URL }, sessionId);
  await sleep(900);
  const p = tag === "iphone" ? "shot-" : "ipad-shot-";
  await shoot(cdp, sessionId, p + "1.png"); // title
  await ev(`S = freshState(); S.screen = 'meet'; ${JSON.stringify(MET)}.forEach(function(k){ S.met[k]=1; }); showTitle = false; render(); true`);
  await sleep(500);
  await shoot(cdp, sessionId, p + "2.png"); // meet the household
  await ev(`S.screen = 'search'; S.room = '${ROOM}'; render(); true`);
  await sleep(500);
  await shoot(cdp, sessionId, p + "3.png"); // search the first room
  await ev(`S.clues = {}; ${JSON.stringify(CLUES)}.forEach(function(k){ S.clues[k]=1; }); render(); true`);
  await sleep(300);
  await ev(`var b = document.querySelector('[data-act="ov"][data-t="notebook"]'); if (b) b.click(); true`);
  await sleep(500);
  await shoot(cdp, sessionId, p + "4.png"); // notebook
  await ev(`var c = document.querySelector('[data-act="closeov"]'); if (c) c.click(); true`);
  await sleep(200);
  await ev(`S = freshState(); S.screen = 'end'; showTitle = false; render(); true`);
  await sleep(400);
  if (MODE === "paywall") {
    await ev(`var g = document.querySelector('[data-xact="ch1end"]'); if (g) g.click(); true`);
    await sleep(500);
  }
  await shoot(cdp, sessionId, p + "5.png"); // paywall or end card
  const jsErrors = (errors || []).filter(e => /error/i.test(e));
  console.log(tag, "js errors:", jsErrors.length, jsErrors.slice(0, 2).join(" | "));
  try { proc.kill("SIGKILL"); } catch (e) {}
  fs.rmSync(PROFILE, { recursive: true, force: true });
}

(async () => {
  await runSize("iphone", 430, 932, 3);
  await runSize("ipad", 1024, 1366, 2);
})().catch(e => { console.error("DRIVER ERROR", e); process.exit(2); });
