"use strict";

// ---------------------------------------------------------------- helpers
const $ = (selector) => document.querySelector(selector);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const prefs = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* storage disabled */ } },
};

function toast(message) {
  const el = document.createElement("div");
  el.className = "toast";
  el.textContent = message;
  $("#toasts").append(el);
  setTimeout(() => el.remove(), 6000);
}

async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    headers: { "X-Requested-With": "dashboard", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401 && path !== "/login") {
    showLogin();
    throw new Error("Please log in");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => `${d.loc.at(-1)}: ${d.msg}`).join(", ") : detail;
    throw new Error(message || `Request failed (${response.status})`);
  }
  return response.status === 204 ? null : response.json();
}

// Dates from the server are already local ("2026-12-03" or "2026-12-03T09:30:00").
const pad = (n) => String(n).padStart(2, "0");
const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const niceDay = (s) => new Date(s.slice(0, 10) + "T12:00").toLocaleDateString(undefined,
  { weekday: "short", day: "numeric", month: "short" });
const niceTime = (s) => `${niceDay(s)}, ${s.slice(11, 16)}`;
let serverToday = isoDay(new Date());

// A deliberately tiny Markdown renderer. Everything is escaped first.
function markdown(text) {
  const inline = (s) => s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
  let html = "", list = false, code = false;
  for (const line of esc(text).split("\n")) {
    if (line.trim().startsWith("```")) {  // fenced code block
      if (list) { html += "</ul>"; list = false; }
      html += code ? "</code></pre>" : "<pre><code>";
      code = !code;
      continue;
    }
    if (code) { html += line + "\n"; continue; }
    const bullet = line.match(/^\s*[-*] (.*)/);
    if (bullet) {
      if (!list) { html += "<ul>"; list = true; }
      html += `<li>${inline(bullet[1])}</li>`;
      continue;
    }
    if (list) { html += "</ul>"; list = false; }
    const heading = line.match(/^#{1,3} (.*)/);
    if (heading) html += `<h4>${inline(heading[1])}</h4>`;
    else if (line.trim()) html += `<p>${inline(line)}</p>`;
  }
  return html + (list ? "</ul>" : "") + (code ? "</code></pre>" : "");
}

// ---------------------------------------------------------------- state
const PAGES = [
  ["today", "☀️ Today"], ["tasks", "✅ Tasks"], ["notes", "📝 Notes"], ["reminders", "⏰ Reminders"],
  ["chat", "💬 Chat"], ["goals", "🎯 Goals"], ["habits", "🔁 Habits"], ["links", "🔗 Links"], ["settings", "⚙️ Settings"],
];
const KIND = { tasks: "task", notes: "note", goals: "goal", links: "link" };
let page = "today";
let cache = {};                 // items shown on the current page, keyed "type:id"
let collections = [];
const filter = { task: "all", note: "all", goal: "all", link: "all" };
let showDone = false, showArchived = false, tagFilter = "";

const remember = (type, items) => { items.forEach((i) => { cache[`${type}:${i.id}`] = i; }); return items; };
const collectionOf = (item) => collections.find((c) => c.id === item.collection_id);
const badge = (item) => {
  const c = collectionOf(item);
  return c ? `<span><i class="dot" style="background:${esc(c.color)}"></i>${esc(c.name)}</span>` : "";
};
const buttons = (type, id) => `<span class="actions">
  <button class="ghost" data-action="edit" data-type="${type}" data-id="${id}" title="Edit" aria-label="Edit">✏️</button>
  <button class="ghost" data-action="delete" data-type="${type}" data-id="${id}" title="Delete" aria-label="Delete">🗑️</button></span>`;
const list = (items, template, empty) =>
  items.length ? items.map(template).join("") : `<p class="empty">${empty}</p>`;
const head = (title, subtitle = "", action = "") => `<div class="page-head"><div><h1>${title}</h1>
  ${subtitle ? `<p class="sub">${subtitle}</p>` : ""}</div><div class="row">${action}</div></div>`;
const addButton = (type, label) => `<button class="primary" data-action="new" data-type="${type}">+ ${label}</button>`;

// ---------------------------------------------------------------- item templates
function taskRow(t) {
  const late = !t.done && t.due_date && t.due_date < serverToday;
  return `<div class="item ${t.done ? "done" : ""}">
    <input type="checkbox" data-change="task" data-id="${t.id}" ${t.done ? "checked" : ""} aria-label="Done">
    <div class="body"><div class="title">${esc(t.title)}</div>
      <div class="meta">
        ${t.due_date ? `<span class="${late ? "late" : ""}">📅 ${niceDay(t.due_date)}</span>` : ""}
        ${t.priority === 1 ? '<span class="high">High priority</span>' : t.priority === 3 ? "<span>Low priority</span>" : ""}
        ${t.repeat !== "none" ? `<span>🔁 ${t.repeat}</span>` : ""}${badge(t)}
        ${t.description ? `<span>${esc(t.description.slice(0, 120))}</span>` : ""}
      </div></div>${buttons("task", t.id)}</div>`;
}

function reminderRow(r) {
  return `<div class="item ${r.active ? "" : "done"}"><span>⏰</span>
    <div class="body"><div class="title">${esc(r.title)}</div>
      <div class="meta"><span>${niceTime(r.remind_at)}</span>
        ${r.repeat !== "none" ? `<span>🔁 ${r.repeat}</span>` : ""}
        ${r.message ? `<span>${esc(r.message.slice(0, 120))}</span>` : ""}</div></div>
    <button class="ghost" data-action="snooze" data-id="${r.id}" title="Remind me in 1 hour">+1h</button>
    ${buttons("reminder", r.id)}</div>`;
}

function noteCard(n) {
  const tags = n.tags.split(",").map((t) => t.trim()).filter(Boolean);
  return `<article class="card">
    <div class="head"><h3>${n.pinned ? "📌 " : ""}${esc(n.title)}</h3>${buttons("note", n.id)}</div>
    <div class="preview markdown">${markdown(n.content)}</div>
    <div class="meta">${badge(n)}
      ${tags.map((t) => `<button class="ghost tag" data-action="tag" data-tag="${esc(t)}">#${esc(t)}</button>`).join("")}</div>
    <div class="row">
      <button class="ghost" data-action="pin" data-id="${n.id}">${n.pinned ? "Unpin" : "Pin"}</button>
      <button class="ghost" data-action="archive" data-id="${n.id}">${n.archived ? "Restore" : "Archive"}</button>
    </div></article>`;
}

function goalCard(g) {
  return `<article class="card">
    <div class="head"><h3>${g.progress === 100 ? "🏆 " : ""}${esc(g.title)}</h3>${buttons("goal", g.id)}</div>
    <div>${esc(g.description)}</div>
    <div class="bar"><i style="width:${g.progress}%"></i></div>
    <div class="meta"><span>${g.progress}%</span>
      ${g.target_date ? `<span>Target: ${niceDay(g.target_date)}</span>` : ""}${badge(g)}</div>
    <div class="row">
      <button data-action="progress" data-id="${g.id}" data-step="-10">−10%</button>
      <button data-action="progress" data-id="${g.id}" data-step="10">+10%</button></div></article>`;
}

function habitRow(h) {
  return `<div class="item"><div class="body"><div class="title">${esc(h.name)}</div>
    <div class="meta"><span>🔥 ${h.streak} day streak</span></div>
    <div class="week">${h.week.map((d) => `<button class="${d.done ? "on" : ""}" data-action="habit"
      data-id="${h.id}" data-day="${d.day}" title="${d.day}" aria-pressed="${d.done}">
      ${new Date(d.day + "T12:00").toLocaleDateString(undefined, { weekday: "narrow" })}</button>`).join("")}</div>
    </div>${buttons("habit", h.id)}</div>`;
}

// ---------------------------------------------------------------- focus timer
const timer = { left: 25 * 60, end: null };
const timerText = () => `${pad(Math.floor(timer.left / 60))}:${pad(timer.left % 60)}`;
setInterval(() => {
  if (!timer.end) return;
  timer.left = Math.max(0, Math.round((timer.end - Date.now()) / 1000));
  if ($("#timer")) $("#timer").textContent = timerText();
  if (timer.left === 0) {
    timer.end = null;
    timer.left = 25 * 60;
    toast("Focus session finished. Take a break!");
    if (window.Notification?.permission === "granted") {
      navigator.serviceWorker?.ready.then((r) => r.showNotification("Focus session finished"));
    }
    if (page === "today") render();
  }
}, 500);

// ---------------------------------------------------------------- chat
// Kept outside the page so that a refresh never loses a draft or a reply in progress.
const chat = { id: null, draft: "", busy: false, question: "", reply: "", error: "" };

const bubble = (role, content, extra = "") => `<div class="bubble ${role}">
  <div class="markdown">${markdown(content)}</div>${extra}</div>`;

async function chatView() {
  const [status, chats] = await Promise.all([api("/chat/status"), api("/chats")]);
  if (!status.enabled) {
    return head("Chat") + `<section class="panel"><p>Add <code>GEMINI_API_KEY=your-key</code> to the
      <code>.env</code> file, then restart the dashboard. Create a key at
      <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">Google AI Studio</a>.</p></section>`;
  }
  if (chat.id && !chats.some((c) => c.id === chat.id)) chat.id = null;
  const messages = chat.id ? await api(`/chats/${chat.id}/messages`) : [];
  remember("message", messages);
  const sameChat = chat.busy || chat.error;
  const saved = messages.map((m) => bubble(m.role, m.content, m.role === "model"
    ? `<button class="ghost" data-action="save-note" data-id="${m.id}">Save as note</button>` : "")).join("");
  const pending = sameChat ? bubble("user", chat.question)
    + (chat.busy || chat.reply
      ? `<div class="bubble model"><div class="markdown" id="live">${markdown(chat.reply || "Thinking…")}</div></div>` : "") : "";
  return head("Chat", esc(status.model), `<button data-action="chat-new">+ New chat</button>`)
    + `<div class="chips">${chats.map((c) => `<button class="${c.id === chat.id ? "active" : ""}"
        data-action="chat-open" data-id="${c.id}">${esc(c.title)}</button>`).join("")}
        ${chat.id ? '<button class="ghost" data-action="chat-delete" title="Delete this chat" aria-label="Delete this chat">🗑️</button>' : ""}</div>
      <section class="panel">
        <div class="messages" id="messages">${saved + pending || '<p class="empty">Ask anything.</p>'}</div>
        <p class="error">${esc(chat.error)}</p>
        <form class="quick" id="chat-form">
          <textarea name="message" rows="3" maxlength="30000" aria-label="Message"
            placeholder="Message…  (Enter to send, Shift+Enter for a new line)">${esc(chat.draft)}</textarea>
          <button class="primary" ${chat.busy ? "disabled" : ""}>Send</button></form>
      </section>`;
}

