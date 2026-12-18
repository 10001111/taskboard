// Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
// The frontend's logic. It only ever calls the backend's /api/... routes with fetch().
// Text from the server is always put on the page with textContent (never innerHTML), so a task called
// <script>alert(1)</script> shows up as text instead of running. That's how the page avoids XSS.
//
// The board is drawn from one object, `state`. After every change the page asks the backend for the board
// again (loadBoard), so what you see is always what the database holds, including changes made in another tab.

const $ = (id) => document.getElementById(id);

const COLUMNS = [
  { key: "todo", label: "To do", dot: "#8a939e" },
  { key: "doing", label: "In progress", dot: "#1a5fd0" },
  { key: "done", label: "Done", dot: "#1f7a45" },
];
const STATUS_LABEL = { todo: "To do", doing: "In progress", done: "Done" };
const PRIORITY_LABEL = { high: "High", normal: "Normal", low: "Low" };

const state = {
  user: null,
  profile: null,
  lists: [],
  listId: Number(localStorage.getItem("taskboard.list")) || null,
  view: localStorage.getItem("taskboard.view") === "list" ? "list" : "board",
  selectedId: null,
  dragId: null,
  focusAddTask: false,
};
const tasksById = new Map();

// --- small helpers ---------------------------------------------------------------------------------

// One helper for every API call: sends and receives JSON, and turns an error answer into an exception.
async function api(method, path, data) {
  const options = { method, headers: {} };
  if (data !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(answer.error || `The server couldn't do that (error ${response.status}). Please try again in a moment.`);
  return answer;
}

function say(text, isError = false) {
  const box = $("message");
  box.textContent = text;
  box.classList.toggle("error", isError);
}

// el("button", { class: "btn", onclick: fn }, "Save") builds an element. Text always goes in as text.
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "value") node.value = value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children) if (child !== null && child !== undefined && child !== false) node.append(child);
  return node;
}

// A small line icon. `d` is one SVG path; decoration only, so screen readers skip it.
function icon(d, size = 14) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  for (const [k, v] of Object.entries({ width: size, height: size, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", "stroke-width": 2.2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" })) {
    svg.setAttribute(k, v);
  }
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", d);
  svg.append(path);
  return svg;
}
const CLOCK = "M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18zM12 7v5l3 2";
const CLOSE = "M6 6l12 12M18 6L6 18";

// A button that asks once more before doing something you can't undo (no pop-up dialog needed).
function confirmButton(label, confirmLabel, onConfirm) {
  let timer = null;
  const button = el("button", { type: "button", class: "btn-danger", text: label });
  button.addEventListener("click", () => {
    if (button.dataset.armed) {
      clearTimeout(timer);
      onConfirm();
      return;
    }
    button.dataset.armed = "1";
    button.textContent = confirmLabel;
    timer = setTimeout(() => { delete button.dataset.armed; button.textContent = label; }, 4000);
  });
  return button;
}

// --- due dates and the countdown -------------------------------------------------------------------

function dueInfo(task, now = Date.now()) {
  if (task.status === "done") return { text: "Finished", tone: "done", label: "Timer stopped" };
  if (!task.due_at) return { text: "No due date", tone: "none", label: "No countdown" };
  const H = 3600000, D = 24 * H;
  const left = Date.parse(task.due_at) - now;
  if (left < 0) {
    const late = -left;
    const text = late >= D
      ? `Overdue by ${Math.floor(late / D)} ${Math.floor(late / D) === 1 ? "day" : "days"}`
      : `Overdue by ${Math.max(1, Math.floor(late / H))} h`;
    return { text, tone: "overdue", label: "Past the due date" };
  }
  if (left < D) {
    const two = (n) => String(n).padStart(2, "0");
    const text = `Due in ${two(Math.floor(left / H))}:${two(Math.floor((left % H) / 60000))}:${two(Math.floor((left % 60000) / 1000))}`;
    return { text, tone: "soon", label: "Time left" };
  }
  const days = Math.floor(left / D);
  return { text: `${days} ${days === 1 ? "day" : "days"} left`, tone: "ok", label: "Time left" };
}

function dueBadge(task) {
  const info = dueInfo(task);
  return el("span", { class: `badge d-${info.tone}`, dataset: { dueFor: task.id } },
    icon(CLOCK, 12), el("span", { class: "due-text", text: info.text }));
}

// Once a second, only the countdown texts change; nothing else on the page is redrawn.
function tick() {
  for (const node of document.querySelectorAll("[data-due-for]")) {
    const task = tasksById.get(Number(node.dataset.dueFor));
    if (!task) continue;
    const info = dueInfo(task);
    const text = node.querySelector(".due-text");
    if (text && text.textContent !== info.text) text.textContent = info.text;
    const label = node.querySelector(".due-label");
    if (label) label.textContent = info.label;
    node.className = node.className.replace(/\bd-\w+/, `d-${info.tone}`);
  }
}
setInterval(tick, 1000);

