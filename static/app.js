"use strict";

const app = document.querySelector("#app");
const state = { user: null, generation: 0, cleanup: null, toastTimer: null };
const icons = {
  chat: '<path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6A8.4 8.4 0 0 1 12.5 3h.5a8.5 8.5 0 0 1 8 8v.5Z"/>',
  shield: '<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
  journal: '<rect x="5" y="3" width="15" height="18" rx="2"/><path d="M9 7h7M9 11h7M9 15h5M3 7h3M3 12h3M3 17h3"/>',
  rules: '<path d="M4 6h9m5 0h2M4 12h2m5 0h9M4 18h9m5 0h2"/><circle cx="15.5" cy="6" r="2.5"/><circle cx="8.5" cy="12" r="2.5"/><circle cx="15.5" cy="18" r="2.5"/>',
  logout: '<path d="M9 5H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h4M14 8l4 4-4 4m-5-4h12"/>',
  send: '<path d="m21 3-7 18-4-8-8-4L21 3Zm0 0L10 13"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  edit: '<path d="m15 5 4 4M4 20l4-1 12-12a2.8 2.8 0 0 0-4-4L4 15l-1 6Z"/>',
  refresh: '<path d="M20 8a8 8 0 0 0-14-3L3 8m0-5v5h5M4 16a8 8 0 0 0 14 3l3-3m0 5v-5h-5"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.01"/>',
  mask: '<path d="M4 12h16M7 7l10 10M7 17 17 7"/>',
  block: '<circle cx="12" cy="12" r="9"/><path d="m6 6 12 12"/>',
};
function icon(name) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.info}</svg>`;
}
function brand() {
  return '<div class="brand"><svg class="brand-mark" viewBox="0 0 40 46" fill="none" aria-hidden="true"><path d="M6 5h28v22a8 8 0 0 1-8 8H14l-8 7V5Z" stroke="#a1d0bf" stroke-width="2.3" stroke-linejoin="round"/><path d="M15 15v10m10-10v10" stroke="#a1d0bf" stroke-width="2.8" stroke-linecap="round"/></svg><div><div class="brand-title">тихо</div><div class="brand-tag">место для диалога</div></div></div>';
}
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = String(text);
  return node;
}
function lengthOf(text) { return Array.from(text.trim()).length; }
function usernameInitial(username) { return Array.from(username || "?").slice(0, 2).join("").toUpperCase(); }
function avatar(username) { return element("div", "avatar", usernameInitial(username)); }
function errorText(error) { return error?.message || "Не удалось выполнить запрос. Попробуйте ещё раз."; }
function showToast(message) {
  const node = document.querySelector("#toast");
  node.textContent = message;
  node.hidden = false;
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => { node.hidden = true; }, 3800);
}
async function request(path, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  let response;
  try {
    response = await fetch(path, {
      credentials: "same-origin", ...options,
      headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
      signal: controller.signal,
    });
  } catch (error) {
    throw new Error(error.name === "AbortError" ? "Сервер долго не отвечает. Попробуйте ещё раз." : "Нет связи с сервером. Проверьте подключение и повторите попытку.");
  } finally { clearTimeout(timeout); }
  let data;
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) {
    let detail = data.warning || data.detail;
    if (Array.isArray(detail)) detail = detail.map(item => item.msg).join(". ");
    const error = new Error(typeof detail === "string" ? detail : "Не удалось выполнить запрос.");
    error.status = response.status;
    error.data = data;
    throw error;
  }
  return data;
}
function go(path, replace = false) {
  if (location.pathname !== path) history[replace ? "replaceState" : "pushState"]({}, "", path);
  renderRoute();
}
document.addEventListener("click", event => {
  const link = event.target.closest("a[data-route]");
  if (!link || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  go(link.getAttribute("href"));
});
window.addEventListener("popstate", renderRoute);
function expiredSession() {
  state.user = null;
  go("/login", true);
  const box = document.querySelector("#auth-error");
  if (box) { box.textContent = "Сеанс завершён. Войдите снова."; box.hidden = false; }
}
function showError(box, message) { box.textContent = message; box.hidden = false; }
function submitBusy(button, busy, label) { button.disabled = busy; button.textContent = busy ? "Подождите…" : label; }
function emptyState(title, description, name = "chat") {
  const empty = element("div", "empty-state");
  const picture = element("div", "empty-icon");
  picture.innerHTML = icon(name);
  empty.append(picture, element("h3", "", title), element("p", "", description));
  return empty;
}
function dateParts(value) {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return { date: "—", time: "—", full: "" };
  return {
    date: new Intl.DateTimeFormat("ru", { day: "numeric", month: "long" }).format(date),
    time: new Intl.DateTimeFormat("ru", { hour: "2-digit", minute: "2-digit" }).format(date),
    full: new Intl.DateTimeFormat("ru", { dateStyle: "medium", timeStyle: "short" }).format(date),
  };
}
function renderAuth(register, initialMessage = "") {
  document.title = `${register ? "Регистрация" : "Вход"} — Тихо`;
  app.innerHTML = `<div class="auth-layout"><aside class="auth-story">${brand()}<div class="auth-copy"><div class="eyebrow">пространство для общения</div><h1>Хороший разговор<br>начинается с уважения.</h1><p>Общий чат с автоматической фильтрацией: мат маскируется, угрозы блокируются. Можно сосредоточиться на диалоге.</p><div class="auth-features"><div class="auth-feature">${icon("chat")}Общение в реальном времени</div><div class="auth-feature">${icon("shield")}Проверка до публикации</div><div class="auth-feature">${icon("rules")}Понятные правила фильтрации</div></div></div><div class="auth-foot">Меньше шума. Больше смысла.</div></aside><main class="auth-content"><div class="auth-card"><div class="eyebrow">рады вас видеть</div><h2>${register ? "Присоединяйтесь к диалогу" : "С возвращением"}</h2><p class="auth-intro">${register ? "Создайте аккаунт, чтобы читать и отправлять сообщения в общем чате." : "Войдите в аккаунт, чтобы продолжить общение."}</p><div id="auth-success" class="success-box" role="status" hidden></div><div id="auth-error" class="error-box" role="alert" hidden></div><form id="auth-form"><div class="field"><label for="username">Имя пользователя</label><input id="username" name="username" autocomplete="username" required minlength="3" maxlength="20" pattern="[A-Za-z0-9_]{3,20}" placeholder="Например, alex" spellcheck="false" autocapitalize="none"><small>3–20 символов: латиница, цифры и знак _</small></div><div class="field"><label for="password">Пароль</label><input id="password" name="password" type="password" autocomplete="${register ? "new-password" : "current-password"}" required ${register ? 'minlength="6"' : ""} maxlength="128" placeholder="${register ? "Не менее 6 символов" : "Введите пароль"}"></div>${register ? '<div class="field"><label for="confirm">Повторите пароль</label><input id="confirm" name="confirm" type="password" autocomplete="new-password" required minlength="6" maxlength="128" placeholder="Ещё раз, для проверки"></div>' : ""}<button class="btn btn-primary" type="submit" id="auth-submit">${register ? "Создать аккаунт" : "Войти"}</button></form><p class="auth-switch">${register ? 'Уже есть аккаунт? <a href="/login" data-route>Войти</a>' : 'Впервые здесь? <a href="/register" data-route>Создать аккаунт</a>'}</p><div class="auth-policy">${icon("shield")}<span>Фильтр включён автоматически. Он не учитывает регистр и распознаёт типичные замены букв цифрами, символами и латиницей.</span></div></div></main></div>`;
  if (initialMessage) { const box = document.querySelector("#auth-success"); box.textContent = initialMessage; box.hidden = false; }
  const form = document.querySelector("#auth-form");
  const errorBox = document.querySelector("#auth-error");
  const button = document.querySelector("#auth-submit");
  const currentGeneration = state.generation;
  form.addEventListener("submit", async event => {
    event.preventDefault();
    errorBox.hidden = true;
    const username = form.elements.username.value;
    const password = form.elements.password.value;
    if (register && password !== form.elements.confirm.value) { showError(errorBox, "Пароль и подтверждение не совпадают."); return; }
    submitBusy(button, true, "");
    try {
      const body = register ? { username, password, confirm: form.elements.confirm.value } : { username, password };
      const result = await request(`/api/auth/${register ? "register" : "login"}`, { method: "POST", body: JSON.stringify(body) });
      if (currentGeneration !== state.generation) return;
      if (register) {
        go("/login", true);
        const success = document.querySelector("#auth-success");
        success.textContent = "Аккаунт создан. Войдите с вашим именем и паролем.";
        success.hidden = false;
        document.querySelector("#username").value = username;
        document.querySelector("#password").focus();
      } else {
        state.user = result.user;
        go(state.user.role === "moderator" ? "/moderation" : "/chat", true);
      }
    } catch (error) {
      if (currentGeneration === state.generation) showError(errorBox, errorText(error));
    } finally { if (currentGeneration === state.generation) submitBusy(button, false, register ? "Создать аккаунт" : "Войти"); }
  });
}
function shell(page) {
  const titles = { chat: ["Пространство общения", "Общий чат для всех участников"], moderation: ["Панель модератора", "Контроль качества общения"], rules: ["Панель модератора", "Управление фильтрацией контента"] };
  document.title = `${page === "chat" ? "Общий чат" : page === "moderation" ? "Журнал модерации" : "Правила фильтрации"} — Тихо`;
  app.innerHTML = `<div class="shell"><aside class="sidebar">${brand()}<div class="nav-label">РАБОЧЕЕ ПРОСТРАНСТВО</div><nav class="nav" aria-label="Основная навигация"><a href="/chat" data-route class="${page === "chat" ? "active" : ""}" title="Общий чат" aria-label="Общий чат" ${page === "chat" ? 'aria-current="page"' : ""}>${icon("chat")}Общий чат</a>${state.user.role === "moderator" ? `<a href="/moderation" data-route class="${page === "moderation" ? "active" : ""}" title="Журнал модерации" aria-label="Журнал модерации" ${page === "moderation" ? 'aria-current="page"' : ""}>${icon("journal")}Журнал модерации</a><a href="/rules" data-route class="${page === "rules" ? "active" : ""}" title="Правила фильтрации" aria-label="Правила фильтрации" ${page === "rules" ? 'aria-current="page"' : ""}>${icon("rules")}Правила фильтрации</a>` : ""}</nav><div class="sidebar-bottom"><div class="sidebar-note">${icon("shield")}<p>Диалог под защитой.<br>Каждое сообщение проходит проверку перед публикацией.</p></div><div class="profile"><div id="profile-avatar" class="avatar"></div><div class="profile-copy"><div id="profile-name" class="profile-name"></div><div class="profile-role">${state.user.role === "moderator" ? "Модератор" : "Участник"}</div></div><button type="button" class="icon-btn" id="logout" title="Выйти из аккаунта" aria-label="Выйти из аккаунта">${icon("logout")}</button></div></div></aside><main class="workspace"><header class="topbar"><div><h1>${titles[page][0]}</h1><p class="topbar-sub">${titles[page][1]}</p></div><span class="topbar-note">${icon("shield")}Проверка до публикации</span></header><section class="page ${page === "chat" ? "chat-page" : ""}" id="page"></section></main></div>`;
  document.querySelector("#profile-avatar").textContent = usernameInitial(state.user.username);
  document.querySelector("#profile-name").textContent = state.user.username;
  document.querySelector("#logout").addEventListener("click", async event => {
    event.currentTarget.disabled = true;
    try { await request("/api/auth/logout", { method: "POST" }); state.user = null; go("/login", true); }
    catch (error) { if (error.status === 401) expiredSession(); else { showToast(errorText(error)); const button = document.querySelector("#logout"); if (button) button.disabled = false; } }
  });
  return document.querySelector("#page");
}
function renderRoute() {
  if (state.cleanup) state.cleanup();
  state.cleanup = null;
  state.generation += 1;
  let path = location.pathname.replace(/\/$/, "") || "/";
  if (!state.user) {
    if (path !== "/register" && path !== "/login") { history.replaceState({}, "", "/login"); path = "/login"; }
    renderAuth(path === "/register");
    return;
  }
  if (!["/chat", "/moderation", "/rules"].includes(path) || (state.user.role !== "moderator" && path !== "/chat")) {
    path = state.user.role === "moderator" ? "/moderation" : "/chat";
    history.replaceState({}, "", path);
  }
  if (path === "/chat") renderChat(shell("chat"));
  else if (path === "/moderation") renderJournal(shell("moderation"));
  else renderRules(shell("rules"));
}

function renderChat(page) {
  page.innerHTML = `<div class="chat-head"><div class="room-label"><div class="room-icon" aria-hidden="true">#</div><div><h2>Общий чат</h2><p>Один разговор — разные взгляды</p></div></div><span class="connection" id="connection" role="status">Подключаемся…</span></div><div class="chat-card"><div class="chat-banner">${icon("shield")}Фильтр включён: мат маскируется, угрозы блокируются.</div><div id="messages" class="message-list" role="log" aria-label="Сообщения общего чата" aria-live="polite" aria-relevant="additions"><div class="page-load"><span class="spinner" aria-label="Загрузка сообщений"></span></div></div><form class="composer" id="message-form"><div class="error-box" id="send-error" role="alert" hidden></div><div class="success-box" id="send-note" role="status" hidden></div><label for="message" class="sr-only">Ваше сообщение</label><div class="composer-row"><textarea id="message" name="text" rows="1" placeholder="Напишите сообщение…" maxlength="5000" aria-describedby="message-hint message-count"></textarea><button class="btn btn-primary" id="send-button" type="submit" aria-label="Отправить сообщение">Отправить${icon("send")}</button></div><div class="composer-hints"><span id="message-hint">Enter — отправить · Shift + Enter — новая строка</span><span id="message-count">0 / 500</span></div></form></div><p class="chat-footer">Фильтр распознаёт типичные замены букв цифрами, символами и латиницей, независимо от регистра.</p>`;
  const generation = state.generation;
  const messagesNode = document.querySelector("#messages");
  const form = document.querySelector("#message-form");
  const input = document.querySelector("#message");
  const count = document.querySelector("#message-count");
  const button = document.querySelector("#send-button");
  const errorBox = document.querySelector("#send-error");
  const noteBox = document.querySelector("#send-note");
  const connection = document.querySelector("#connection");
  const draftKey = `tiho-draft-${state.user.id}`;
  const messages = new Map();
  let disposed = false, socket = null, retryTimer = null, heartbeat = null, retries = 0, sending = false, loaded = false, historyLoading = false, historyReloadNeeded = false, online = 0;
  try { input.value = sessionStorage.getItem(draftKey) || ""; } catch { /* Storage can be disabled by browser settings. */ }
  function saveDraft() { try { if (input.value) sessionStorage.setItem(draftKey, input.value); else sessionStorage.removeItem(draftKey); } catch { /* The draft remains in the input. */ } }
  function updateInput() {
    const size = lengthOf(input.value);
    count.textContent = `${size} / 500`;
    count.classList.toggle("over-limit", size > 500);
    button.disabled = sending || size < 1 || size > 500;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 180)}px`;
    saveDraft();
  }
  input.addEventListener("input", () => { errorBox.hidden = true; noteBox.hidden = true; updateInput(); });
  input.addEventListener("keydown", event => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (!button.disabled) form.requestSubmit(); } });
  function renderMessages(forceBottom = false) {
    const nearBottom = messagesNode.scrollHeight - messagesNode.scrollTop - messagesNode.clientHeight < 100;
    const sorted = [...messages.values()].sort((a, b) => a.id - b.id);
    messagesNode.replaceChildren();
    if (!sorted.length) { messagesNode.append(emptyState("Разговор ещё не начался", "Отправьте первое сообщение. Его увидят все участники общего чата.")); return; }
    let previousDate = "";
    for (const message of sorted) {
      const when = dateParts(message.created_at);
      const dayKey = new Date(message.created_at).toDateString();
      if (dayKey !== previousDate) { messagesNode.append(element("div", "date-divider", when.date)); previousDate = dayKey; }
      const row = element("article", `message${message.author === state.user.username ? " own" : ""}`);
      row.dataset.messageId = message.id;
      const body = element("div", "message-body");
      const meta = element("div", "message-meta");
      const time = element("time", "message-time", when.time);
      time.dateTime = message.created_at;
      time.title = when.full;
      meta.append(element("span", "message-author", message.author), time);
      body.append(meta, element("div", "message-text", message.text));
      if (message.is_filtered) { const filtered = element("div", "filtered-note"); filtered.innerHTML = icon("shield"); filtered.append(document.createTextNode("Отфильтровано")); body.append(filtered); }
      row.append(avatar(message.author), body);
      messagesNode.append(row);
    }
    if (forceBottom || nearBottom) messagesNode.scrollTop = messagesNode.scrollHeight;
  }
  function addMessage(message, forceBottom = false) {
    if (!message || !Number.isInteger(message.id)) return;
    if (messages.has(message.id)) {
      if (forceBottom) renderMessages(true);
      return;
    }
    messages.set(message.id, message);
    renderMessages(forceBottom);
  }
  async function loadHistory() {
    if (disposed) return;
    if (historyLoading) { historyReloadNeeded = true; return; }
    historyLoading = true;
    try {
      const result = await request("/api/messages?limit=50");
      if (disposed) return;
      for (const message of result.items) messages.set(message.id, message);
      renderMessages(!loaded);
      loaded = true;
    } catch (error) {
      if (disposed) return;
      if (error.status === 401) { expiredSession(); return; }
      if (!loaded && !messages.size) {
        messagesNode.replaceChildren(emptyState("История пока недоступна", errorText(error), "info"));
        const retry = element("button", "btn btn-secondary", "Повторить загрузку");
        retry.type = "button";
        retry.addEventListener("click", loadHistory);
        messagesNode.firstChild.append(retry);
      }
    } finally {
      historyLoading = false;
      // An HTTP snapshot started before the WebSocket handshake may miss a
      // message. Always repeat that snapshot once the subscription is ready.
      if (historyReloadNeeded && !disposed) { historyReloadNeeded = false; loadHistory(); }
    }
  }
  function updateConnection(connected) {
    connection.classList.toggle("online", connected);
    connection.textContent = connected ? `${online || 1} в сети` : "Восстанавливаем связь…";
    connection.title = connected ? "Новые сообщения появляются автоматически" : "Чат подключится автоматически. Черновик сохранён.";
  }
  function connect() {
    if (disposed) return;
    socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
    socket.addEventListener("open", () => {
      retries = 0;
      updateConnection(true);
      loadHistory();
      clearInterval(heartbeat);
      heartbeat = setInterval(() => { if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "ping" })); }, 20000);
    });
    socket.addEventListener("message", event => {
      if (disposed) return;
      let data;
      try { data = JSON.parse(event.data); } catch { return; }
      if (data.type === "message") addMessage(data.message);
      else if (data.type === "ready" || data.type === "presence") { online = data.online; updateConnection(true); }
    });
    socket.addEventListener("close", event => {
      clearInterval(heartbeat);
      if (disposed) return;
      if (event.code === 1008 || event.code === 4401) { expiredSession(); return; }
      updateConnection(false);
      retryTimer = setTimeout(connect, Math.min(1000 * 2 ** retries++, 15000));
    });
    socket.addEventListener("error", () => { if (!disposed) updateConnection(false); });
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (sending) return;
    const text = input.value;
    const size = lengthOf(text);
    errorBox.hidden = true; noteBox.hidden = true;
    if (size < 1 || size > 500) { showError(errorBox, "Сообщение должно содержать от 1 до 500 символов."); return; }
    sending = true; updateInput();
    try {
      const result = await request("/api/messages", { method: "POST", body: JSON.stringify({ text }) });
      if (disposed) return;
      addMessage(result.message, true);
      if (input.value === text) input.value = "";
      if (result.status === "MASK") { noteBox.textContent = "Сообщение отправлено. Нежелательные фрагменты заменены на ***."; noteBox.hidden = false; }
    } catch (error) {
      if (disposed) return;
      if (error.status === 401) { expiredSession(); return; }
      showError(errorBox, error.data?.status === "BLOCK" ? `Сообщение заблокировано. ${error.message} Черновик сохранён.` : errorText(error));
    } finally {
      sending = false;
      if (!disposed && generation === state.generation) { updateInput(); input.focus(); }
    }
  });
  state.cleanup = () => { disposed = true; saveDraft(); clearTimeout(retryTimer); clearInterval(heartbeat); socket?.close(); };
  updateInput();
  connect();
  // Load history even if the WebSocket handshake is temporarily unavailable.
  loadHistory();
}

function resultBadge(status) {
  const badge = element("span", `badge ${status === "BLOCK" ? "badge-block" : "badge-mask"}`);
  badge.innerHTML = icon(status === "BLOCK" ? "block" : "mask");
  badge.append(document.createTextNode(status === "BLOCK" ? "Заблокировано" : "Маскировка"));
  return badge;
}
function renderJournal(page) {
  page.innerHTML = `<div class="page-heading"><div><h2>Журнал модерации</h2><p>Срабатывания фильтра и решения по сообщениям.</p></div><a href="/rules" data-route class="btn btn-secondary">${icon("rules")}Настроить правила</a></div><div class="error-box" id="journal-error" role="alert" hidden></div><div class="panel"><div class="panel-toolbar"><div class="tabs" role="group" aria-label="Фильтр по результату"><button type="button" class="tab active" data-status="">Все события</button><button type="button" class="tab" data-status="MASK">Маскировка</button><button type="button" class="tab" data-status="BLOCK">Блокировка</button></div><button type="button" id="journal-refresh" class="btn btn-quiet">${icon("refresh")}Обновить</button></div><div id="journal-content"><div class="page-load"><span class="spinner" aria-label="Загрузка журнала"></span></div></div><div class="pagination" id="journal-pagination" hidden><span id="journal-total"></span><div class="pagination-controls"><button type="button" class="btn btn-secondary" id="journal-previous">Назад</button><button type="button" class="btn btn-secondary" id="journal-next">Далее</button></div></div></div><p class="page-note">${icon("info")}Одно сообщение может вызвать несколько правил. Для каждого сработавшего правила сохраняется отдельное событие.</p>`;
  let status = "", offset = 0, disposed = false, version = 0;
  const limit = 20;
  state.cleanup = () => { disposed = true; };
  const content = document.querySelector("#journal-content");
  const errorBox = document.querySelector("#journal-error");
  const previous = document.querySelector("#journal-previous");
  const next = document.querySelector("#journal-next");
  const refresh = document.querySelector("#journal-refresh");
  async function load() {
    const requestVersion = ++version;
    errorBox.hidden = true;
    refresh.disabled = true;
    previous.disabled = true; next.disabled = true;
    document.querySelectorAll("[data-status]").forEach(button => { const selected = button.dataset.status === status; button.classList.toggle("active", selected); button.setAttribute("aria-pressed", String(selected)); });
    try {
      const query = new URLSearchParams({ limit, offset });
      if (status) query.set("status", status);
      const result = await request(`/api/moderation/events?${query}`);
      if (disposed || requestVersion !== version) return;
      content.replaceChildren();
      if (!result.items.length) content.append(emptyState(status ? "Таких событий пока нет" : "Пока всё спокойно", status ? "Выберите другой статус или вернитесь к списку всех событий." : "Здесь появятся срабатывания правил маскировки и блокировки.", "shield"));
      else {
        const wrap = element("div", "table-wrap");
        const table = element("table", "data-table");
        table.innerHTML = '<thead><tr><th scope="col">Дата и время</th><th scope="col">Отправитель</th><th scope="col">Категория</th><th scope="col">Результат</th></tr></thead>';
        const tbody = element("tbody");
        for (const item of result.items) {
          const row = element("tr");
          const when = dateParts(item.created_at);
          const time = element("td", "time-cell", when.date);
          time.append(element("small", "", when.time));
          time.title = when.full;
          const sender = element("td");
          const senderContent = element("div", "sender-cell");
          senderContent.append(avatar(item.sender), element("span", "", item.sender));
          sender.append(senderContent);
          const resultCell = element("td"); resultCell.append(resultBadge(item.result));
          row.append(time, sender, element("td", "", item.category), resultCell);
          tbody.append(row);
        }
        table.append(tbody); wrap.append(table); content.append(wrap);
      }
      document.querySelector("#journal-pagination").hidden = !result.total;
      document.querySelector("#journal-total").textContent = `${offset + 1}–${Math.min(offset + limit, result.total)} из ${result.total} событий`;
      previous.disabled = offset === 0; next.disabled = offset + limit >= result.total;
    } catch (error) {
      if (disposed || requestVersion !== version) return;
      if (error.status === 401) { expiredSession(); return; }
      showError(errorBox, errorText(error));
      content.replaceChildren(emptyState("Не удалось загрузить журнал", "Нажмите «Обновить», чтобы повторить попытку.", "info"));
      document.querySelector("#journal-pagination").hidden = true;
    } finally { if (!disposed && requestVersion === version) refresh.disabled = false; }
  }
  document.querySelectorAll("[data-status]").forEach(button => button.addEventListener("click", () => { status = button.dataset.status; offset = 0; load(); }));
  previous.addEventListener("click", () => { offset = Math.max(0, offset - limit); load(); });
  next.addEventListener("click", () => { offset += limit; load(); });
  refresh.addEventListener("click", load);
  load();
}

function renderRules(page) {
  page.innerHTML = `<div class="page-heading"><div><h2>Правила фильтрации</h2><p>Автофильтр уже включён: мат маскируется, угрозы блокируются.</p></div><button type="button" id="add-rule" class="btn btn-primary">${icon("plus")}Добавить правило</button></div><div id="rules-error" class="error-box" role="alert" hidden></div><div class="panel"><div class="panel-toolbar"><label class="search-wrap">${icon("search")}<span class="sr-only">Поиск по фразе или категории</span><input type="search" id="rule-search" class="search-input" placeholder="Поиск по фразе или категории"></label><label><span class="sr-only">Состояние правил</span><select id="rule-state" class="select-input rules-filter"><option value="all">Все правила</option><option value="active">Активные</option><option value="inactive">Отключённые</option></select></label></div><div id="rules-content"><div class="page-load"><span class="spinner" aria-label="Загрузка правил"></span></div></div><div class="pagination rules-pagination"><div class="rules-page-info" aria-live="polite"><span class="summary-line" id="rules-summary"></span><span id="rules-page-number"></span></div><div class="pagination-controls"><button type="button" id="rules-refresh" class="btn btn-quiet" title="Обновить правила" aria-label="Обновить правила">${icon("refresh")}<span>Обновить</span></button><button type="button" id="rules-previous" class="btn btn-secondary" disabled>Назад</button><button type="button" id="rules-next" class="btn btn-secondary" disabled>Далее</button></div></div></div><p class="page-note">${icon("info")}Правила действуют сразу. Фильтр не учитывает регистр, распознаёт типичные замены букв цифрами, символами и латиницей. Дополнительные фразы ищутся на границах слов; блокировка имеет приоритет.</p><dialog id="rule-dialog" aria-labelledby="rule-dialog-title"><div class="dialog-header"><div><h2 id="rule-dialog-title">Новое правило</h2><p>Точное выражение, которое будет проверять фильтр.</p></div><button type="button" class="icon-btn" id="dialog-close" aria-label="Закрыть форму">${icon("close")}</button></div><form id="rule-form"><div class="dialog-body"><div id="rule-form-error" class="error-box" role="alert" hidden></div><div class="field"><label for="rule-phrase">Фраза</label><input id="rule-phrase" name="phrase" required maxlength="200" placeholder="Слово или выражение"><small>Совпадения ищутся на границах слов.</small></div><div class="field"><label for="rule-category">Категория</label><input id="rule-category" name="category" required maxlength="60" placeholder="Например, оскорбления"></div><div class="field"><label for="rule-action">Действие</label><select id="rule-action" name="action"><option value="MASK">Маскировать фрагмент</option><option value="BLOCK">Блокировать сообщение</option></select><small id="action-hint">Совпавший фрагмент будет заменён на ***.</small></div><label class="check-field"><input type="checkbox" id="rule-active" name="is_active" checked>Правило активно</label></div><div class="dialog-footer"><button class="btn btn-secondary" id="dialog-cancel" type="button">Отмена</button><button class="btn btn-primary" id="rule-save" type="submit">Сохранить правило</button></div></form></dialog>`;
  let rules = [], editing = null, disposed = false, pageIndex = 0;
  const pageSize = 30;
  const content = document.querySelector("#rules-content");
  const errorBox = document.querySelector("#rules-error");
  const search = document.querySelector("#rule-search");
  const filter = document.querySelector("#rule-state");
  const summary = document.querySelector("#rules-summary");
  const pageNumber = document.querySelector("#rules-page-number");
  const previous = document.querySelector("#rules-previous");
  const next = document.querySelector("#rules-next");
  const refresh = document.querySelector("#rules-refresh");
  const dialog = document.querySelector("#rule-dialog");
  const form = document.querySelector("#rule-form");
  const save = document.querySelector("#rule-save");
  const formError = document.querySelector("#rule-form-error");
  function updateActionHint() { document.querySelector("#action-hint").textContent = form.elements.action.value === "MASK" ? "Совпавший фрагмент будет заменён на ***." : "Сообщение не попадёт в чат. Автор сможет исправить черновик."; }
  function openEditor(rule = null) {
    editing = rule;
    form.reset();
    formError.hidden = true;
    document.querySelector("#rule-dialog-title").textContent = rule ? "Изменить правило" : "Новое правило";
    form.elements.phrase.value = rule?.phrase || "";
    form.elements.category.value = rule?.category || "";
    form.elements.action.value = rule?.action || "MASK";
    form.elements.is_active.checked = rule ? Boolean(rule.is_active) : true;
    updateActionHint();
    dialog.showModal();
    form.elements.phrase.focus();
  }
  function renderList() {
    const needle = search.value.trim().toLocaleLowerCase("ru");
    const matched = rules.filter(rule => (!needle || `${rule.phrase} ${rule.category}`.toLocaleLowerCase("ru").includes(needle)) && (filter.value === "all" || Boolean(rule.is_active) === (filter.value === "active")));
    const pageCount = Math.max(1, Math.ceil(matched.length / pageSize));
    pageIndex = Math.max(0, Math.min(pageIndex, pageCount - 1));
    const first = pageIndex * pageSize;
    const displayed = matched.slice(first, first + pageSize);
    content.replaceChildren();
    summary.textContent = `Найдено: ${matched.length} из ${rules.length}`;
    pageNumber.textContent = `${matched.length ? `${first + 1}–${first + displayed.length} · ` : ""}Страница ${pageIndex + 1} из ${pageCount}`;
    previous.disabled = pageIndex === 0;
    next.disabled = pageIndex + 1 >= pageCount;
    if (!displayed.length) {
      content.append(emptyState(rules.length ? "Правила не найдены" : "Добавьте первое правило", rules.length ? "Измените поисковый запрос или выберите другое состояние." : "Задайте фразу и выберите, маскировать её или блокировать сообщение.", "rules"));
      return;
    }
    const wrap = element("div", "table-wrap");
    const table = element("table", "data-table");
    table.innerHTML = '<thead><tr><th scope="col">Фраза</th><th scope="col">Категория</th><th scope="col">Действие</th><th scope="col">Состояние</th><th scope="col"><span class="sr-only">Действия</span></th></tr></thead>';
    const tbody = element("tbody");
    for (const rule of displayed) {
      const row = element("tr");
      const action = element("td"); action.append(resultBadge(rule.action));
      const status = element("td");
      const statusWrap = element("div", "rule-status");
      const toggle = element("button", `switch${rule.is_active ? " on" : ""}`);
      toggle.type = "button";
      toggle.setAttribute("role", "switch"); toggle.setAttribute("aria-checked", String(Boolean(rule.is_active)));
      toggle.setAttribute("aria-label", `${rule.is_active ? "Отключить" : "Включить"} правило: ${rule.phrase}`);
      toggle.title = rule.is_active ? "Отключить правило" : "Включить правило";
      toggle.addEventListener("click", async () => {
        toggle.disabled = true; errorBox.hidden = true;
        try {
          const result = await request(`/api/rules/${rule.id}`, { method: "PUT", body: JSON.stringify({ phrase: rule.phrase, category: rule.category, action: rule.action, is_active: !rule.is_active }) });
          if (disposed) return;
          rules = rules.map(item => item.id === rule.id ? result.rule : item);
          renderList(); showToast(result.rule.is_active ? "Правило включено" : "Правило отключено");
        } catch (error) { if (disposed) return; if (error.status === 401) { expiredSession(); return; } showError(errorBox, errorText(error)); toggle.disabled = false; }
      });
      statusWrap.append(toggle, element("span", "", rule.is_active ? "Активно" : "Отключено")); status.append(statusWrap);
      const actions = element("td");
      const actionsWrap = element("div", "rules-actions");
      const edit = element("button", "icon-btn"); edit.type = "button"; edit.innerHTML = icon("edit"); edit.title = "Изменить правило"; edit.setAttribute("aria-label", `Изменить правило: ${rule.phrase}`); edit.addEventListener("click", () => openEditor(rule));
      actionsWrap.append(edit); actions.append(actionsWrap);
      row.append(element("td", "rule-phrase", rule.phrase), element("td", "", rule.category), action, status, actions); tbody.append(row);
    }
    table.append(tbody); wrap.append(table); content.append(wrap);
  }
  async function load() {
    refresh.disabled = true; errorBox.hidden = true;
    try {
      const result = await request("/api/rules");
      if (disposed) return;
      rules = result.items; renderList();
    } catch (error) {
      if (disposed) return;
      if (error.status === 401) { expiredSession(); return; }
      showError(errorBox, errorText(error));
      if (!rules.length) content.replaceChildren(emptyState("Не удалось загрузить правила", "Нажмите «Обновить», чтобы повторить попытку.", "info"));
    } finally { if (!disposed) refresh.disabled = false; }
  }
  form.addEventListener("submit", async event => {
    event.preventDefault(); formError.hidden = true;
    if (save.disabled) return;
    const editingId = editing?.id;
    const payload = { phrase: form.elements.phrase.value.trim(), category: form.elements.category.value.trim(), action: form.elements.action.value, is_active: form.elements.is_active.checked };
    if (!payload.phrase || !payload.category) { showError(formError, "Заполните фразу и категорию."); return; }
    submitBusy(save, true, "");
    try {
      const result = await request(editingId ? `/api/rules/${editingId}` : "/api/rules", { method: editingId ? "PUT" : "POST", body: JSON.stringify(payload) });
      if (disposed) return;
      if (editingId) rules = rules.map(rule => rule.id === editingId ? result.rule : rule);
      else {
        rules.unshift(result.rule);
        search.value = "";
        filter.value = "all";
        pageIndex = 0;
      }
      renderList(); dialog.close(); showToast("Правило сохранено. Изменения уже действуют.");
    } catch (error) { if (disposed) return; if (error.status === 401) { expiredSession(); return; } showError(formError, errorText(error)); }
    finally { if (!disposed) submitBusy(save, false, "Сохранить правило"); }
  });
  document.querySelector("#add-rule").addEventListener("click", () => openEditor());
  document.querySelector("#dialog-close").addEventListener("click", () => dialog.close());
  document.querySelector("#dialog-cancel").addEventListener("click", () => dialog.close());
  form.elements.action.addEventListener("change", updateActionHint);
  search.addEventListener("input", () => { pageIndex = 0; renderList(); });
  filter.addEventListener("change", () => { pageIndex = 0; renderList(); });
  previous.addEventListener("click", () => { pageIndex -= 1; renderList(); page.scrollTop = 0; });
  next.addEventListener("click", () => { pageIndex += 1; renderList(); page.scrollTop = 0; });
  refresh.addEventListener("click", load);
  state.cleanup = () => { disposed = true; if (dialog.open) dialog.close(); };
  load();
}

async function boot() {
  let failure = "";
  try { const result = await request("/api/auth/me"); state.user = result.user; }
  catch (error) { if (error.status !== 401) failure = errorText(error); }
  renderRoute();
  if (failure) { const box = document.querySelector("#auth-error"); if (box) showError(box, failure); }
}
boot();
