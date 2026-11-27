export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') || 'http://127.0.0.1:8000'

const WORKSPACE_STORAGE_KEY = 'voxproof-workspace-id'

export function getWorkspaceId(): string {
  try {
    const existing = localStorage.getItem(WORKSPACE_STORAGE_KEY)
    if (existing && existing.length >= 8) return existing
    const generated =
      typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
        ? `vp_${crypto.randomUUID().replace(/-/g, '').slice(0, 16)}`
        : `vp_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`
    localStorage.setItem(WORKSPACE_STORAGE_KEY, generated)
    return generated
  } catch {
    return 'vp_session_default'
  }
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

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        'X-Workspace-Id': getWorkspaceId(),
        ...(init?.headers || {}),
      },
      ...init,
    })
  } catch {
    throw new Error(
      `Unable to reach the VOXPROOF backend at ${API_BASE_URL}. Ensure the FastAPI server is running.`
    )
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
