const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

async function handleResponse(response) {
  if (!response.ok) {
    let detail = '请求失败'
    let payload = null
    try {
      payload = await response.json()
    } catch {
      // Keep the generic message if the backend did not return JSON.
    }

    if (typeof payload?.detail === 'string') {
      detail = payload.detail
    } else if (payload?.detail && typeof payload.detail === 'object') {
      const error = new Error(payload.detail.message ?? detail)
      error.detail = payload.detail
      throw error
    } else if (payload?.detail) {
      detail = payload.detail
    }

    throw new Error(detail)
  }

  return response.json()
}

async function fetchJson(url) {
  const response = await fetch(url)
  return handleResponse(response)
}

export async function fetchPlatformHealth() {
  try {
    return await fetchJson(`${API_BASE_URL}/api/health`)
  } catch {
    return null
  }
}

export async function fetchPlatformReport(runId) {
  const encodedRunId = runId ? encodeURIComponent(runId) : ''
  const reportUrl = runId
    ? `${API_BASE_URL}/api/platform/report/${encodedRunId}`
    : `${API_BASE_URL}/api/platform/report`
  const report = await fetchJson(reportUrl)
  return { report, source: 'api' }
}

export async function fetchPlatformAuthStatus() {
  try {
    return await fetchJson(`${API_BASE_URL}/api/platform/auth/status`)
  } catch {
    return null
  }
}

export async function fetchPlatformHistory() {
  try {
    return await fetchJson(`${API_BASE_URL}/api/platform/history`)
  } catch {
    return []
  }
}

export async function deletePlatformHistoryRun(runId) {
  const encodedRunId = encodeURIComponent(runId)
  const response = await fetch(`${API_BASE_URL}/api/platform/history/${encodedRunId}`, {
    method: 'DELETE',
  })
  return handleResponse(response)
}

export async function runPlatformPipeline(payload) {
  const response = await fetch(`${API_BASE_URL}/api/platform/run`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  })

  return handleResponse(response)
}

export async function savePlatformAuthSession(cookieString) {
  const response = await fetch(`${API_BASE_URL}/api/platform/auth/session`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ cookie_string: cookieString }),
  })
  return handleResponse(response)
}

export async function verifyPlatformAuthSession() {
  const response = await fetch(`${API_BASE_URL}/api/platform/auth/verify`, {
    method: 'POST',
  })
  return handleResponse(response)
}

export async function clearPlatformAuthSession() {
  const response = await fetch(`${API_BASE_URL}/api/platform/auth/session`, {
    method: 'DELETE',
  })
  return handleResponse(response)
}