function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const two = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${two(d.getHours())}:${two(d.getMinutes())}`;
}

function longDate(iso) {
  return new Date(iso).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

// --- theme -------------------------------------------------------------------------------------------

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  $("theme").setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
}
applyTheme(localStorage.getItem("taskboard.theme")
  || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
$("theme").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("taskboard.theme", next);
  applyTheme(next);
});

// --- announcements (public) -------------------------------------------------------------------

let latestNewsRequest = 0;

async function loadNews() {
  const request = ++latestNewsRequest;
  try {
    const items = await api("GET", "/api/announcements");
    if (request !== latestNewsRequest) return;
    $("news").replaceChildren(...items.map(item => el("li", {}, el("strong", { text: item.title }), " – ", item.body)));
    $("news-status").textContent = "";
  } catch (error) {
    if (request === latestNewsRequest) $("news-status").textContent = `Announcements could not refresh: ${error.message}`;
    throw error;
  }
}

function refreshNews() {
  loadNews().catch(error => console.error("Could not refresh announcements:", error));
}

setInterval(refreshNews, 30000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) {
    refreshNews();
    if (!state.user) loadPracticeHint();
  }
});

// --- signing in and out ------------------------------------------------------------------------

function showSignedIn(user) {
  state.user = user;
  $("welcome").hidden = !!user;
  $("board").hidden = !user;
  $("who").hidden = !user;
  $("view-switch").hidden = !user;
  $("account").querySelector(".message")?.remove();
  if (!user) {
    state.profile = null;
    startChat(null);
    showProfile(false);
    loadPracticeHint();
    loadReset();
    return;
  }
  showResetNotice({ active: false });  // signing in ends any reset that was waiting (you remembered after all)
  showWho({ email: user.email, display_name: "", has_avatar: false, version: 0 });
  loadProfile();
  loadBoard();
}

$("account-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const action = event.submitter?.dataset.action === "signup" ? "signup" : "signin";
  try {
    const user = await api("POST", `/api/${action}`, { email: $("email").value, password: $("password").value });
    $("password").value = "";
    state.selectedId = null;
    showSignedIn(user);
    say(action === "signup" ? "Account created. Press + New list to make your first list." : "");
  } catch (error) {
    alertInCard(error.message);
    if (action === "signin") loadPracticeHint();
  }
});

// Before signing in, the message box is hidden with the board, so errors show in the sign-in card.
function alertInCard(text, isError = true) {
  let box = $("account").querySelector(".message");
  if (!box) {
    box = el("p", { class: "message", role: "alert" });
    $("account").append(box);
  }
  box.classList.toggle("error", isError);
  box.textContent = text;
}

$("signout").addEventListener("click", async () => {
  await api("POST", "/api/signout");
  say("");
  state.lists = [];
  state.selectedId = null;
  showSignedIn(null);
});

// --- the practice accounts' hint on the sign-in card ----------------------------------------------------
// The emails come from the database, so the hint stays right after someone changes Alice's or Bob's email.

async function loadPracticeHint() {
  try {
    const users = await api("GET", "/api/practice-users");
    if (!users.length) return;  // keep the hint written in index.html
    const hint = $("practice-hint");
    const parts = ["Practice users: "];
    users.forEach((u, i) => {
      if (i) parts.push(", ");
      // An administrator may have reset the password without telling the website.
      parts.push(el("code", { text: u.email }), " / ", u.password ? el("code", { text: u.password }) : el("em", { text: "password changed" }));
    });
    parts.push(". Or make your own account.");
    hint.replaceChildren(...parts);
  } catch {
    // The profiles upgrade (05_profiles.sql) isn't there yet: the hint in index.html stays.
  }
}

// --- your profile: picture, name and email -----------------------------------------------------------

const PRESETS = ["fox", "owl", "cat", "whale", "robot", "cactus", "planet", "rocket"];

function avatarContent(holder, profile) {
  if (profile.avatar_preset) {
    holder.replaceChildren(el("img", { src: `/avatars/${profile.avatar_preset}.svg`, alt: "" }));
  } else if (profile.has_avatar) {
    holder.replaceChildren(el("img", { src: `/api/profile/avatar?v=${profile.version}`, alt: "" }));
  } else {
    holder.textContent = (profile.display_name || profile.email || "?").charAt(0);
  }
}

function showWho(profile) {
  state.profile = profile;
  startChat(profile);
  $("who-name").textContent = profile.display_name || profile.email;
  $("who-email").textContent = profile.display_name ? profile.email : "";
  avatarContent($("avatar"), profile);
  avatarContent($("profile-avatar"), profile);
  $("avatar-remove").hidden = !(profile.has_avatar || profile.avatar_preset);
  // The shared practice accounts may only use drawn pictures.
  $("upload-label").hidden = $("upload-note").hidden = Boolean(profile.practice);
  $("practice-picture-note").hidden = !profile.practice;
  $("practice-profile-note").hidden = !profile.practice;
  for (const button of document.querySelectorAll(".preset")) {
    button.setAttribute("aria-pressed", String(button.dataset.preset === profile.avatar_preset));
  }
}

for (const name of PRESETS) {
  const button = el("button", { type: "button", class: "preset", "data-preset": name, "aria-pressed": "false",
    "aria-label": `Use the ${name} drawing` }, el("img", { src: `/avatars/${name}.svg`, alt: "" }));
  button.addEventListener("click", async () => {
    try {
      showWho(await api("PUT", "/api/profile/avatar-preset", { preset: name }));
      sayProfile(`Picture changed to the ${name} drawing.`);
    } catch (error) {
      sayProfile(error.message, true);
    }
  });
  $("presets").append(button);
}

async function loadProfile() {
  try {
    showWho(await api("GET", "/api/profile"));
  } catch (error) {
    say(error.message, true);
  }
}

function sayProfile(text, isError = false) {
  const box = $("profile-message");
  box.textContent = text;
  box.classList.toggle("error", isError);
}

function showProfile(show) {
  $("profile").hidden = !show;
  $("profile-open").setAttribute("aria-expanded", String(show));
  if (!show) return;
  sayProfile("");
  $("display-name").value = state.profile ? state.profile.display_name : "";
  $("new-email").value = state.profile ? state.profile.email : "";
  for (const id of ["email-password", "pw-current", "pw-new", "pw-again"]) $(id).value = "";
  $("display-name").focus();
}

$("profile-open").addEventListener("click", () => showProfile($("profile").hidden));
$("profile-close").addEventListener("click", () => { showProfile(false); $("profile-open").focus(); });
$("profile").addEventListener("keydown", (event) => {
  if (event.key === "Escape") { showProfile(false); $("profile-open").focus(); }
});

$("name-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    showWho(await api("PATCH", "/api/profile", { display_name: $("display-name").value }));
    sayProfile("Name saved.");
    loadNews().catch(error => sayProfile(`Name saved, but announcements could not refresh: ${error.message}`, true));
  } catch (error) {
    sayProfile(error.message, true);
  }
});

$("email-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const profile = await api("POST", "/api/profile/email", { email: $("new-email").value, password: $("email-password").value });
    $("email-password").value = "";
    showWho(profile);
    state.user = { ...state.user, email: profile.email };
    sayProfile(`Email changed to ${profile.email}. Sign in with it from now on.`);
    if (profile.practice) loadPracticeHint();
    loadNews().catch(error => sayProfile(`Email changed, but announcements could not refresh: ${error.message}`, true));
  } catch (error) {
    sayProfile(error.message, true);
  }
});

$("password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const fields = ["pw-current", "pw-new", "pw-again"].map($);
  if (fields[1].value !== fields[2].value) {
    sayProfile("The two new passwords aren't the same.", true);
    fields[2].focus();
    return;
  }
  try {
    await api("POST", "/api/profile/password", {
      current_password: fields[0].value, new_password: fields[1].value, new_password_again: fields[2].value,
    });
    sayProfile("Password changed. Sign in with the new one from now on.");
    if (state.profile && state.profile.practice) loadPracticeHint();
  } catch (error) {
    sayProfile(error.message, true);
  } finally {
    for (const field of fields) field.value = "";  // never leave passwords sitting in the page
  }
});

// The picture is cropped to a square and drawn at 256 x 256 in the browser, then sent as a JPEG, so a large
// photo becomes a small file (usually 10 to 40 KB) before it reaches the database.
function shrinkPicture(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const side = Math.min(img.naturalWidth, img.naturalHeight);
      const canvas = document.createElement("canvas");
      canvas.width = canvas.height = 256;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";  // a transparent PNG gets a white background in the JPEG
      ctx.fillRect(0, 0, 256, 256);
      ctx.drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side, 0, 0, 256, 256);
      URL.revokeObjectURL(url);
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("The picture couldn't be read."))), "image/jpeg", 0.88);
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("That file isn't a picture this browser can read.")); };
    img.src = url;
  });
}

$("avatar-file").addEventListener("change", async () => {
  const file = $("avatar-file").files[0];
  $("avatar-file").value = "";
  if (!file) return;
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
    sayProfile("Choose a PNG, JPEG or WebP picture.", true);
    return;
  }
  try {
    const blob = await shrinkPicture(file);
    const response = await fetch("/api/profile/avatar", { method: "PUT", headers: { "Content-Type": "image/jpeg" }, body: blob });
    const answer = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(answer.error || `The server couldn't do that (error ${response.status}). Please try again in a moment.`);
    showWho(answer);
    sayProfile(`Picture saved (${Math.round(blob.size / 1024)} KB).`);
  } catch (error) {
    sayProfile(error.message, true);
  }
});

