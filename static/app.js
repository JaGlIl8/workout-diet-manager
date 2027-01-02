const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];
// 每種運動的圖示文字和顏色，圓環和紀錄列表共用。ink 是疊在 color 上面的字色
const ACTIVITY_STYLE = {
  running: { char: "跑", color: "#1D9E75", ink: "#ffffff" },
  walking: { char: "走", color: "#5DCAA5", ink: "#04342C" },
  cycling: { char: "騎", color: "#378ADD", ink: "#ffffff" },
  swimming: { char: "游", color: "#85B7EB", ink: "#042C53" },
  weighted_squat: { char: "蹲", color: "#D85A30", ink: "#ffffff" },
  weighted_lunge: { char: "弓", color: "#F0997B", ink: "#4A1B0C" },
  deadlift: { char: "舉", color: "#BA7517", ink: "#ffffff" },
  bench_press: { char: "推", color: "#EF9F27", ink: "#412402" },
  squat: { char: "蹲", color: "#AFA9EC", ink: "#26215C" },
  lunge: { char: "弓", color: "#ED93B1", ink: "#4B1528" },
  push_up: { char: "伏", color: "#7F77DD", ink: "#ffffff" },
  pull_up: { char: "引", color: "#D4537E", ink: "#ffffff" },
  sit_up: { char: "仰", color: "#534AB7", ink: "#ffffff" },
  jump_rope: { char: "跳", color: "#639922", ink: "#ffffff" },
  plank: { char: "板", color: "#97C459", ink: "#173404" },
};
const FALLBACK_STYLE = { char: "運", color: "#888780", ink: "#ffffff" };
// 圓環畫太多圈會看不清楚，第 6 個目標開始改用長條
const MAX_RINGS = 5;
const SVG_NS = "http://www.w3.org/2000/svg";

const METRIC_GROUPS = [
  ["distance", "有氧（距離）"],
  ["volume", "負重訓練"],
  ["reps", "徒手訓練"],
  ["minutes", "計時"],
];

// 畫面需要的資料全部放這裡。改完 state 再呼叫 render()，畫面就會照著重畫
const state = {
  me: null,
  activities: [],
  activityById: {},
  today: null,
  thisWeek: null,
  // viewWeek 是使用者想看的週，dataWeek 是手上資料的週，兩個不同就代表還在讀取
  viewWeek: null,
  workouts: null,
  progress: null,
  goals: null,
  dataWeek: null,
  selectedWorkout: null,
  panel: null,
  nutrition: null,
  foodDay: null,
  selectedMeal: null,
  loading: false,
  loadError: null,
  tab: "workout",
};

// 每次讀取都給一個編號，用來判斷回來的是不是最新的那一次
let loadSeq = 0;

// s 是 "2026-12-23" 這種文字。不直接用 new Date(s)，因為它會當成 UTC，時區不同時可能差一天
function parseDate(s) {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
}

// d 是 Date 物件，轉回 "2026-12-23"
function toISO(d) {
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

// s 是日期文字，n 可以是負的
function addDays(s, n) {
  const d = parseDate(s);
  d.setDate(d.getDate() + n);
  return toISO(d);
}

// 回傳 s 那一週的週日，跟後端的 week_start 一樣
function weekStartOf(s) {
  const d = parseDate(s);
  d.setDate(d.getDate() - d.getDay());
  return toISO(d);
}

function shortDate(s) {
  const d = parseDate(s);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

function weekdayOf(s) {
  return WEEKDAYS[parseDate(s).getDay()];
}

function fmt(n) {
  return Number(n).toLocaleString("zh-TW", { maximumFractionDigits: 1 });
}

// 建立一個 HTML 元素。on 開頭的是事件，其他就是屬性，後面接著放子元素
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  appendAll(node, children);
  return node;
}

// null 和 false 會直接跳過，所以外面可以寫「條件 ? 元素 : null」
function appendAll(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

function add(node, ...children) {
  appendAll(node, children);
}

// 清空再放新的內容
function fill(node, ...children) {
  node.replaceChildren();
  appendAll(node, children);
}

// 跟後端溝通都走這裡。失敗就丟出 Error，message 是可以直接給使用者看的文字
async function api(method, path, body) {
  let res;
  try {
    res = await fetch(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("連線失敗，請重新整理頁面");
  }
  if (res.ok) return res.json();
  if (res.status === 401) throw Object.assign(new Error("登入已過期，請重新整理頁面"), { status: 401 });
  let message = res.status >= 500 ? "伺服器暫時無法處理，請稍後再試" : `發生錯誤（${res.status}）`;
  try {
    const data = await res.json();
    if (typeof data.detail === "string") message = data.detail;
    else if (Array.isArray(data.detail)) message = "有欄位的格式不正確，請檢查數字";
  } catch {}
  throw Object.assign(new Error(message), { status: res.status });
}

// 包住「儲存」這種動作：還沒做完之前再按一次會直接忽略，避免連按兩下新增兩筆
function once(action) {
  let running = false;
  return async (e) => {
    if (running) return;
    running = true;
    const button = e.currentTarget;
    button.disabled = true;
    try {
      await action();
    } finally {
      running = false;
      button.disabled = false;
    }
  };
}

function toast(message) {
  const node = document.getElementById("toast");
  node.textContent = message;
  node.hidden = false;
  // 前一則還沒消失就跳新的，要重新計時
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { node.hidden = true; }, 2800);
}

function editableFrom() {
  return addDays(state.thisWeek, -7);
}

// 日期文字的格式固定，可以直接比大小
function canEditViewWeek() {
  return state.viewWeek >= editableFrom();
}

function metricOf(activityId) {
  const activity = state.activityById[activityId];
  return activity ? activity.metric : null;
}

function unitOf(metric) {
  return { distance: "km", volume: "kg", reps: "下", minutes: "分鐘" }[metric] || "";
}

// w 是一筆運動紀錄。算法要跟後端 progress.py 的 SQL 一樣
function amountOf(metric, w) {
  const n = (v) => Number(v) || 0;
  if (metric === "distance") return n(w.distance_km);
  if (metric === "minutes") return n(w.minutes);
  if (metric === "reps") return n(w.sets) * n(w.reps);
  if (metric === "volume") return n(w.weight_kg) * n(w.sets) * n(w.reps);
  return 0;
}

function styleOf(activityId) {
  const activity = state.activityById[activityId];
  return (activity && ACTIVITY_STYLE[activity.code]) || FALLBACK_STYLE;
}

function icon(activityId, size = 36) {
  const st = styleOf(activityId);
  return el("span", {
    class: "ico",
    style: `width:${size}px;height:${size}px;background:${st.color};color:${st.ink};font-size:${Math.round(size * 0.45)}px`,
    "aria-hidden": "true",
  }, st.char);
}

function detailOf(w) {
  const parts = [];
  if (w.distance_km) parts.push(`${fmt(w.distance_km)} km`);
  if (w.weight_kg && w.sets && w.reps) parts.push(`${fmt(w.weight_kg)}kg × ${w.sets} × ${w.reps}`);
  else if (w.sets && w.reps) parts.push(`${w.sets} 組 × ${w.reps} 下`);
  if (w.minutes) parts.push(`${w.minutes} 分鐘`);
  if (w.note) parts.push(w.note);
  return parts.join(" · ");
}

async function fetchWeek(week) {
  const data = await api("GET", week ? `/week?week=${week}` : "/week");
  return {
    workouts: data.workouts,
    progress: data.progress,
    goals: data.goals,
    today: data.today,
    thisWeek: data.this_week,
    viewWeek: data.week_start,
    dataWeek: data.week_start,
  };
}

async function refresh() {
  const seq = ++loadSeq;
  state.loading = true;
  state.loadError = null;
  render();
  try {
    const data = await fetchWeek(state.viewWeek);
    // 等資料的時候使用者又換了一週，這次的結果就不要了
    if (seq !== loadSeq) return;
    if (data.dataWeek !== state.dataWeek) state.selectedWorkout = null;
    Object.assign(state, data, { loading: false, nutrition: null });
    // 換週之後飲食的資料也要重抓
    nutritionFor = null;
    if (!state.foodDay || weekStartOf(state.foodDay) !== state.viewWeek) {
      state.foodDay = defaultFoodDay();
      state.selectedMeal = null;
    }
  } catch (e) {
    if (seq !== loadSeq) return;
    state.loading = false;
    state.loadError = e.message;
  }
  render();
}

function changeWeek(days) {
  state.panel = null;
  state.viewWeek = addDays(state.viewWeek, days);
  refresh();
}

// 標題、分頁這些不會變的部分只建立一次，之後 render() 只換中間的內容
let shell = null;
const PROVIDER_LABEL = { aad: "Microsoft", google: "Google", dev: "本機開發" };

function buildShell() {
  const tabButton = (key, label) => el("button", {
    type: "button",
    "data-tab": key,
    onclick: () => switchTab(key),
  }, label);
  shell = {
    week: el("div"),
    tabs: el("div", { class: "tabs" }, tabButton("workout", "運動"), tabButton("food", "飲食")),
    body: el("div"),
  };
  const provider = PROVIDER_LABEL[state.me.provider] || state.me.provider;
  fill(document.getElementById("app"),
    el("header", { class: "app-header" },
      el("h1", { text: "健身飲食紀錄" }),
      el("div", { class: "user-box" },
        el("span", { class: "user-name", title: `${provider} 帳號`, text: state.me.display_name || `${provider} 帳號` }),
        el("a", { href: "/.auth/logout?post_logout_redirect_uri=/", text: "登出" }))),
    shell.week,
    shell.tabs,
    shell.body,
    privacyLink());
}

function switchTab(key) {
  if (state.tab === key) return;
  state.tab = key;
  state.panel = null;
  render();
}

// 依照 state 把畫面重畫一次
function render() {
  if (!shell) buildShell();
  fill(shell.week, renderWeekBar());
  shell.tabs.querySelectorAll("[data-tab]").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === state.tab);
  });
  fill(shell.body, renderBody());
}

