import * as session from "./session.js";

/**
 * Where the API lives: the one place to change it. "" means the same origin as these pages, which is how
 * FastAPI serves them (the API at /, the app at /app/). To host the frontend somewhere else, put the API's
 * origin here (for example "http://localhost:8000"), add the frontend's origin to CORS_ORIGINS in .env,
 * and add the API's origin to connect-src and img-src in the Content-Security-Policy.
 */
export const API_BASE = "";

export class ApiError extends Error {
  /**
   * status: the HTTP status, or 0 when the server could not be reached.
   * detail: the API's message (always a sentence that can be shown).
   * fieldErrors: { fieldName: "friendly message" } from a 422 response.
   * retryAfter: seconds to wait, from a 429's Retry-After header.
   */
  constructor(status, detail, { fieldErrors = {}, retryAfter = 0 } = {}) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.fieldErrors = fieldErrors;
    this.retryAfter = retryAfter;
    this.handled = false;   // true when the app has already dealt with it (a 401 sends you to log in)
  }
}

/**
 * Call the API. Sends the Bearer token unless auth is false.
 *   json: an object sent as JSON      form: an object sent as a URL-encoded form, or a FormData
 *   raw: return the Response itself (for files)
 * Returns parsed JSON, or null for 204. Throws ApiError for anything that isn't 2xx.
 */
export async function api(path, { method = "GET", json, form, auth = true, signal, raw = false } = {}) {
  const headers = { Accept: "application/json" };
  let body;
  if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  } else if (form instanceof FormData) {
    body = form;   // the browser sets the multipart boundary itself
  } else if (form) {
    body = new URLSearchParams(form);
  }
  const accessToken = auth ? session.token() : null;
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;

  let response;
  try {
    // credentials "omit": the API uses the Authorization header, never cookies.
    response = await fetch(API_BASE + path, { method, headers, body, signal, credentials: "omit" });
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError(0, "We couldn't reach Roll Call. Check your connection and try again.");
  }

  if (!response.ok) {
    const error = await toApiError(response);
    if (response.status === 401 && accessToken) {
      // The token was refused (expired, or the account changed): log out; the router sends you to log in.
      error.handled = true;
      session.end("rejected");
    }
    throw error;
  }
  if (raw) return response;
  if (response.status === 204) return null;
  const type = response.headers.get("Content-Type") || "";
  return type.includes("json") ? response.json() : response.text();
}

/** Every course, fetched a page (100, the API's maximum) at a time. */
export async function fetchAllCourses({ signal, orderBy = "code" } = {}) {
  const courses = [];
  for (let skip = 0; skip < 10_000; skip += 100) {
    const page = await api(`/courses/?order_by=${orderBy}&limit=100&skip=${skip}`, { auth: false, signal });
    courses.push(...page);
    if (page.length < 100) break;
  }
  return courses;
}

async function toApiError(response) {
  let detail = "";
  const fieldErrors = {};
  try {
    const data = await response.json();
    if (typeof data.detail === "string") {
      detail = data.detail;
    } else if (Array.isArray(data.detail)) {
      for (const problem of data.detail) {
        const loc = (problem.loc || []).filter((part) => typeof part === "string" && part !== "body"
          && part !== "query" && part !== "path");
        const field = loc[0] || "form";
        fieldErrors[field] ??= friendlyValidationMessage(problem);
      }
      detail = "Some details need another look.";
    }
  } catch { /* not JSON */ }
  const retryAfter = Number.parseInt(response.headers.get("Retry-After") || "0", 10) || 0;
  return new ApiError(response.status, detail || fallbackDetail(response.status), { fieldErrors, retryAfter });
}

function fallbackDetail(status) {
  if (status >= 500) return "Something went wrong on our side. Please try again in a moment.";
  if (status === 429) return "That's a lot of tries in a short time.";
  return "Something went wrong.";
}

/** Pydantic's messages are written for developers; turn the common ones into plain language. */
function friendlyValidationMessage({ type = "", msg = "", ctx = {} }) {
  switch (type) {
    case "missing": return "This is required.";
    case "string_too_short": return ctx.min_length > 1 ? `Use at least ${ctx.min_length} characters.` : "This is required.";
    case "string_too_long": return `Keep this to ${ctx.max_length} characters or fewer.`;
    case "string_pattern_mismatch": return "This isn't in the expected format.";
    case "int_parsing": case "int_type": case "int_from_float": return "Enter a whole number.";
    case "greater_than": return `Enter a number above ${ctx.gt}.`;
    case "greater_than_equal": return `Enter ${ctx.ge} or more.`;
    case "less_than": return `Enter a number below ${ctx.lt}.`;
    case "less_than_equal": return `Enter ${ctx.le} or less.`;
    case "enum": case "literal_error": return "Choose one of the options.";
    case "extra_forbidden": return "This field isn't accepted here.";
    case "value_error":
      return /email/i.test(msg) ? "Enter a valid email address, like name@university.edu." : msg.replace(/^Value error, /, "");
    default: return msg || "This doesn't look right.";
  }
}