$("avatar-remove").addEventListener("click", async () => {
  try {
    showWho(await api("DELETE", "/api/profile/avatar"));
    sayProfile("Picture removed.");
  } catch (error) {
    sayProfile(error.message, true);
  }
});

// --- loading and changing the board ---------------------------------------------------------------

async function loadBoard() {
  try {
    state.lists = await api("GET", "/api/board");
  } catch (error) {
    say(error.message, true);
  }
  render();
}

// Run a change, then reload the board so the page always shows what the database holds.
async function act(change) {
  try {
    await change();
    say("");
  } catch (error) {
    say(error.message, true);
  }
  await loadBoard();
}

function currentList() {
  return state.lists.find((l) => l.id === state.listId) || state.lists[0] || null;
}

function moveTask(task, status) {
  if (task.status === status) return;
  task.status = status;           // move it on the page straight away...
  task.done = status === "done";
  render();
  act(() => api("PATCH", `/api/tasks/${task.id}`, { status }));  // ...then save it and read the board back
}

function addTaskForm(list) {
  const input = el("input", { class: "input", placeholder: "Add a task…", maxlength: 200, required: true, "aria-label": `New task in ${list.name}` });
  return el("form", {
    class: "add-task",
    onsubmit: (event) => {
      event.preventDefault();
      const title = input.value;
      state.focusAddTask = true;
      act(async () => {
        const task = await api("POST", "/api/tasks", { list_id: list.id, title });
        state.selectedId = task.id;
      });
    },
  }, input, el("button", { type: "submit", class: "btn-primary", text: "Add" }));
}

// --- drawing ---------------------------------------------------------------------------------------

function render() {
  tasksById.clear();
  for (const list of state.lists) for (const task of list.tasks) tasksById.set(task.id, task);

  const list = currentList();
  state.listId = list ? list.id : null;
  if (list) localStorage.setItem("taskboard.list", String(list.id));
  if (state.selectedId !== null && !(list && list.tasks.some((t) => t.id === state.selectedId))) state.selectedId = null;

  renderTabs();
  for (const button of document.querySelectorAll("#view-switch .seg")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === state.view));
  }
  $("empty").hidden = !!list;
  $("list-head").hidden = !list;
  $("work").hidden = !list;
  if (!list) return;

  const done = list.tasks.filter((t) => t.status === "done").length;
  const total = list.tasks.length;
  const pct = total ? Math.round((done / total) * 100) : 0;
  $("board-title").textContent = list.name;
  $("summary").textContent = `${total} ${total === 1 ? "task" : "tasks"} · ${done} done`;
  $("progress").setAttribute("aria-valuenow", String(pct));
  $("progress-bar").style.width = `${pct}%`;
  $("progress-text").textContent = `${pct}%`;

  $("columns").hidden = state.view !== "board";
  $("rows").hidden = state.view !== "list";
  if (state.view === "board") renderColumns(list); else renderRows(list);
  renderPanel(list);

  if (state.focusAddTask) {
    state.focusAddTask = false;
    document.querySelector(state.view === "board" ? "#columns .add-task input" : "#rows .add-task input")?.focus();
  }
}

function renderTabs() {
  $("tabs").replaceChildren(...state.lists.map((list) => el("button", {
    type: "button",
    class: "tab",
    "aria-pressed": String(list.id === state.listId),
    text: list.name,
    onclick: () => { state.listId = list.id; state.selectedId = null; render(); },
  })));
}

function renderColumns(list) {
  $("columns").replaceChildren(...COLUMNS.map((column) => {
    const tasks = list.tasks.filter((t) => t.status === column.key);
    const node = el("section", { class: "column", "aria-label": `${column.label}, ${tasks.length} ${tasks.length === 1 ? "task" : "tasks"}` },
      el("div", { class: "column-head" },
        el("span", { class: "column-dot", style: `background:${column.dot}`, "aria-hidden": "true" }),
        el("h2", { text: column.label }),
        el("span", { class: "count", text: String(tasks.length) })),
      ...tasks.map(renderCard),
      tasks.length ? null : el("p", { class: "column-empty", text: "Nothing here yet. Drag a card here." }),
      column.key === "todo" ? addTaskForm(list) : null);

    // Drag and drop: a column accepts a card dragged from another column.
    node.addEventListener("dragover", (event) => {
      if (state.dragId === null) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = "move";
      node.classList.add("over");
    });
    node.addEventListener("dragleave", (event) => {
      if (!node.contains(event.relatedTarget)) node.classList.remove("over");
    });
    node.addEventListener("drop", (event) => {
      event.preventDefault();
      node.classList.remove("over");
      const task = tasksById.get(Number(event.dataTransfer.getData("text/plain")) || state.dragId);
      state.dragId = null;
      if (task) moveTask(task, column.key);
    });
    return node;
  }));
}

