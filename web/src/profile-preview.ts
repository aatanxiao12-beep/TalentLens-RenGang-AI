/** 人物画像预览：核对解析结果。 */
import type { CandidateProfile, ResumeDate } from "./types/profile";
import { escapeHtml } from "./ui";

function dateText(value?: ResumeDate | null): string {
  if (!value) {
    return "";
  }
  if (value.is_present) {
    return "至今";
  }
  return value.raw || value.normalized || "";
}

function dateRange(start?: ResumeDate | null, end?: ResumeDate | null): string {
  const from = dateText(start);
  const to = end?.is_present ? "至今" : dateText(end);
  if (from && to) {
    return `${from} — ${to}`;
  }
  return from || to || "";
}

function joinParts(parts: (string | null | undefined)[], sep = " · "): string {
  return parts.filter(Boolean).join(sep);
}

function chipList(items: string[]): string {
  if (!items.length) {
    return "";
  }
  return `<ul class="chips">${items.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`;
}

function block(title: string, body: string): string {
  if (!body.trim()) {
    return "";
  }
  return `
    <section class="profile-block">
      <h3>${escapeHtml(title)}</h3>
      ${body}
    </section>
  `;
}

function timelineItem(head: string, meta: string, detail: string, tags: string[] = []): string {
  if (!head && !detail && !tags.length) {
    return "";
  }
  return `
    <li class="profile-timeline__item">
      <div class="profile-timeline__head">
        <strong>${escapeHtml(head || "—")}</strong>
        ${meta ? `<span class="meta">${escapeHtml(meta)}</span>` : ""}
      </div>
      ${detail ? `<p>${escapeHtml(detail)}</p>` : ""}
      ${tags.length ? chipList(tags) : ""}
    </li>
  `;
}

/** 未入标准字段的原文：放在末尾展示，不与 summary 重复。 */
function restParagraphs(unmapped: string[], summary?: string | null): string[] {
  const compact = (text: string) => text.replace(/\s+/g, "");
  const sum = summary ? compact(summary) : "";
  const seen = new Set<string>();
  const result: string[] = [];
  for (const raw of unmapped) {
    const text = raw.trim();
    if (!text) {
      continue;
    }
    const key = compact(text);
    if (seen.has(key) || (sum && (sum.includes(key) || key.includes(sum)))) {
      continue;
    }
    seen.add(key);
    result.push(text);
  }
  return result;
}

/** 渲染完整画像预览 HTML。 */
export function renderProfilePreview(profile: CandidateProfile): string {
  const basic = profile.basic_info;
  const name = basic.name || "未识别姓名";
  const subtitle = joinParts([
    basic.current_title,
    basic.years_of_experience != null ? `${basic.years_of_experience} 年经验` : null,
    basic.location,
  ]);

  const contact = joinParts([basic.email, basic.phone], "  ·  ");

  const education = profile.education
    .map((item) => {
      const detail = joinParts([
        item.major,
        item.coursework?.length ? `主修：${item.coursework.join("、")}` : null,
      ]);
      return timelineItem(
        joinParts([item.institution, item.degree], " · "),
        dateRange(item.start, item.end),
        detail,
      );
    })
    .join("");

  const experience = profile.experience
    .map((item) => {
      const detail = [item.description, ...(item.achievements || [])].filter(Boolean).join("；");
      return timelineItem(
        joinParts([item.company, item.position], " · "),
        dateRange(item.start, item.end),
        detail,
        item.technologies || [],
      );
    })
    .join("");

  const projects = profile.projects
    .map((item) => {
      const detail = [item.description, ...(item.achievements || [])].filter(Boolean).join("；");
      return timelineItem(
        joinParts([item.name, item.role], " · "),
        "",
        detail,
        item.technologies || [],
      );
    })
    .join("");

  const skills = profile.skills.map((item) => item.name).filter(Boolean);
  const certs = profile.certifications
    .map((item) => joinParts([item.name, item.issuer], " · "))
    .filter(Boolean);

  const rest = restParagraphs(
    profile.unmapped_blocks.map((item) => item.text),
    profile.summary,
  );
  const restHtml = rest.length
    ? `<div class="profile-rest">${rest.map((text) => `<p>${escapeHtml(text)}</p>`).join("")}</div>`
    : "";

  return `
    <section class="profile-preview reveal" aria-labelledby="profile-preview-title">
      <div class="profile-preview__head">
        <div>
          <p class="kicker">核对</p>
          <h2 id="profile-preview-title">人物画像</h2>
        </div>
        <p class="meta">请确认姓名、经历与技能是否准确。有误请重新上传简历。</p>
      </div>
      <div class="profile-card">
        <header class="profile-card__hero">
          <h3>${escapeHtml(name)}</h3>
          ${subtitle ? `<p class="profile-card__sub">${escapeHtml(subtitle)}</p>` : ""}
          ${contact ? `<p class="meta">${escapeHtml(contact)}</p>` : ""}
          ${basic.target_role ? `<p class="meta">意向：${escapeHtml(basic.target_role)}</p>` : ""}
          <p class="profile-privacy">仅用于本场核对。后续调用模型时，姓名、邮箱、电话等会替换为占位符脱敏，不以明文送出。</p>
        </header>
        ${profile.summary ? block("简介", `<p>${escapeHtml(profile.summary)}</p>`) : ""}
        ${education ? block("教育", `<ul class="profile-timeline">${education}</ul>`) : ""}
        ${experience ? block("工作", `<ul class="profile-timeline">${experience}</ul>`) : ""}
        ${projects ? block("项目", `<ul class="profile-timeline">${projects}</ul>`) : ""}
        ${skills.length ? block("技能", chipList(skills)) : ""}
        ${certs.length ? block("证书", `<ul class="profile-plain">${certs.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`) : ""}
        ${restHtml}
      </div>
    </section>
  `;
}

/** 解析中占位。 */
export function renderProfilePreviewLoading(): string {
  return `
    <section class="profile-preview profile-preview--loading" aria-busy="true">
      <p class="meta" role="status">正在阅读简历，生成人物画像…</p>
    </section>
  `;
}

/** 解析失败占位。 */
export function renderProfilePreviewError(message: string): string {
  return `
    <section class="profile-preview profile-preview--error">
      <p class="banner banner-error" role="alert">${escapeHtml(message)}</p>
      <p class="meta">请检查文件格式，或换一份 PDF / Word 再试。</p>
    </section>
  `;
}