function renderBody() {
  const ready = state.dataWeek === state.viewWeek;
  if (!ready && state.loadError) {
    return el("section", { class: "card" },
      el("p", { class: "danger", text: state.loadError }),
      el("button", { onclick: refresh }, "重試"));
  }
  if (!ready) {
    return el("section", { class: "card" }, el("p", { class: "muted", text: "讀取中…" }));
  }
  const content = state.tab === "workout"
    ? [renderProgress(), renderRecords()]
    : [renderFood()];
  const wrapper = el("div", { class: state.loading ? "is-loading" : "" }, content);
  // 要等新元素放進頁面後才找得到，所以晚一點再套用選取效果
  queueMicrotask(() => (state.tab === "food" ? applyMealSelection(false) : applySelection(false)));
  return wrapper;
}

function renderWeekBar() {
  const isThisWeek = state.viewWeek === state.thisWeek;
  let sub = "只能查看";
  if (state.dataWeek !== state.viewWeek) sub = "讀取中…";
  else if (isThisWeek) sub = `本週 · 還剩 ${state.progress.days_left} 天`;
  else if (state.viewWeek === editableFrom()) sub = "上週 · 還可以補記";
  return el("div", { class: "week-bar" },
    el("button", { class: "icon-btn", "aria-label": "上一週", onclick: () => changeWeek(-7) }, "‹"),
    el("div", { class: "week-label" },
      el("div", { class: "week-range", text: `${shortDate(state.viewWeek)} – ${shortDate(addDays(state.viewWeek, 6))}` }),
      el("div", { class: "muted small", text: sub })),
    el("button", { class: "icon-btn", "aria-label": "下一週", disabled: isThisWeek, onclick: () => changeWeek(7) }, "›"));
}

// SVG 元素要用 createElementNS 建立，用 el() 做出來的不會顯示
function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

// 再點一次同一筆就是取消選取
function selectWorkout(id, scroll) {
  state.selectedWorkout = state.selectedWorkout === id ? null : id;
  applySelection(scroll);
}

