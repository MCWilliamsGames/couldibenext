#!/usr/bin/env python3
"""Build the App Store copy of "Could I Be Next?" (www/index.html) from
the web master.

The web master (could-i-be-next-full.html — the complete night Matthew
approved Dec 12, 2026) is NEVER edited for store changes. This script
applies the store-only patch, sha256-GUARDED: it refuses to run if the
master drifts from the recorded hash.

Patch contents (the game's story content is NOT touched):
  1. UNLOCK GATE + PAYWALL + PURCHASE BRIDGE inserted before </body>:
     - Chapter 1 plays fully free. Every door into Chapters 2–6 is
       gated by ONE non-consumable purchase, "Full Game Unlock"
       (com.mcwilliamsgames.couldibenext.unlock, $5.99):
         a. the "Continue — Chapter 2" button on the End of Chapter 1
            card (data-xact="ch1end"),
         b. chapter-replay buttons for Chapters 2–6 on the final end
            card (data-xact="replay", data-ch>=2),
         c. the title-screen Continue button when the saved game is
            already in Chapter 2+ (checked via the game's own
            loadSave()),
         d. defense in depth: goChapter(n>=2) itself is wrapped, with
            a one-shot startScript suppressor so a blocked transition
            can never half-fire.
       A capture-phase click interceptor stops the gated tap, opens
       the paywall (Buy / Restore Purchases / Not Now), and — after a
       successful purchase or restore — re-clicks the very button the
       player tapped, so the night continues exactly where they were.
     - The bridge is cordova-plugin-purchase (fleet pattern, adapted
       from unearth-build): entitlement persists in localStorage
       (cibn_unlocked). In a plain browser the bridge is inert: buys
       report "not available", nothing unlocks, no errors.
"""
import hashlib, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MASTER = "/home/hatch/workspace/your_files/could-i-be-next/could-i-be-next-full.html"
MASTER_SHA256 = "a33005d3a9649aa2857aaadd175a067b7091a7e7fe5d9868c4bfa901276633f1"
OUT = os.path.join(HERE, "www", "index.html")

src = open(MASTER, "rb").read()
sha = hashlib.sha256(src).hexdigest()
if sha != MASTER_SHA256:
    print(f"REFUSING: master drifted (sha256 {sha} != {MASTER_SHA256})")
    sys.exit(1)
html = src.decode("utf-8")

# The gate anchors must exist in the master or the patch is meaningless.
for anchor in ['data-xact=\\"ch1end\\"', 'function goChapter', 'function startScript',
               'data-xact=\\"replay\\"', 'function loadSave']:
    assert anchor.replace('\\"', '"') in html, f"gate anchor missing from master: {anchor}"

