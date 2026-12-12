const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export async function apiRequest(path, options = {}) {
  const url = `${API_BASE_URL}${path}`;
  const isFormData = options.body instanceof FormData;
  const headers = isFormData
    ? { ...(options.headers || {}) }
    : { "Content-Type": "application/json", ...(options.headers || {}) };

  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        detail = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // Keep HTTP status fallback when response is not JSON.
    }
    throw new Error(detail);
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

export function uploadEmailFile(file) {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest("/api/emails/upload", {
    method: "POST",
    body: formData,
  });
}

export function loadSampleEmails() {
  return apiRequest("/api/emails/load-samples", {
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
