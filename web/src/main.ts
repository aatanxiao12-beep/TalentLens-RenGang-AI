/** 入口：History 路由 + 点击代理。页面按路由渲染，不引入框架。 */
import { api } from "./api";
import { clearSession, getToken, getUser, isLoggedIn, saveSession } from "./auth";
import { navigate, parseRoute } from "./router";
import { renderLogin, renderRegister } from "./pages/auth";
import { renderHome } from "./pages/home";
import { renderInterview } from "./pages/interview";
import { renderPrepare } from "./pages/prepare";
import { renderReport } from "./pages/report";
import { banner, focusPage, setTitle, shell } from "./ui";

const mounted = document.getElementById("app");
if (!mounted) {
  throw new Error("缺少 #app");
}
const root: HTMLElement = mounted;

let renderSeq = 0;

async function currentUser() {
  const cached = getUser();
  if (cached) {
    return cached;
  }
  const token = getToken();
  if (!token) {
    return null;
  }
  try {
    const user = await api.me();
    saveSession(token, user);
    return user;
  } catch {
    clearSession();
    return null;
  }
}

async function render(): Promise<void> {
  const seq = ++renderSeq;
  const route = parseRoute(location.pathname);
  const loggedIn = isLoggedIn();
  if ((route.name === "login" || route.name === "register") && loggedIn) {
    navigate("/");
    return;
  }
  if (route.name !== "login" && route.name !== "register" && !loggedIn) {
    navigate("/login");
    return;
  }

  if (route.name === "login") {
    await renderLogin(root);
    if (seq === renderSeq) {
      focusPage();
    }
    return;
  }
  if (route.name === "register") {
    await renderRegister(root);
    if (seq === renderSeq) {
      focusPage();
    }
    return;
  }

  const user = await currentUser();
  if (seq !== renderSeq) {
    return;
  }
  if (!user) {
    navigate("/login");
    return;
  }

  if (route.name === "home") {
    const status = new URLSearchParams(location.search).get("status") || undefined;
    await renderHome(root, user, status);
  } else if (route.name === "prepare") {
    renderPrepare(root, user);
  } else if (route.name === "interview") {
    await renderInterview(root, user, route.id);
  } else if (route.name === "report") {
    await renderReport(root, user, route.id);
  } else {
    setTitle("这里没有内容");
    root.innerHTML = shell(
      user,
      `<section class="hero">
         <h1>这里没有内容。</h1>
         ${banner("error", "这个页面不存在")}
         <p><a href="/">回到你的面试</a></p>
       </section>`,
    );
  }
  if (seq === renderSeq) {
    focusPage();
  }
}

root.addEventListener("click", (event) => {
  const target = event.target;
  if (!(target instanceof Element)) {
    return;
  }
  const logout = target.closest("[data-action=logout]");
  if (logout) {
    event.preventDefault();
    void api
      .logout()
      .catch(() => undefined)
      .finally(() => {
        clearSession();
        navigate("/login");
      });
    return;
  }
  const link = target.closest("a[href]");
  if (!(link instanceof HTMLAnchorElement)) {
    return;
  }
  if (link.target === "_blank" || link.origin !== location.origin) {
    return;
  }
  if (link.hash && link.pathname === location.pathname && !link.search) {
    return;
  }
  if (link.pathname.startsWith("/api")) {
    return;
  }
  event.preventDefault();
  navigate(`${link.pathname}${link.search}`);
});

window.addEventListener("popstate", () => {
  void render();
});
window.addEventListener("talentlens:route", () => {
  void render();
});

void render();
