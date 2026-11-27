export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || 'http://127.0.0.1:8000'

const DEMO_TOKEN_STORAGE_KEY = 'voxproof-demo-token'

async function getDemoToken(forceRefresh = false): Promise<string | null> {
  try {
    if (!forceRefresh) {
      const existing = sessionStorage.getItem(DEMO_TOKEN_STORAGE_KEY)
      if (existing && existing.includes('.')) return existing
    }
    const response = await fetch(`${API_BASE_URL}/demo/session`, { method: 'POST' })
    if (!response.ok) return null
    const data = (await response.json()) as { token?: string }
    if (data?.token) {
      sessionStorage.setItem(DEMO_TOKEN_STORAGE_KEY, data.token)
      return data.token
    }
  } catch {
    // Ignore when backend is unreachable; requestJson surfaces connection errors cleanly
  }
  return null
}

export type ExtractionResult = {
  transcript: string
  work_description: string
  price: number | null
  currency: string | null
  advance_amount: number | null
  remaining_amount: number | null
  deadline: string | null
  payment_terms: string | null
  responsibilities: string | null
  missing_fields: string[]
  ambiguous_terms: string[]
  validation_warnings: string[]
  ready_for_confirmation: boolean
}

export type SavedAgreement = {
  id: number
  transcript: string
  work_description: string
  price: number | null
  currency: string | null
  advance_amount: number | null
  remaining_amount: number | null
  deadline: string | null
  payment_terms: string | null
  responsibilities: string | null
  status: string | null
  language: string | null
  is_demo?: number
  created_at: string
  updated_at: string | null
}

export type UpdateAgreementPayload = {
  work_description?: string
  price?: number | null
  advance_amount?: number | null
  remaining_amount?: number | null
  deadline?: string | null
  payment_terms?: string | null
  responsibilities?: string | null
}

export type SaveAgreementPayload = {
  transcript: string
  work_description: string
  price: number | null
  currency: string | null
  advance_amount: number | null
  remaining_amount: number | null
  deadline: string | null
  payment_terms: string | null
  responsibilities: string | null
  status: 'draft' | 'confirmed'
  language: string
}

export type SaveAgreementResponse = {
  message: string
  agreement_id: number
  status: string
  created_at: string
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const data = await response.json()
    if (typeof data?.detail === 'string') {
      return data.detail
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      return data.detail.map((item: { msg?: string }) => item.msg || 'Invalid input').join('; ')
    }
  } catch {
    // Ignore non-JSON error body
  }
  return `Request failed with status ${response.status}`
}

async function requestJson<T>(path: string, init?: RequestInit, retryAuth = true): Promise<T> {
  let response: Response
  const demoToken = await getDemoToken(false)
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        ...(demoToken ? { 'X-Demo-Token': demoToken } : {}),
        ...(init?.headers || {}),
      },
      ...init,
    })
  } catch {
    throw new Error(
      `Unable to reach the VOXPROOF backend at ${API_BASE_URL}. Ensure the FastAPI server is running.`
    )
  }

  if (response.status === 401 && retryAuth) {
    const refreshed = await getDemoToken(true)
    if (refreshed) {
      return requestJson<T>(path, init, false)
    }
  }

  if (!response.ok) {
    throw new Error(await parseErrorMessage(response))
  }

  return (await response.json()) as T
}

export function extractAgreement(transcript: string): Promise<ExtractionResult> {
  return requestJson<ExtractionResult>('/agreements/extract', {
    method: 'POST',
    body: JSON.stringify({ transcript }),
  })
}

export function fetchAgreements(): Promise<SavedAgreement[]> {
  return requestJson<SavedAgreement[]>('/agreements')
}

export function fetchAgreement(id: number): Promise<SavedAgreement> {
  return requestJson<SavedAgreement>(`/agreements/${id}`)
}

export function createAgreement(payload: SaveAgreementPayload): Promise<SaveAgreementResponse> {
  return requestJson<SaveAgreementResponse>('/agreements', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function updateAgreementById(
  id: number,
  payload: UpdateAgreementPayload
): Promise<SavedAgreement> {
  return requestJson<SavedAgreement>(`/agreements/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export function deleteAgreementById(id: number): Promise<{ message: string; agreement_id: number }> {
  return requestJson<{ message: string; agreement_id: number }>(`/agreements/${id}`, {
    method: 'DELETE',
  })
}

export function checkHealth(): Promise<{ status: string; service: string; demo_mode?: boolean }> {
  return requestJson<{ status: string; service: string; demo_mode?: boolean }>('/health')
}
