/** 总结页。优先读缓存；仅首次或缺失时才 POST 生成。 */
import { api, ApiError, type ReportPublic } from "../api";
import type { User } from "../api";
import { radarChart } from "../radar";
import { downloadReportMarkdown, printReport } from "../report-export";
import { hrefOf } from "../router";
import { banner, escapeHtml, gradeUnits, matchGradeLabel, setTitle, shell } from "../ui";

export async function renderReport(root: HTMLElement, user: User, id: string): Promise<void> {
  setTitle("这场面试");
  root.innerHTML = shell(
    user,
    `<section><p class="kicker">TalentLens</p><h1>这场面试。</h1><p class="lede" role="status">正在打开总结…</p></section>`,
    "folio",
  );
  try {
    const report = await loadReport(id);
    paint(root, user, id, report);
  } catch (err) {
    root.innerHTML = shell(
      user,
      `<section>
         <p class="kicker">TalentLens</p>
         <h1>总结还没准备好。</h1>
         ${banner("error", err instanceof ApiError ? err.message : "暂时无法打开总结")}
         <p class="row">
           <button type="button" class="btn btn--primary" data-action="retry-report">再试一次</button>
           <a href="${hrefOf({ name: "interview", id })}">回到这场对话</a>
         </p>
       </section>`,
      "folio",
    );
    root.querySelector("[data-action=retry-report]")?.addEventListener("click", () => {
      void renderReport(root, user, id);
    });
  }
}

async function loadReport(id: string): Promise<ReportPublic> {
  try {
    return await api.getReport(id);
  } catch (err) {
    if (err instanceof ApiError && err.code === 404) {
      return api.generateReport(id);
    }
    throw err;
  }
}

function paint(root: HTMLElement, user: User, id: string, report: ReportPublic): void {
  setTitle(report.match_grade_label);
  const chart = radarChart(report.radar, `report-${id}`);
  const hasChart = Boolean(chart);

  root.innerHTML = shell(
    user,
    `
    <article class="report reveal">
      <header class="report-hero" data-grade="${escapeHtml(report.match_grade)}">
        <p class="kicker">这场面试 · 总结</p>
        <div class="report-hero__head">
          <h1>${escapeHtml(report.match_grade_label)}</h1>
          <p class="report-hero__badge">人岗匹配</p>
        </div>
        <p class="report-hero__comment">${escapeHtml(report.match_comment)}</p>
      </header>

      <section class="report-snapshot" aria-labelledby="report-summary-title">
        ${
          hasChart
            ? `<div class="report-snapshot__chart">${chart}</div>`
            : `<div class="report-snapshot__chart report-snapshot__chart--empty" aria-hidden="true">
                 <p class="meta">维度较少，请看下方明细。</p>
               </div>`
        }
        <div class="report-snapshot__copy">
          <h2 id="report-summary-title">总评</h2>
          <p class="report-summary">${escapeHtml(report.summary)}</p>
        </div>
      </section>

      <section class="report-axes" aria-labelledby="report-axes-title">
        <div class="report-section-head">
          <h2 id="report-axes-title">能力维度</h2>
          <p class="meta">五级：不匹配 · 较弱 · 一般 · 良好 · 优秀</p>
        </div>
        <div class="axis-grid">
          ${report.radar.map(axisCard).join("")}
        </div>
      </section>

      <section class="report-insights" aria-label="亮点与建议">
        <div class="insight-grid">
          ${insightPanel("strengths", "闪光处", report.strengths)}
          ${insightPanel("weaknesses", "还可以更好", report.weaknesses)}
          ${insightPanel("suggestions", "接下来", report.suggestions)}
        </div>
      </section>

      <footer class="report-foot row">
        <button type="button" class="btn btn--ghost" data-action="export-md">导出 Markdown</button>
        <button type="button" class="btn btn--ghost" data-action="print-report">打印</button>
        <a class="btn btn--ghost" href="${hrefOf({ name: "interview", id })}">回到这场对话</a>
        <a class="btn btn--primary" href="/">你的面试</a>
      </footer>
    </article>
  `,
    "folio",
  );

  root.querySelector("[data-action=export-md]")?.addEventListener("click", () => {
    downloadReportMarkdown(report, id);
  });
  root.querySelector("[data-action=print-report]")?.addEventListener("click", () => {
    printReport();
  });
}

function axisCard(
  axis: { name: string; grade: string; evidence?: string | null },
  index: number,
): string {
  const label = matchGradeLabel(axis.grade);
  const width = (gradeUnits(axis.grade) / 5) * 100;
  return `
    <article class="axis-card" data-grade="${escapeHtml(axis.grade)}">
      <div class="axis-card__head">
        <span class="axis-card__index">${String(index + 1).padStart(2, "0")}</span>
        <h3>${escapeHtml(axis.name)}</h3>
        <span class="axis-card__grade">${escapeHtml(label)}</span>
      </div>
      <div class="axis-card__track" role="presentation" aria-hidden="true">
        <span class="axis-card__fill" style="width: ${width}%"></span>
      </div>
      ${axis.evidence ? `<p class="axis-card__evidence">${escapeHtml(axis.evidence)}</p>` : ""}
    </article>
  `;
}

function insightPanel(
  tone: "strengths" | "weaknesses" | "suggestions",
  title: string,
  items: { title: string; detail: string }[],
): string {
  if (!items.length) {
    return "";
  }
  return `
    <section class="insight-panel insight-panel--${tone}">
      <h2>${escapeHtml(title)}</h2>
      <ul class="insight-list">
        ${items
          .map(
            (item) => `
              <li>
                <strong>${escapeHtml(item.title)}</strong>
                <p>${escapeHtml(item.detail)}</p>
              </li>`,
          )
          .join("")}
      </ul>
    </section>
  `;
}
