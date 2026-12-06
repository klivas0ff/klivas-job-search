const DEFAULT_BASE = 'http://localhost:8765';

async function resolveBase() {
  try {
    const stored = await chrome.storage.local.get(['klivas_base', 'ext_access', 'ext_refresh', 'ext_grant_id']);
    const base = (stored.klivas_base || DEFAULT_BASE).replace(/\/$/, '');
    return { base, auth: stored };
  } catch (e) {
    return { base: DEFAULT_BASE, auth: {} };
  }
}

async function apiFetch(path, options) {
  const { base, auth } = await resolveBase();
  const opts = Object.assign({ headers: {} }, options || {});
  opts.headers = Object.assign({}, opts.headers || {});
  if (auth.ext_access) opts.headers.Authorization = 'Bearer ' + auth.ext_access;
  let res = await fetch(base + path, opts);
  if (res.status === 401 && auth.ext_refresh) {
    const refreshed = await fetch(base + '/api/v1/ext/token/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: auth.ext_refresh }),
    });
    if (refreshed.ok) {
      const tok = await refreshed.json();
      await chrome.storage.local.set({
        ext_access: tok.access_token,
        ext_refresh: tok.refresh_token,
        ext_grant_id: tok.grant_id,
      });
      opts.headers.Authorization = 'Bearer ' + tok.access_token;
      res = await fetch(base + path, opts);
    }
  }
  return res;
}

async function readCapabilities() {
  const { base } = await resolveBase();
  const r = await fetch(base + '/api/v1/ext/capabilities');
  if (!r.ok) return { auth_mode: 'off', pairing_supported: false, base };
  const data = await r.json();
  data.base = base;
  return data;
}

async function redeemPairing(code, device) {
  const { base } = await resolveBase();
  const r = await fetch(base + '/api/v1/ext/pair/redeem', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code, device: device || 'KLIVAS extension' }),
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || 'pair_failed');
  await chrome.storage.local.set({
    ext_access: data.access_token,
    ext_refresh: data.refresh_token,
    ext_grant_id: data.grant_id,
  });
  return data;
}