async function sendChat() {
  const message = chat.draft.trim();
  if (!message || chat.busy) return;
  Object.assign(chat, { busy: true, question: message, reply: "", error: "", draft: "" });
  const input = $("#chat-form textarea");
  if (input) input.value = "";
  await render();
  const startedIn = chat.id;
  let finished = false;
  try {
    const response = await fetch("/api/chat/send", {
      method: "POST",
      headers: { "X-Requested-With": "dashboard", "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: startedIn, message }),
    });
    if (response.status === 401) { showLogin(); return; }
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {                       // one JSON object per line
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line);
        if (event.delta) {
          chat.reply += event.delta;
          if ($("#live")) $("#live").innerHTML = markdown(chat.reply);
        }
        if (event.error) chat.error = event.error;
        if (event.chat_id) { chat.id = event.chat_id; finished = true; }
      }
    }
    if (!finished && !chat.error) chat.error = "The reply was interrupted.";
  } catch (error) {
    chat.error = error.message;
  } finally {
    chat.busy = false;
    // Nothing was saved: give the message back so it can be sent again.
    if (!finished && !chat.draft) chat.draft = message;
    if (finished) { chat.question = ""; chat.reply = ""; }
    if (finished && chat.error) { toast(chat.error); chat.error = ""; }
    if (page === "chat") await render();
  }
}

