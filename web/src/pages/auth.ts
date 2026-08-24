/** 登录 / 注册。T 型布局：左侧视觉区在 shell，右侧只渲染表单卡片。 */
import { api, ApiError } from "../api";
import { saveSession } from "../auth";
import { emailFormatError } from "../email";
import { navigate } from "../router";
import { banner, escapeHtml, focusPage, setTitle, shell } from "../ui";

type AuthMode = "login" | "register";

function authCard(
  mode: AuthMode,
  error: string,
  fields: string,
  submitLabel: string,
  devLoginEnabled: boolean,
): string {
  const isLogin = mode === "login";
  return `
    <section class="auth-card reveal" aria-labelledby="auth-title">
      <h1 id="auth-title">${isLogin ? "欢迎回来" : "创建账户"}</h1>
      <p class="auth-lede">${isLogin ? "继续你的面试。" : "从这里开始第一场。"}</p>
      ${error ? banner("error", error) : ""}
      <form class="auth-form stack" id="${mode}-form">
        ${fields}
        <div class="auth-actions">
          <button type="submit" class="btn btn--primary">${submitLabel}</button>
        </div>
      </form>
      ${
        devLoginEnabled
          ? `<div class="auth-dev">
               <p class="auth-dev-label">开发者模式</p>
               <button type="button" class="btn btn--ghost" data-action="dev-login">一键创建开发者账户并进入</button>
             </div>`
          : ""
      }
      <p class="auth-alt">
        ${isLogin ? `<a href="/register">还没有账户</a>` : `<a href="/login">已有账户，去登录</a>`}
      </p>
    </section>
  `;
}

async function loadDevLoginEnabled(): Promise<boolean> {
  try {
    const cfg = await api.authConfig();
    return cfg.dev_login_enabled;
  } catch {
    return false;
  }
}

export async function renderLogin(root: HTMLElement, error = "", email = ""): Promise<void> {
  const devLoginEnabled = await loadDevLoginEnabled();
  setTitle("欢迎回来");
  root.innerHTML = shell(
    null,
    authCard(
      "login",
      error,
      `
      <div class="field">
        <label for="login-email">邮箱</label>
        <input id="login-email" name="email" type="email" inputmode="email" autocomplete="username" required
          placeholder="name@example.com"
          value="${escapeHtml(email)}" ${error ? 'aria-invalid="true"' : ""} />
      </div>
      <div class="field">
        <label for="login-password">密码</label>
        <input id="login-password" name="password" type="password" autocomplete="current-password" required
          ${error ? 'aria-invalid="true"' : ""} />
      </div>
    `,
      "登录",
      devLoginEnabled,
    ),
    "gate",
  );
  bindAuth(root, "login", devLoginEnabled);
  if (error) {
    focusPage();
  }
}

export async function renderRegister(
  root: HTMLElement,
  error = "",
  email = "",
  nickname = "",
): Promise<void> {
  const devLoginEnabled = await loadDevLoginEnabled();
  setTitle("创建账户");
  root.innerHTML = shell(
    null,
    authCard(
      "register",
      error,
      `
      <div class="field">
        <label for="reg-email">邮箱</label>
        <input id="reg-email" name="email" type="email" inputmode="email" autocomplete="username" required
          placeholder="name@example.com"
          value="${escapeHtml(email)}" ${error ? 'aria-invalid="true"' : ""} />
      </div>
      <div class="field">
        <label for="reg-password">密码</label>
        <input id="reg-password" name="password" type="password" autocomplete="new-password" required minlength="8" />
      </div>
      <div class="field">
        <label for="reg-nickname">称呼（可选）</label>
        <input id="reg-nickname" name="nickname" type="text" maxlength="100" autocomplete="nickname"
          value="${escapeHtml(nickname)}" />
      </div>
    `,
      "创建并进入",
      devLoginEnabled,
    ),
    "gate",
  );
  bindAuth(root, "register", devLoginEnabled);
  if (error) {
    focusPage();
  }
}

function bindAuth(root: HTMLElement, mode: AuthMode, devLoginEnabled: boolean): void {
  const form = root.querySelector("form") as HTMLFormElement;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const email = String(data.get("email") || "");
    const nickname = String(data.get("nickname") || "");
    const emailErr = emailFormatError(email);
    if (emailErr) {
      if (mode === "login") {
        void renderLogin(root, emailErr, email);
      } else {
        void renderRegister(root, emailErr, email, nickname);
      }
      return;
    }
    const button = form.querySelector("button[type=submit]") as HTMLButtonElement;
    button.disabled = true;
    try {
      const token =
        mode === "login"
          ? await api.login(email, String(data.get("password")))
          : await api.register(email, String(data.get("password")), nickname);
      saveSession(token.access_token, token.user);
      navigate("/");
    } catch (err) {
      const message = err instanceof ApiError ? err.message : mode === "login" ? "现在无法登录" : "现在无法创建账户";
      if (mode === "login") {
        void renderLogin(root, message, email);
      } else {
        void renderRegister(root, message, email, nickname);
      }
    }
  });

  if (devLoginEnabled) {
    const devBtn = root.querySelector("[data-action=dev-login]") as HTMLButtonElement | null;
    devBtn?.addEventListener("click", async () => {
      devBtn.disabled = true;
      try {
        const token = await api.devLogin();
        saveSession(token.access_token, token.user);
        navigate("/");
      } catch (err) {
        const message = err instanceof ApiError ? err.message : "开发者登录失败";
        if (mode === "login") {
          void renderLogin(root, message);
        } else {
          void renderRegister(root, message);
        }
      }
    });
  }
}
