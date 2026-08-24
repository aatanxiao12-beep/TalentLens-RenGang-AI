/** 面试列表。筛选走 ?status=，已完成进总结、其余继续当场。 */
import { api, ApiError, type InterviewListItem } from "../api";
import type { User } from "../api";
import { hrefOf } from "../router";
import { banner, chevron, escapeHtml, formatTime, setTitle, shell, statusLabel } from "../ui";

export async function renderHome(root: HTMLElement, user: User, status?: string): Promise<void> {
  setTitle("你的面试");
  root.innerHTML = shell(
    user,
    `<section><p class="kicker">TalentLens</p><h1>你的面试。</h1><p class="lede" role="status">正在打开…</p></section>`,
  );
  let items: InterviewListItem[] = [];
  let error = "";
  try {
    items = await api.listInterviews(status);
  } catch (err) {
    error = err instanceof ApiError ? err.message : "暂时无法打开你的面试";
  }
  const filters = [
    ["", "全部"],
    ["in_progress", "进行中"],
    ["completed", "已完成"],
  ] as const;
  const greeting = user.nickname ? `${user.nickname}，继续。` : "继续。";
  root.innerHTML = shell(
    user,
    `
    <section class="reveal">
      <p class="kicker">${escapeHtml(greeting)}</p>
      <h1>你的面试。</h1>
      <p class="lede">每一场，只关于一份简历，和一个职位。</p>
    </section>
    <div class="toolbar">
      <div class="seg" role="group" aria-label="筛选">
        ${filters
          .map(
            ([value, label]) =>
              `<a href="${value ? `/?status=${value}` : "/"}" ${status === value || (!status && !value) ? 'aria-current="page"' : ""}>${label}</a>`,
          )
          .join("")}
      </div>
      <a class="btn btn--primary" href="${hrefOf({ name: "prepare" })}">新的一场</a>
    </div>
    ${error ? banner("error", error) : ""}
    ${
      items.length
        ? `<ul class="sessions">${items.map(sessionCard).join("")}</ul>`
        : error
          ? ""
          : `<section class="empty">
              <h2>还没有开始。</h2>
              <p class="lede">准备好简历和职位，就可以走进第一问。</p>
              <a class="btn btn--primary" href="${hrefOf({ name: "prepare" })}">开始一场面试</a>
            </section>`
    }
  `,
  );
}

function sessionCard(item: InterviewListItem): string {
  const href =
    item.status === "completed"
      ? hrefOf({ name: "report", id: item.session_id })
      : hrefOf({ name: "interview", id: item.session_id });
  const detail = [
    item.candidate_name,
    `${item.completed_rounds} 轮`,
    `${item.elapsed_minutes} 分钟`,
    item.current_focus_name,
    formatTime(item.updated_at),
  ]
    .filter(Boolean)
    .map((part) => escapeHtml(String(part)))
    .join("  ·  ");
  return `
    <li>
      <a class="session" href="${href}">
        <div>
          <p class="kicker">${escapeHtml(statusLabel(item.status))}</p>
          <h2>${escapeHtml(item.job_title)}</h2>
          <p class="meta">${detail}</p>
        </div>
        ${chevron()}
      </a>
    </li>
  `;
}