// ---------------------------------------------------------------- pages
function collectionChips(kind) {
  const mine = collections.filter((c) => c.kind === kind);
  const chip = (value, label) => `<button class="${filter[kind] === value ? "active" : ""}"
    data-action="filter" data-kind="${kind}" data-value="${value}">${label}</button>`;
  const selected = mine.find((c) => String(c.id) === filter[kind]);
  return `<div class="chips">${chip("all", "All")}${chip("none", "Unsorted")}
    ${mine.map((c) => chip(String(c.id), `<i class="dot" style="background:${esc(c.color)}"></i>${esc(c.name)}`)).join("")}
    <button class="ghost" data-action="new" data-type="collection">+ Collection</button>
    ${selected ? buttons("collection", selected.id) : ""}</div>`;
}

const inCollection = (kind) => (item) => filter[kind] === "all"
  || (filter[kind] === "none" ? item.collection_id === null : String(item.collection_id) === filter[kind]);

const views = {
  chat: chatView,

  async today() {
    const d = await api("/today");
    serverToday = d.date;
    remember("task", [...d.overdue, ...d.due_today, ...d.upcoming, ...d.someday, ...d.completed_today]);
    remember("reminder", d.reminders); remember("habit", d.habits);
    remember("goal", d.goals); remember("note", d.pinned_notes);
    const hour = new Date().getHours();
    const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
    const stat = (value, label, cls = "") => `<div class="panel stat"><b class="${cls}">${value}</b><span>${label}</span></div>`;
    const section = (title, items, template, empty) =>
      `<section class="panel"><h2>${title}</h2>${list(items, template, empty)}</section>`;
    const habitsDone = d.habits.filter((h) => h.done_today).length;
    return head(greeting, new Date(d.date + "T12:00").toLocaleDateString(undefined,
        { weekday: "long", day: "numeric", month: "long", year: "numeric" }))
      + `<form class="quick" id="quick">
          <select name="type" aria-label="Type"><option value="task">Task for today</option><option value="note">Note / idea</option></select>
          <input name="title" placeholder="Quick capture… press Enter" maxlength="300" required>
          <button class="primary">Add</button></form>
        <div class="stats">
          ${stat(d.overdue.length, "Overdue", d.overdue.length ? "late" : "")}
          ${stat(d.due_today.length, "Due today")}
          ${stat(d.completed_today.length, "Done today")}
          ${stat(`${habitsDone}/${d.habits.length}`, "Habits today")}</div>
        <div class="columns"><div class="stack">
          ${d.overdue.length ? section("⚠️ Overdue", d.overdue, taskRow, "") : ""}
          ${section("Today", d.due_today, taskRow, "Nothing due today.")}
          ${section("Next 7 days", d.upcoming, taskRow, "Nothing coming up.")}
          ${section("Things I want to do (no date)", d.someday, taskRow, "Add a task without a date to see it here.")}
          ${d.completed_today.length ? section("Completed today", d.completed_today, taskRow, "") : ""}
        </div><div class="stack">
          ${section("Reminders this week", d.reminders, reminderRow, "No reminders this week.")}
          ${section("Habits", d.habits, habitRow, "No habits yet.")}
          ${section("Goals in progress", d.goals, (g) => `<div class="item"><div class="body">${esc(g.title)}
              <div class="bar"><i style="width:${g.progress}%"></i></div></div><span class="meta">${g.progress}%</span></div>`, "No active goals.")}
          ${section("📌 Pinned notes", d.pinned_notes, (n) => `<div class="item"><div class="body">${esc(n.title)}</div>
              <button class="ghost" data-action="edit" data-type="note" data-id="${n.id}">Open</button></div>`, "Pin a note to keep it here.")}
          <section class="panel"><h2>Focus timer</h2><p class="timer" id="timer">${timerText()}</p>
            <div class="row"><button class="primary" data-action="timer">${timer.end ? "Pause" : "Start"}</button>
            <button data-action="timer-reset">Reset</button></div></section>
        </div></div>`;
  },

  async tasks() {
    const all = remember("task", await api("/tasks"));
    const mine = all.filter(inCollection("task"));
    const shown = mine.filter((t) => showDone || !t.done);
    const doneCount = mine.filter((t) => t.done).length;
    return head("Tasks", `${mine.length - doneCount} open, ${doneCount} done`,
        `<button data-action="toggle-done">${showDone ? "Hide" : "Show"} completed</button>${addButton("task", "Task")}`)
      + collectionChips("task") + `<section class="panel">${list(shown, taskRow, "No tasks here.")}</section>`;
  },

  async notes() {
    const all = remember("note", await api("/notes"));
    const shown = all.filter(inCollection("note")).filter((n) => n.archived === showArchived)
      .filter((n) => !tagFilter || n.tags.split(",").map((t) => t.trim()).includes(tagFilter));
    return head("Notes", showArchived ? "Archived notes" : "Ideas, projects and anything else",
        `${tagFilter ? `<button data-action="tag" data-tag="">#${esc(tagFilter)} ✕</button>` : ""}
         <button data-action="toggle-archived">${showArchived ? "Back to notes" : "Archive"}</button>${addButton("note", "Note")}`)
      + collectionChips("note") + `<div class="grid">${list(shown, noteCard, "No notes here.")}</div>`;
  },

  async reminders() {
    const all = remember("reminder", await api("/reminders"));
    return head("Reminders", "You get a notification at the time you choose", addButton("reminder", "Reminder"))
      + `<div class="stack"><section class="panel"><h2>Upcoming</h2>
          ${list(all.filter((r) => r.active), reminderRow, "No upcoming reminders.")}</section>
        <section class="panel"><h2>Past or paused</h2>
          ${list(all.filter((r) => !r.active), reminderRow, "Nothing here.")}</section></div>`;
  },

  async goals() {
    const all = remember("goal", await api("/goals"));
    return head("Goals", "Things you set out to do", addButton("goal", "Goal")) + collectionChips("goal")
      + `<div class="grid">${list(all.filter(inCollection("goal")), goalCard, "No goals here.")}</div>`;
  },

  async habits() {
    const all = remember("habit", await api("/habits"));
    return head("Habits", "Click a day to check it off", addButton("habit", "Habit"))
      + `<section class="panel">${list(all, habitRow, "No habits yet.")}</section>`;
  },

  async links() {
    const all = remember("link", await api("/links"));
    return head("Links", "Your shortcuts", addButton("link", "Link")) + collectionChips("link")
      + `<div class="grid">${list(all.filter(inCollection("link")), (l) => `<article class="card">
          <div class="head"><h3><a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.title)}</a></h3>
          ${buttons("link", l.id)}</div><div class="meta"><span>${esc(l.url)}</span>${badge(l)}</div></article>`,
        "No links here.")}</div>`;
  },

  async settings() {
    const push = await api("/push/key");
    return head("Settings") + `<div class="stack">
      <section class="panel"><h2>Notifications</h2>
        <p>${push.enabled ? "Turn this on once on each device (computer, phone)."
          : "Push is not configured: add the VAPID keys to your .env file. Reminders still show inside the app."}</p>
        <div class="row"><button class="primary" data-action="enable-push" ${push.enabled ? "" : "disabled"}>Enable on this device</button>
        <button data-action="test-push" ${push.enabled ? "" : "disabled"}>Send a test</button></div></section>
      <section class="panel"><h2>Backup</h2><p>Download all your data as a JSON file.</p>
        <button data-action="export">Download backup</button></section>
      <section class="panel"><h2>Session</h2><button data-action="logout">Log out</button></section></div>`;
  },
};

async function searchView(term) {
  const results = await api("/search?q=" + encodeURIComponent(term));
  for (const r of results) remember(r.type, [r]);
  return head("Search", `${results.length} result(s) for “${esc(term)}”`)
    + `<section class="panel">${list(results, (r) => `<div class="item">
        <span class="tag">${r.type}</span><div class="body">${esc(r.title)}</div>
        ${buttons(r.type, r.id)}</div>`, "Nothing found.")}</section>`;
}

let renderId = 0;
async function render() {
  const mine = ++renderId;      // ignore answers that arrive after a newer render
  const term = $("#search").value.trim();
  try {
    const nextCollections = await api("/collections");
    if (mine !== renderId) return;
    collections = nextCollections;
    cache = {};
    remember("collection", collections);
    const html = term ? await searchView(term) : await views[page]();
    if (mine !== renderId) return;
    const typed = $("#quick input")?.value, focused = document.activeElement?.closest("#quick");
    const typing = document.activeElement?.closest("#chat-form");
    $("#view").innerHTML = html;
    if (typing) $("#chat-form textarea")?.focus();
    if ($("#messages")) $("#messages").scrollTop = $("#messages").scrollHeight;
    if (typed && $("#quick input")) $("#quick input").value = typed;
    if (focused) $("#quick input")?.focus();
  } catch (error) {
    toast(error.message);
  }
}

// ---------------------------------------------------------------- forms
const REPEAT = [["none", "Never"], ["daily", "Every day"], ["weekly", "Every week"], ["monthly", "Every month"]];
const title = { name: "title", label: "Title", required: true, maxlength: 300 };
const area = (name, label, rows = 3) => ({ name, label, type: "textarea", rows });
const inCollectionField = { name: "collection_id", label: "Collection", type: "collection" };

const FORMS = {
  task: { path: "/tasks", fields: [title, area("description", "Details"),
    { name: "due_date", label: "Due date", type: "date" },
    { name: "priority", label: "Priority", type: "select", number: true, options: [[1, "High"], [2, "Normal"], [3, "Low"]], initial: 2 },
    { name: "repeat", label: "Repeat", type: "select", options: REPEAT }, inCollectionField] },
  note: { path: "/notes", fields: [title,
    area("content", "Content (supports # headings, - lists, **bold**, `code`)", 12),
    { name: "tags", label: "Tags, separated by commas", maxlength: 300 }, inCollectionField,
    { name: "pinned", label: "Pin to Today", type: "checkbox" }] },
  reminder: { path: "/reminders", fields: [title, area("message", "Message"),
    { name: "remind_at", label: "When", type: "datetime-local", required: true },
    { name: "repeat", label: "Repeat", type: "select", options: REPEAT },
    { name: "active", label: "Active", type: "checkbox", initial: true }] },
  goal: { path: "/goals", fields: [title, area("description", "Why / details"),
    { name: "target_date", label: "Target date", type: "date" },
    { name: "progress", label: "Progress (%)", type: "number", number: true, min: 0, max: 100, initial: 0 },
    inCollectionField] },
  habit: { path: "/habits", fields: [{ name: "name", label: "Habit", required: true, maxlength: 200 }] },
  link: { path: "/links", fields: [{ ...title, maxlength: 200 },
    { name: "url", label: "Address (https://…)", type: "url", required: true }, inCollectionField] },
  collection: { path: "/collections", fields: [{ name: "name", label: "Name", required: true, maxlength: 100 },
    { name: "color", label: "Color", type: "color", initial: "#6366f1" }] },
};

function fieldHtml(field, value, type) {
  const attrs = `name="${field.name}" ${field.required ? "required" : ""} ${field.maxlength ? `maxlength="${field.maxlength}"` : ""}`;
  if (field.type === "checkbox") {
    return `<label class="check"><input type="checkbox" ${attrs} ${value ? "checked" : ""}> ${field.label}</label>`;
  }
  let control;
  if (field.type === "textarea") {
    control = `<textarea ${attrs} rows="${field.rows}">${esc(value)}</textarea>`;
  } else if (field.type === "select" || field.type === "collection") {
    const options = field.type === "select" ? field.options
      : [["", "Unsorted"], ...collections.filter((c) => c.kind === type).map((c) => [c.id, c.name])];
    control = `<select ${attrs}>${options.map(([v, label]) =>
      `<option value="${v}" ${String(v) === String(value ?? "") ? "selected" : ""}>${esc(label)}</option>`).join("")}</select>`;
  } else {
    const shown = field.type === "datetime-local" && value ? value.slice(0, 16) : value;
    control = `<input type="${field.type || "text"}" ${attrs} value="${esc(shown)}"
      ${field.min !== undefined ? `min="${field.min}" max="${field.max}"` : ""}>`;
  }
  return `<label>${field.label}${control}</label>`;
}

function openForm(type, item) {
  const spec = FORMS[type];
  const kind = KIND[page];
  const initial = (field) => {
    if (item) return item[field.name];
    if (field.type === "collection") return Number(filter[type]) || "";
    if (field.type === "datetime-local") {
      const d = new Date(Date.now() + 3600e3);
      return `${isoDay(d)}T${pad(d.getHours())}:00`;
    }
    return field.initial ?? "";
  };
  const dialog = $("#dialog");
  dialog.innerHTML = `<form><h2>${item ? "Edit" : "New"} ${type}</h2>
    ${spec.fields.map((f) => fieldHtml(f, initial(f), type)).join("")}
    <p class="error"></p><div class="row end">
    <button type="button" data-action="close">Cancel</button><button class="primary">Save</button></div></form>`;
  dialog.querySelector("form").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.target;
    const data = {};
    for (const field of spec.fields) {
      const input = form.elements[field.name];
      let value = field.type === "checkbox" ? input.checked : input.value;
      if (field.type === "collection") value = value ? Number(value) : null;
      else if (field.type === "date") value = value || null;
      else if (field.number) value = Number(value);
      // When editing, send only what changed (so an old reminder can still be renamed).
      const before = item && (field.type === "datetime-local" ? item[field.name].slice(0, 16) : item[field.name]);
      if (!item || value !== before) data[field.name] = value;
    }
    if (type === "collection" && !item) data.kind = kind;
    try {
      await api(item ? `${spec.path}/${item.id}` : spec.path, item ? "PATCH" : "POST", data);
      dialog.close();
      render();
    } catch (error) {
      form.querySelector(".error").textContent = error.message;
    }
  };
  dialog.showModal();
}

// ---------------------------------------------------------------- notifications
let lastSeen = null;
async function checkNotifications() {
  if ($("#app").hidden) return;
  if (document.hidden) {  // a push subscription already covers a background tab
    const registration = await navigator.serviceWorker?.getRegistration();
    if (await registration?.pushManager?.getSubscription()) return;
  }
  const items = await api("/notifications").catch(() => null);
  if (!items) return;
  const unread = items.filter((n) => !n.read).length;
  $("#badge").hidden = unread === 0;
  $("#badge").textContent = unread;
  const newest = items[0]?.id ?? 0;
  if (lastSeen !== null && newest > lastSeen) {
    items.filter((n) => n.id > lastSeen).reverse().forEach((n) => toast(`⏰ ${n.title}`));
    // Without a push subscription, show the system notification from the open tab.
    const registration = await navigator.serviceWorker?.getRegistration();
    if (registration && window.Notification?.permission === "granted"
        && !(await registration.pushManager?.getSubscription())) {
      items.filter((n) => n.id > lastSeen).forEach((n) => registration.showNotification(n.title, { body: n.body }));
    }
    if (!$("#dialog").open) render();
  }
  lastSeen = newest;
}

async function enablePush() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    throw new Error("This browser does not support push. On iPhone, add the site to your Home Screen first.");
  }
  if (await Notification.requestPermission() !== "granted") throw new Error("Notifications were blocked");
  const { publicKey } = await api("/push/key");
  await navigator.serviceWorker.register("/sw.js");
  const registration = await navigator.serviceWorker.ready;
  const key = Uint8Array.from(atob(publicKey.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const subscription = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  await api("/push/subscribe", "POST", subscription.toJSON());
  toast("Notifications enabled on this device");
}

// ---------------------------------------------------------------- events
const actions = {
  new: (el) => openForm(el.dataset.type),
  edit: (el) => openForm(el.dataset.type, cache[`${el.dataset.type}:${el.dataset.id}`]),
  close: () => $("#dialog").close(),
  async delete(el) {
    const { type, id } = el.dataset;
    const warning = type === "collection" ? "Delete this collection? Its items are kept as Unsorted." : `Delete this ${type}?`;
    if (!confirm(warning)) return;
    await api(`${FORMS[type].path}/${id}`, "DELETE");
    if (type === "collection") filter[KIND[page]] = "all";
    render();
  },
  filter(el) { filter[el.dataset.kind] = el.dataset.value; render(); },
  tag(el) { tagFilter = el.dataset.tag; render(); },
  "toggle-done"() { showDone = !showDone; render(); },
  "toggle-archived"() { showArchived = !showArchived; render(); },
  async pin(el) { await api(`/notes/${el.dataset.id}`, "PATCH", { pinned: !cache[`note:${el.dataset.id}`].pinned }); render(); },
  async archive(el) { await api(`/notes/${el.dataset.id}`, "PATCH", { archived: !cache[`note:${el.dataset.id}`].archived }); render(); },
  async progress(el) {
    const progress = Math.min(100, Math.max(0, cache[`goal:${el.dataset.id}`].progress + Number(el.dataset.step)));
    await api(`/goals/${el.dataset.id}`, "PATCH", { progress });
    render();
  },
  async habit(el) { await api(`/habits/${el.dataset.id}/toggle/${el.dataset.day}`, "POST"); render(); },
  async snooze(el) { await api(`/reminders/${el.dataset.id}/snooze`, "POST", { minutes: 60 }); toast("I'll remind you in 1 hour"); render(); },
  "chat-new"() { if (chat.busy) return; chat.id = null; chat.error = ""; render(); },
  "chat-open"(el) { if (chat.busy) return; chat.id = Number(el.dataset.id); chat.error = ""; render(); },
  async "chat-delete"() {
    if (chat.busy || !confirm("Delete this chat?")) return;
    await api(`/chats/${chat.id}`, "DELETE");
    chat.id = null;
    chat.error = "";
    render();
  },
  async "save-note"(el) {
    const { content } = cache[`message:${el.dataset.id}`];
    const first = content.split("\n").find((l) => l.trim()) || "Chat answer";
    await api("/notes", "POST", { title: first.replace(/[#*`]/g, "").trim().slice(0, 100) || "Chat answer",
      content: content.slice(0, 100000), tags: "chat" });
    toast("Saved to Notes");
  },
  timer() {
    timer.end = timer.end ? null : Date.now() + timer.left * 1000;
    render();
  },
  "timer-reset"() { timer.end = null; timer.left = 25 * 60; render(); },
  async bell() {
    const box = $("#inbox");
    if (!box.hidden) { box.hidden = true; return; }
    const items = await api("/notifications");
    box.innerHTML = "<h2>Notifications</h2>" + list(items, (n) => `<div class="item"><div class="body">
      ${n.read ? "" : "🔵 "}${esc(n.title)}<div class="meta"><span>${niceTime(n.created_at)}</span><span>${esc(n.body)}</span></div></div></div>`,
      "Nothing yet.");
    box.hidden = false;
    await api("/notifications/read", "POST");
    $("#badge").hidden = true;
  },
  theme() {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    prefs.set("theme", next);
  },
  "enable-push": enablePush,
  async "test-push"() {
    const { sent } = await api("/push/test", "POST");
    toast(sent ? `Sent to ${sent} device(s)` : "No device received it. Click “Enable on this device” first.");
  },
  async export() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(await api("/export"), null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: `dashboard-backup-${isoDay(new Date())}.json` });
    a.click();
    URL.revokeObjectURL(url);
  },
  async logout() { await api("/logout", "POST"); showLogin(); },
};