function renderCard(task) {
  const priority = task.details && task.details.priority;
  const card = el("article", { class: `task-card${task.id === state.selectedId ? " selected" : ""}`, draggable: "true" },
    el("div", { class: "badges" },
      priority ? el("span", { class: `badge p-${priority}`, text: PRIORITY_LABEL[priority] || priority }) : null,
      dueBadge(task)),
    el("button", {
      type: "button",
      class: `card-title${task.status === "done" ? " struck" : ""}`,
      text: task.title,
      onclick: () => { state.selectedId = task.id; render(); $("panel").querySelector("h2")?.focus(); },
    }),
    task.description ? el("p", { class: "card-desc", text: task.description }) : null);

  card.addEventListener("dragstart", (event) => {
    event.dataTransfer.setData("text/plain", String(task.id));
    event.dataTransfer.effectAllowed = "move";
    state.dragId = task.id;
    requestAnimationFrame(() => card.classList.add("dragging"));
  });
  card.addEventListener("dragend", () => {
    state.dragId = null;
    card.classList.remove("dragging");
    for (const column of document.querySelectorAll(".column.over")) column.classList.remove("over");
  });
  return card;
}

function renderRows(list) {
  const ordered = COLUMNS.flatMap((column) => list.tasks.filter((t) => t.status === column.key));
  $("rows").replaceChildren(
    ...ordered.map((task) => {
      const priority = task.details && task.details.priority;
      const box = el("input", { type: "checkbox", "aria-label": `Done: ${task.title}` });
      box.checked = task.status === "done";
      box.addEventListener("change", () => act(() => api("PATCH", `/api/tasks/${task.id}`, { done: box.checked })));
      return el("div", { class: `task-row${task.id === state.selectedId ? " selected" : ""}` },
        box,
        el("button", {
          type: "button",
          class: `row-title${task.status === "done" ? " struck" : ""}`,
          text: task.title,
          onclick: () => { state.selectedId = task.id; render(); },
        }),
        el("span", { class: `badge s-${task.status}`, text: STATUS_LABEL[task.status] }),
        priority ? el("span", { class: `badge p-${priority}`, text: PRIORITY_LABEL[priority] || priority }) : null,
        dueBadge(task));
    }),
    ordered.length ? null : el("p", { class: "rows-empty", text: "No tasks in this list yet." }),
    addTaskForm(list));
}

function renderPanel(list) {
  const panel = $("panel");
  const task = list.tasks.find((t) => t.id === state.selectedId);
  panel.hidden = !task;
  if (!task) { panel.replaceChildren(); return; }

  const info = dueInfo(task);
  const priority = (task.details && task.details.priority) || "";
  const close = () => { state.selectedId = null; render(); };

  const optionButtons = (label, options, current, onPick) => {
    const id = `group-${label.toLowerCase()}`;
    return el("div", { class: "field" },
      el("span", { class: "field-label", id, text: label }),
      el("div", { class: "segmented", role: "group", "aria-labelledby": id, style: "flex-wrap:wrap" },
        ...options.map(([value, text]) => el("button", {
          type: "button", class: "seg", text, "aria-pressed": String(value === current),
          onclick: () => { if (value !== current) onPick(value); },
        }))));
  };

  const title = el("input", { class: "input", value: task.title, maxlength: 200, required: true });
  const due = el("input", { class: "input", type: "datetime-local", value: toLocalInput(task.due_at) });
  const description = el("textarea", { maxlength: 2000, placeholder: "Add more detail…" });
  description.value = task.description || "";

  const form = el("form", {
    class: "field",
    onsubmit: (event) => {
      event.preventDefault();
      act(() => api("PATCH", `/api/tasks/${task.id}`, {
        title: title.value,
        description: description.value,
        due_at: due.value ? new Date(due.value).toISOString() : null,
      }));
    },
  },
    el("label", { class: "field" }, el("span", { class: "field-label", text: "Title" }), title),
    el("label", { class: "field" }, el("span", { class: "field-label", text: "Due date" }),
      el("span", { class: "row" }, due,
        el("button", { type: "button", class: "btn", text: "Clear", onclick: () => { due.value = ""; } }))),
    el("label", { class: "field" }, el("span", { class: "field-label", text: "Description" }), description),
    el("div", { class: "row" }, el("button", { type: "submit", class: "btn-primary", text: "Save changes" })));

  panel.replaceChildren(
    el("div", { class: "panel-head" },
      el("div", {},
        el("p", { class: "panel-kicker", text: `${list.name} · Task #${task.id}` }),
        el("h2", { id: "panel-title", tabindex: "-1", text: task.title })),
      el("button", { type: "button", class: "icon-btn", "aria-label": "Close details", onclick: close }, icon(CLOSE, 18))),
    el("div", { class: `countdown d-${info.tone}`, dataset: { dueFor: task.id } },
      icon(CLOCK, 28),
      el("div", { class: "field", style: "gap:2px" },
        el("span", { class: "countdown-label due-label", text: info.label }),
        el("span", { class: "countdown-time due-text", role: "timer", text: info.text }),
        el("span", { class: "countdown-date", text: task.due_at ? `Due ${longDate(task.due_at)}` : "Set a due date below to start a countdown" }))),
    optionButtons("Status", COLUMNS.map((c) => [c.key, c.label]), task.status,
      (status) => moveTask(task, status)),
    optionButtons("Priority", [["high", "High"], ["normal", "Normal"], ["low", "Low"], ["", "None"]], priority,
      (value) => act(() => api("PATCH", `/api/tasks/${task.id}`, { priority: value || null }))),
    form,
    el("p", { class: "db-note", text:
      `Saved in public.tasks, id ${task.id}: status = '${task.status}', done = ${task.done}, ` +
      `position = ${task.position}, details = ${JSON.stringify(task.details || {})}` }),
    el("div", { class: "panel-actions" },
      el("span", { class: "muted small", text: "Esc closes this panel." }),
      confirmButton("Delete task", "Click again to delete", () => act(async () => {
        await api("DELETE", `/api/tasks/${task.id}`);
        state.selectedId = null;
      }))));
  panel.onkeydown = (event) => { if (event.key === "Escape") close(); };
}

// --- the toolbar ---------------------------------------------------------------------------------------

for (const button of document.querySelectorAll("#view-switch .seg")) {
  button.addEventListener("click", () => {
    state.view = button.dataset.view;
    localStorage.setItem("taskboard.view", state.view);
    render();
  });
}

function showNewListForm(show) {
  $("new-list").hidden = !show;
  $("new-list-open").hidden = show;
  if (show) $("list-name").focus();
}
$("new-list-open").addEventListener("click", () => showNewListForm(true));
$("new-list-cancel").addEventListener("click", () => showNewListForm(false));
$("new-list").addEventListener("submit", (event) => {
  event.preventDefault();
  const input = $("list-name");
  act(async () => {
    const made = await api("POST", "/api/lists", { name: input.value });
    input.value = "";
    state.listId = made.id;
    state.selectedId = null;
    showNewListForm(false);
  });
});

