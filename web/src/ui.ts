/** 公共展示：转义、壳层、状态文案。API 文本必须走 escapeHtml。 */
import type { User } from "./api";
import { hrefOf } from "./router";

export type ShellTone = "gate" | "studio" | "stage" | "folio";

export function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => {
    switch (char) {
      case "&":
        return "&amp;";
      case "<":
        return "&lt;";
      case ">":
        return "&gt;";
      case '"':
        return "&quot;";
      default:
        return "&#39;";
    }
  });
}

export function statusLabel(status: string): string {
  switch (status) {
    case "in_progress":
      return "进行中";
    case "completed":
      return "已完成";
    case "pending":
      return "即将开始";
    case "abandoned":
      return "已结束";
    default:
      return status;
  }
}

export function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return new Intl.DateTimeFormat("zh-CN", {
    month: "long",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

/** 登录页左侧：T 型竖栏的视觉区 */
export function authSpire(): string {
  return `
    <aside class="t-spire" aria-hidden="false">
      <div class="t-spire__wash" aria-hidden="true"></div>
      <div class="t-spire__beam" aria-hidden="true"></div>
      <div class="t-spire__grain" aria-hidden="true"></div>
      <div class="t-spire__line" aria-hidden="true"></div>
      <div class="t-spire__body">
        <a class="t-spire__brand" href="${hrefOf({ name: "home" })}">TalentLens</a>
        <p class="t-spire__glyph" aria-hidden="true">镜</p>
        <p class="t-spire__lede">一份简历，一个职位，一场对话。</p>
        <ol class="t-spire__steps">
          <li><span>01</span>简历</li>
          <li><span>02</span>职位</li>
          <li><span>03</span>对话</li>
        </ol>
      </div>
    </aside>
  `;
}

function appRail(user: User, path: string): string {
  return `
    <aside class="t-rail" aria-label="站点导航">
      <a class="t-rail__brand" href="${hrefOf({ name: "home" })}">TalentLens</a>
      <nav class="t-rail__nav">
        <a href="${hrefOf({ name: "home" })}" ${path === "/" ? 'aria-current="page"' : ""}>面试</a>
        <a href="${hrefOf({ name: "prepare" })}" ${path === "/new" ? 'aria-current="page"' : ""}>新的一场</a>
      </nav>
      <div class="t-rail__foot">
        <span class="who">${escapeHtml(user.nickname || user.email)}</span>
        <button type="button" class="linkish" data-action="logout">退出</button>
      </div>
    </aside>
  `;
}

export function shell(user: User | null, body: string, tone: ShellTone = "studio"): string {
  document.body.className = `tone-${tone}`;
  const path = location.pathname.replace(/\/+$/, "") || "/";

  if (tone === "gate") {
    return `
      <div class="t-auth">
        ${authSpire()}
        <div class="t-auth__desk">
          <header class="t-auth__band">
            <nav class="t-auth__tabs" aria-label="账户">
              <a href="/login" ${path === "/login" ? 'aria-current="page"' : ""}>登录</a>
              <a href="/register" ${path === "/register" ? 'aria-current="page"' : ""}>注册</a>
            </nav>
          </header>
          <main id="main" class="t-auth__main">${body}</main>
        </div>
      </div>
    `;
  }

  if (!user) {
    return `<main id="main" class="main">${body}</main>`;
  }

  return `
    <div class="t-app">
      ${appRail(user, path)}
      <div class="t-app__desk">
        <main id="main" class="t-app__main main-${tone}">${body}</main>
      </div>
    </div>
  `;
}

export function banner(kind: "error" | "info", text: string): string {
  return `<p class="banner banner-${kind}" role="status">${escapeHtml(text)}</p>`;
}

export function setTitle(page: string): void {
  document.title = page === "TalentLens" ? page : `${page} · TalentLens`;
}

export function focusPage(): void {
  const heading = document.querySelector("#main h1, #main .auth-card h1");
  if (!(heading instanceof HTMLElement)) {
    return;
  }
  heading.tabIndex = -1;
  heading.focus();
}

export function matchGradeLabel(grade: string): string {
  switch (grade) {
    case "none":
      return "不匹配";
    case "shallow":
      return "较弱";
    case "partial":
      return "一般";
    case "clear":
      return "良好";
    case "verified":
      return "优秀";
    default:
      return grade;
  }
}

export function gradeUnits(grade: string): number {
  switch (grade) {
    case "none":
      return 1;
    case "shallow":
      return 2;
    case "partial":
      return 3;
    case "clear":
      return 4;
    case "verified":
      return 5;
    default:
      return 2;
  }
}

export function chevron(): string {
  return `<svg class="go" viewBox="0 0 24 24" aria-hidden="true">
    <path fill="currentColor" d="M9.3 5.3a1 1 0 0 1 1.4 0l6 6a1 1 0 0 1 0 1.4l-6 6a1 1 0 1 1-1.4-1.4L14.6 12 9.3 6.7a1 1 0 0 1 0-1.4z"/>
  </svg>`;
}