document.addEventListener("click", async (event) => {
  const el = event.target.closest("[data-action]");
  if (!el) return;
  try { await actions[el.dataset.action](el); } catch (error) { toast(error.message); }
});

document.addEventListener("change", async (event) => {
  if (event.target.dataset.change !== "task") return;
  try {
    await api(`/tasks/${event.target.dataset.id}`, "PATCH", { done: event.target.checked });
  } catch (error) { toast(error.message); }
  render();
});

document.addEventListener("submit", async (event) => {
  if (event.target.id !== "quick") return;
  event.preventDefault();
  const form = event.target;
  const name = form.elements.title.value.trim();
  if (!name) return;
  try {
    if (form.elements.type.value === "note") await api("/notes", "POST", { title: name });
    else await api("/tasks", "POST", { title: name, due_date: serverToday });
    form.reset();
    toast("Saved");
    await render();
    $("#quick input")?.focus();
  } catch (error) { toast(error.message); }
});

document.addEventListener("input", (event) => {
  if (event.target.closest("#chat-form")) chat.draft = event.target.value;
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.target.closest("#chat-form")) {
    event.preventDefault();
    sendChat();
  }
});
document.addEventListener("submit", (event) => {
  if (event.target.id !== "chat-form") return;
  event.preventDefault();
  sendChat();
});