// "Delete list" asks once more: the first click arms it for four seconds.
const deleteList = confirmButton("Delete list", "Click again: delete the list and its tasks", () => {
  const list = currentList();
  if (!list) return;
  act(async () => {
    await api("DELETE", `/api/lists/${list.id}`);
    state.listId = null;
    state.selectedId = null;
  });
});
deleteList.id = "delete-list";
$("delete-list").replaceWith(deleteList);

$("refresh").addEventListener("click", loadBoard);

// --- testing tools -----------------------------------------------------------------------------------

$("slow").addEventListener("click", async () => {
  const button = $("slow");
  const result = $("slow-result");
  button.disabled = true;
  result.textContent = "Running… the database is busy with this request for 20 seconds.";
  const started = Date.now();
  try {
    await api("POST", "/api/slow", { seconds: 20 });
    result.textContent = "Finished after 20 seconds: the page waited, and nothing was lost.";
  } catch (error) {
    const seconds = Math.round((Date.now() - started) / 1000);
    result.textContent = `Stopped after ${seconds} s: ${error.message}`;
  } finally {
    button.disabled = false;
  }
});

// --- chat (a sidebar on the right) --------------------------------------------------------------------
// Alice and Bob have separate rooms; registered accounts share a members' room. The page asks for new messages every few
// seconds (only those after the last one it has), and stops asking while the tab is hidden: no point talking to an
// empty room. The sidebar folds away to a slim strip; while folded, a badge counts what you missed.

// resetAt: when the server says the room was last emptied (null: never; undefined: not asked yet).
// room: "alice", "bob" or "members", from the last answer (null: not asked yet). week: the week of the last check.
const chat = { open: false, generation: 0, lastId: 0, timer: null, presenceTimer: null, refreshTimer: null,
  suffixLength: null, refreshRequested: false, refreshVersion: 0, resetAt: undefined, room: null, week: null,
  unread: 0, busy: false, request: Promise.resolve(), presenceBusy: false };
const CHAT_EVERY_MS = 4000;
const PRESENCE_EVERY_MS = 15000;
const CHAT_ACTIVITY_KEY = "taskboard.chatActivity";
const DAY_MS = 86400000;
const WEEK_MS = 7 * DAY_MS;

// Alice's and Bob's rooms reload their list each Monday at 00:00 UTC. Nothing is deleted: the page just reads the
// room's kept messages again. (The members' room has Reset chat room instead.)
function chatWeek() {
  return Math.floor((Date.now() + 3 * DAY_MS) / WEEK_MS);  // 1 January 1970 was a Thursday: weeks start on Monday
}

function weeklyRoom() {
  return chat.room !== null && chat.room !== "members";
}

function updateChatRefresh() {
  $("chat-refresh").hidden = !weeklyRoom();
  if (!weeklyRoom()) return;
  const left = Math.max(0, (chatWeek() + 1) * WEEK_MS - 3 * DAY_MS - Date.now());
  const seconds = Math.floor(left / 1000);
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor(seconds % 86400 / 3600);
  const minutes = Math.floor(seconds % 3600 / 60);
  $("chat-refresh").textContent = `Weekly refresh in ${days}d ${hours}h ${minutes}m ${seconds % 60}s (Monday UTC)`;
  if (chat.week !== null && chat.week !== chatWeek()) pollChat();
}

function recordChatActivity() {
  if (!chat.open) return;
  const now = Date.now();
  if (now - (Number(localStorage.getItem(CHAT_ACTIVITY_KEY)) || 0) >= 5000) {
    localStorage.setItem(CHAT_ACTIVITY_KEY, String(now));
  }
}

for (const event of ["pointerdown", "pointermove", "keydown", "scroll", "touchstart"]) {
  window.addEventListener(event, recordChatActivity, { passive: true });
}

async function pollPresence() {
  if (!chat.open || chat.presenceBusy) return;
  const generation = chat.generation;
  chat.presenceBusy = true;
  try {
    const lastActivity = Number(localStorage.getItem(CHAT_ACTIVITY_KEY)) || Date.now();
    const idleSeconds = Math.min(86400, Math.max(0, Math.floor((Date.now() - lastActivity) / 1000)));
    const answer = await api("POST", "/api/chat/presence", {
      nickname: $("chat-nickname").value.trim(), idle_seconds: idleSeconds,
    });
    if (!chat.open || chat.generation !== generation) return;
    const mine = answer.visitors.find((visitor) => visitor.mine);
    $("chat-nick-help").textContent = mine ? `Your chat name: ${mine.nickname}` : "A unique suffix is added to your nickname.";
    if (chat.suffixLength !== null && chat.suffixLength !== answer.suffix_length) {
      chat.refreshRequested = true;
      chat.refreshVersion += 1;
      pollChat();
    }
    $("chat-online-count").textContent = `${answer.online_count} online (including AFK)`;
    $("chat-online-badge").textContent = String(answer.online_count);
    $("chat-online-badge").setAttribute("aria-label", `${answer.online_count} online visitors, including AFK`);
    labelChatToggle();
    $("chat-visitors").replaceChildren(...answer.visitors.map((visitor) =>
      el("li", { text: `${visitor.nickname}${visitor.mine ? " (you)" : ""}: ${visitor.status.toUpperCase()}` })));
    $("chat-presence-error").textContent = "";
  } catch (error) {
    if (!chat.open || chat.generation !== generation) return;
    $("chat-online-count").textContent = "Online visitors: unknown";
    $("chat-online-badge").textContent = "?";
    $("chat-online-badge").setAttribute("aria-label", "Online visitors: unknown");
    labelChatToggle();
    $("chat-visitors").replaceChildren();
    $("chat-presence-error").textContent = error.message;
  } finally {
    if (chat.generation === generation) chat.presenceBusy = false;
  }
}

function chatFolded() {
  return $("chat").classList.contains("folded");
}

function labelChatToggle() {
  const action = chatFolded() ? "Open the chat" : "Fold the chat away";
  $("chat-toggle").setAttribute("aria-label", `${action}. ${$("chat-online-badge").getAttribute("aria-label")}`);
}

function setChatFolded(folded) {
  $("chat").classList.toggle("folded", folded);
  document.body.classList.toggle("chat-folded", folded);
  $("chat-toggle").setAttribute("aria-expanded", String(!folded));
  labelChatToggle();
  localStorage.setItem("taskboard.chatFolded", folded ? "1" : "0");
  if (!folded) {
    chat.unread = 0;
    showUnread();
    scrollChatToEnd();
  }
}

