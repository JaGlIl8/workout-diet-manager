const WEEKDAYS = ["日", "一", "二", "三", "四", "五", "六"];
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
const MAX_RINGS = 5;
const SVG_NS = "http://www.w3.org/2000/svg";

const METRIC_GROUPS = [
  ["distance", "有氧（距離）"],
  ["volume", "負重訓練"],
  ["reps", "徒手訓練"],
  ["minutes", "計時"],
];

const state = {
  me: null,
  activities: [],
  activityById: {},
  today: null,
  thisWeek: null,
  viewWeek: null,
  workouts: null,
  progress: null,
  goals: null,
  dataWeek: null,
  selectedWorkout: null,
  form: null,
  loading: false,
  loadError: null,
  tab: "workout",
};

let loadSeq = 0;

function parseDate(s) {
  const [y, m, d] = s.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function toISO(d) {
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

function addDays(s, n) {
  const d = parseDate(s);
  d.setDate(d.getDate() + n);
  return toISO(d);
}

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

function appendAll(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

function fill(node, ...children) {
  node.replaceChildren();
  appendAll(node, children);
}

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
  if (res.status === 401) throw new Error("登入已過期，請重新整理頁面");
  if (res.status >= 500) throw new Error("伺服器暫時無法處理，請稍後再試");
  let message = `發生錯誤（${res.status}）`;
  try {
    const data = await res.json();
    if (typeof data.detail === "string") message = data.detail;
    else if (Array.isArray(data.detail)) message = "有欄位的格式不正確，請檢查數字";
  } catch {}
  throw new Error(message);
}

function toast(message) {
  const node = document.getElementById("toast");
  node.textContent = message;
  node.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { node.hidden = true; }, 2800);
}

function editableFrom() {
  return addDays(state.thisWeek, -7);
}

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
    if (seq !== loadSeq) return;
    if (data.dataWeek !== state.dataWeek) state.selectedWorkout = null;
    Object.assign(state, data, { loading: false });
  } catch (e) {
    if (seq !== loadSeq) return;
    state.loading = false;
    state.loadError = e.message;
  }
  render();
}

function changeWeek(days) {
  state.form = null;
  state.viewWeek = addDays(state.viewWeek, days);
  refresh();
}

function render() {
  fill(document.getElementById("app"),
    el("header", { class: "app-header" },
      el("h1", { text: "健身飲食紀錄" }),
      el("a", { href: "/.auth/logout", text: "登出" })),
    renderWeekBar(),
    renderTabs(),
    renderBody(),
  );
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
    : [renderFoodPlaceholder()];
  const wrapper = el("div", { class: state.loading ? "is-loading" : "" }, content);
  queueMicrotask(() => applySelection(false));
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

function renderTabs() {
  const tab = (key, label) => el("button", {
    class: state.tab === key ? "active" : "",
    onclick: () => { state.tab = key; state.form = null; render(); },
  }, label);
  return el("div", { class: "tabs" }, tab("workout", "運動"), tab("food", "飲食"));
}

function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}

function selectWorkout(id, scroll) {
  state.selectedWorkout = state.selectedWorkout === id ? null : id;
  applySelection(scroll);
}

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