let searchDelay;
$("#search").addEventListener("input", () => { clearTimeout(searchDelay); searchDelay = setTimeout(render, 250); });
document.addEventListener("keydown", (event) => {
  if (event.key === "/" && !event.target.closest("input, textarea, select, dialog")) {
    event.preventDefault();
    $("#search").focus();
  }
});

// ---------------------------------------------------------------- startup
function route() {
  page = location.hash.slice(1) in views ? location.hash.slice(1) : "today";
  $("#nav").innerHTML = PAGES.map(([id, label]) =>
    `<a href="#${id}" class="${id === page ? "active" : ""}">${label}</a>`).join("");
  $("#search").value = "";
  tagFilter = "";
  render();
}

function showLogin() {
  $("#app").hidden = true;
  $("#login").hidden = false;
  if ($("#dialog").open) $("#dialog").close();
  $("#view").innerHTML = "";
}

async function start() {
  try { await api("/collections"); } catch { showLogin(); return; }
  $("#login").hidden = true;
  $("#app").hidden = false;
  route();
  checkNotifications();
}

$("#login").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("#login-error").textContent = "";
  try {
    await api("/login", "POST", { password: event.target.elements.password.value });
    event.target.reset();
    start();
  } catch (error) { $("#login-error").textContent = error.message; }
});

window.addEventListener("hashchange", () => { if (!$("#app").hidden) route(); });
// Coming back to the tab the next morning shows fresh data.
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !$("#app").hidden && !$("#dialog").open) { render(); checkNotifications(); }
});
setInterval(checkNotifications, 30000);  // answered from server memory, not the database

document.documentElement.dataset.theme = prefs.get("theme")
  || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
start();
