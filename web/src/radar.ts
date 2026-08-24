/** 能力雷达图：纯 SVG，无第三方图表库。 */
import { escapeHtml, gradeUnits, matchGradeLabel } from "./ui";

export type RadarAxis = { name: string; grade: string; evidence?: string | null };

const SIZE = 420;
const CX = SIZE / 2;
const CY = SIZE / 2;
const MAX_R = 148;
const LABEL_R = MAX_R + 30;

/** 生成带网格、多边形与轴标签的雷达图 HTML。 */
export function radarChart(axes: RadarAxis[], chartId: string): string {
  if (axes.length < 3) {
    return "";
  }

  const n = axes.length;
  const rings = [1, 2, 3, 4, 5].map((level) => ringPolygon(n, (level / 5) * MAX_R));
  const spokes = axes.map((_, index) => spokeLine(index, n));
  const dataPoints = axes.map((axis, index) => polar(index, n, gradeUnits(axis.grade)));
  const dataPolygon = polygonPoints(dataPoints);
  const labels = axes.map((axis, index) => axisLabel(axis, index, n));

  return `
    <figure class="radar-figure" role="img" aria-labelledby="${chartId}-title">
      <figcaption id="${chartId}-title" class="sr-only">能力雷达：${axes
        .map((axis) => `${axis.name} ${matchGradeLabel(axis.grade)}`)
        .join("，")}</figcaption>
      <svg class="radar-svg" viewBox="0 0 ${SIZE} ${SIZE}" aria-hidden="true">
        <g class="radar-grid">
          ${rings.map((points) => `<polygon points="${points}" />`).join("")}
          ${spokes.join("")}
        </g>
        <polygon class="radar-shape" points="${dataPolygon}" />
        ${dataPoints
          .map(
            ([x, y], index) =>
              `<circle class="radar-node" data-grade="${escapeHtml(axes[index].grade)}" cx="${x}" cy="${y}" r="4.5" />`,
          )
          .join("")}
        <g class="radar-labels">${labels.join("")}</g>
      </svg>
    </figure>
  `;
}

function polar(index: number, total: number, units: number): [number, number] {
  const angle = startAngle(index, total);
  const radius = (units / 5) * MAX_R;
  return [CX + radius * Math.cos(angle), CY + radius * Math.sin(angle)];
}

function startAngle(index: number, total: number): number {
  return -Math.PI / 2 + (2 * Math.PI * index) / total;
}

function ringPolygon(total: number, radius: number): string {
  const points: [number, number][] = [];
  for (let index = 0; index < total; index += 1) {
    const angle = startAngle(index, total);
    points.push([CX + radius * Math.cos(angle), CY + radius * Math.sin(angle)]);
  }
  return polygonPoints(points);
}

function spokeLine(index: number, total: number): string {
  const angle = startAngle(index, total);
  const x = CX + MAX_R * Math.cos(angle);
  const y = CY + MAX_R * Math.sin(angle);
  return `<line x1="${CX}" y1="${CY}" x2="${x}" y2="${y}" />`;
}

function polygonPoints(points: [number, number][]): string {
  return points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
}

function axisLabel(axis: RadarAxis, index: number, total: number): string {
  const angle = startAngle(index, total);
  const x = CX + LABEL_R * Math.cos(angle);
  const y = CY + LABEL_R * Math.sin(angle);
  const anchor = labelAnchor(angle);
  const grade = matchGradeLabel(axis.grade);
  return `
    <text class="radar-label" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}">
      <tspan class="radar-label__name" x="${x.toFixed(1)}" dy="0">${escapeHtml(axis.name)}</tspan>
      <tspan class="radar-label__grade" x="${x.toFixed(1)}" dy="1.25em" data-grade="${escapeHtml(axis.grade)}">${escapeHtml(grade)}</tspan>
    </text>
  `;
}

function labelAnchor(angle: number): "start" | "middle" | "end" {
  const cos = Math.cos(angle);
  if (cos > 0.35) {
    return "start";
  }
  if (cos < -0.35) {
    return "end";
  }
  return "middle";
}