// 點圓環或點列表，兩邊會一起亮。圓環中間的字也跟著換
function applySelection(scroll) {
  const sel = state.selectedWorkout;
  document.querySelectorAll("[data-workout]").forEach((node) => {
    const match = Number(node.dataset.workout) === sel;
    if (node.classList.contains("seg")) node.style.opacity = sel === null || match ? 1 : 0.22;
    else node.classList.toggle("sel", match);
    if (match && scroll && !node.classList.contains("seg")) node.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
  const center = document.getElementById("ring-center");
  if (!center) return;
  const w = state.workouts.workouts.find((x) => x.id === sel);
  if (w) {
    const metric = metricOf(w.activity_id);
    center.replaceChildren(
      el("div", { class: "ring-big", text: `${fmt(amountOf(metric, w))}` }),
      el("div", { class: "muted small", text: `${unitOf(metric)} · ${w.activity_name}` }));
  } else {
    const goals = state.progress.goals.slice(0, MAX_RINGS);
    const achieved = goals.filter((g) => g.achieved).length;
    center.replaceChildren(
      el("div", { class: "ring-big", text: `${achieved}/${goals.length}` }),
      el("div", { class: "muted small", text: "目標達成" }));
  }
}

// 每個目標一圈，最外圈是第一個。圈上每一段是一筆紀錄，方便看出是哪次運動貢獻的
function renderRings(goals) {
  const size = 220;
  const c = size / 2;
  const outer = 100;
  const gap = 5;
  // 目標越多圈就越細，中間留 38 放文字
  const width = Math.min(18, (outer - 38) / goals.length - gap);
  const root = svg("svg", { viewBox: `0 0 ${size} ${size}`, class: "rings", role: "img", "aria-label": "本週目標圓環" });

  goals.forEach((g, i) => {
    const r = outer - width / 2 - i * (width + gap);
    const circumference = 2 * Math.PI * r;
    root.append(svg("circle", { cx: c, cy: c, r, fill: "none", stroke: "var(--card-2)", "stroke-width": width }));

    const records = state.workouts.workouts
      .filter((w) => w.activity_id === g.activity_id)
      .map((w) => ({ w, amount: amountOf(g.metric, w) }))
      .filter((x) => x.amount > 0);
    const segGap = records.length > 1 ? 2 : 0;
    let start = 0;
    for (const { w, amount } of records) {
      const room = circumference - start;
      // 這一圈已經滿了，超過目標的部分不再往下畫
      if (room <= 1) break;
      const length = Math.min((amount / g.target) * circumference, room);
      const visible = Math.max(length - segGap, 1);
      const seg = svg("circle", {
        cx: c, cy: c, r, fill: "none",
        stroke: styleOf(g.activity_id).color,
        "stroke-width": width,
        // 畫一段弧：dasharray 決定多長，dashoffset 決定從哪裡開始
        "stroke-dasharray": `${visible} ${circumference}`,
        "stroke-dashoffset": -start,
        // SVG 的圓從右邊開始畫，轉 -90 度才會從正上方開始
        transform: `rotate(-90 ${c} ${c})`,
        class: "seg",
        "data-workout": w.id,
      });
      seg.addEventListener("click", () => selectWorkout(w.id, true));
      root.append(seg);
      start += length;
    }
  });
  return root;
}

function renderProgress() {
  const p = state.progress;
  const card = el("section", { class: "card" });

  if (p.goals.length === 0) {
    add(card, 
      el("p", { class: "muted", text: "這週沒有設定目標。" }),
      actionButtons(),
      renderPanelSlot());
    return card;
  }

  const ringGoals = p.goals.slice(0, MAX_RINGS);
  const extraGoals = p.goals.slice(MAX_RINGS);

  add(card, 
    el("div", { class: "rings-wrap" },
      renderRings(ringGoals),
      el("div", { id: "ring-center", class: "ring-center" })),
    p.all_achieved ? el("div", { class: "banner", text: "這週的目標全部達成了 🎉" }) : null,
    el("div", { class: "legend" },
      ringGoals.map((g) => el("div", {
        class: canEditViewWeek() ? "legend-row clickable" : "legend-row",
        onclick: canEditViewWeek() ? () => openWorkoutForm(null, g.activity_id) : null,
      },
        icon(g.activity_id, 22),
        el("span", { class: "legend-name", text: g.activity_name }),
        el("span", { class: g.achieved ? "small success" : "small muted",
          text: `${fmt(g.done)} / ${fmt(g.target)} ${g.unit} · ${g.percent}%` }),
        canEditViewWeek() ? el("span", { class: "legend-add", text: "＋" }) : null))),
    extraGoals.map((g) => el("div", { class: "goal" },
      el("div", { class: "goal-top" },
        el("span", {}, icon(g.activity_id, 22), ` ${g.activity_name}`),
        el("span", { class: "muted small", text: `${fmt(g.done)} / ${fmt(g.target)} ${g.unit}` })),
      el("div", { class: "bar" },
        el("div", { style: `width:${Math.min(g.percent, 100)}%;background:${styleOf(g.activity_id).color}` })))),
    actionButtons(),
    renderPanelSlot(),
  );
  return card;
}

function actionButtons() {
  const button = (kind, label) => el("button", {
    type: "button",
    "data-panel-btn": kind,
    class: panelKey(state.panel) === kind ? "toggle active" : "toggle",
    onclick: () => togglePanel(kind),
  }, label);
  return el("div", { class: "row-buttons" },
    canEditViewWeek() ? button("workout", "＋ 新增紀錄") : null,
    button("goals", "管理目標"));
}

function renderRecords() {
  const list = state.workouts.workouts;
  const card = el("section", { class: "card" },
    el("div", { class: "section-head" }, el("h2", { text: "這週的紀錄" })));

  if (list.length === 0) {
    add(card, el("p", { class: "muted", text: "這週還沒有紀錄。" }));
    return card;
  }

  const byDay = {};
  for (const w of list) (byDay[w.logged_on] ||= []).push(w);
  for (const day of Object.keys(byDay).sort().reverse()) {
    add(card, el("div", { class: "day-title", text: `${shortDate(day)}（${weekdayOf(day)}）` }));
    for (const w of byDay[day]) {
      add(card, el("div", { class: "record", "data-workout": w.id, onclick: () => selectWorkout(w.id, false) },
        icon(w.activity_id),
        el("div", { class: "record-text" },
          el("div", { text: w.activity_name }),
          el("div", { class: "muted small", text: detailOf(w) })),
        w.editable ? el("button", {
          class: "edit-btn",
          // 不擋的話，點「編輯」也會算成點了這一列
          onclick: (e) => { e.stopPropagation(); openWorkoutForm(w); },
        }, "編輯") : null));
    }
  }

  const goalIds = new Set(state.progress.goals.map((g) => g.activity_id));
  const others = state.progress.without_goal.filter((x) => !goalIds.has(x.activity_id));
  if (others.length > 0) {
    add(card, el("p", { class: "muted small", style: "margin-top:10px",
      text: `沒有目標的項目：${others.map((x) => `${x.activity_name} ${fmt(x.done)} ${x.unit}`).join("、")}` }));
  }
  return card;
}

let nutritionSeq = 0;
// 目前已經讀取（或正在讀取）哪一天的飲食資料，避免重複抓
let nutritionFor = null;

function defaultFoodDay() {
  return state.viewWeek === state.thisWeek ? state.today : addDays(state.viewWeek, 6);
}

function ensureNutrition() {
  if (nutritionFor === state.foodDay) return;
  loadNutrition();
}

async function loadNutrition() {
  const seq = ++nutritionSeq;
  const day = state.foodDay;
  nutritionFor = day;
  let result;
  try {
    const [profile, dayData, meals] = await Promise.all([
      api("GET", "/profile"),
      api("GET", `/nutrition/day?day=${day}`),
      api("GET", `/meals?day=${day}`),
    ]);
    result = { profile, day: dayData, meals, forDay: day };
  } catch (e) {
    result = { error: e.message, forDay: day };
  }
  if (seq !== nutritionSeq) return;
  state.nutrition = result;
  if (state.tab === "food") render();
}

// 存檔之後呼叫：先收起表單，再重新抓資料
async function reloadNutrition(message) {
  closePanel();
  await wait(PANEL_MS);
  const loading = loadNutrition();
  if (state.nutrition && !state.nutrition.error) {
    state.nutrition = { ...state.nutrition, forDay: null };
    render();
  }
  await loading;
  if (message) toast(message);
}

const OBJECTIVES = [["lose", "減重"], ["maintain", "維持"], ["gain", "增肌"]];

function segmentedChoice(options, value, onpick) {
  return el("div", { class: "segmented" },
    options.map(([key, label]) => el("button", {
      type: "button",
      class: key === value ? "active" : "",
      onclick: () => onpick(key),
    }, label)));
}

// n 裡面有 profile、day（營養目標）、meals（吃了什麼），由 loadNutrition 放進來
function renderFood() {
  const n = state.nutrition;
  if (!n || (n.error && n.forDay !== state.foodDay)) {
    ensureNutrition();
    return el("section", { class: "card" }, el("p", { class: "muted", text: "讀取中…" }));
  }
  if (n.error) {
    return el("section", { class: "card" },
      el("p", { class: "danger", text: n.error }),
      el("button", { onclick: () => { nutritionFor = null; state.nutrition = null; render(); } }, "重試"));
  }
  if (!n.profile) {
    return el("section", { class: "card" },
      el("h2", { text: "先建立你的基本資料" }),
      el("p", { class: "muted small", text: "用來計算每天的熱量和營養素目標，之後隨時可以修改。" }),
      buildProfileForm(true));
  }
  // 換了日期但新資料還沒回來，先把舊的變淡，不要整個閃掉
  const stale = n.forDay !== state.foodDay;
  if (stale) ensureNutrition();
  return el("div", { class: stale ? "is-loading" : "" },
    renderIntakeCard(n),
    renderMealList(n),
    renderTargetsCard(n));
}

const FOOD_RINGS = [
  { key: "calories", label: "熱量", unit: "kcal", color: "#EF9F27" },
  { key: "protein_g", label: "蛋白質", unit: "g", color: "#D4537E" },
  { key: "carbs_g", label: "碳水", unit: "g", color: "#378ADD" },
  { key: "fat_g", label: "脂肪", unit: "g", color: "#5DCAA5" },
];

function dayLabel(day) {
  return day === state.today ? "今天" : `${shortDate(day)}（${weekdayOf(day)}）`;
}

function pickFoodDay(day) {
  if (day === state.foodDay) return;
  closePanel();
  state.selectedMeal = null;
  state.foodDay = day;
  render();
}

function foodDayPicker() {
  return el("div", { class: "days" },
    [0, 1, 2, 3, 4, 5, 6].map((i) => {
      const day = addDays(state.viewWeek, i);
      return el("button", {
        type: "button",
        class: day === state.foodDay ? "active" : "",
        disabled: day > state.today,
        onclick: () => pickFoodDay(day),
      }, WEEKDAYS[i], el("small", { text: shortDate(day) }));
    }));
}

function renderFoodRings(meals, target) {
  const size = 220;
  const c = size / 2;
  const outer = 100;
  const gap = 5;
  const width = Math.min(18, (outer - 38) / FOOD_RINGS.length - gap);
  const root = svg("svg", { viewBox: `0 0 ${size} ${size}`, class: "rings", role: "img", "aria-label": "這天的營養攝取圓環" });

  FOOD_RINGS.forEach((ring, i) => {
    const r = outer - width / 2 - i * (width + gap);
    const circumference = 2 * Math.PI * r;
    root.append(svg("circle", { cx: c, cy: c, r, fill: "none", stroke: "var(--card-2)", "stroke-width": width }));
    const goal = target[ring.key];
    if (!(goal > 0)) return;

    const parts = meals
      .map((m) => ({ id: m.id, value: m.totals[ring.key] || 0 }))
      .filter((part) => part.value > 0);

    // 從最晚新增的那餐開始分配，直到圈滿為止，所以剛吃的一定看得到
    const shares = new Map();
    let room = 1;
    for (const part of [...parts].sort((a, b) => b.id - a.id)) {
      // 小數相減會留下一點點誤差，不能直接跟 0 比
      if (room < 0.001) break;
      const share = Math.min(part.value / goal, room);
      shares.set(part.id, share);
      room -= share;
    }
    const segGap = shares.size > 1 ? 2 : 0;

    const arc = (id, from, to) => {
      const seg = svg("circle", {
        cx: c, cy: c, r, fill: "none",
        stroke: ring.color,
        "stroke-width": width,
        "stroke-dasharray": `${Math.max((to - from) * circumference - segGap, 1)} ${circumference}`,
        "stroke-dashoffset": -from * circumference,
        transform: `rotate(-90 ${c} ${c})`,
        class: "seg",
        "data-meal": id,
      });
      seg.addEventListener("click", () => selectMeal(id, true));
      return seg;
    };

    let from = 0;
    for (const part of parts) {
      const share = shares.get(part.id);
      if (!share) continue;
      root.append(arc(part.id, from, from + share));
      from += share;
    }
  });
  return root;
}

function foodLegend(totals, target) {
  return el("div", { class: "legend" },
    FOOD_RINGS.map((ring) => {
      const eaten = totals[ring.key];
      const goal = target[ring.key];
      const percent = goal > 0 ? Math.round((eaten / goal) * 100) : 0;
      return el("div", { class: "legend-row" },
        el("span", { class: "dot", style: `background:${ring.color}` }),
        el("span", { class: "legend-name", text: ring.label }),
        el("span", { class: percent > 100 ? "small over" : "small muted",
          text: `${fmt(eaten)} / ${fmt(goal)} ${ring.unit} · ${percent}%` }));
    }));
}

function foodExtras(totals, target) {
  return el("div", { class: "food-extras small muted" },
    el("span", { text: `糖 ${fmt(totals.sugar_g)} g` }),
    el("span", { text: `膳食纖維 ${fmt(totals.fiber_g)} / ${fmt(target.fiber_g)} g` }),
    el("span", { class: totals.sodium_mg > target.sodium_mg ? "danger" : "",
      text: `鈉 ${fmt(totals.sodium_mg)} / ${fmt(target.sodium_mg)} mg` }));
}

function renderIntakeCard(n) {
  const target = n.day.day;
  const totals = n.meals.totals;
  const card = el("section", { class: "card" }, foodDayPicker());
  if (target) {
    add(card,
      el("div", { class: "rings-wrap" },
        renderFoodRings(n.meals.meals, target),
        el("div", { id: "food-center", class: "ring-center" })),
      foodLegend(totals, target),
      foodExtras(totals, target));
  } else {
    add(card,
      el("p", { class: "small", text: `${dayLabel(n.forDay)}吃了 ${fmt(totals.calories)} kcal` }),
      el("p", { class: "muted small", text: "記錄體重後，就能看到吃了目標的多少。" }));
  }
  if (n.meals.editable) {
    add(card, el("div", { class: "row-buttons" },
      el("button", {
        type: "button",
        "data-panel-btn": "meal",
        class: panelKey(state.panel) === "meal" ? "toggle active" : "toggle",
        onclick: () => togglePanel("meal"),
      }, "＋ 新增飲食")));
  }
  add(card, renderPanelSlot(["meal"]));
  return card;
}

function selectMeal(id, scroll) {
  state.selectedMeal = state.selectedMeal === id ? null : id;
  applyMealSelection(scroll);
}

function applyMealSelection(scroll) {
  const sel = state.selectedMeal;
  document.querySelectorAll("[data-meal]").forEach((node) => {
    const match = Number(node.dataset.meal) === sel;
    if (node.classList.contains("seg")) node.style.opacity = sel === null || match ? 1 : 0.22;
    else node.classList.toggle("sel", match);
    if (match && scroll && !node.classList.contains("seg")) node.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });
  const center = document.getElementById("food-center");
  const n = state.nutrition;
  if (!center || !n || !n.meals || !n.day.day) return;
  const meal = n.meals.meals.find((m) => m.id === sel);
  if (meal) {
    center.replaceChildren(
      el("div", { class: "ring-big", text: fmt(meal.totals.calories) }),
      el("div", { class: "muted small", text: `kcal · ${meal.eaten_at} 這一餐` }));
  } else {
    center.replaceChildren(
      el("div", { class: "ring-big", text: fmt(n.meals.totals.calories) }),
      el("div", { class: "muted small", text: `/ ${fmt(n.day.day.calories)} kcal` }));
  }
}

function renderMealList(n) {
  const meals = n.meals.meals;
  const card = el("section", { class: "card" },
    el("div", { class: "section-head" }, el("h2", { text: `${dayLabel(n.forDay)}吃了什麼` })));
  if (meals.length === 0) {
    add(card, el("p", { class: "muted", text: "還沒有紀錄。" }));
    return card;
  }
  for (const m of meals) {
    add(card, el("div", { class: "record", "data-meal": m.id, onclick: () => selectMeal(m.id, false) },
      el("div", { class: "meal-time", text: m.eaten_at || "—" }),
      el("div", { class: "record-text" },
        el("div", {},
          el("strong", { text: `${fmt(m.totals.calories)} kcal` }),
          el("span", { class: "muted small",
            text: ` · 蛋白質 ${fmt(m.totals.protein_g)} · 碳水 ${fmt(m.totals.carbs_g)} · 脂肪 ${fmt(m.totals.fat_g)} g` }),
          SOURCE_LABEL[m.source] ? el("span", { class: "tag muted source-tag", text: SOURCE_LABEL[m.source] }) : null),
        el("div", { class: "muted small",
          text: m.items.map((i) => (i.portion_desc ? `${i.food_name} ${i.portion_desc}` : i.food_name)).join("、") })),
      n.meals.editable ? el("button", {
        class: "edit-btn",
        onclick: (e) => { e.stopPropagation(); openPanel({ kind: "meal", existing: m }); },
      }, "編輯") : null));
  }
  return card;
}

function renderTargetsCard(n) {
  const d = n.day;
  const targetSlot = () => renderPanelSlot(["profile", "weight", "manual"]);
  if (d.missing === "weight") {
    return el("section", { class: "card" },
      el("p", { class: "muted", text: "還沒有體重紀錄，記錄一次就能計算營養目標。" }),
      foodButtons(),
      targetSlot());
  }

  const t = d.day;
  const row = (label, value, unit, extra, ref = "1") => el("div", { class: "nutrient-row" },
    el("span", {}, label, el("sup", { text: ref })),
    el("span", {}, el("strong", { text: fmt(value) }), ` ${unit}`, extra ? el("span", { class: "muted small", text: ` ${extra}` }) : null));

  return el("section", { class: "card" },
    el("div", { class: "section-head" },
      el("h2", { text: `${dayLabel(n.forDay)}的營養目標` }),
      el("span", { class: d.source === "manual" ? "tag" : "tag muted", text: d.source === "manual" ? "自訂目標" : "公式計算" })),
    el("div", { class: "kcal-big" }, el("strong", { text: fmt(t.calories) }), " kcal", el("sup", { text: d.source === "manual" ? "" : "1,3" })),
    d.exercise.kcal > 0 ? el("p", { class: "muted small",
      text: `含這天運動的 +${fmt(d.exercise.kcal)} kcal（${d.exercise.items.map((i) => `${i.activity_name} ${i.minutes} 分鐘`).join("、")}${d.exercise.estimated ? "，部分時間為估算" : ""}）` }) : null,
    row("蛋白質", t.protein_g, "g", null, "2"),
    row("碳水化合物", t.carbs_g, "g"),
    row("脂肪", t.fat_g, "g"),
    row("膳食纖維", t.fiber_g, "g"),
    row("鈉", t.sodium_mg, "mg", "以下"),
    d.breakdown ? renderBreakdown(d.breakdown) : null,
    foodButtons(),
    targetSlot(),
    renderFootnotes(d.source === "manual"));
}

const MEAL_MAIN_FIELDS = [["protein_g", "蛋白質 g"], ["fat_g", "脂肪 g"], ["carbs_g", "碳水 g"], ["sugar_g", "糖 g"]];
const MEAL_MORE_FIELDS = [["fiber_g", "纖維 g", "0.1", "decimal"], ["sodium_mg", "鈉 mg", "1", "numeric"]];
const MAX_MEAL_ITEMS = 20;

function nowHHMM() {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

// 跟後端的 kcal_from_macros 一樣：蛋白質 4、脂肪 9、碳水 4
function macroKcal(item) {
  if (item.protein_g === null && item.fat_g === null && item.carbs_g === null) return null;
  return Math.round((item.protein_g || 0) * 4 + (item.fat_g || 0) * 9 + (item.carbs_g || 0) * 4);
}

function itemKcal(item) {
  return item.calories !== null ? item.calories : macroKcal(item);
}

function blankMealItem() {
  return {
    food_name: "", portion_desc: "", calories: null,
    protein_g: null, fat_g: null, carbs_g: null, sugar_g: null, fiber_g: null, sodium_mg: null,
    confidence: null, more: false,
  };
}

const MEAL_NUTRIENTS = ["calories", "protein_g", "fat_g", "carbs_g", "sugar_g", "fiber_g", "sodium_mg"];
const WHOLE_NUMBER_FIELDS = new Set(["calories", "sodium_mg"]);
const CONFIDENCE_LABEL = { high: "高", medium: "中", low: "低" };
const AI_IMAGE_SIZE = { photo: 1024, label: 1600 };
const SOURCE_LABEL = { photo: "拍照估計", label: "營養標示" };

function isBlankMealItem(item) {
  return !item.food_name.trim() && !item.portion_desc.trim() && MEAL_NUTRIENTS.every((key) => item[key] === null);
}

// 叫出選照片的視窗。使用者選好之後才會有結果，所以包成 Promise
function pickImage() {
  return new Promise((resolve) => {
    const input = el("input", { type: "file", accept: "image/*" });
    input.addEventListener("change", () => resolve(input.files[0] || null));
    input.click();
  });
}

// 先在手機上縮小再上傳，比較快，也比較省 AI 的費用
async function shrinkImage(file, maxSide) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    throw new Error("這張照片的格式無法讀取，請換一張，或改用截圖");
  }
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", 0.85);
}

// 把 AI 回傳的一項變成表單用的格式。營養標示要記住「每份」的數字，之後改份數才能重算
function aiItem(raw, kind) {
  const item = { ...blankMealItem(), ...raw, portion_desc: raw.portion_desc || "" };
  item.more = Boolean(item.portion_desc || item.fiber_g !== null || item.sodium_mg !== null);
  if (kind === "label") {
    item.base = Object.fromEntries(MEAL_NUTRIENTS.map((key) => [key, raw[key]]));
    item.basePortion = item.portion_desc;
    item.servings = 1;
  }
  return item;
}

// 永遠從每份的數字重新乘，不要拿乘過的再乘
function applyServings(item, servings) {
  item.servings = servings;
  for (const key of MEAL_NUTRIENTS) {
    const value = item.base[key];
    if (value === null) item[key] = null;
    else if (WHOLE_NUMBER_FIELDS.has(key)) item[key] = Math.round(value * servings);
    else item[key] = Math.round(value * servings * 10) / 10;
  }
  item.portion_desc = (servings === 1 ? item.basePortion : `${item.basePortion} × ${servings}`).slice(0, 50);
}

// existing 有值就是編輯那一餐，沒有就是新增
function buildMealForm(existing) {
  const n = state.nutrition;
  const day = n.forDay;
  const form = {
    eaten_at: existing ? existing.eaten_at : (day === state.today ? nowHHMM() : "12:00"),
    source: existing ? existing.source : "manual",
    items: existing
      ? existing.items.map((i) => ({
          ...i,
          portion_desc: i.portion_desc || "",
          more: Boolean(i.portion_desc || i.fiber_g !== null || i.sodium_mg !== null),
        }))
      : [blankMealItem()],
  };
  const box = el("div", { class: "form-box" });
  const preview = el("div", { class: "hint" });
  const error = el("div", { class: "error" });
  // 正在辨識哪一種（photo 或 label），null 代表沒有在跑
  let aiBusy = null;
  let aiMessage = "";

  function aiSection() {
    const ai = state.me.ai;
    if (!ai || ai.limit <= 0) return null;
    const left = Math.max(ai.limit - ai.used, 0);
    const button = (kind, label) => el("button", {
      type: "button",
      class: "toggle",
      disabled: aiBusy !== null || left === 0,
      onclick: () => analyze(kind),
    }, aiBusy === kind ? "辨識中…" : label);
    return el("div", { class: "ai-box" },
      el("div", { class: "row-buttons" }, button("photo", "拍餐點"), button("label", "拍營養標示")),
      aiMessage ? el("div", { class: "small ai-message", text: aiMessage }) : null,
      el("div", { class: "muted small", text: left === 0
        ? "今天的 AI 辨識次數已經用完了"
        : `AI 會幫你填表，儲存前請確認數字。今天還能用 ${left} 次` }));
  }

  async function analyze(kind) {
    const file = await pickImage();
    if (!file) return;
    error.textContent = "";
    aiMessage = "";
    aiBusy = kind;
    draw();
    try {
      const image = await shrinkImage(file, AI_IMAGE_SIZE[kind]);
      const result = await api("POST", "/meals/analyze", { kind, image });
      state.me.ai = result.ai;
      if (result.items.length === 0) {
        aiMessage = result.note || "照片裡找不到可以辨識的內容，請換一張試試";
      } else {
        const added = result.items.map((raw) => aiItem(raw, kind));
        // 還沒填的空白項目就丟掉，已經填的留著
        const kept = form.items.filter((item) => !isBlankMealItem(item));
        form.items = [...kept, ...added].slice(0, MAX_MEAL_ITEMS);
        form.source = kind;
        aiMessage = `AI 填入了 ${added.length} 項。${result.note}`;
      }
    } catch (e) {
      if (e.status === 429 && state.me.ai) state.me.ai.used = state.me.ai.limit;
      error.textContent = e.message;
    } finally {
      aiBusy = null;
      draw();
    }
  }

  function updatePreview() {
    const kcal = form.items.reduce((sum, i) => sum + (itemKcal(i) || 0), 0);
    let text = `這一餐 ${fmt(kcal)} kcal`;
    const target = n.day.day;
    if (target) {
      const after = n.meals.totals.calories - (existing ? existing.totals.calories : 0) + kcal;
      text += `，儲存後${dayLabel(day)}共 ${fmt(after)} / ${fmt(target.calories)} kcal（${Math.round((after / target.calories) * 100)}%）`;
    }
    preview.textContent = text;
  }

  function textField(label, value, maxlength, placeholder, oninput) {
    return el("label", { class: "field" },
      el("span", { text: label }),
      el("input", { type: "text", maxlength, placeholder, value, oninput: (e) => oninput(e.target.value) }));
  }

  function itemEditor(item, index) {
    let kcalInput = null;
    let servingsField = null;
    const updateKcalHint = () => {
      const kcal = macroKcal(item);
      kcalInput.placeholder = kcal === null ? "自動計算" : `約 ${kcal}`;
    };
    const set = (key) => (v) => {
      item[key] = v;
      // 手動改過數字，就不能再用份數重算，不然會把使用者改的蓋掉
      if (item.base && MEAL_NUTRIENTS.includes(key)) {
        item.base = null;
        if (servingsField) servingsField.hidden = true;
      }
      updateKcalHint();
      updatePreview();
    };
    const kcalField = numberField("熱量 kcal", item.calories, set("calories"));
    kcalInput = kcalField.querySelector("input");
    updateKcalHint();
    if (item.base) {
      servingsField = el("div", { class: "servings" },
        el("label", { class: "field" },
          el("span", { text: "吃了幾份" }),
          el("input", {
            type: "number", min: "0.1", step: "0.1", inputmode: "decimal",
            value: item.servings,
            // 用 onchange 不用 oninput，因為 draw() 會重建輸入框，打到一半游標會跳掉
            onchange: (e) => {
              const servings = Number(e.target.value);
              if (!(servings > 0)) {
                e.target.value = item.servings;
                return;
              }
              applyServings(item, servings);
              draw();
            },
          })),
        el("p", { class: "muted small", text: "數字是標示上的每份 × 份數，改份數會重新計算" }));
    }
    return el("div", { class: "meal-item-form" },
      el("div", { class: "meal-item-head" },
        el("span", { class: "field-label" },
          `第 ${index + 1} 項`,
          item.confidence ? el("span", { class: `tag conf-${item.confidence}`, text: `AI 把握：${CONFIDENCE_LABEL[item.confidence]}` }) : null),
        form.items.length > 1 ? el("button", {
          type: "button",
          class: "link-btn danger",
          onclick: () => { form.items.splice(index, 1); draw(); },
        }, "移除") : null),
      el("div", { class: "grid-2" },
        textField("名稱", item.food_name, "100", "例如：雞腿便當", (v) => { item.food_name = v; }),
        kcalField),
      servingsField,
      el("div", { class: "grid-4" },
        MEAL_MAIN_FIELDS.map(([key, label]) => numberField(label, item[key], set(key), { step: "0.1", inputmode: "decimal" }))),
      item.more
        ? el("div", { class: "grid-3" },
            textField("份量", item.portion_desc, "50", "例如：1 杯", (v) => { item.portion_desc = v; }),
            MEAL_MORE_FIELDS.map(([key, label, step, inputmode]) => numberField(label, item[key], set(key), { step, inputmode })))
        : el("button", {
            type: "button",
            class: "link-btn more-btn",
            onclick: () => { item.more = true; draw(); },
          }, "＋ 份量、纖維、鈉"));
  }

  // 整理成後端 MealIn 要的格式
  function payload() {
    return {
      eaten_on: day,
      eaten_at: form.eaten_at,
      source: form.source,
      items: form.items.map((i) => ({
        food_name: i.food_name.trim(),
        portion_desc: i.portion_desc.trim() || null,
        calories: i.calories,
        protein_g: i.protein_g,
        fat_g: i.fat_g,
        carbs_g: i.carbs_g,
        sugar_g: i.sugar_g,
        fiber_g: i.fiber_g,
        sodium_mg: i.sodium_mg,
        confidence: i.confidence || null,
      })),
    };
  }

  const onSave = once(save);

  async function save() {
    error.textContent = "";
    if (!form.eaten_at) {
      error.textContent = "請填時間";
      return;
    }
    if (form.items.some((i) => !i.food_name.trim())) {
      error.textContent = "每一項都要填名稱";
      return;
    }
    if (form.items.some((i) => itemKcal(i) === null)) {
      error.textContent = "每一項都要填熱量，或至少填蛋白質、脂肪、碳水其中一項";
      return;
    }
    try {
      if (existing) await api("PUT", `/meals/${existing.id}`, payload());
      else await api("POST", "/meals", payload());
      await reloadNutrition(existing ? "已更新" : "已新增");
    } catch (e) {
      error.textContent = e.message;
    }
  }

  async function remove() {
    if (!confirm("確定要刪除這一餐嗎？")) return;
    try {
      await api("DELETE", `/meals/${existing.id}`);
      state.selectedMeal = null;
      await reloadNutrition("已刪除");
    } catch (e) {
      error.textContent = e.message;
    }
  }

  function draw() {
    fill(box,
      el("div", { class: "form-title", text: existing ? "編輯這一餐" : "新增飲食" }),
      el("p", { class: "muted small", text: `${shortDate(day)}（${weekdayOf(day)}）` }),
      el("label", { class: "field" },
        el("span", { text: "時間" }),
        el("input", { type: "time", value: form.eaten_at, oninput: (e) => { form.eaten_at = e.target.value; } })),
      aiSection(),
      form.items.map(itemEditor),
      form.items.length < MAX_MEAL_ITEMS ? el("button", {
        type: "button",
        class: "link-btn add-item-btn",
        onclick: () => { form.items.push(blankMealItem()); draw(); },
      }, "＋ 再加一項") : null,
      preview,
      error,
      el("div", { class: "row-buttons" },
        el("button", { type: "button", onclick: closePanel }, "取消"),
        el("button", { type: "button", class: "save-btn", onclick: onSave }, "儲存")),
      existing ? el("button", { type: "button", class: "danger-btn", onclick: remove }, "刪除這一餐") : null);
    updatePreview();
  }

  draw();
  return box;
}

const OBJECTIVE_NOTE = { lose: "減重：再 −15%，但不低於安靜熱量消耗", maintain: "維持：不調整", gain: "增肌：再 +10%" };
const SOURCES = [
  {
    mark: "1",
    text: "國民健康署「國人膳食營養素參考攝取量」第八版：安靜熱量消耗（衛公式-2，p.38）、身體活動等級（p.40）、運動後過耗氧 EPEE（p.39）、碳水 50–65% 且至少 130 g、脂質 20–30%、膳食纖維 14 g/1000 kcal、鈉 2300 mg（總表 p.718–722）",
    url: "https://www.hpa.gov.tw/Pages/ashx/GetFile.ashx?lang=c&type=1&sid=a67b0afc22034e1c91793ebe57e370f1",
  },
  {
    mark: "2",
    text: "International Society of Sports Nutrition Position Stand: protein and exercise（Jäger et al., 2017）：有運動習慣的健康成人每天 1.4–2.0 g/kg。有腎臟疾病者請先諮詢醫師。",
    url: "https://doi.org/10.1186/s12970-017-0177-8",
  },
  {
    mark: "3",
    text: "減重 −15%、增肌 +10% 是本 app 的設定，不在上述參考資料中。",
    url: null,
  },
];

function renderBreakdown(b) {
  const line = (text, ref) => el("div", {}, text, ref ? el("sup", { text: ref }) : null);
  return el("div", {},
    el("div", { class: "breakdown muted small" },
      line(`安靜熱量消耗 ${fmt(b.ree_per_kg)} kcal/kg × ${fmt(b.weight_kg)} kg = ${fmt(b.ree)} kcal`, "1"),
      line(`× 身體活動等級 ${b.pal}（低）= ${fmt(b.maintenance)} kcal，運動依紀錄另外加上`, "1"),
      line(OBJECTIVE_NOTE[b.objective], b.objective === "maintain" ? null : "3"),
      line(`蛋白質 ${b.protein_per_kg} g/kg`, "2"),
      line(`脂質 ${b.fat_percent}%、碳水 ${b.carb_percent}%、膳食纖維 14 g/1000 kcal、鈉 2300 mg 以下`, "1"),
      line(`體重 ${fmt(b.weight_kg)} kg（${b.weight_measured_on}）、${b.age} 歲`)),
    b.notes && b.notes.includes("carbs_below_amdr")
      ? el("div", { class: "warning small", text: `因為蛋白質採用 ISSN 的標準，脂質已降到 20%，碳水仍低於 DRIs 建議的 50%（目前 ${b.carb_percent}%）。` })
      : null);
}

function renderFootnotes(manual) {
  return el("ol", { class: "footnotes" },
    SOURCES.map((src) => el("li", { value: src.mark },
      src.text,
      src.url ? [" ", el("a", { href: src.url, target: "_blank", rel: "noopener noreferrer", text: "原文連結" })] : null)),
    manual ? el("li", { class: "plain", text: "目前使用自訂目標，數值不是由上述公式計算。" }) : null);
}

function foodButtons() {
  const button = (kind, label) => el("button", {
    type: "button",
    "data-panel-btn": kind,
    class: panelKey(state.panel) === kind ? "toggle active" : "toggle",
    onclick: () => togglePanel(kind),
  }, label);
  return el("div", { class: "row-buttons", style: "margin-top:12px" },
    button("profile", "個人資料"),
    button("weight", "記錄體重"),
    state.nutrition.profile && !state.nutrition.day.missing ? button("manual", "自訂目標") : null);
}

function buildProfileForm(first) {
  const p = state.nutrition.profile || {};
  const form = {
    sex: p.sex || null,
    birth_year: p.birth_year || null,
    height_cm: p.height_cm || null,
    objective: p.objective || "maintain",
    weight_kg: null,
  };
  const box = el("div", { class: first ? "" : "form-box" });
  const error = el("div", { class: "error" });

  const onSave = once(save);

  async function save() {
    error.textContent = "";
    if (!form.sex || !form.birth_year || !form.height_cm || (first && !form.weight_kg)) {
      error.textContent = "請把每個欄位都填好";
      return;
    }
    try {
      await api("PUT", "/profile", form);
      if (first) {
        state.nutrition = null;
        await loadNutrition();
        toast("已建立，營養目標計算好了");
      } else {
        await reloadNutrition("已更新個人資料");
      }
    } catch (e) {
      error.textContent = e.message;
    }
  }

  function draw() {
    fill(box,
      first ? null : el("div", { class: "form-title", text: "個人資料" }),
      el("div", { class: "field-label", text: "性別（公式需要）" }),
      segmentedChoice([["M", "男"], ["F", "女"]], form.sex, (v) => { form.sex = v; draw(); }),
      el("div", { class: "grid-2" },
        numberField("出生年（西元）", form.birth_year, (v) => { form.birth_year = v; }),
        numberField("身高 cm", form.height_cm, (v) => { form.height_cm = v; }, { step: "0.1", inputmode: "decimal" })),
      first ? numberField("目前體重 kg", form.weight_kg, (v) => { form.weight_kg = v; }, { step: "0.1", inputmode: "decimal" }) : null,
      el("div", { class: "field-label", text: "目標" }),
      segmentedChoice(OBJECTIVES, form.objective, (v) => { form.objective = v; draw(); }),
      error,
      el("div", { class: "row-buttons" },
        first ? null : el("button", { type: "button", onclick: closePanel }, "取消"),
        el("button", { type: "button", class: "save-btn", onclick: onSave }, "儲存")),
    );
  }

  draw();
  return box;
}

function buildWeightPanel() {
  const box = el("div", { class: "form-box" });
  const error = el("div", { class: "error" });
  const listBox = el("div", {}, el("p", { class: "muted small", text: "讀取中…" }));
  const form = { measured_on: state.today, weight_kg: null };

  api("GET", "/weights").then((list) => {
    fill(listBox,
      list.length === 0 ? el("p", { class: "muted small", text: "還沒有紀錄。" }) : null,
      list.slice(0, 5).map((w) => el("div", { class: "nutrient-row" },
        el("span", { text: w.measured_on }),
        el("span", {}, `${fmt(w.weight_kg)} kg`,
          w.editable ? el("button", { type: "button", class: "link-btn danger", style: "margin-left:10px",
            onclick: () => removeWeight(w) }, "刪除") : null))));
  }).catch((e) => fill(listBox, el("p", { class: "danger small", text: e.message })));

  async function removeWeight(w) {
    if (!confirm(`刪除 ${w.measured_on} 的體重紀錄？`)) return;
    try {
      await api("DELETE", `/weights/${w.id}`);
      await reloadNutrition("已刪除");
    } catch (e) {
      error.textContent = e.message;
    }
  }

  const onSave = once(save);

  async function save() {
    error.textContent = "";
    if (!(form.weight_kg > 0)) {
      error.textContent = "請輸入體重";
      return;
    }
    try {
      await api("POST", "/weights", form);
      await reloadNutrition("已記錄體重");
    } catch (e) {
      error.textContent = e.message;
    }
  }

  fill(box,
    el("div", { class: "form-title", text: "記錄體重" }),
    el("p", { class: "muted small", text: "營養目標每週以最新體重紀錄更新" }),
    el("div", { class: "grid-2" },
      el("label", { class: "field" },
        el("span", { text: "日期" }),
        el("input", { type: "date", value: form.measured_on, min: editableFrom(), max: state.today,
          oninput: (e) => { form.measured_on = e.target.value; } })),
      numberField("體重 kg", form.weight_kg, (v) => { form.weight_kg = v; }, { step: "0.1", inputmode: "decimal" })),
    error,
    el("div", { class: "row-buttons" },
      el("button", { type: "button", onclick: closePanel }, "取消"),
      el("button", { type: "button", class: "save-btn", onclick: onSave }, "儲存")),
    el("div", { class: "field-label", style: "margin-top:14px", text: "最近的紀錄" }),
    listBox);
  return box;
}

function buildManualTargetsForm() {
  const d = state.nutrition.day;
  const form = {
    calories: d.base.calories,
    protein_g: d.base.protein_g,
    fat_g: d.base.fat_g,
    carbs_g: d.base.carbs_g,
  };
  const box = el("div", { class: "form-box" });
  const error = el("div", { class: "error" });
  const check = el("div", { class: "hint" });

  function updateCheck() {
    const kcal = form.protein_g * 4 + form.fat_g * 9 + form.carbs_g * 4;
    check.textContent = `三大營養素加起來約 ${fmt(kcal)} kcal（目標 ${fmt(form.calories)} kcal）`;
  }

  const onSave = once(save);

  async function save() {
    error.textContent = "";
    try {
      await api("PUT", "/nutrition/targets", form);
      await reloadNutrition("已套用自訂目標");
    } catch (e) {
      error.textContent = e.message;
    }
  }

  async function backToFormula() {
    try {
      await api("DELETE", "/nutrition/targets/manual");
      await reloadNutrition("已改回公式計算");
    } catch (e) {
      error.textContent = e.message;
    }
  }

  const set = (key) => (v) => { form[key] = v ?? 0; updateCheck(); };
  fill(box,
    el("div", { class: "form-title", text: "自訂目標" }),
    el("p", { class: "muted small", text: "自訂專業營養師提供的飲食目標。有運動的日子，熱量一樣會自動加上運動消耗。" }),
    el("div", { class: "grid-2" },
      numberField("熱量 kcal", form.calories, set("calories")),
      numberField("蛋白質 g", form.protein_g, set("protein_g")),
      numberField("碳水 g", form.carbs_g, set("carbs_g")),
      numberField("脂肪 g", form.fat_g, set("fat_g"))),
    check,
    error,
    el("div", { class: "row-buttons" },
      el("button", { type: "button", onclick: closePanel }, "取消"),
      el("button", { type: "button", class: "save-btn", onclick: onSave }, "儲存")),
    d.source === "manual" ? el("button", { type: "button", class: "danger-btn", onclick: backToFormula }, "改回公式計算") : null);
  updateCheck();
  return box;
}

function numberField(label, value, oninput, { step = "1", inputmode = "numeric", placeholder = "" } = {}) {
  return el("label", { class: "field" },
    el("span", { text: label }),
    el("input", {
      type: "number", min: "0", step, inputmode, placeholder,
      value: value ?? "",
      oninput: (e) => oninput(e.target.value === "" ? null : Number(e.target.value)),
    }));
}

// 要跟 style.css 裡 .slide 的 0.3s 一樣
const PANEL_MS = 300;
// 目前開著的那個面板元素
let panelSlide = null;
// 動畫還在跑的時候不接受新的操作
let panelBusy = false;

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// 每種面板剛打開時的狀態。寫成函式，每次打開才會是全新的一份
const PANEL_DEFAULTS = {
  workout: () => ({ kind: "workout", existing: null, presetActivityId: null }),
  goals: () => ({ kind: "goals", view: "list", editing: null }),
  profile: () => ({ kind: "profile" }),
  weight: () => ({ kind: "weight" }),
  manual: () => ({ kind: "manual" }),
  meal: () => ({ kind: "meal", existing: null }),
};

function panelKey(panel) {
  if (!panel) return null;
  if (panel.kind === "workout") return panel.existing ? "edit" : "workout";
  if (panel.kind === "meal") return panel.existing ? "meal-edit" : "meal";
  return panel.kind;
}

function updatePanelButtons() {
  document.querySelectorAll("[data-panel-btn]").forEach((b) => {
    b.classList.toggle("active", panelKey(state.panel) === b.dataset.panelBtn);
  });
}

// 同時只開一個面板，已經有開著的就先收起來再開新的
async function openPanel(panel) {
  if (panelBusy) return;
  panelBusy = true;
  try {
    if (state.panel) {
      closePanel();
      await wait(PANEL_MS);
    }
    state.panel = { ...panel, opened: false };
    render();
    // 先讓瀏覽器真的畫出「收起」的樣子，再加上 open，不然會直接跳出來，沒有動畫
    if (panelSlide) panelSlide.getBoundingClientRect();
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    if (panelSlide && state.panel) {
      panelSlide.classList.add("open");
      state.panel.opened = true;
      setTimeout(() => panelSlide && panelSlide.scrollIntoView({ block: "nearest", behavior: "smooth" }), 120);
    }
  } finally {
    panelBusy = false;
  }
}

function closePanel() {
  state.panel = null;
  if (panelSlide) panelSlide.classList.remove("open");
  updatePanelButtons();
}

function togglePanel(kind) {
  if (panelBusy) return;
  if (panelKey(state.panel) === kind) {
    closePanel();
    return;
  }
  openPanel(PANEL_DEFAULTS[kind]());
}

function openWorkoutForm(existing, presetActivityId = null) {
  openPanel({ kind: "workout", existing, presetActivityId });
}

// kinds 是這個位置能放哪些面板，不傳就是都可以
function renderPanelSlot(kinds = null) {
  if (!state.panel) {
    panelSlide = null;
    return null;
  }
  if (kinds && !kinds.includes(state.panel.kind)) return null;
  const builders = {
    workout: () => buildWorkoutForm(state.panel.existing, state.panel.presetActivityId),
    goals: buildGoalsPanel,
    profile: () => buildProfileForm(false),
    weight: buildWeightPanel,
    manual: buildManualTargetsForm,
    meal: () => buildMealForm(state.panel.existing),
  };
  const inner = builders[state.panel.kind]();
  panelSlide = el("div", { class: state.panel.opened ? "slide open" : "slide" },
    el("div", { class: "slide-inner" }, inner));
  return panelSlide;
}

function activityPicker(selectedId, onpick, hidden = new Set()) {
  return METRIC_GROUPS.map(([metric, label]) => {
    const items = state.activities.filter((a) => a.metric === metric && !hidden.has(a.id));
    if (items.length === 0) return null;
    return [
      el("div", { class: "cat", text: label }),
      el("div", { class: "picker-grid" },
        items.map((a) => el("button", {
          type: "button",
          class: a.id === selectedId ? "pick on" : "pick",
          onclick: () => onpick(a.id),
        }, icon(a.id, 40), el("span", { text: a.name })))),
    ];
  });
}

// existing 有值就是編輯。presetActivityId 是從圖例點進來時，先幫忙選好的運動
function buildWorkoutForm(existing, presetActivityId) {
  const defaultDate = state.viewWeek === state.thisWeek ? state.today : addDays(state.viewWeek, 6);
  const form = existing
    ? { ...existing }
    : { logged_on: defaultDate, activity_id: presetActivityId };
  let showPicker = !form.activity_id;
  const oldAmount = existing ? amountOf(metricOf(existing.activity_id), existing) : 0;

  const box = el("div", { class: "form-box" });
  const preview = el("div", { class: "hint" });
  const error = el("div", { class: "error" });

  function updatePreview() {
    if (!form.activity_id) return;
    const metric = metricOf(form.activity_id);
    const amount = amountOf(metric, form);
    let text = `這筆是 ${fmt(amount)} ${unitOf(metric)}`;
    const sameWeek = weekStartOf(form.logged_on) === state.viewWeek;
    const goal = sameWeek && state.progress.goals.find((g) => g.activity_id === form.activity_id);
    if (goal) {
      // 編輯時要先扣掉這筆原本的量，不然會算兩次
      const before = existing && existing.activity_id === form.activity_id && weekStartOf(existing.logged_on) === state.viewWeek ? oldAmount : 0;
      const after = goal.done - before + amount;
      text += `，儲存後達成 ${Math.floor((after / goal.target) * 100)}%`;
    }
    preview.textContent = text;
  }

  function dayPicker() {
    const chipWeek = weekStartOf(form.logged_on);
    // 換週時停在同樣的星期幾，但不能超過今天
    const pickWeek = (week) => {
      const sameWeekday = addDays(week, parseDate(form.logged_on).getDay());
      form.logged_on = sameWeekday > state.today ? state.today : sameWeekday;
      draw();
    };
    return [
      el("div", { class: "field-label", text: "日期" }),
      el("div", { class: "segmented" },
        el("button", { type: "button", class: chipWeek === editableFrom() ? "active" : "", onclick: () => pickWeek(editableFrom()) }, "上週"),
        el("button", { type: "button", class: chipWeek === state.thisWeek ? "active" : "", onclick: () => pickWeek(state.thisWeek) }, "本週")),
      el("div", { class: "days" },
        [0, 1, 2, 3, 4, 5, 6].map((i) => {
          const day = addDays(chipWeek, i);
          return el("button", {
            type: "button",
            class: day === form.logged_on ? "active" : "",
            disabled: day > state.today || day < editableFrom(),
            onclick: () => { form.logged_on = day; draw(); },
          }, WEEKDAYS[i], el("small", { text: shortDate(day) }));
        })),
    ];
  }

  function metricFields() {
    const metric = metricOf(form.activity_id);
    const set = (key) => (v) => { form[key] = v; updatePreview(); };
    if (metric === "distance") {
      return el("div", { class: "grid-2" },
        numberField("距離 km（必填）", form.distance_km, set("distance_km"), { step: "0.1", inputmode: "decimal" }),
        numberField("時間 分鐘（選填）", form.minutes, set("minutes")));
    }
    if (metric === "volume") {
      return el("div", { class: "grid-3" },
        numberField("重量 kg", form.weight_kg, set("weight_kg"), { step: "0.5", inputmode: "decimal" }),
        numberField("組數", form.sets, set("sets")),
        numberField("每組次數", form.reps, set("reps")));
    }
    if (metric === "reps") {
      return el("div", { class: "grid-2" },
        numberField("組數", form.sets, set("sets")),
        numberField("每組次數", form.reps, set("reps")));
    }
    return numberField("時間 分鐘", form.minutes, set("minutes"));
  }

  function payload() {
    const fields = {
      distance: ["distance_km", "minutes"],
      volume: ["weight_kg", "sets", "reps"],
      reps: ["sets", "reps"],
      minutes: ["minutes"],
    }[metricOf(form.activity_id)];
    // 這種運動用不到的欄位一律送 null，後端看到不該有的欄位會拒絕
    const values = Object.fromEntries(
      ["minutes", "distance_km", "sets", "reps", "weight_kg"].map((k) => [k, fields.includes(k) ? form[k] ?? null : null]));
    return { logged_on: form.logged_on, activity_id: form.activity_id, note: form.note || "", ...values };
  }

  async function finish(message, week) {
    closePanel();
    await wait(PANEL_MS);
    if (week) state.viewWeek = week;
    await refresh();
    toast(message);
  }

  const onSave = once(save);

  async function save() {
    error.textContent = "";
    if (!form.activity_id) {
      error.textContent = "請先選擇項目";
      return;
    }
    try {
      if (existing) await api("PUT", `/workouts/${existing.id}`, payload());
      else await api("POST", "/workouts", payload());
      await finish(existing ? "已更新" : "已新增", weekStartOf(form.logged_on));
    } catch (e) {
      error.textContent = e.message;
    }
  }

  async function remove() {
    if (!confirm("確定要刪除這筆紀錄嗎？")) return;
    try {
      await api("DELETE", `/workouts/${existing.id}`);
      await finish("已刪除", null);
    } catch (e) {
      error.textContent = e.message;
    }
  }

  function pick(id) {
    // 換了運動，之前填的數字就沒有意義了
    if (id !== form.activity_id) {
      for (const k of ["minutes", "distance_km", "sets", "reps", "weight_kg"]) form[k] = null;
    }
    form.activity_id = id;
    showPicker = false;
    draw();
  }

  function draw() {
    const chosen = form.activity_id && !showPicker
      ? el("div", { class: "chosen" },
          icon(form.activity_id, 40),
          el("span", { class: "chosen-name", text: state.activityById[form.activity_id].name }),
          el("button", { type: "button", class: "link-btn", onclick: () => { showPicker = true; draw(); } }, "更換項目"))
      : null;

    fill(box,
      el("div", { class: "form-title", text: existing ? "編輯紀錄" : "新增紀錄" }),
      showPicker ? activityPicker(form.activity_id, pick) : chosen,
      form.activity_id && !showPicker ? [
        ...dayPicker(),
        metricFields(),
        el("label", { class: "field" },
          el("span", { text: "備註（選填）" }),
          el("input", { type: "text", maxlength: "200", value: form.note || "", oninput: (e) => { form.note = e.target.value; } })),
        preview,
      ] : null,
      error,
      el("div", { class: "row-buttons" },
        el("button", { type: "button", onclick: closePanel }, "取消"),
        form.activity_id && !showPicker ? el("button", { type: "button", class: "save-btn", onclick: onSave }, "儲存") : null),
      existing ? el("button", { type: "button", class: "danger-btn", onclick: remove }, "刪除這筆紀錄") : null,
    );
    updatePreview();
  }

  draw();
  return box;
}

function effectiveText() {
  const week = state.goals.change_effective_week;
  if (week === state.thisWeek) return "這週還沒有運動紀錄，新增或修改的目標會從這週開始生效。";
  return `這週已經有運動紀錄，新增或修改的目標會從下週（${shortDate(week)} 起）開始生效。`;
}

function buildGoalsPanel() {
  const panel = state.panel;
  const box = el("div", { class: "form-box" });
  const showList = () => { panel.view = "list"; panel.editing = null; draw(); };
  const showForm = (goal) => { panel.view = "form"; panel.editing = goal; draw(); };

  function draw() {
    fill(box, panel.view === "form" ? goalForm(panel.editing, showList) : goalList(showForm));
  }

  draw();
  return box;
}

// g.end_week 有值代表已經排定結束，不能再改
function goalList(showForm) {
  const row = (g, note) => el("div", { class: "goal" },
    el("div", { class: "goal-top" },
      el("span", { class: "goal-name" }, icon(g.activity_id, 26), el("span", { text: g.activity_name })),
      el("span", { text: `每週 ${fmt(g.target_value)} ${g.unit}` })),
    note ? el("div", { class: "small muted", text: note }) : null,
    g.end_week === null ? el("div", { class: "goal-actions" },
      el("button", { type: "button", class: "link-btn", onclick: () => showForm(g) }, "修改"),
      el("button", { type: "button", class: "link-btn danger", onclick: () => stopGoal(g) }, "刪除")) : null);

  const current = state.goals.goals.map((g) => row(g, g.end_week ? `${shortDate(g.end_week)} 那週起不再追蹤` : null));
  const upcoming = state.goals.upcoming.map((g) => row(g, `${shortDate(g.start_week)} 那週開始生效`));

  return [
    el("div", { class: "form-title", text: "管理目標" }),
    el("div", { class: "hint", text: effectiveText() }),
    el("div", { class: "field-label", text: "目前的目標" }),
    current.length ? current : el("p", { class: "muted", text: "還沒有目標。" }),
    upcoming.length ? [el("div", { class: "field-label", style: "margin-top:12px", text: "即將生效" }), upcoming] : null,
    el("div", { class: "row-buttons", style: "margin-top:12px" },
      el("button", { type: "button", onclick: closePanel }, "取消"),
      el("button", { type: "button", class: "save-btn", onclick: () => showForm(null) }, "＋ 新增目標")),
  ];
}

async function stopGoal(goal) {
  if (!confirm(`確定要刪除「${goal.activity_name}」的目標嗎？\n${effectiveText()}`)) return;
  try {
    const result = await api("DELETE", `/goals/${goal.id}`);
    if (state.panel) state.panel.view = "list";
    await refresh();
    toast(result.status === "deleted" ? "已刪除目標" : `已刪除，${shortDate(result.effective_week)} 那週起不再追蹤，之前的週仍保留紀錄`);
  } catch (e) {
    toast(e.message);
  }
}

function goalForm(existing, back) {
  // 已經有目標的運動就不用再出現在選單裡
  const taken = new Set([...state.goals.goals, ...state.goals.upcoming]
    .filter((g) => g.end_week === null)
    .map((g) => g.activity_id));
  const wrap = el("div");

  if (!existing && state.activities.every((a) => taken.has(a.id))) {
    fill(wrap,
      el("p", { class: "muted", text: "所有項目都已經有目標了。" }),
      el("button", { type: "button", onclick: back }, "返回"));
    return wrap;
  }

  const form = {
    activity_id: existing ? existing.activity_id : null,
    target: existing ? existing.target_value : null,
    calc: { weight: null, sets: null, reps: null, times: null },
  };
  let showPicker = !existing;
  const error = el("div", { class: "error" });
  let targetInput = null;

  // 負重的目標是總重量，很難自己想，所以給四個數字幫忙算
  function calculator() {
    const result = el("div", { class: "hint" });
    const recalc = () => {
      const { weight, sets, reps, times } = form.calc;
      if ([weight, sets, reps, times].every((v) => v > 0)) {
        form.target = weight * sets * reps * times;
        targetInput.value = form.target;
        result.textContent = `${fmt(weight)}kg × ${sets} 組 × ${reps} 下 × 每週 ${times} 次 = ${fmt(form.target)} kg`;
      } else {
        result.textContent = "填入四個數字，自動算出每週訓練量";
      }
    };
    const set = (key) => (v) => { form.calc[key] = v; recalc(); };
    queueMicrotask(recalc);
    return [
      el("div", { class: "grid-4" },
        numberField("重量 kg", form.calc.weight, set("weight"), { step: "0.5", inputmode: "decimal" }),
        numberField("組數", form.calc.sets, set("sets")),
        numberField("次數", form.calc.reps, set("reps")),
        numberField("每週次數", form.calc.times, set("times"))),
      result,
    ];
  }

  const onSave = once(save);

  async function save() {
    error.textContent = "";
    if (!(form.target > 0)) {
      error.textContent = "請輸入大於 0 的目標";
      return;
    }
    try {
      const result = existing
        ? await api("PUT", `/goals/${existing.id}`, { target_value: form.target })
        : await api("POST", "/goals", { activity_id: form.activity_id, target_value: form.target });
      if (state.panel) { state.panel.view = "list"; state.panel.editing = null; }
      await refresh();
      toast(`已儲存，${shortDate(result.effective_week)} 那週開始生效`);
    } catch (e) {
      error.textContent = e.message;
    }
  }

  function pick(id) {
    if (id !== form.activity_id) form.target = null;
    form.activity_id = id;
    showPicker = false;
    draw();
  }

  function draw() {
    const ready = form.activity_id && !showPicker;
    const metric = ready ? metricOf(form.activity_id) : null;
    const integer = metric === "reps" || metric === "minutes";
    targetInput = el("input", {
      type: "number", min: "0",
      step: integer ? "1" : metric === "distance" ? "0.5" : "1",
      inputmode: integer ? "numeric" : "decimal",
      value: form.target ?? "",
      oninput: (e) => { form.target = e.target.value === "" ? null : Number(e.target.value); },
    });
    const chosen = ready && !existing
      ? el("div", { class: "chosen" },
          icon(form.activity_id, 40),
          el("span", { class: "chosen-name", text: state.activityById[form.activity_id].name }),
          el("button", { type: "button", class: "link-btn", onclick: () => { showPicker = true; draw(); } }, "更換項目"))
      : null;

    fill(wrap,
      el("div", { class: "form-title", text: existing ? `修改目標：${existing.activity_name}` : "新增目標" }),
      el("div", { class: "hint", text: effectiveText() }),
      showPicker ? activityPicker(form.activity_id, pick, taken) : chosen,
      ready ? [
        metric === "volume" ? calculator() : null,
        el("label", { class: "field" },
          el("span", { text: `每週目標（${unitOf(metric)}）` }),
          targetInput),
      ] : null,
      error,
      el("div", { class: "row-buttons" },
        el("button", { type: "button", onclick: back }, "返回"),
        ready ? el("button", { type: "button", class: "save-btn", onclick: onSave }, "儲存") : null),
    );
  }

  draw();
  return wrap;
}

// 手機上看不到 console，有沒接到的錯誤就直接顯示出來
window.addEventListener("error", (e) => toast(`程式錯誤：${e.message}`));
window.addEventListener("unhandledrejection", (e) => toast(`程式錯誤：${e.reason && e.reason.message ? e.reason.message : e.reason}`));

function renderLogin() {
  const back = encodeURIComponent("/");
  fill(document.getElementById("app"),
    el("section", { class: "login" },
      el("h1", { text: "健身飲食紀錄" }),
      el("p", { class: "muted", text: "記錄每週的運動和飲食，請先登入。" }),
      el("a", { class: "login-btn", href: `/.auth/login/google?post_login_redirect_uri=${back}` }, "使用 Google 帳號登入"),
      el("a", { class: "login-btn", href: `/.auth/login/aad?post_login_redirect_uri=${back}` }, "使用 Microsoft 帳號登入"),
      privacyLink()));
}

function privacyLink() {
  return el("footer", { class: "app-footer" }, el("a", { href: "/privacy", text: "隱私權政策" }));
}

// 免費方案閒置後要等它醒來，大約試一分鐘
const BOOT_RETRIES = 12;
const BOOT_RETRY_MS = 5000;

function renderBoot(message) {
  fill(document.getElementById("app"), el("p", { class: "muted boot", text: message }));
}

// 打開網頁後第一個執行的函式
async function init(attempt = 1) {
  try {
    const [me, activities] = await Promise.all([api("GET", "/me"), api("GET", "/activities")]);
    state.me = me;
    state.activities = activities;
    state.activityById = Object.fromEntries(activities.map((a) => [a.id, a]));
    Object.assign(state, await fetchWeek(null));
    state.foodDay = defaultFoodDay();
    render();
  } catch (e) {
    shell = null;
    if (e.status === 401) {
      renderLogin();
      return;
    }
    // 連不上或 5xx 多半是伺服器還在啟動，等一下再試
    const waking = !e.status || e.status >= 500;
    if (waking && attempt < BOOT_RETRIES) {
      renderBoot("伺服器正在啟動，請稍候…");
      await wait(BOOT_RETRY_MS);
      return init(attempt + 1);
    }
    fill(document.getElementById("app"),
      el("div", { class: "boot" },
        el("p", { class: "danger", text: e.message }),
        el("button", { onclick: () => location.reload() }, "重新整理")));
  }
}

// 登入後網址會多出 #token=...，那是登入憑證，馬上從網址列清掉
function clearLoginToken() {
  if (location.hash.startsWith("#token=")) {
    history.replaceState(null, "", location.pathname + location.search);
  }
}

clearLoginToken();
init();
