/** 邮箱格式校验（与后端 normalize_email 规则对齐）。 */

const EMAIL_RE =
  /^[a-z0-9](?:[a-z0-9._%+-]*[a-z0-9])?@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$/i;

export function isValidEmail(value: string): boolean {
  const email = (value || "").trim();
  if (!email || email.length > 255 || /\s/.test(email) || email.includes("..")) {
    return false;
  }
  return EMAIL_RE.test(email);
}

export function emailFormatError(value: string): string | null {
  if (!value.trim()) {
    return "请填写邮箱";
  }
  if (!isValidEmail(value)) {
    return "邮箱格式不正确，请填写如 name@example.com";
  }
  return null;
}
