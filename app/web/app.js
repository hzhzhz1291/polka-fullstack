"use strict";

const byId = (id) => document.getElementById(id);
const state = {
  token: sessionStorage.getItem("polka-access"),
  user: null,
  genre: "",
  page: "catalog",
  nextBook: null,
  register: false,
  searchVersion: 0,
};

function element(tag, className, text) {
  const result = document.createElement(tag);
  if (className) result.className = className;
  if (text !== undefined) result.textContent = text;
  return result;
}

function action(text, style, handler) {
  const button = element("button", "button " + style, text);
  button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await handler();
    } finally {
      button.disabled = false;
    }
  });
  return button;
}

function message(id, text) {
  const node = byId(id);
  node.textContent = text || "";
  node.hidden = !text;
}

let feedbackTimer;
function notify(text) {
  message("feedback", text);
  window.clearTimeout(feedbackTimer);
  feedbackTimer = window.setTimeout(() => message("feedback", ""), 4300);
}

function setSession(token, user) {
  state.token = token;
  state.user = user;
  if (token) sessionStorage.setItem("polka-access", token);
  else sessionStorage.removeItem("polka-access");
  byId("account-button").textContent = user ? "Выйти" : "Войти";
  message("user-name", user?.name);
  byId("add-book").hidden = user?.role !== "admin";
}

async function api(path, { method = "GET", data, form } = {}) {
  const headers = {};
  if (state.token) headers.Authorization = "Bearer " + state.token;
  if (data) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { method, headers, body: data ? JSON.stringify(data) : form });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && state.token && path !== "/auth/login") setSession(null, null);
    const detail = typeof result.detail === "string" ? result.detail : "Проверь данные и попробуй ещё раз.";
    throw new Error(response.status >= 500 ? "Сервис сейчас недоступен. Попробуй позже." : detail);
  }
  return result;
}

function empty(target, title, detail, signIn = false) {
  const box = element("div", "empty");
  box.append(element("h3", null, title), element("p", null, detail));
  if (signIn) box.append(action("Войти", "primary", () => openAuth()));
  target.replaceChildren(box);
}

function pluralBooks(count) {
  const last = count % 10;
  const lastTwo = count % 100;
  if (lastTwo >= 11 && lastTwo <= 14) return count + " книг";
  if (last === 1) return count + " книга";
  if (last >= 2 && last <= 4) return count + " книги";
  return count + " книг";
}

function bookCard(book) {
  const card = element("article", "book-card");
  const cover = element("div", "cover " + book.cover);
  cover.setAttribute("aria-hidden", "true");
  cover.append(element("span", "cover-author", book.author), element("strong", "cover-title", book.title));

  const content = element("div", "card-content");
  content.append(element("p", "meta", book.genre + " · " + book.year),
                 element("h3", null, book.title), element("p", "author", book.author));
  const buttons = element("div", "card-actions");
  const label = book.available ? "Свободна" : "На руках";
  const borrowButton = action(book.available ? "Взять книгу" : "Выдана", "subtle", () => borrow(book.id));
  borrowButton.disabled = !book.available;
  borrowButton.setAttribute("aria-label", borrowButton.textContent + " «" + book.title + "»");
  buttons.append(element("span", book.available ? "badge good" : "badge", label), borrowButton);
  content.append(buttons);
  card.append(cover, content);
  return card;
}

async function showBooks() {
  const version = ++state.searchVersion;
  const params = new URLSearchParams();
  if (byId("query").value.trim()) params.set("q", byId("query").value.trim());
  if (state.genre) params.set("genre", state.genre);
  if (byId("available").checked) params.set("available", "true");
  try {
    const books = await api("/api/books?" + params);
    if (version !== state.searchVersion) return;
    message("book-count", pluralBooks(books.length));
    if (books.length === 0) {
      empty(byId("book-list"), "Книг не нашлось", "Измени запрос или сбрось фильтры.");
    } else {
      byId("book-list").replaceChildren(...books.map(bookCard));
    }
  } catch (error) {
    if (version === state.searchVersion) empty(byId("book-list"), "Каталог не загрузился", error.message);
  }
}

async function borrow(id) {
  if (!state.user) {
    openAuth(id);
    return;
  }
  try {
    const loan = await api("/api/loans", { method: "POST", data: { book_id: id } });
    notify("Книга выдана до " + formatDate(loan.due_at) + ".");
    await showBooks();
    if (state.page === "loans") await showLoans();
  } catch (error) {
    notify(error.message);
    await showBooks();
  }
}

function formatDate(value) {
  return new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" }).format(new Date(value));
}

function record(title, text, control) {
  const row = element("article", "record");
  const body = element("div");
  body.append(element("h3", null, title), element("p", null, text));
  row.append(body, control);
  return row;
}

async function showLoans() {
  const target = byId("loan-list");
  if (!state.user) {
    empty(target, "Войди, чтобы увидеть свои книги", "Здесь будут текущие выдачи и история возвратов.", true);
    return;
  }
  try {
    const loans = await api("/api/loans");
    if (!loans.length) {
      empty(target, "Здесь пока пусто", "Возьми книгу в каталоге, и она появится в этом списке.");
      return;
    }
    target.replaceChildren(...loans.map(loan => {
      const description = loan.book.author + " · " +
        (loan.returned_at ? "Возвращена " + formatDate(loan.returned_at) : "Вернуть до " + formatDate(loan.due_at));
      const control = loan.returned_at ? element("span", "badge good", "Возвращена") :
        action("Вернуть", "subtle", async () => {
          try {
            await api("/api/loans/" + loan.id + "/return", { method: "POST" });
            notify("Книга возвращена.");
            await showLoans();
          } catch (error) { notify(error.message); }
        });
      return record(loan.book.title, description, control);
    }));
  } catch (error) { empty(target, "Список не загрузился", error.message); }
}