function showUnread() {
  $("chat-unread").hidden = chat.unread === 0;
  $("chat-unread").textContent = chat.unread > 99 ? "99+" : String(chat.unread);
}

function scrollChatToEnd() {
  const log = $("chat-log");
  log.scrollTop = log.scrollHeight;
}

function placeChat() {
  // Start just below the top bar while it is on screen, then use the full height once it has scrolled away.
  $("chat").style.top = `${Math.max(0, document.querySelector(".topbar").getBoundingClientRect().bottom)}px`;
}

function addChatMessages(messages, unreadAfter = 0) {
  const log = $("chat-log");
  const nearEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  for (const m of messages) {
    if (m.id <= chat.lastId) continue;
    chat.lastId = m.id;
    const time = new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    log.append(el("li", { class: m.mine ? "chat-msg mine" : "chat-msg" },
      el("div", { class: "chat-meta" }, el("strong", { text: m.mine ? `${m.nickname} (you)` : m.nickname }),
        el("time", { datetime: m.created_at, text: time })),
      el("div", { class: "chat-text", text: m.body })));
    if (!m.mine && chatFolded() && m.id > unreadAfter) chat.unread += 1;
  }
  // The server keeps the latest 100; the page does too, so a long visit doesn't grow without end.
  while (log.children.length > 100) log.firstElementChild.remove();
  showUnread();
  if (nearEnd || messages.some((m) => m.mine)) scrollChatToEnd();
}

// Returns the check that is on its way, so the reload button can wait for it.
function pollChat() {
  if (chat.open && !chat.busy && !document.hidden) chat.request = readChat();
  return chat.request;
}

async function readChat() {
  const generation = chat.generation;
  const week = chatWeek();
  const refresh = chat.refreshRequested || (weeklyRoom() && chat.week !== null && chat.week !== week);
  const refreshVersion = chat.refreshVersion;
  const previousSuffixLength = chat.suffixLength;
  const previousId = chat.lastId;
  chat.busy = true;
  try {
    const answer = await api("GET", `/api/chat?after=${refresh ? 0 : chat.lastId}`);
    if (!chat.open || chat.generation !== generation) return;
    // Someone emptied the room since the last check. Every message still on the server is newer than the ones on
    // screen, so this answer already holds all of them: clear the list and show just those.
    const wasReset = chat.resetAt !== undefined && answer.reset_at !== chat.resetAt;
    if (chat.resetAt === undefined) showResetNote(answer.reset_at ? `Last reset ${resetTime(answer.reset_at)}.` : "");
    else if (wasReset) showResetNote(`A member emptied the room ${resetTime(answer.reset_at)}.`);
    chat.resetAt = answer.reset_at;
    if (refresh || wasReset) {
      $("chat-log").replaceChildren();
      chat.lastId = 0;
    }
    if (wasReset) chat.unread = 0;
    chat.week = week;
    chat.room = answer.room;
    updateChatRefresh();                                 // the weekly countdown: Alice's and Bob's rooms
    $("chat-reset").hidden = answer.room !== "members";  // Reset chat room: registered accounts only
    if (answer.room !== "members") showResetConfirm(false);
    chat.suffixLength = answer.suffix_length;
    chat.refreshRequested = chat.refreshVersion !== refreshVersion
      || (!refresh && previousSuffixLength !== null && previousSuffixLength !== answer.suffix_length);
    const members = answer.room === "members";
    const room = answer.room.charAt(0).toUpperCase() + answer.room.slice(1);
    $("chat-title").textContent = members ? "Members' room" : `${room}'s room`;
    $("chat-body").placeholder = members ? "Message everyone in the members' room…"
      : `Message everyone signed in as ${room}…`;
    $("chat-room-info").textContent = members
      ? "All signed-up accounts share this room. Alice's and Bob's practice rooms are separate. Your board and profile remain private."
      : `Everyone signed in as ${room} shares this room. The other practice room and the members' room are separate.`;
    $("chat-poll-error").textContent = "";
    addChatMessages(answer.messages, refresh && !wasReset ? previousId : 0);
  } catch (error) {
    if (chat.open && chat.generation === generation) $("chat-poll-error").textContent = error.message;
  } finally {
    if (chat.generation === generation) chat.busy = false;
  }
}

function startChat(profile) {
  const wanted = Boolean(profile && state.user);
  if (wanted === chat.open) return;
  chat.open = wanted;
  chat.generation += 1;
  chat.busy = false;
  chat.presenceBusy = false;
  $("chat").hidden = !wanted;
  document.body.classList.toggle("has-chat", wanted);
  clearInterval(chat.timer);
  clearInterval(chat.presenceTimer);
  clearInterval(chat.refreshTimer);
  $("chat-log").replaceChildren();
  $("chat-visitors").replaceChildren();
  $("chat-online-count").textContent = "Online visitors: unknown";
  $("chat-online-badge").textContent = "?";
  $("chat-online-badge").setAttribute("aria-label", "Online visitors: unknown");
  $("chat-presence-error").textContent = "";
  $("chat-poll-error").textContent = "";
  $("chat-message").textContent = "";
  chat.lastId = 0;
  chat.suffixLength = null;
  chat.refreshRequested = false;
  chat.refreshVersion = 0;
  chat.resetAt = undefined;
  chat.room = null;
  chat.week = null;
  $("chat-refresh").hidden = true;
  $("chat-reset").hidden = true;
  showResetConfirm(false);
  showResetNote("");
  chat.unread = 0;
  if (!wanted) {
    document.body.classList.remove("chat-folded");
    return;
  }
  $("chat-title").textContent = "Chat room";
  $("chat-nickname").value = localStorage.getItem("taskboard.chatNickname") || "";
  localStorage.setItem(CHAT_ACTIVITY_KEY, String(Date.now()));
  showChatTab("chat-room");
  fitPrompt();
  setChatFolded(localStorage.getItem("taskboard.chatFolded") === "1");
  placeChat();
  pollChat();
  pollPresence();
  chat.timer = setInterval(pollChat, CHAT_EVERY_MS);
  chat.presenceTimer = setInterval(pollPresence, PRESENCE_EVERY_MS);
  chat.refreshTimer = setInterval(updateChatRefresh, 1000);
}

