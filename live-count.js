/*!
 * live-count.js — 「いま見ている人」の数を表示する共通スクリプト
 *
 * Firebase Realtime Database（Spark＝完全無料プラン）の presence を使う。
 *   presence/{アプリID}/{セッションID} = { t: サーバー時刻 }
 * ページを開いたら自分のセッションを書き、閉じたら onDisconnect() で消す。
 * どのページもこの1ファイルを読み込むだけでよい。
 *
 * カウントしない（＝書き込まない）場合：
 *   1. AI・ボット … navigator.webdriver / ボットUA
 *   2. 確認用アクセス … URL に ?no_ga=1（Googleアナリティクス除外と同じ合図）
 *   3. 本人の端末 … localStorage の zukan_exclude_self が '1'
 *      URL の ?exclude_me=1 でオン、?exclude_me=0 でオフ。バッジを長押しでも切り替わる。
 *      この旗は Googleアナリティクス（GA4）の除外とも共通で、各ページのGA4スニペットが
 *      同じ旗を見て gtag.js の読み込み自体をやめる。
 *   いずれの場合も「ほかの人が何人見ているか」の読み取り表示は行う。
 *
 * 検証用：?lc_test=1 を付けると navigator.webdriver でも数える（動作確認専用）。
 */
(function () {
  'use strict';

  /* ---------- 設定 ---------- */
  var SDK_VER = '10.12.2';
  var APP_MOD = 'https://www.gstatic.com/firebasejs/' + SDK_VER + '/firebase-app.js';
  var DB_MOD = 'https://www.gstatic.com/firebasejs/' + SDK_VER + '/firebase-database.js';

  // Firebase のクライアント設定（公開前提の値）
  var CONFIG = {
    apiKey: 'AIzaSyAQjOuPvq_BbhPSrPXzKY7SDsxBQZOc5F8',
    authDomain: 'zukan-live-count.firebaseapp.com',
    databaseURL: 'https://zukan-live-count-default-rtdb.asia-southeast1.firebasedatabase.app',
    projectId: 'zukan-live-count',
    storageBucket: 'zukan-live-count.firebasestorage.app',
    messagingSenderId: '40064344315',
    appId: '1:40064344315:web:3da85e667372a523ac505e'
  };

  var EXCL_KEY = 'zukan_exclude_self';
  var HEARTBEAT_MS = 45000;   // 45秒ごとに生存時刻を更新
  var STALE_MS = 5 * 60 * 1000; // 5分以上更新がないセッションは数えない

  // 「図鑑置き場」にまとめる図鑑アプリ（本棚 zukan を含む）
  var ZUKAN_APPS = [
    'zukan', 'caudex-zukan', 'succulent-zukan', 'houseplant-zukan', 'orchid-zukan',
    'rose-zukan', 'flower-zukan', 'vegetable-zukan', 'fruit-zukan', 'tree-zukan',
    'yasou-zukan', 'wildflower-zukan', 'fern-moss-zukan', 'carnivorous-zukan',
    'mushroom-zukan', 'aquatic-zukan', 'herb-zukan'
  ];

  /* ---------- 端末・URL の判定 ---------- */
  if (!/^https?:$/.test(location.protocol)) return;

  var ua = navigator.userAgent || '';
  var search = location.search || '';
  var hasParam = function (re) { return re.test(search); };

  // ?exclude_me=1 / 0 で本人端末の除外を切り替える（この端末の全ページ共通）
  var selfExcluded = false;
  try {
    if (hasParam(/[?&]exclude_me=1(&|$)/)) localStorage.setItem(EXCL_KEY, '1');
    if (hasParam(/[?&]exclude_me=0(&|$)/)) localStorage.removeItem(EXCL_KEY);
    selfExcluded = localStorage.getItem(EXCL_KEY) === '1';
  } catch (e) { selfExcluded = false; }

  // 検証用 ?lc_test=1 は自動判定をすべて外す（動作確認専用）
  var LC_TEST = hasParam(/[?&]lc_test=1(&|$)/);
  var BOT_RE = new RegExp([
    'googlebot', 'bingbot', 'bingpreview', 'slurp', 'duckduckbot', 'baiduspider', 'yandex',
    'sogou', 'exabot', 'ahrefs', 'semrush', 'mj12', 'dotbot', 'petalbot', 'bytespider',
    'gptbot', 'ccbot', 'claude-web', 'headless', 'phantomjs', 'puppeteer', 'playwright',
    'scrapy', 'curl/', 'wget', 'python-requests', 'facebookexternalhit', 'embedly',
    'pinterest', 'slackbot', 'twitterbot', 'discordbot', 'whatsapp', 'telegrambot',
    'applebot', 'lighthouse', 'pagespeed', 'uptime', 'monitoring'
  ].join('|') + '|(?:^|[^a-z])(?:bot|spider|crawler)(?=[^a-z]|$)', 'i');

  function isBot() {
    if (LC_TEST) return false;
    if (navigator.webdriver === true) return true;
    if (BOT_RE.test(ua)) return true;
    return false;
  }
  function isGaExcluded() { return hasParam(/[?&]no_ga=1(&|$)/); }

  // 書き込み（カウント登録）してよいか
  // 閲覧中の表示は管理者（自分を除外した端末）にだけ見せる。他の訪問者には表示しない。
  function canShow() {
    if (selfExcluded) return true;
    try { return /[?&]lc_show=1(&|$)/.test(location.search); } catch (e) { return false; }
  }

  function shouldRegister() {
    if (isGaExcluded()) return false;
    if (isBot()) return false;
    if (selfExcluded) return false;
    return true;
  }

  /* ---------- どのアプリか ---------- */
  function appIdFromPath() {
    var seg = location.pathname.split('/').filter(function (s) { return s.length; });
    if (!seg.length) return 'portal';
    if (/^index\.html?$/i.test(seg[0])) return 'portal';
    // 2階層のページ（例：/guide/monstera/）は「親-子」のIDに分ける（guide に混ざらないように）
    if (seg.length > 1 && !/^index\.html?$/i.test(seg[1])) {
      return seg.filter(function (s) { return !/^index\.html?$/i.test(s); }).join('-');
    }
    return seg[0];
  }
  var APP_ID = appIdFromPath();

  /* ---------- 見た目 ---------- */
  var CSS = [
    '.lc-pill{display:inline-flex;align-items:center;gap:4px;',
    'font:600 11px/1 -apple-system,BlinkMacSystemFont,"Hiragino Sans","Noto Sans JP","Yu Gothic UI",sans-serif;',
    'letter-spacing:.02em;color:#f4f7ee;background:rgba(28,44,30,.82);',
    'border:1px solid rgba(255,255,255,.22);border-radius:999px;padding:4px 9px;',
    'box-shadow:0 1px 6px rgba(0,0,0,.18);white-space:nowrap;user-select:none;-webkit-user-select:none;',
    'cursor:default}',
    '.lc-pill b{font-weight:700}',
    '.lc-pill[hidden]{display:none!important}',
    '.lc-dot{width:6px;height:6px;border-radius:50%;background:#59d16a;box-shadow:0 0 4px #59d16a;flex:0 0 auto}',
    '.lc-inline{margin-left:auto;flex:0 0 auto;transform:translateY(-1px)}',
    '.lc-off{margin-left:4px;padding-left:5px;border-left:1px solid rgba(255,255,255,.35);font-size:9.5px;font-weight:600;opacity:.8}',
    '.lc-fixed{position:fixed;right:9px;bottom:calc(env(safe-area-inset-bottom,0px) + var(--lc-bottom,12px));z-index:2147483000;pointer-events:auto}',
    '@media print{.lc-fixed,.lc-inline{display:none!important}}'
  ].join('');

  function injectStyle() {
    var st = document.createElement('style');
    st.id = 'lc-style';
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  function makePill() {
    var el = document.createElement('span');
    el.className = 'lc-pill';
    el.hidden = true;
    el.setAttribute('role', 'status');
    el.setAttribute('aria-live', 'polite');
    el.innerHTML = '<span class="lc-dot" aria-hidden="true"></span><span class="lc-label">閲覧中 <b>0</b>人</span>';
    el.title = 'いま同時に見ている人の数（長押しでこの端末をカウントから外す）';
    return el;
  }

  function setPill(el, n) {
    if (!canShow()) { el.hidden = true; return; }
    if (!el) return;
    var b = el.querySelector('b');
    if (b) b.textContent = String(n);
    var label = el.querySelector('.lc-label');
    var off = el.querySelector('.lc-off');
    if (selfExcluded) {
      // 自分を除外している端末では、状態がわかるように「自分は除外」を出す
      el.hidden = false;
      if (!off && label) {
        off = document.createElement('span');
        off.className = 'lc-off';
        off.textContent = '自分は除外';
        label.appendChild(off);
      }
    } else {
      if (off && off.parentNode) off.parentNode.removeChild(off);
      el.hidden = !(n > 0);
    }
  }

  // バッジの置き場所。戻りバーがあればその右端、なければ右下に固定表示。
  var pill = null;
  function mountPill() {
    pill = makePill();
    // 1) ページが用意した差し込み先（例：ゲームのヘッダー）
    var slot = document.querySelector('[data-lc-slot]');
    if (slot) {
      slot.appendChild(pill);
      pill.classList.add('lc-inline');
      return;
    }
    // 2) 図鑑の戻りバー右端
    var bar = document.querySelector('.shelfbar');
    if (bar) {
      bar.appendChild(pill);
      pill.classList.add('lc-inline');
      return;
    }
    // 3) 右下に固定表示
    var box = document.createElement('div');
    box.className = 'lc-fixed';
    box.appendChild(pill);
    document.body.appendChild(box);
    watchSlot();
  }

  // 後から差し込み先が現れたら（React アプリなど）そこへ移す
  function watchSlot() {
    if (!window.MutationObserver) return;
    var mo = new MutationObserver(function () {
      var slot = document.querySelector('[data-lc-slot]');
      if (!slot) return;
      mo.disconnect();
      var box = pill.parentNode;
      slot.appendChild(pill);
      pill.classList.add('lc-inline');
      if (box && box.classList && box.classList.contains('lc-fixed') && box.parentNode) {
        box.parentNode.removeChild(box);
      }
    });
    mo.observe(document.body, { childList: true, subtree: true });
    setTimeout(function () { try { mo.disconnect(); } catch (e) {} }, 60000);
  }

  /* ---------- 長押しで「自分を除外」を切り替え ---------- */
  var pressTimer = null;
  var spentPress = false;

  function bindToggle(el) {
    if (!el) return;
    // 長押しで文字選択・拡大が始まらないようにする（タップ操作は妨げない）
    el.style.userSelect = 'none';
    el.style.webkitUserSelect = 'none';
    el.style.touchAction = 'manipulation';
    el.style.cursor = 'default';
    if (!el.title) el.title = '長押しでこの端末をカウントから外す／戻す';
    el.addEventListener('pointerdown', function (ev) {
      if (ev.pointerType === 'mouse' && ev.button !== 0) return;
      if (pressTimer) clearTimeout(pressTimer);
      pressTimer = setTimeout(function () {
        pressTimer = null;
        spentPress = true;
        toggleSelf();
      }, 700);
    });
    ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (t) {
      el.addEventListener(t, function () {
        if (pressTimer) { clearTimeout(pressTimer); pressTimer = null; }
      });
    });
    el.addEventListener('click', function (ev) {
      // バッジ自体はリンクではないので、タップで戻りバーが開かないようにする
      ev.preventDefault();
      ev.stopPropagation();
      spentPress = false;
    }, true);
    el.addEventListener('contextmenu', function (ev) {
      // 長押しメニューが出ると切り替えが中断されるため抑止
      ev.preventDefault();
    });
  }

  function toast(msg) {
    var t = document.createElement('div');
    t.textContent = msg;
    t.style.cssText = 'position:fixed;left:50%;bottom:80px;transform:translateX(-50%);' +
      'max-width:88vw;background:rgba(24,36,26,.94);color:#f4f7ee;border-radius:10px;' +
      'padding:9px 14px;font:600 12.5px/1.5 -apple-system,BlinkMacSystemFont,"Hiragino Sans",' +
      '"Noto Sans JP",sans-serif;z-index:2147483001;box-shadow:0 6px 20px rgba(0,0,0,.3);text-align:center';
    document.body.appendChild(t);
    setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 2600);
  }

  /* ---------- 状態 ---------- */
  var ctx = {
    appId: APP_ID,
    sessionId: (Date.now().toString(36) + Math.random().toString(36).slice(2, 10)),
    db: null, sdk: null, myRef: null, unsubConn: null, hbTimer: null
  };

  var dailyCounted = false;
  function countDaily() {
    if (dailyCounted || !ctx.db || !ctx.sdk || !ctx.sdk.increment) return;
    dailyCounted = true;
    try {
      var day = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Tokyo', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
      ctx.sdk.set(ctx.sdk.ref(ctx.db, 'stats/' + day + '/' + ctx.appId), ctx.sdk.increment(1)).catch(function () {});
    } catch (e) {}
  }

  function startSelf() {
    if (!ctx.db || !ctx.sdk) return;
    countDaily();
    var s = ctx.sdk, db = ctx.db;
    stopSelfQuiet();
    ctx.myRef = s.ref(db, 'presence/' + ctx.appId + '/' + ctx.sessionId);
    var myRef = ctx.myRef;
    ctx.unsubConn = s.onValue(s.ref(db, '.info/connected'), function (snap) {
      if (snap.val() !== true) return;
      s.onDisconnect(myRef).remove().then(function () {
        return s.set(myRef, { t: s.serverTimestamp() });
      }).catch(function () {});
    });
    ctx.hbTimer = setInterval(function () {
      if (document.visibilityState === 'hidden') return;
      s.set(myRef, { t: s.serverTimestamp() }).catch(function () {});
    }, HEARTBEAT_MS);
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible' && ctx.myRef && shouldRegister()) {
        s.set(ctx.myRef, { t: s.serverTimestamp() }).catch(function () {});
      }
    });
  }

  function stopSelfQuiet() {
    if (ctx.hbTimer) { clearInterval(ctx.hbTimer); ctx.hbTimer = null; }
    if (ctx.unsubConn) { try { ctx.unsubConn(); } catch (e) {} ctx.unsubConn = null; }
    if (ctx.myRef && ctx.sdk) {
      try { ctx.sdk.set(ctx.myRef, null); } catch (e) {}
    }
    ctx.myRef = null;
  }

  // GA4（G-W3WQ7QD21B）側にも同じ意思を伝える。
  // ページを開いた時点の判定は各HTMLのGA4スニペットが行うので、ここでは読み込み済みの
  // タグからの送信をその場で止める／再開する。
  var GA_DISABLE_KEY = 'ga-disable-G-W3WQ7QD21B';
  function gaDisable(on) {
    try {
      if (on) window[GA_DISABLE_KEY] = true;
      else if (window[GA_DISABLE_KEY]) window[GA_DISABLE_KEY] = false;
    } catch (e) {}
  }

  function toggleSelf() {
    try {
      if (localStorage.getItem(EXCL_KEY) === '1') {
        localStorage.removeItem(EXCL_KEY);
        selfExcluded = false;
        gaDisable(false);
        if (ctx.db && ctx.sdk) startSelf();
        toast('この端末をカウントに戻しました');
      } else {
        localStorage.setItem(EXCL_KEY, '1');
        selfExcluded = true;
        gaDisable(true);
        stopSelfQuiet();
        toast('この端末はカウントから外しました（他の人の数は表示します）');
      }
    } catch (e) {
      toast('このブラウザでは切り替えできませんでした');
    }
  }

  /* ---------- 人数の数え方 ---------- */
  function countSessions(data) {
    if (!data || typeof data !== 'object') return 0;
    var n = 0, now = Date.now();
    for (var k in data) {
      if (!Object.prototype.hasOwnProperty.call(data, k)) continue;
      var v = data[k];
      if (!v || typeof v !== 'object') continue;   // 空 = 退出済み
      var t = (typeof v.t === 'number') ? v.t : null;
      if (t === null) n++;                          // 接続直後（サーバー時刻の反映待ち）
      else if (Math.abs(now - t) < STALE_MS) n++;
    }
    return n;
  }

  /* ---------- ポータル用：全体・アプリ別・グループ別 ---------- */
  var totalEl = null, appEls = [], groupEls = [];

  function setupPortalTargets() {
    totalEl = document.querySelector('[data-lc="total"]');
    appEls = Array.prototype.slice.call(document.querySelectorAll('[data-lc^="app"]'));
    groupEls = Array.prototype.slice.call(document.querySelectorAll('[data-lc="group"]'));
  }

  function pick(data, id) {
    if (!data || typeof data !== 'object') return 0;
    var own = Object.prototype.hasOwnProperty.call(data, id) ? data[id] : null;
    return countSessions(own);
  }

  function sumGroup(data, ids) {
    var n = 0;
    for (var i = 0; i < ids.length; i++) n += pick(data, ids[i]);
    return n;
  }

  function renderPortal(data) {
    if (!canShow()) {
      if (totalEl) totalEl.hidden = true;
      appEls.forEach(function (el) { el.hidden = true; });
      groupEls.forEach(function (el) { el.hidden = true; });
      return;
    }
    var total = 0;
    if (data && typeof data === 'object') {
      for (var k in data) {
        if (!Object.prototype.hasOwnProperty.call(data, k)) continue;
        total += countSessions(data[k]);
      }
    }
    if (totalEl) {
      // 0人のときも隠さず常に表示する（ポータルで「見られていない」と誤解されるため）
      totalEl.innerHTML = '<span class="lc-dot" aria-hidden="true"></span>いま全体で <b>' + total + '</b> 人が閲覧中' +
        (selfExcluded ? '<span class="lc-off">自分は除外</span>' : '');
      totalEl.hidden = false;
    }
    appEls.forEach(function (el) {
      var id = el.getAttribute('data-app') || el.getAttribute('data-lc-app');
      var n = pick(data, id);
      if (n > 0) {
        el.textContent = '🟢 いま ' + n + ' 人が閲覧中';
        el.hidden = false;
      } else {
        el.hidden = true;
      }
    });
    groupEls.forEach(function (el) {
      var n = sumGroup(data, ZUKAN_APPS);
      if (n > 0) {
        el.textContent = '🟢 いま ' + n + ' 人が閲覧中';
        el.hidden = false;
      } else {
        el.hidden = true;
      }
    });
  }

  /* ---------- 起動 ---------- */
  function boot() {
    injectStyle();
    setupPortalTargets();
    var isPortal = !!totalEl || appEls.length > 0 || groupEls.length > 0;
    if (!isPortal) {
      mountPill();
      bindToggle(pill);
    } else if (totalEl) {
      // ポータルの全体バッジも長押しで「自分を除外」を切り替えられるようにする
      bindToggle(totalEl);
    }

    Promise.all([import(APP_MOD), import(DB_MOD)]).then(function (mods) {
      var appMod = mods[0], dbMod = mods[1];
      var s = {
        initializeApp: appMod.initializeApp,
        getDatabase: dbMod.getDatabase,
        ref: dbMod.ref,
        set: dbMod.set,
        onValue: dbMod.onValue,
        onDisconnect: dbMod.onDisconnect,
        serverTimestamp: dbMod.serverTimestamp,
        increment: dbMod.increment
      };
      ctx.sdk = s;
      var app = s.initializeApp(CONFIG, 'live-count');
      ctx.db = s.getDatabase(app);

      if (shouldRegister()) startSelf();

      if (isPortal) {
        s.onValue(s.ref(ctx.db, 'presence'), function (snap) { renderPortal(snap.val()); });
      } else {
        s.onValue(s.ref(ctx.db, 'presence/' + ctx.appId), function (snap) {
          setPill(pill, countSessions(snap.val()));
        });
      }
    }).catch(function () {
      // 読み込めない環境では何も表示しない（ページの邪魔をしない）
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
