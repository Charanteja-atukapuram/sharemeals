const configuredApi = (import.meta.env.VITE_API_URL || 'http://localhost:8000/api').replace(/\/+$/, '');
const API = configuredApi.endsWith('/api') ? configuredApi : `${configuredApi}/api`;
export function token(){ return localStorage.getItem('sharemeal_token'); }
export async function api(path, options={}) {
  const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const headers = { ...(options.body && !isForm ? {'Content-Type':'application/json'} : {}), ...(token() ? {Authorization:`Bearer ${token()}`} : {}), ...options.headers };
  const response = await fetch(`${API}${path}`, { ...options, headers });
  const data = response.status === 204 ? null : await response.json().catch(()=>({detail:'Unexpected server response'}));
  if (!response.ok) throw new Error(data?.detail || 'Something went wrong. Please try again.');
  return data;
}
export function setSession(data){ localStorage.setItem('sharemeal_token',data.access_token); localStorage.setItem('sharemeal_user',JSON.stringify(data.user)); }
export function clearSession(){ localStorage.removeItem('sharemeal_token'); localStorage.removeItem('sharemeal_user'); }
export function currentUser(){ try{return JSON.parse(localStorage.getItem('sharemeal_user')||'null')}catch{return null} }
