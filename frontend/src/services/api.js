const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const TOKEN_STORAGE_KEY = "mailpilot_auth_token";
let onUnauthorizedCallback = null;

export function getAuthToken() {
  try {
    return (
      window.sessionStorage.getItem(TOKEN_STORAGE_KEY) ||
      window.localStorage.getItem(TOKEN_STORAGE_KEY) ||
      null
    );
  } catch {
    return null;
  }
}

export function setAuthToken(token, rememberMe = true) {
  try {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    if (!token) return;
    if (rememberMe) {
      window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    }
  } catch {
    // Ignore storage quota / private-mode restrictions cleanly.
  }
}

export function clearAuthToken() {
  try {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage cleanup errors.
  }
}

export function setUnauthorizedHandler(handler) {
  onUnauthorizedCallback = typeof handler === "function" ? handler : null;
}

export async function apiRequest(path, options = {}) {
  const url = `${API_BASE_URL}${path}`;
  const isFormData = options.body instanceof FormData;
  const token = getAuthToken();
  const baseHeaders = isFormData ? {} : { "Content-Type": "application/json" };
  if (token) {
    baseHeaders.Authorization = `Bearer ${token}`;
  }
  const headers = {
    ...baseHeaders,
    ...(options.headers || {}),
  };

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (!response.ok) {
    if (
      response.status === 401 &&
      !path.startsWith("/api/auth/login") &&
      !path.startsWith("/api/auth/onboard")
    ) {
      clearAuthToken();
      if (onUnauthorizedCallback) {
        onUnauthorizedCallback();
      }
    }
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        detail = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // Keep HTTP status fallback when response is not JSON.
    }
    const err = new Error(detail);
    err.status = response.status;
    throw err;
  }

  return response.json();
}

function buildQuery(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && String(val).trim() !== "") {
      qs.set(key, String(val).trim());
    }
  });
  const text = qs.toString();
  return text ? `?${text}` : "";
}

export function fetchHealth() {
  return apiRequest("/api/health");
}

export function ingestEmail(payload) {
  return apiRequest("/api/emails/ingest", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function previewEmailFile(file, fieldMapping = null) {
  const formData = new FormData();
  formData.append("file", file);
  if (fieldMapping && Object.keys(fieldMapping).length > 0) {
    formData.append("field_mapping", JSON.stringify(fieldMapping));
  }
  return apiRequest("/api/emails/preview", {
    method: "POST",
    body: formData,
  });
}

export function uploadEmailFile(file, fieldMapping = null) {
  const formData = new FormData();
  formData.append("file", file);
  if (fieldMapping && Object.keys(fieldMapping).length > 0) {
    formData.append("field_mapping", JSON.stringify(fieldMapping));
  }
  return apiRequest("/api/emails/upload", {
    method: "POST",
    body: formData,
  });
}

export function loadSampleEmails(dataset = "default") {
  return apiRequest(`/api/emails/load-samples${buildQuery({ dataset })}`, {
    method: "POST",
  });
}

export function resetDemoData() {
  return apiRequest("/api/emails/reset-demo", {
    method: "POST",
    body: JSON.stringify({ confirm: true }),
  });
}

export function fetchEmails(params = {}) {
  return apiRequest(`/api/emails${buildQuery(params)}`);
}

export function fetchTickets(params = {}) {
  return apiRequest(`/api/tickets${buildQuery(params)}`);
}

export function fetchTicket(ticketId) {
  return apiRequest(`/api/tickets/${ticketId}`);
}

export function updateTicketStatus(ticketId, status) {
  return apiRequest(`/api/tickets/${ticketId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });
}

export function updateTicket(ticketId, payload) {
  return apiRequest(`/api/tickets/${ticketId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function generateTicketReply(ticketId) {
  return apiRequest(`/api/tickets/${ticketId}/generate-reply`, {
    method: "POST",
  });
}

export function resolveTicket(ticketId, internalNotes = null) {
  return apiRequest(`/api/tickets/${ticketId}/resolve`, {
    method: "POST",
    body: JSON.stringify(
      internalNotes !== null ? { internal_notes: internalNotes } : {}
    ),
  });
}

export function reopenTicket(ticketId, status = "ticket_created") {
  return apiRequest(`/api/tickets/${ticketId}/reopen`, {
    method: "POST",
    body: JSON.stringify({ status }),
  });
}

export function fetchAnalyticsOverview() {
  return apiRequest("/api/analytics/overview");
}

export function fetchAnalyticsCategories() {
  return apiRequest("/api/analytics/categories");
}

export function fetchAnalyticsUrgency() {
  return apiRequest("/api/analytics/urgency");
}

export function fetchAnalyticsSLA() {
  return apiRequest("/api/analytics/sla");
}

export function fetchSettings() {
  return apiRequest("/api/settings");
}

export function updateSettings(payload) {
  return apiRequest("/api/settings", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function fetchIndustryProfiles() {
  return apiRequest("/api/settings/profiles");
}

export function applyIndustryProfile(payload) {
  return apiRequest("/api/settings/apply-industry", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCustomConfig(payload) {
  return apiRequest("/api/settings/custom-config", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function fetchDemoAccounts() {
  return apiRequest("/api/auth/demo-accounts");
}

export function loginUser(payload) {
  return apiRequest("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function onboardWorkspace(payload) {
  return apiRequest("/api/auth/onboard", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutUser() {
  return apiRequest("/api/auth/logout", {
    method: "POST",
  });
}

export function fetchMe() {
  return apiRequest("/api/auth/me");
}

export function fetchOrganizations() {
  return apiRequest("/api/organizations");
}

export function switchOrganization(organizationId) {
  return apiRequest("/api/organizations/switch", {
    method: "POST",
    body: JSON.stringify({ organization_id: organizationId }),
  });
}

export function updateCurrentOrganization(payload) {
  return apiRequest("/api/organizations/current", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchTeamUsers() {
  return apiRequest("/api/users");
}
