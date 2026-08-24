/** 总结导出为 Markdown 或触发打印。 */
import type { ReportPublic } from "./api";
import { matchGradeLabel } from "./ui";

export function reportToMarkdown(report: ReportPublic): string {
  const lines: string[] = [
    "# TalentLens 面试总结",
    "",
    `## 人岗匹配：${report.match_grade_label}`,
    "",
    report.match_comment,
    "",
    "## 总评",
    "",
    report.summary,
    "",
  ];

  if (report.radar.length) {
    lines.push("## 能力维度", "");
    for (const axis of report.radar) {
      lines.push(`### ${axis.name} · ${matchGradeLabel(axis.grade)}`);
      if (axis.evidence) {
        lines.push("", axis.evidence);
      }
      lines.push("");
    }
  }

  const section = (title: string, items: { title: string; detail: string }[]) => {
    if (!items.length) {
      return;
    }
    lines.push(`## ${title}`, "");
    for (const item of items) {
      lines.push(`### ${item.title}`, "", item.detail, "");
    }
  };

  section("闪光处", report.strengths);
  section("还可以更好", report.weaknesses);
  section("接下来", report.suggestions);

  return lines.join("\n").trim() + "\n";
}

export function downloadReportMarkdown(report: ReportPublic, sessionId: string): void {
  const text = reportToMarkdown(report);
  const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `talentlens-report-${sessionId}.md`;
  link.click();
  URL.revokeObjectURL(url);
}

export function printReport(): void {
  window.print();
}