// Reset chat room (registered accounts, members' room only): deletes every message on the server, for everyone.
// It asks first, with Cancel focused, because nothing brings the messages back. Other open pages notice the new
// reset time at their next check and clear their lists.
function resetTime(iso) {
  return new Date(iso).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function showResetNote(text, isError = false) {
  $("chat-reset-note").textContent = text;
  $("chat-reset-note").classList.toggle("error", isError);
}

function showResetConfirm(open) {
  $("chat-reset-confirm").hidden = !open;
  $("chat-reset-open").setAttribute("aria-expanded", String(open));
  if (!open) return;
  const count = $("chat-log").children.length;
  $("chat-reset-question").firstElementChild.textContent = count
    ? `Delete all ${count} message${count === 1 ? "" : "s"} in this room, for everyone?`
    : "Delete every message in this room, for everyone?";
  showResetNote("");
  $("chat-reset-no").focus();
}

async function resetChat() {
  const generation = chat.generation;
  let done = false;
  for (const id of ["chat-reset-yes", "chat-reset-no", "chat-reset-open"]) $(id).disabled = true;
  try {
    while (chat.busy) await chat.request;  // a check already on its way lands first...
    chat.busy = true;                      // ...and none starts until the room is empty
    const answer = await api("DELETE", "/api/chat");
    if (!chat.open || chat.generation !== generation) return;
    chat.resetAt = answer.reset_at;  // so the next check doesn't mistake this reset for someone else's
    $("chat-log").replaceChildren();
    chat.unread = 0;
    showUnread();
    showResetConfirm(false);
    showResetNote(`You emptied the room ${resetTime(answer.reset_at)}: ${answer.removed} `
      + `message${answer.removed === 1 ? "" : "s"} deleted.`);
    done = true;
  } catch (error) {
    if (chat.open && chat.generation === generation) showResetNote(error.message, true);
  } finally {
    if (chat.generation === generation) chat.busy = false;
    for (const id of ["chat-reset-yes", "chat-reset-no", "chat-reset-open"]) $(id).disabled = false;
    if (done) $("chat-reset-open").focus();  // the confirmation is gone: keep keyboard users where they were
  }
}

$("chat-reset-open").addEventListener("click", () => showResetConfirm($("chat-reset-confirm").hidden));
$("chat-reset-no").addEventListener("click", () => {
  showResetConfirm(false);
  $("chat-reset-open").focus();
});
$("chat-reset-confirm").addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  showResetConfirm(false);
  $("chat-reset-open").focus();
});
$("chat-reset-yes").addEventListener("click", resetChat);

$("chat-toggle").addEventListener("click", () => setChatFolded(!chatFolded()));
window.addEventListener("scroll", placeChat, { passive: true });
window.addEventListener("resize", placeChat);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) { pollChat(); pollPresence(); }
});

// Two tabs in the sidebar: the conversation, and the rules with the reasons behind them.
function showChatTab(which) {
  for (const [tab, panel] of [["chat-tab-room", "chat-room"], ["chat-tab-info", "chat-info"]]) {
    const on = panel === which;
    $(tab).setAttribute("aria-selected", String(on));
    $(tab).tabIndex = on ? 0 : -1;
    $(panel).hidden = !on;
  }
  if (which === "chat-room") scrollChatToEnd();
}
$("chat-tab-room").addEventListener("click", () => showChatTab("chat-room"));
$("chat-tab-info").addEventListener("click", () => showChatTab("chat-info"));
for (const id of ["chat-tab-room", "chat-tab-info"]) {
  $(id).addEventListener("keydown", (event) => {  // arrow keys move between tabs, as screen-reader users expect
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    const next = id === "chat-tab-room" ? "chat-tab-info" : "chat-tab-room";
    showChatTab(next === "chat-tab-room" ? "chat-room" : "chat-info");
    $(next).focus();
  });
}

// The nickname is a name tag, not a password: remembered in this browser as soon as it's typed.
$("chat-nickname").addEventListener("change", () => {
  localStorage.setItem("taskboard.chatNickname", $("chat-nickname").value.trim());
  pollPresence();
});

// The prompt bar: it grows with the text (up to a few lines), counts characters, and sends on Enter.
function fitPrompt() {
  const box = $("chat-body");
  box.style.height = "auto";
  box.style.height = `${Math.min(box.scrollHeight, 140)}px`;
  const length = box.value.length;
  $("chat-count").textContent = `${length} / 300`;
  $("chat-count").classList.toggle("near", length > 270);
  $("chat-send").disabled = box.value.trim() === "";
}
$("chat-body").addEventListener("input", fitPrompt);
for (const button of document.querySelectorAll(".chat-emoji-options button")) {
  button.addEventListener("click", () => {
    const box = $("chat-body");
    const emoji = button.dataset.emoji;
    if (box.value.length - (box.selectionEnd - box.selectionStart) + emoji.length > box.maxLength) {
      $("chat-message").textContent = "The message is too long to add that emoji.";
      return;
    }
    box.setRangeText(emoji, box.selectionStart, box.selectionEnd, "end");
    $("chat-message").textContent = "";
    fitPrompt();
    box.focus();
  });
}
$("chat-body").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!$("chat-send").disabled) $("chat-form").requestSubmit();
  }
});

$("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const nickname = $("chat-nickname").value.trim();
  const body = $("chat-body").value.trim();
  if (!nickname) {
    $("chat-message").textContent = "Make up a nickname first (at the top): it's how others tell you apart.";
    $("chat-nickname").focus();
    return;
  }
  $("chat-send").disabled = true;
  try {
    const message = await api("POST", "/api/chat", { nickname, body });
    localStorage.setItem("taskboard.chatNickname", nickname);
    $("chat-body").value = "";
    $("chat-message").textContent = "";
    addChatMessages([message]);
  } catch (error) {
    $("chat-message").textContent = error.message;
  } finally {
    fitPrompt();
    $("chat-body").focus();
  }
});

// --- forgot your password ------------------------------------------------------------------------------
// The code is printed in THIS browser's console and nowhere else: the server keeps it in this browser's own signed
// cookie, and only makes one for a browser that has signed in to the account before (backend/password_reset.py).

const reset = { status: { active: false }, timer: null, loggedCode: null };

