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
      !path.startsWith("/api/auth/register") &&
      !path.startsWith("/api/auth/onboard") &&
      !path.startsWith("/api/auth/change-password")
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

export function generateTicketReply(ticketId, tone = "professional") {
  return apiRequest(`/api/tickets/${ticketId}/generate-reply`, {
    method: "POST",
    body: JSON.stringify({ tone }),
  });
}

export function sendTicketReply(ticketId, payload) {
  return apiRequest(`/api/tickets/${ticketId}/send-reply`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function mergeTickets(ticketId, payload) {
  return apiRequest(`/api/tickets/${ticketId}/merge`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function splitTicket(ticketId, payload) {
  return apiRequest(`/api/tickets/${ticketId}/split`, {
    method: "POST",
    body: JSON.stringify(payload),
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

export function registerAccount(payload) {
  return apiRequest("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function changePassword(payload) {
  return apiRequest("/api/auth/change-password", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchUserPreferences() {
  return apiRequest("/api/auth/preferences");
}

export function updateUserPreferences(payload) {
  return apiRequest("/api/auth/preferences", {
    method: "PATCH",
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

export function fetchAdminOverview() {
  return apiRequest("/api/admin/overview");
}

export function submitFeedback(payload) {
  return apiRequest("/api/feedback", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchMyFeedback() {
  return apiRequest("/api/feedback/mine");
}

export function fetchAdminDashboard(range = "all") {
  return apiRequest(`/api/admin/dashboard${buildQuery({ range })}`);
}

export function fetchAdminUsers(params = {}) {
  return apiRequest(`/api/admin/users${buildQuery(params)}`);
}

export function fetchAdminUserDetail(userId) {
  return apiRequest(`/api/admin/users/${userId}`);
}

export function updateAdminUserStatus(userId, payload) {
  return apiRequest(`/api/admin/users/${userId}/status`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchAdminFeedback(params = {}) {
  return apiRequest(`/api/admin/feedback${buildQuery(params)}`);
}

export function updateAdminFeedback(feedbackId, payload) {
  return apiRequest(`/api/admin/feedback/${feedbackId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function fetchAdminAnalytics(range = "30d") {
  return apiRequest(`/api/admin/analytics${buildQuery({ range })}`);
}

export function fetchAdminSystem() {
  return apiRequest("/api/admin/system");
}

export function fetchGmailStatus() {
  return apiRequest("/api/gmail/status");
}

export function fetchGmailAuthUrl() {
  return apiRequest("/api/gmail/auth-url");
}

export function syncGmailMailbox(payload = {}) {
  return apiRequest("/api/gmail/sync", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function disconnectGmailMailbox() {
  return apiRequest("/api/gmail/disconnect", {
    method: "POST",
  });
}

export function updateEmailOverrides(emailId, payload) {
  return apiRequest(`/api/emails/${emailId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function reEvaluateEmails() {
  return apiRequest("/api/emails/re-evaluate", {
    method: "POST",
  });
}

export function fetchEmailFeed(params = {}) {
  return apiRequest(`/api/emails/feed${buildQuery(params)}`);
}

export function searchGlobalWorkspace(q, limit = 6) {
  return apiRequest(`/api/emails/search${buildQuery({ q, limit })}`);
}

export function openEmailRecord(emailId) {
  return apiRequest(`/api/emails/${emailId}/open`, {
    method: "POST",
  });
}

export function setEmailReadState(emailId, isRead) {
  return apiRequest(`/api/emails/${emailId}/read`, {
    method: "PATCH",
    body: JSON.stringify({ is_read: Boolean(isRead) }),
  });
}

export function bulkSetEmailsRead(emailIds, isRead = true) {
  return apiRequest("/api/emails/bulk-read", {
    method: "POST",
    body: JSON.stringify({ email_ids: emailIds, is_read: Boolean(isRead) }),
  });
}

export function createTicketFromEmail(emailId) {
  return apiRequest(`/api/emails/${emailId}/create-ticket`, {
    method: "POST",
  });
}

export function fetchSlaSimulationStatus() {
  return apiRequest("/api/sla/simulation");
}

export function advanceSlaSimulation(advanceHours = 4) {
  return apiRequest("/api/sla/simulate", {
    method: "POST",
    body: JSON.stringify({ advance_hours: advanceHours, reset: false }),
  });
}

export function resetSlaSimulation() {
  return apiRequest("/api/sla/simulate", {
    method: "POST",
    body: JSON.stringify({ advance_hours: 0, reset: true }),
  });
}

export function fetchIncidents(statusFilter = "all") {
  const qs = statusFilter && statusFilter !== "all" ? `?status=${encodeURIComponent(statusFilter)}` : "";
  return apiRequest(`/api/incidents${qs}`);
}

export function scanIncidents() {
  return apiRequest("/api/incidents/scan", {
    method: "POST",
  });
}

export function updateIncidentStatus(incidentId, status, reason = null) {
  return apiRequest(`/api/incidents/${incidentId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status, reason: reason || null }),
  });
}

export function fetchAuditLogs(params = {}) {
  return apiRequest(`/api/audit-logs${buildQuery(params)}`);
}