let noticeTimer;
async function showNotices() {
  window.clearTimeout(noticeTimer);
  const target = byId("notice-list");
  if (!state.user) {
    empty(target, "Войди, чтобы увидеть уведомления", "Подтверждения выдач появятся после выбора книги.", true);
    return;
  }
  try {
    const notices = await api("/api/notices");
    if (state.page !== "notices") return;
    if (!notices.length) {
      empty(target, "Уведомлений пока нет", "После выдачи книги здесь появится дата возврата.");
      return;
    }
    target.replaceChildren(...notices.map(notice => record(
      "Выдача книги «" + notice.book_title + "»",
      "Вернуть до " + formatDate(notice.due_at),
      element("span", notice.delivered_at ? "badge good" : "badge",
              notice.delivered_at ? "Готово" : "Готовится")
    )));
    if (notices.some(notice => !notice.delivered_at)) noticeTimer = window.setTimeout(showNotices, 2500);
  } catch (error) { empty(target, "Уведомления не загрузились", error.message); }
}

function route() {
  const hash = location.hash.slice(1);
  state.page = ["loans", "notices"].includes(hash) ? hash : "catalog";
  for (const page of ["catalog", "loans", "notices"]) byId(page).hidden = page !== state.page;
  document.querySelectorAll("[data-page]").forEach(link => {
    if (link.dataset.page === state.page) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  window.clearTimeout(noticeTimer);
  if (state.page === "catalog") {
    showBooks();
    if (hash === "books") window.requestAnimationFrame(() => byId("books").scrollIntoView());
  } else if (state.page === "loans") showLoans();
  else showNotices();
}

function authMode(register) {
  state.register = register;
  byId("auth-title").textContent = register ? "Регистрация" : "Вход";
  byId("auth-submit").textContent = register ? "Создать аккаунт" : "Войти";
  byId("toggle-auth").textContent = register ? "Уже есть аккаунт" : "Создать аккаунт";
  byId("name-field").hidden = !register;
  byId("auth-form").elements.name.required = register;
  byId("auth-form").elements.password.autocomplete = register ? "new-password" : "current-password";
  message("auth-error", "");
}

function openAuth(bookId = null) {
  const dialog = byId("auth-dialog");
  state.nextBook = bookId;
  byId("auth-form").reset();
  byId("auth-reason").hidden = bookId === null;
  authMode(false);
  if (!dialog.open) dialog.showModal();
}

byId("auth-form").addEventListener("submit", async event => {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.currentTarget));
  const button = byId("auth-submit");
  button.disabled = true;
  try {
    if (state.register) {
      await api("/auth/register", {
        method: "POST", data: { name: values.name.trim(), email: values.email, password: values.password },
      });
    }
    const token = await api("/auth/login", {
      method: "POST", form: new URLSearchParams({ username: values.email, password: values.password }),
    });
    state.token = token.access_token;
    const user = await api("/auth/me");
    setSession(token.access_token, user);
    const bookId = state.nextBook;
    state.nextBook = null;
    byId("auth-dialog").close();
    route();
    if (bookId !== null) await borrow(bookId);
    else notify("Вход выполнен.");
  } catch (error) { message("auth-error", error.message); }
  finally { button.disabled = false; }
});

byId("book-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const data = Object.fromEntries(new FormData(form));
  data.year = Number(data.year);
  const button = form.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    await api("/api/books", { method: "POST", data });
    byId("book-dialog").close();
    notify("Книга добавлена.");
    await showBooks();
  } catch (error) { message("book-error", error.message); }
  finally { button.disabled = false; }
});

byId("account-button").addEventListener("click", () => {
  if (state.user) {
    setSession(null, null);
    route();
    notify("Ты вышел из аккаунта.");
  } else openAuth();
});
byId("toggle-auth").addEventListener("click", () => authMode(!state.register));
byId("add-book").addEventListener("click", () => {
  byId("book-form").reset();
  message("book-error", "");
  byId("book-dialog").showModal();
});
document.querySelectorAll("[data-close]").forEach(button => {
  button.addEventListener("click", () => byId(button.dataset.close).close());
});
document.querySelectorAll("[data-genre]").forEach(button => {
  button.addEventListener("click", () => {
    state.genre = button.dataset.genre;
    document.querySelectorAll("[data-genre]").forEach(item => item.setAttribute("aria-pressed", String(item === button)));
    showBooks();
  });
});
let searchTimer;
byId("query").addEventListener("input", () => {
  window.clearTimeout(searchTimer);
  searchTimer = window.setTimeout(showBooks, 230);
});
byId("available").addEventListener("change", showBooks);
window.addEventListener("hashchange", route);

async function init() {
  if (state.token) {
    try { setSession(state.token, await api("/auth/me")); }
    catch { setSession(null, null); }
  }
  route();
}
init();
