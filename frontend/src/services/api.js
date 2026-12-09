import axios from "axios";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1";

/**
 * Extract a clean, user-safe error message from an Axios error.
 */
export function normalizeApiError(error) {
  if (error?.response?.data?.error?.message) {
    return error.response.data.error.message;
  }
  if (error?.response?.data?.detail) {
    return typeof error.response.data.detail === "string"
      ? error.response.data.detail
      : "Request validation failed.";
  }
  if (error?.code === "ECONNABORTED") {
    return "Backend request timed out. Verify the CyberTrace backend server is responsive.";
  }
  if (error?.request && !error?.response) {
    return `Unable to reach backend API at ${API_BASE_URL}. Confirm the CyberTrace backend is running.`;
  }
  return error?.message || "An unexpected API error occurred.";
}

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
});

api.interceptors.request.use((config) => {
  try {
    const token = globalThis?.localStorage?.getItem("cybertrace_token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  } catch {
    // Ignore storage access errors in non-browser test environments
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const normalizedError = new Error(normalizeApiError(error));
    normalizedError.status = error?.response?.status ?? null;
    normalizedError.code = error?.response?.data?.error?.code ?? error?.code ?? "API_ERROR";
    normalizedError.details = error?.response?.data?.error?.details ?? null;
    normalizedError.originalError = error;
    return Promise.reject(normalizedError);
  }
);

export default api;
