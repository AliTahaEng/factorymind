import axios, { AxiosInstance, isAxiosError } from 'axios';
import type {
  AuthResponse,
  User,
  InspectionList,
  InspectionSummary,
  Inspection,
  DefectRate,
  ModelPerformance,
  ModelVersion,
} from '@/types/api';

const TOKEN_KEY = 'factorymind_token';
const LOGIN_PATH = '/api/v1/auth/login';

const apiClient: AxiosInstance = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000',
  headers: { 'Content-Type': 'application/json' },
});

// Attach JWT token to every request
apiClient.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = localStorage.getItem(TOKEN_KEY);
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

// Auto-logout on 401, but a refused sign-in stays on its form, which says why
apiClient.interceptors.response.use(
  (res) => res,
  (error) => {
    const isSignIn = error.config?.url === LOGIN_PATH;
    if (error.response?.status === 401 && !isSignIn && typeof window !== 'undefined') {
      localStorage.removeItem(TOKEN_KEY);
      window.location.href = '/login';
    }
    return Promise.reject(error);
  }
);

export async function login(username: string, password: string): Promise<AuthResponse> {
  const res = await apiClient.post<AuthResponse>(LOGIN_PATH, { username, password });
  return res.data;
}

export async function logout(): Promise<void> {
  await apiClient.post('/api/v1/auth/logout');
  if (typeof window !== 'undefined') {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export async function getMe(): Promise<User> {
  const res = await apiClient.get<User>('/api/v1/auth/me');
  return res.data;
}

export async function getInspections(
  page = 1,
  size = 20,
  search = ''
): Promise<InspectionList> {
  const res = await apiClient.get<InspectionList>('/api/v1/inspections', {
    params: { page, page_size: size, ...(search && { search }) },
  });
  return res.data;
}

export async function getInspection(id: string): Promise<Inspection> {
  const res = await apiClient.get<Inspection>(`/api/v1/inspections/${id}`);
  return res.data;
}

/** The inspected picture, or null when none is stored. An <img> could not send the token. */
export async function getFrame(id: string): Promise<Blob | null> {
  try {
    const res = await apiClient.get<Blob>(`/api/v1/inspections/${id}/frame`, {
      responseType: 'blob',
    });
    return res.data;
  } catch (error) {
    if (isAxiosError(error) && error.response?.status === 404) return null;
    throw error;
  }
}

export async function getSummary(since: string): Promise<InspectionSummary> {
  const res = await apiClient.get<InspectionSummary>('/api/v1/analytics/summary', {
    params: { since },
  });
  return res.data;
}

export async function getDefectRates(): Promise<DefectRate[]> {
  const res = await apiClient.get<{ data: DefectRate[]; days: number }>('/api/v1/analytics/defect-rates');
  return res.data.data;
}

export async function getModelPerformance(): Promise<ModelPerformance[]> {
  const res = await apiClient.get<{ models: ModelPerformance[] }>('/api/v1/analytics/model-performance');
  return res.data.models;
}

export async function getModels(): Promise<ModelVersion[]> {
  const res = await apiClient.get<ModelVersion[]>('/api/v1/models');
  return res.data;
}

export async function promoteModel(name: string, version: string): Promise<void> {
  await apiClient.post(`/api/v1/models/${name}/promote`, null, { params: { version } });
}

export async function rollbackModel(name: string): Promise<void> {
  await apiClient.post(`/api/v1/models/${name}/rollback`);
}

export default apiClient;