function renderRings(goals) {
  const size = 220;
  const c = size / 2;
  const outer = 100;
  const gap = 5;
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
      if (room <= 1) break;
      const length = Math.min((amount / g.target) * circumference, room);
      const visible = Math.max(length - segGap, 1);
      const seg = svg("circle", {
        cx: c, cy: c, r, fill: "none",
        stroke: styleOf(g.activity_id).color,
        "stroke-width": width,
        "stroke-dasharray": `${visible} ${circumference}`,
        "stroke-dashoffset": -start,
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
    card.append(
      el("p", { class: "muted", text: "這週沒有設定目標。" }),
      actionButtons(),
      renderFormSlot());
    return card;
  }

  const ringGoals = p.goals.slice(0, MAX_RINGS);
  const extraGoals = p.goals.slice(MAX_RINGS);

  card.append(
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
    renderFormSlot(),
  );
  return card;
}

function actionButtons() {
  return el("div", { class: "row-buttons" },
    canEditViewWeek() ? el("button", { onclick: () => openWorkoutForm(null) }, "＋ 新增紀錄") : null,
    el("button", { onclick: openGoalsSheet }, "管理目標"));
}

function renderRecords() {
  const list = state.workouts.workouts;
  const card = el("section", { class: "card" },
    el("div", { class: "section-head" }, el("h2", { text: "這週的紀錄" })));

  if (list.length === 0) {
    card.append(el("p", { class: "muted", text: "這週還沒有紀錄。" }));
    return card;
  }

  const byDay = {};
  for (const w of list) (byDay[w.logged_on] ||= []).push(w);
  for (const day of Object.keys(byDay).sort().reverse()) {
    card.append(el("div", { class: "day-title", text: `${shortDate(day)}（${weekdayOf(day)}）` }));
    for (const w of byDay[day]) {
      card.append(el("div", { class: "record", "data-workout": w.id, onclick: () => selectWorkout(w.id, false) },
        icon(w.activity_id),
        el("div", { class: "record-text" },
          el("div", { text: w.activity_name }),
          el("div", { class: "muted small", text: detailOf(w) })),
        w.editable ? el("button", {
          class: "edit-btn",
          onclick: (e) => { e.stopPropagation(); openWorkoutForm(w); },
        }, "編輯") : null));
    }
  }

  const goalIds = new Set(state.progress.goals.map((g) => g.activity_id));
  const others = state.progress.without_goal.filter((x) => !goalIds.has(x.activity_id));
  if (others.length > 0) {
    card.append(el("p", { class: "muted small", style: "margin-top:10px",
      text: `沒有目標的項目：${others.map((x) => `${x.activity_name} ${fmt(x.done)} ${x.unit}`).join("、")}` }));
  }
  return card;
}

function renderFoodPlaceholder() {
  return el("section", { class: "card" },
    el("h2", { text: "飲食" }),
    el("p", { class: "muted", text: "即將推出：拍照記錄飲食、營養目標、保健食品。" }));
}

function openSheet(title, body) {
  const root = document.getElementById("sheet-root");
  const close = () => { fill(root); document.removeEventListener("keydown", onKey); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  const overlay = el("div", { class: "sheet-overlay", onclick: (e) => { if (e.target === overlay) close(); } },
    el("div", { class: "sheet", role: "dialog", "aria-label": title },
      el("div", { class: "sheet-head" },
        el("h2", { text: title }),
        el("button", { class: "icon-btn", "aria-label": "關閉", onclick: close }, "×")),
      body));
  fill(root, overlay);
  return close;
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

function activitySelect(selectedId, onchange, excludeIds = new Set()) {
  const select = el("select", { onchange: (e) => onchange(Number(e.target.value)) });
  for (const [metric, label] of METRIC_GROUPS) {
    const options = state.activities.filter((a) => a.metric === metric && !excludeIds.has(a.id));
    if (options.length === 0) continue;
    select.append(el("optgroup", { label },
      options.map((a) => el("option", { value: a.id, selected: a.id === selectedId }, a.name))));
  }
  return select;
}

let formSlide = null;

function openWorkoutForm(existing, presetActivityId = null) {
  state.form = { existing, presetActivityId, opened: false };
  render();
  requestAnimationFrame(() => {
    if (!formSlide || !state.form) return;
    formSlide.classList.add("open");
    state.form.opened = true;
    setTimeout(() => formSlide && formSlide.scrollIntoView({ block: "nearest", behavior: "smooth" }), 120);
  });
}

function closeWorkoutForm() {
  state.form = null;
  if (formSlide) formSlide.classList.remove("open");
}

function renderFormSlot() {
  if (!state.form) {
    formSlide = null;
    return null;
  }
  const inner = buildWorkoutForm(state.form.existing, state.form.presetActivityId);
  formSlide = el("div", { class: state.form.opened ? "slide open" : "slide" },
    el("div", { class: "slide-inner" }, inner));
  return formSlide;
}

function activityPicker(selectedId, onpick) {
  return METRIC_GROUPS.map(([metric, label]) => {
    const items = state.activities.filter((a) => a.metric === metric);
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
      const before = existing && existing.activity_id === form.activity_id && weekStartOf(existing.logged_on) === state.viewWeek ? oldAmount : 0;
      const after = goal.done - before + amount;
      text += `，儲存後達成 ${Math.floor((after / goal.target) * 100)}%`;
    }
    preview.textContent = text;
  }

  function dayPicker() {
    const chipWeek = weekStartOf(form.logged_on);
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
    const values = Object.fromEntries(
      ["minutes", "distance_km", "sets", "reps", "weight_kg"].map((k) => [k, fields.includes(k) ? form[k] ?? null : null]));
    return { logged_on: form.logged_on, activity_id: form.activity_id, note: form.note || "", ...values };
  }

  async function finish(message, week) {
    closeWorkoutForm();
    await new Promise((resolve) => setTimeout(resolve, 280));
    if (week) state.viewWeek = week;
    await refresh();
    toast(message);
  }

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
        el("button", { type: "button", onclick: closeWorkoutForm }, "取消"),
        form.activity_id && !showPicker ? el("button", { type: "button", class: "save-btn", onclick: save }, "儲存") : null),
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

function openGoalsSheet() {
  const body = el("div");
  const close = openSheet("管理目標", body);

  const goalRow = (g, note) => el("div", { class: "goal" },
    el("div", { class: "goal-top" },
      el("span", { text: g.activity_name }),
      el("span", { text: `每週 ${fmt(g.target_value)} ${g.unit}` })),
    note ? el("div", { class: "small muted", text: note }) : null,
    g.end_week === null ? el("div", { style: "display: flex; gap: 16px; margin-top: 4px" },
      el("button", { class: "link-btn", onclick: () => { close(); openGoalForm(g); } }, "修改"),
      el("button", { class: "link-btn danger", onclick: () => stopGoal(g, close) }, "停止")) : null);

  const current = state.goals.goals.map((g) => goalRow(g,
    g.end_week ? `${shortDate(g.end_week)} 那週起不再追蹤` : null));
  const upcoming = state.goals.upcoming.map((g) => goalRow(g, `${shortDate(g.start_week)} 那週開始生效`));

  fill(body,
    el("div", { class: "hint", text: effectiveText() }),
    el("h2", { text: "目前的目標", style: "margin-bottom: 8px" }),
    current.length ? current : el("p", { class: "muted", text: "還沒有目標。" }),
    upcoming.length ? el("h2", { text: "即將生效", style: "margin: 14px 0 8px" }) : null,
    upcoming,
    el("button", { class: "primary", style: "margin-top: 12px", onclick: () => { close(); openGoalForm(null); } }, "＋ 新增目標"),
  );
}

async function stopGoal(goal, closeList) {
  const message = `確定要停止「${goal.activity_name}」的目標嗎？\n${effectiveText()}`;
  if (!confirm(message)) return;
  try {
    const result = await api("DELETE", `/goals/${goal.id}`);
    closeList();
    await refresh();
    toast(result.status === "deleted" ? "已刪除目標" : `已停止，${shortDate(result.effective_week)} 那週起不再追蹤`);
    openGoalsSheet();
  } catch (e) {
    toast(e.message);
  }
}

function openGoalForm(existing) {
  const taken = new Set([...state.goals.goals, ...state.goals.upcoming]
    .filter((g) => g.end_week === null)
    .map((g) => g.activity_id));
  const choices = state.activities.filter((a) => !taken.has(a.id));
  if (!existing && choices.length === 0) {
    toast("所有項目都已經有目標了");
    return;
  }

  const form = {
    activity_id: existing ? existing.activity_id : choices[0].id,
    target: existing ? existing.target_value : null,
    calc: { weight: null, sets: null, reps: null, times: null },
  };
  const body = el("div");
  const close = openSheet(existing ? `修改目標：${existing.activity_name}` : "新增目標", body);
  const error = el("div", { class: "error" });
  let targetInput = null;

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
    const node = el("div", {},
      el("div", { class: "grid-4" },
        numberField("重量 kg", form.calc.weight, set("weight"), { step: "0.5", inputmode: "decimal" }),
        numberField("組數", form.calc.sets, set("sets")),
        numberField("次數", form.calc.reps, set("reps")),
        numberField("每週次數", form.calc.times, set("times"))),
      result);
    queueMicrotask(recalc);
    return node;
  }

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
      close();
      await refresh();
      toast(`已儲存，${shortDate(result.effective_week)} 那週開始生效`);
      openGoalsSheet();
    } catch (e) {
      error.textContent = e.message;
    }
  }

  function draw() {
    const metric = metricOf(form.activity_id);
    const integer = metric === "reps" || metric === "minutes";
    targetInput = el("input", {
      type: "number", min: "0",
      step: integer ? "1" : metric === "distance" ? "0.5" : "1",
      inputmode: integer ? "numeric" : "decimal",
      value: form.target ?? "",
      oninput: (e) => { form.target = e.target.value === "" ? null : Number(e.target.value); },
    });
    fill(body,
      el("div", { class: "hint", text: effectiveText() }),
      existing ? null : el("label", { class: "field" },
        el("span", { text: "項目" }),
        activitySelect(form.activity_id, (id) => { form.activity_id = id; form.target = null; draw(); }, taken)),
      metric === "volume" ? calculator() : null,
      el("label", { class: "field" },
        el("span", { text: `每週目標（${unitOf(metric)}）` }),
        targetInput),
      error,
      el("button", { class: "primary", onclick: save }, "儲存"),
    );
  }

  draw();
}

async function init() {
  try {
    const [me, activities] = await Promise.all([api("GET", "/me"), api("GET", "/activities")]);
    state.me = me;
    state.activities = activities;
    state.activityById = Object.fromEntries(activities.map((a) => [a.id, a]));
    Object.assign(state, await fetchWeek(null));
    render();
  } catch (e) {
    fill(document.getElementById("app"),
      el("p", { class: "danger", text: e.message }),
      el("button", { onclick: () => location.reload() }, "重新整理"));
  }
}

init();