GATE = r"""<style>
.cibn-pw{position:fixed;inset:0;z-index:9998;background:rgba(6,8,14,.88);
 display:flex;align-items:center;justify-content:center;padding:20px}
.cibn-sheet{background:#141a29;border:1.5px solid #c9a227;border-radius:18px;
 max-width:520px;width:100%;padding:30px 26px;color:#f3ead2;text-align:center;
 box-shadow:0 24px 60px rgba(0,0,0,.6);max-height:92vh;overflow:auto}
.cibn-sheet h2{color:#e8c766;margin:0 0 12px;font-size:27px;letter-spacing:.4px}
.cibn-sheet p{font-size:16.5px;line-height:1.55;margin:10px 0;color:#e9e0c8}
.cibn-sheet .cibn-fair{border:1px solid rgba(201,162,39,.55);border-radius:12px;
 padding:10px 14px;font-size:15px;color:#d9c98f;background:rgba(201,162,39,.08)}
.cibn-btn{display:block;width:100%;margin:14px 0 0;padding:16px 14px;border-radius:14px;
 border:1.5px solid #c9a227;background:#1d2740;color:#f3ead2;font-size:17.5px;
 font-weight:700;cursor:pointer}
.cibn-btn.primary{background:linear-gradient(180deg,#d9ae3a,#b98a1d);color:#191204;border-color:#e8c766}
.cibn-btn.ghost{background:transparent;border-color:rgba(201,162,39,.4);font-weight:600}
.cibn-status{min-height:22px;font-size:15px;color:#e8c766;margin-top:14px}
</style>
<div class="cibn-pw" id="cibn-paywall" style="display:none" role="dialog" aria-modal="true" aria-labelledby="cibn-pw-title">
  <div class="cibn-sheet">
    <h2 id="cibn-pw-title">The Night Continues</h2>
    <p>Chapter 1 was the free taste — the storm, the household, and the first murder.
       The rest of the night is waiting: five more chapters, the whole story, and a dawn that has to be earned.</p>
    <div class="cibn-fair">One fair price, the whole story, nothing else to buy. No timers. No ads. Ever.</div>
    <button class="cibn-btn primary" id="cibn-buy" type="button">Unlock the Full Game — $5.99</button>
    <button class="cibn-btn" id="cibn-restore" type="button">Restore Purchases</button>
    <button class="cibn-btn ghost" id="cibn-notnow" type="button">Not Now</button>
    <div class="cibn-status" id="cibn-status" role="status"></div>
  </div>
</div>
<script>
/* ============ STORE UNLOCK GATE + PURCHASE BRIDGE (store build only) ============
   One non-consumable product: com.mcwilliamsgames.couldibenext.unlock
   ("Full Game Unlock", $5.99). Chapter 1 is fully free; the gate sits
   on the chapter boundary only — the game's story content is untouched.
   Entitlement persists in localStorage (cibn_unlocked). In a plain
   browser the bridge is inert — no unlock, no errors. */
(function () {
  var PID = 'com.mcwilliamsgames.couldibenext.unlock';
  var LSKEY = 'cibn_unlocked';
  var store = null, APPLE = null, ready = false;
  var pendingBtn = null, suppressScript = false;

  function lsGet(k, d) { try { var v = localStorage.getItem(k); return v === null ? d : v; } catch (e) { return d; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function unlocked() { return lsGet(LSKEY, 'false') === 'true'; }

  var pw = document.getElementById('cibn-paywall');
  var statusEl = document.getElementById('cibn-status');
  function setStatus(msg) { if (statusEl) statusEl.textContent = msg || ''; }
  function openPaywall(btn) { pendingBtn = btn || null; setStatus(''); if (pw) pw.style.display = 'flex'; }
  function closePaywall() { if (pw) pw.style.display = 'none'; }
  function runPending() {
    var b = pendingBtn; pendingBtn = null; closePaywall();
    if (b) setTimeout(function () { b.click(); }, 80);
  }
  function applyUnlock(fromUser) {
    var wasLocked = !unlocked();
    lsSet(LSKEY, 'true');
    if (pw && pw.style.display !== 'none') {
      setStatus('The full game is yours — the night continues.');
      setTimeout(runPending, 900);
    } else if (fromUser && wasLocked) {
      /* silent: ownership found at init/restore with no paywall open */
    }
  }

  /* ---------- the gate: capture-phase click interception ---------- */
  document.addEventListener('click', function (ev) {
    if (unlocked()) return;
    var t = ev.target;
    if (!t || !t.closest) return;
    var hit = null;
    var b1 = t.closest('[data-xact="ch1end"]');
    if (b1) hit = b1;
    if (!hit) {
      var b2 = t.closest('[data-xact="replay"]');
      if (b2 && parseInt(b2.getAttribute('data-ch'), 10) >= 2) hit = b2;
    }
    if (!hit) {
      var b3 = t.closest('[data-act="continue"]');
      if (b3) {
        try {
          var s = (typeof loadSave === 'function') ? loadSave() : null;
          if (s && s.chapter >= 2) hit = b3;
        } catch (e) {}
      }
    }
    if (hit) { ev.stopPropagation(); ev.preventDefault(); openPaywall(hit); }
  }, true);

  /* ---------- defense in depth: wrap the chapter door itself ---------- */
  if (typeof window.goChapter === 'function') {
    var origGo = window.goChapter;
    window.goChapter = function (n) {
      if (n >= 2 && !unlocked()) { suppressScript = true; openPaywall(null); return; }
      return origGo.apply(this, arguments);
    };
  }
  if (typeof window.startScript === 'function') {
    var origSS = window.startScript;
    window.startScript = function (id) {
      if (suppressScript) { suppressScript = false; return; }
      return origSS.apply(this, arguments);
    };
  }

  /* ---------- CdvPurchase bridge (fleet pattern) ---------- */
  var TXT = {
    opening: 'Opening the App Store…', checking: 'Checking with the App Store…',
    none: 'No previous purchase was found on this Apple ID.',
    error: 'The App Store reported a problem. Please try again.',
    startFail: 'The purchase could not be started. Please try again.',
    unavailable: 'Purchases are not available right now.'
  };
  function product() { try { return store.get(PID, APPLE) || store.get(PID); } catch (e) { return null; } }
  function owned() {
    try { if (store.owned && store.owned(PID)) return true; } catch (e) {}
    var p = product();
    return !!(p && p.owned);
  }
  function initStore() {
    if (store) return true;
    if (!window.CdvPurchase) return false;
    var CP = window.CdvPurchase;
    store = CP.store;
    APPLE = CP.Platform.APPLE_APPSTORE;
    try { store.register([{ id: PID, type: CP.ProductType.NON_CONSUMABLE, platform: APPLE }]); } catch (e) {}
    try {
      var w = store.when();
      w.approved(function (tr) {
        try { if (tr.verify) tr.verify(); } catch (e) {}
        try { tr.finish(); } catch (e) {}
        if (owned()) applyUnlock(true);
      });
      if (w.verified) w.verified(function (r) { try { r.finish(); } catch (e) {} if (owned()) applyUnlock(true); });
      if (w.finished) w.finished(function () { if (owned()) applyUnlock(true); });
      if (w.productUpdated) w.productUpdated(function () { if (owned()) applyUnlock(true); });
      if (w.error) w.error(function () { setStatus(TXT.error); });
    } catch (e) {}
    try { if (store.error) store.error(function () { setStatus(TXT.error); }); } catch (e) {}
    try {
      var pr = store.initialize([APPLE]);
      if (pr && pr.then) pr.then(function () { ready = true; if (owned()) applyUnlock(false); }, function () {});
      else { ready = true; }
    } catch (e) { ready = true; }
    try { if (store.ready) store.ready(function () { ready = true; if (owned()) applyUnlock(false); }); } catch (e) {}
    try { store.update(); } catch (e) {}
    return true;
  }
  window.__cibnBuy = function () {
    if (!initStore()) { setStatus(TXT.unavailable); return; }
    var p = product();
    var offer = null;
    try { offer = p && p.getOffer ? p.getOffer() : null; } catch (e) {}
    try {
      if (offer && offer.order) { setStatus(TXT.opening); offer.order(); return; }
      if (p && store.order) { setStatus(TXT.opening); store.order(p); return; }
    } catch (e) { setStatus(TXT.startFail); return; }
    try { store.update(); } catch (e) {}
    setStatus(TXT.checking);
    setTimeout(function () {
      var p2 = product();
      try {
        var o2 = p2 && p2.getOffer ? p2.getOffer() : null;
        if (o2 && o2.order) { setStatus(TXT.opening); o2.order(); }
        else setStatus(TXT.startFail);
      } catch (e) { setStatus(TXT.startFail); }
    }, 1600);
  };
  window.__cibnRestore = function () {
    if (!initStore()) { setStatus(TXT.unavailable); return; }
    try {
      if (store.restorePurchases) { setStatus(TXT.checking); store.restorePurchases(); }
      else if (store.refresh) { setStatus(TXT.checking); store.refresh(); }
      else { setStatus(TXT.unavailable); return; }
    } catch (e) { setStatus(TXT.error); return; }
    setTimeout(function () { if (owned() || unlocked()) applyUnlock(true); else setStatus(TXT.none); }, 3000);
  };

  var bB = document.getElementById('cibn-buy');
  if (bB) bB.addEventListener('click', function () { window.__cibnBuy(); });
  var bR = document.getElementById('cibn-restore');
  if (bR) bR.addEventListener('click', function () { window.__cibnRestore(); });
  var bN = document.getElementById('cibn-notnow');
  if (bN) bN.addEventListener('click', function () { pendingBtn = null; closePaywall(); });

  var tries = 0;
  var iv = setInterval(function () { tries++; if (initStore() || tries > 20) clearInterval(iv); }, 300);
  document.addEventListener('deviceready', function () { initStore(); }, false);
  initStore();
})();
</script>
</body>"""

n = html.count("</body>")
assert n == 1, f"</body> count {n} != 1"
html = html.replace("</body>", GATE, 1)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w").write(html)
print(f"wrote {OUT} ({len(html)} bytes) sha256 {hashlib.sha256(html.encode()).hexdigest()}")
