import axios from 'axios';

const API_BASE_URL = process.env.REACT_APP_API_BASE_URL || '/api';

// Create axios instance
export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor to add auth token
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

let refreshing: Promise<string> | null = null;
async function refreshAccess(refresh: string): Promise<string> {
  const {data} = await axios.post(API_BASE_URL + '/auth/token/refresh/', {refresh});
  if (localStorage.getItem('refresh_token') !== refresh) throw new Error('Session changed');
  localStorage.setItem('access_token', data.access);
  if (data.refresh) localStorage.setItem('refresh_token', data.refresh);
  return data.access;
}

api.interceptors.response.use(response => response, async error => {
  const req = error.config;
  const refresh = localStorage.getItem('refresh_token');
  if (error.response?.status !== 401 || !req || req._retry || !refresh || req.url.startsWith('/auth/')) throw error;
  req._retry = true;
  try {
    const current = localStorage.getItem('access_token');
    if (req.headers.Authorization === 'Bearer ' + current) {
      if (!refreshing) refreshing = refreshAccess(refresh).finally(() => { refreshing = null; });
      await refreshing;
    }
    return api(req);
  } catch (e) {
    if (localStorage.getItem('refresh_token') === refresh) {
      localStorage.removeItem('access_token');
      localStorage.removeItem('refresh_token');
      window.location.assign('/login');
    }
    throw e;
  }
});
export default api;
