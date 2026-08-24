/** 路径解析。筛选状态走查询参数，不进这段枚举。 */
export type Route =
  | { name: "login" }
  | { name: "register" }
  | { name: "home" }
  | { name: "prepare" }
  | { name: "interview"; id: string }
  | { name: "report"; id: string }
  | { name: "notfound" };

export function parseRoute(path: string): Route {
  const clean = path.replace(/\/+$/, "") || "/";
  if (clean === "/login") {
    return { name: "login" };
  }
  if (clean === "/register") {
    return { name: "register" };
  }
  if (clean === "/") {
    return { name: "home" };
  }
  if (clean === "/new") {
    return { name: "prepare" };
  }
  const report = clean.match(/^\/interviews\/([^/]+)\/report$/);
  if (report) {
    return { name: "report", id: decodeURIComponent(report[1]) };
  }
  const interview = clean.match(/^\/interviews\/([^/]+)$/);
  if (interview) {
    return { name: "interview", id: decodeURIComponent(interview[1]) };
  }
  return { name: "notfound" };
}

export function navigate(path: string): void {
  const url = new URL(path, location.origin);
  const next = `${url.pathname}${url.search}`;
  const current = `${location.pathname}${location.search}`;
  if (current !== next) {
    history.pushState(null, "", next);
  }
  window.dispatchEvent(new Event("talentlens:route"));
}

export function hrefOf(route: Route): string {
  switch (route.name) {
    case "login":
      return "/login";
    case "register":
      return "/register";
    case "home":
      return "/";
    case "prepare":
      return "/new";
    case "interview":
      return `/interviews/${route.id}`;
    case "report":
      return `/interviews/${route.id}/report`;
    default:
      return "/";
  }
}