function untilTime(iso) {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function logResetCode(status) {
  if (!status.code || reset.loggedCode === status.code) return;
  reset.loggedCode = status.code;
  console.log("%cTaskboard: your password reset code", "font-weight:700;font-size:14px;color:#1f7a45");
  console.log(`%c${status.code}`, "font:700 28px/1.3 ui-monospace,Consolas,monospace;letter-spacing:6px");
  console.log(`For ${status.email}. Type it in the "Verify it's your account" window (the link is in the notice `
    + `under the top bar), with your email. It works only in this browser, until ${untilTime(status.expires_at)}.`);
  console.warn("Never paste anything into this console because someone asked you to: it could hand them your "
    + "account. Taskboard only ever asks you to READ your code here.");
}

function showResetNotice(status) {
  reset.status = status;
  clearTimeout(reset.timer);
  const notice = $("reset-notice");
  if (!status.active || state.user) {
    notice.hidden = true;
    return;
  }
  const until = untilTime(status.expires_at);
  if (status.verified) {
    $("reset-notice-text").replaceChildren(
      el("strong", { text: `Code accepted for ${status.email}.` }),
      ` Choose your new password in this browser before ${until}.`);
    $("reset-notice-open").textContent = "Choose a new password";
  } else {
    $("reset-notice-text").replaceChildren(
      el("strong", { text: `Password reset for ${status.email}.` }),
      " Your 6-digit code is in this browser's console: press ", el("kbd", { text: "F12" }),
      " (on a Mac ", el("kbd", { text: "Option+Cmd+J" }), ") and open the ", el("strong", { text: "Console" }),
      ` tab. It works only in this browser, on this computer, until ${until}.`);
    $("reset-notice-open").textContent = "Enter your code";
  }
  notice.hidden = false;
  logResetCode(status);
  // When the 10 minutes run out, ask again: the server forgets the code, and the notice goes away.
  reset.timer = setTimeout(loadReset, Math.max(new Date(status.expires_at) - Date.now(), 0) + 1000);
}

async function loadReset() {
  try {
    showResetNotice(await api("GET", "/api/password-reset"));
  } catch {
    // No notice is better than a broken one; the sign-in card still works.
  }
}

function openResetDialog() {
  const status = reset.status;
  if (!status.active) return;
  const dialog = $("reset-dialog");
  $("verify-form").hidden = status.verified;
  $("newpass-form").hidden = !status.verified;
  $("reset-step").textContent = status.verified ? "Step 2 of 2" : "Step 1 of 2";
  $("reset-title").textContent = status.verified ? "Choose a new password" : "Verify it's your account";
  for (const id of ["verify-message", "newpass-message"]) $(id).textContent = "";
  $("newpass-email").textContent = status.email;
  $("newpass-practice").hidden = !status.practice;
  $("newpass-username").value = status.email;  // lets a password manager save the new password for this email
  if (!dialog.open) dialog.showModal();
  $(status.verified ? "newpass" : "verify-email").focus();
}

for (const button of document.querySelectorAll("dialog [data-close]")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}

$("forgot-open").addEventListener("click", () => {
  $("forgot-email").value = $("email").value;
  $("forgot-message").textContent = "";
  $("forgot-dialog").showModal();
  $("forgot-email").focus();
});

$("forgot-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const status = await api("POST", "/api/password-reset", { email: $("forgot-email").value });
    $("forgot-dialog").close();
    showResetNotice(status);
    $("reset-notice-open").focus();
  } catch (error) {
    $("forgot-message").textContent = error.message;
  }
});

$("reset-notice-open").addEventListener("click", openResetDialog);

$("reset-notice-cancel").addEventListener("click", async () => {
  await api("DELETE", "/api/password-reset").catch(() => {});
  showResetNotice({ active: false });
});

$("verify-code").addEventListener("input", (event) => {
  event.target.value = event.target.value.replace(/\D/g, "").slice(0, 6);  // digits only, as you type
});

$("verify-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const status = await api("POST", "/api/password-reset/verify",
      { email: $("verify-email").value, code: $("verify-code").value });
    $("verify-code").value = "";
    showResetNotice(status);
    openResetDialog();  // the same window moves on to step 2
  } catch (error) {
    $("verify-message").textContent = error.message;
    const status = await api("GET", "/api/password-reset").catch(() => null);
    if (status && !status.active) {  // five wrong tries, or the time ran out: the reset is gone
      $("reset-dialog").close();
      showResetNotice(status);
      alertInCard(error.message);
    }
  }
});

$("newpass-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const done = await api("POST", "/api/password-reset/finish",
      { new_password: $("newpass").value, new_password_again: $("newpass-again").value });
    $("newpass").value = $("newpass-again").value = "";
    $("reset-dialog").close();
    showResetNotice({ active: false });
    $("email").value = done.email;
    $("password").value = "";
    $("password").focus();
    alertInCard("Your password is changed. Sign in with the new one.", false);
    loadPracticeHint();  // on Alice or Bob, the card now shows the new password
  } catch (error) {
    $("newpass-message").textContent = error.message;
  }
});

// --- copies of this page --------------------------------------------------------------------------------

// The author's own addresses: the two Vercel projects, their preview deployments, and your own computer.
const HOME = "https://taskboard-six-iota.vercel.app";
const OWN_HOSTS = ["taskboard-six-iota.vercel.app", "todolist-kanban-six.vercel.app", "localhost", "127.0.0.1", "[::1]"];
const OWN_PREVIEWS = "-10001111s-projects.vercel.app";

// Served from any other address, the page tells the official site where it runs, at most once a day per browser
// (backend/copies.py). Only the page's address is sent, nothing about the visitor. A page opened from a file has
// no address and stays quiet. Whatever happens here, the page itself carries on.
function reportCopy() {
  try {
    const host = location.hostname;
    if (!host || OWN_HOSTS.includes(host) || host.endsWith(OWN_PREVIEWS)) return;
    const today = new Date().toISOString().slice(0, 10);
    if (localStorage.getItem("taskboard.ping") === today) return;
    localStorage.setItem("taskboard.ping", today);
    navigator.sendBeacon(`${HOME}/api/ping`, location.origin + location.pathname);
  } catch {
    // no storage or no sendBeacon in this browser: nothing to report with
  }
}

// --- start -------------------------------------------------------------------------------------------

async function start() {
  try {
    const health = await api("GET", "/api/health");
    const database = health.provider === "Neon" ? "Neon PostgreSQL" : "PostgreSQL";
    $("health").textContent = `Connected to ${database}: version ${health.server_version}.`;
    $("health-dot").className = "dot ok";
    $("tools").hidden = Boolean(health.online);  // the slow query is off on the public site
    if (health.redis) {
      const stats = await api("GET", "/api/stats");
      $("visits").textContent = `Visits so far: ${stats.visits}`;
    }
  } catch (error) {
    $("health").textContent = `Can't reach the server right now: ${error.message} Reload the page to try again.`;
    $("health-dot").className = "dot bad";
  }
  try {
    await loadNews();
    showSignedIn((await api("GET", "/api/me")).user);
  } catch (error) {
    say(error.message, true);
  }
}

reportCopy();
start();
