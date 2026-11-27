import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Mic, ShieldCheck, FileText, History, Settings, Languages,
  CircleHelp, Check, Square, ArrowRight, Volume2, Sparkles,
  Clock3, Plus, X, Menu, Mic2, AlertTriangle, Loader2, RefreshCw, Trash2
} from 'lucide-react'
import {
  API_BASE_URL,
  checkHealth,
  createAgreement,
  deleteAgreementById,
  extractAgreement,
  fetchAgreement,
  fetchAgreements,
  updateAgreementById,
  type ExtractionResult,
  type SavedAgreement,
} from './api'
import './App.css'

const SAMPLE_TRANSCRIPT =
  'I am hiring an electrician to repair the wiring in my kitchen. The agreed price is 2500 rupees. He will complete the work by Sunday evening. I will pay 1000 rupees as an advance and the remaining 1500 rupees after the work is completed. The electrician will provide the required materials.'

const CURRENCY_SYMBOLS: Record<string, string> = {
  INR: '₹',
  USD: '$',
  EUR: '€',
  GBP: '£',
}

function formatCurrencySymbol(currency: string | null | undefined): string {
  if (!currency) return '₹'
  return CURRENCY_SYMBOLS[currency.toUpperCase()] || `${currency} `
}

function formatTimestamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString()
}

type SpeechRecognitionResult = {
  transcript: string
}

type SpeechRecognitionEvent = {
  results: ArrayLike<ArrayLike<SpeechRecognitionResult>>
}

type SpeechRecognitionInstance = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: SpeechRecognitionEvent) => void) | null
  onerror: ((event?: { error?: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionInstance

declare global {
  interface Window {
    SpeechRecognition?: SpeechRecognitionConstructor
    webkitSpeechRecognition?: SpeechRecognitionConstructor
  }
}

const languages = [
  { label: 'English', code: 'en-IN' },
  { label: 'हिन्दी', code: 'hi-IN' },
  { label: 'తెలుగు', code: 'te-IN' },
  { label: 'தமிழ்', code: 'ta-IN' },
  { label: 'ಕನ್ನಡ', code: 'kn-IN' },
  { label: 'বাংলা', code: 'bn-IN' },
  { label: 'मराठी', code: 'mr-IN' },
]

function App() {
  const [language, setLanguage] = useState('en-IN')
  const [transcript, setTranscript] = useState('')
  const [work, setWork] = useState('')
  const [amount, setAmount] = useState('')
  const [currency, setCurrency] = useState('INR')
  const [advanceAmount, setAdvanceAmount] = useState('')
  const [remainingAmount, setRemainingAmount] = useState('')
  const [deadline, setDeadline] = useState('')
  const [paymentTerms, setPaymentTerms] = useState('')
  const [responsibilities, setResponsibilities] = useState('')
  const [extractionMeta, setExtractionMeta] = useState<Pick<
    ExtractionResult,
    'missing_fields' | 'ambiguous_terms' | 'validation_warnings' | 'ready_for_confirmation'
  > | null>(null)

  const [isRecording, setIsRecording] = useState(false)
  const [recordingError, setRecordingError] = useState('')
  const [formError, setFormError] = useState('')
  const [isExtracting, setIsExtracting] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [showPreview, setShowPreview] = useState(false)
  const [savedMessage, setSavedMessage] = useState('')

  const [agreements, setAgreements] = useState<SavedAgreement[]>([])
  const [isLoadingAgreements, setIsLoadingAgreements] = useState(false)
  const [agreementsError, setAgreementsError] = useState('')
  const [selectedAgreement, setSelectedAgreement] = useState<SavedAgreement | null>(null)
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [isEditingRecord, setIsEditingRecord] = useState(false)
  const [isUpdatingRecord, setIsUpdatingRecord] = useState(false)
  const [editRecordError, setEditRecordError] = useState('')
  const [editWork, setEditWork] = useState('')
  const [editPrice, setEditPrice] = useState('')
  const [editAdvance, setEditAdvance] = useState('')
  const [editRemaining, setEditRemaining] = useState('')
  const [editDeadline, setEditDeadline] = useState('')
  const [editTerms, setEditTerms] = useState('')
  const [editResponsibilities, setEditResponsibilities] = useState('')

  const [activeTab, setActiveTab] = useState('Create agreement')
  const [mobileMenu, setMobileMenu] = useState(false)
  const [autoExtractOnStop, setAutoExtractOnStop] = useState(true)
  const [backendStatus, setBackendStatus] = useState<'checking' | 'online' | 'offline'>('checking')

  const baseTranscriptRef = useRef('')
  const latestTranscriptRef = useRef('')
  const autoExtractRef = useRef(true)

  useEffect(() => {
    autoExtractRef.current = autoExtractOnStop
  }, [autoExtractOnStop])

  useEffect(() => {
    latestTranscriptRef.current = transcript
  }, [transcript])

  const loadAgreements = useCallback(async () => {
    setIsLoadingAgreements(true)
    setAgreementsError('')
    try {
      const items = await fetchAgreements()
      setAgreements(items)
    } catch (err) {
      setAgreementsError(err instanceof Error ? err.message : 'Failed to load agreements.')
    } finally {
      setIsLoadingAgreements(false)
    }
  }, [])

  const checkBackendHealth = useCallback(async () => {
    setBackendStatus('checking')
    try {
      await checkHealth()
      setBackendStatus('online')
    } catch {
      setBackendStatus('offline')
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    const init = async () => {
      setIsLoadingAgreements(true)
      setAgreementsError('')
      try {
        const [items] = await Promise.all([
          fetchAgreements(),
          checkHealth().then(
            () => {
              if (!cancelled) setBackendStatus('online')
            },
            () => {
              if (!cancelled) setBackendStatus('offline')
            }
          ),
        ])
        if (!cancelled) setAgreements(items)
      } catch (err) {
        if (!cancelled) {
          setAgreementsError(err instanceof Error ? err.message : 'Failed to load agreements.')
          setBackendStatus('offline')
        }
      } finally {
        if (!cancelled) setIsLoadingAgreements(false)
      }
    }
    void init()
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!savedMessage) return
    const timer = window.setTimeout(() => setSavedMessage(''), 4000)
    return () => window.clearTimeout(timer)
  }, [savedMessage])

  const applyExtraction = (result: ExtractionResult) => {
    setWork(result.work_description || '')
    setAmount(result.price !== null ? String(result.price) : '')
    setCurrency(result.currency || 'INR')
    setAdvanceAmount(result.advance_amount !== null ? String(result.advance_amount) : '')
    setRemainingAmount(result.remaining_amount !== null ? String(result.remaining_amount) : '')
    setDeadline(result.deadline || '')
    setPaymentTerms(result.payment_terms || '')
    setResponsibilities(result.responsibilities || '')
    setExtractionMeta({
      missing_fields: result.missing_fields,
      ambiguous_terms: result.ambiguous_terms,
      validation_warnings: result.validation_warnings,
      ready_for_confirmation: result.ready_for_confirmation,
    })
  }

  const runExtraction = async (inputText?: string) => {
    const textToExtract = (inputText ?? transcript).trim()
    if (textToExtract.length < 5) {
      setRecordingError('Please speak or type at least 5 characters before extracting terms.')
      return
    }
    setRecordingError('')
    setFormError('')
    setIsExtracting(true)
    try {
      const result = await extractAgreement(textToExtract)
      applyExtraction(result)
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Could not extract agreement details.')
    } finally {
      setIsExtracting(false)
    }
  }

  const startRecording = () => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition

    if (!Recognition) {
      setRecordingError(
        'Speech recognition is not supported in this browser. Try Chrome or Edge, or type your agreement below.'
      )
      return
    }

    setRecordingError('')
    baseTranscriptRef.current = transcript.trim()

    const recognition = new Recognition()
    recognition.lang = language
    recognition.continuous = true
    recognition.interimResults = true

    recognition.onresult = (event) => {
      let spoken = ''
      for (let i = 0; i < event.results.length; i++) {
        spoken += event.results[i][0].transcript + ' '
      }
      const cleanSpoken = spoken.trim()
      const combined = baseTranscriptRef.current
        ? cleanSpoken
          ? `${baseTranscriptRef.current} ${cleanSpoken}`
          : baseTranscriptRef.current
        : cleanSpoken
      setTranscript(combined)
      latestTranscriptRef.current = combined
    }

    recognition.onerror = (event) => {
      setIsRecording(false)
      const code = event?.error
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        setRecordingError('Microphone permission was denied. Allow microphone access in your browser settings or type below.')
      } else if (code === 'no-speech') {
        setRecordingError('No speech was detected. Tap the microphone and speak clearly, or type your agreement below.')
      } else if (code === 'audio-capture') {
        setRecordingError('No microphone was found on this device. Check your audio input or type your agreement below.')
      } else if (code === 'network') {
        setRecordingError('Speech recognition network error. Check your connection or type your agreement below.')
      } else {
        setRecordingError('Microphone access or speech recognition failed. Check browser permissions and try again.')
      }
    }

    recognition.onend = () => {
      setIsRecording(false)
      const latest = latestTranscriptRef.current.trim()
      if (autoExtractRef.current && latest.length >= 5) {
        void runExtraction(latest)
      } else if (latest.length === 0) {
        setRecordingError('No speech was captured. Tap the microphone to try again, or type your agreement below.')
      }
    }

    try {
      recognition.start()
      setIsRecording(true)
    } catch {
      setRecordingError('Could not start the microphone. Please try again.')
      setIsRecording(false)
    }

    ;(window as Window & { voxRecognition?: SpeechRecognitionInstance }).voxRecognition = recognition
  }

  const stopRecording = () => {
    const win = window as Window & { voxRecognition?: SpeechRecognitionInstance }
    win.voxRecognition?.stop()
    setIsRecording(false)
  }

  const clearAgreementForm = () => {
    setTranscript('')
    setWork('')
    setAmount('')
    setCurrency('INR')
    setAdvanceAmount('')
    setRemainingAmount('')
    setDeadline('')
    setPaymentTerms('')
    setResponsibilities('')
    setExtractionMeta(null)
    setRecordingError('')
    setFormError('')
  }

  const loadSample = () => {
    setTranscript(SAMPLE_TRANSCRIPT)
    setRecordingError('')
    setFormError('')
    void runExtraction(SAMPLE_TRANSCRIPT)
  }

  const handleAmountChange = (value: string) => {
    setAmount(value)
    const parsedPrice = Number(value)
    const parsedAdvance = Number(advanceAmount)
    if (value && advanceAmount && !Number.isNaN(parsedPrice) && !Number.isNaN(parsedAdvance) && parsedAdvance <= parsedPrice) {
      setRemainingAmount(String(Math.round((parsedPrice - parsedAdvance) * 100) / 100))
    }
  }

  const handleAdvanceChange = (value: string) => {
    setAdvanceAmount(value)
    const parsedPrice = Number(amount)
    const parsedAdvance = Number(value)
    if (amount && value && !Number.isNaN(parsedPrice) && !Number.isNaN(parsedAdvance) && parsedAdvance <= parsedPrice) {
      setRemainingAmount(String(Math.round((parsedPrice - parsedAdvance) * 100) / 100))
    } else if (!value) {
      setRemainingAmount('')
    }
  }

  const validatePaymentConsistency = (
    parsedPrice: number,
    parsedAdvance: number | null,
    parsedRemaining: number | null
  ): string | null => {
    if (Number.isNaN(parsedPrice) || parsedPrice <= 0) {
      return 'Agreed price must be a valid number greater than zero.'
    }
    if (parsedAdvance !== null && (Number.isNaN(parsedAdvance) || parsedAdvance < 0)) {
      return 'Advance payment must be zero or a positive number.'
    }
    if (parsedAdvance !== null && parsedAdvance > parsedPrice) {
      return 'Advance payment cannot exceed the total agreed price.'
    }
    if (parsedRemaining !== null && (Number.isNaN(parsedRemaining) || parsedRemaining < 0)) {
      return 'Remaining payment cannot be negative.'
    }
    if (parsedRemaining !== null && parsedRemaining > parsedPrice) {
      return 'Remaining payment cannot exceed the total agreed price.'
    }
    if (
      parsedAdvance !== null &&
      parsedRemaining !== null &&
      Math.abs(parsedAdvance + parsedRemaining - parsedPrice) > 0.01
    ) {
      return 'Advance payment and remaining payment must equal the agreed price.'
    }
    return null
  }

  const createPreview = () => {
    if (!work.trim() && !amount.trim() && !deadline.trim() && transcript.trim().length >= 5) {
      void runExtraction()
      setFormError('Terms extracted from your transcript. Please review the details before confirming.')
      return
    }

    const parsedPrice = Number(amount)
    const parsedAdvance = advanceAmount.trim() ? Number(advanceAmount) : null
    const parsedRemaining = remainingAmount.trim() ? Number(remainingAmount) : null

    if (transcript.trim().length < 5) {
      setFormError('Please provide the original agreement transcript (at least 5 characters) before reviewing.')
      return
    }
    if (!work.trim() || !amount.trim() || !deadline.trim()) {
      setFormError('Please fill in the work description, agreed price, and completion deadline.')
      return
    }
    const paymentError = validatePaymentConsistency(parsedPrice, parsedAdvance, parsedRemaining)
    if (paymentError) {
      setFormError(paymentError)
      return
    }

    setFormError('')
    setShowPreview(true)
  }

  const saveAgreement = async () => {
    const parsedPrice = amount.trim() ? Number(amount) : null
    const parsedAdvance = advanceAmount.trim() ? Number(advanceAmount) : null
    const parsedRemaining = remainingAmount.trim() ? Number(remainingAmount) : null

    if (parsedPrice === null) {
      setFormError('Agreed price is required before saving.')
      return
    }
    const paymentError = validatePaymentConsistency(parsedPrice, parsedAdvance, parsedRemaining)
    if (paymentError) {
      setFormError(paymentError)
      return
    }

    setIsSaving(true)
    setFormError('')

    try {
      await createAgreement({
        transcript: transcript.trim(),
        work_description: work.trim(),
        price: parsedPrice,
        currency: currency || 'INR',
        advance_amount: parsedAdvance,
        remaining_amount: parsedRemaining,
        deadline: deadline.trim() || null,
        payment_terms: paymentTerms.trim() || null,
        responsibilities: responsibilities.trim() || null,
        status: 'confirmed',
        language,
      })

      await loadAgreements()
      clearAgreementForm()
      setShowPreview(false)
      setSavedMessage('Agreement confirmed and saved to database.')
      setActiveTab('My agreements')
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Failed to save agreement.')
    } finally {
      setIsSaving(false)
    }
  }

  const speakAgreement = (item?: {
    work: string
    price: string | number | null
    currency?: string | null
    advance?: string | number | null
    remaining?: string | number | null
    deadline: string | null
    paymentTerms?: string | null
    responsibilities?: string | null
  }) => {
    if (!('speechSynthesis' in window)) {
      setRecordingError('Text-to-speech is not supported in this browser.')
      return
    }
    const target = item || {
      work,
      price: amount,
      currency,
      advance: advanceAmount,
      remaining: remainingAmount,
      deadline,
      paymentTerms,
      responsibilities,
    }
    const parts = [
      `Please confirm this agreement.`,
      `Work: ${target.work}.`,
      target.price ? `Agreed price: ${target.price} ${target.currency || 'INR'}.` : '',
      target.advance ? `Advance payment: ${target.advance}.` : '',
      target.remaining ? `Remaining payment: ${target.remaining}.` : '',
      target.deadline ? `Deadline: ${target.deadline}.` : '',
      target.paymentTerms ? `Payment terms: ${target.paymentTerms}.` : '',
      target.responsibilities ? `Responsibilities: ${target.responsibilities}.` : '',
    ].filter(Boolean)

    const utterance = new SpeechSynthesisUtterance(parts.join(' '))
    utterance.lang = language
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(utterance)
  }

  const openAgreementDetail = async (id: number) => {
    setAgreementsError('')
    setIsEditingRecord(false)
    setEditRecordError('')
    try {
      const fresh = await fetchAgreement(id)
      setSelectedAgreement(fresh)
      setEditWork(fresh.work_description)
      setEditPrice(fresh.price !== null ? String(fresh.price) : '')
      setEditAdvance(fresh.advance_amount !== null ? String(fresh.advance_amount) : '')
      setEditRemaining(fresh.remaining_amount !== null ? String(fresh.remaining_amount) : '')
      setEditDeadline(fresh.deadline || '')
      setEditTerms(fresh.payment_terms || '')
      setEditResponsibilities(fresh.responsibilities || '')
    } catch (err) {
      setAgreementsError(err instanceof Error ? err.message : 'Could not load agreement details.')
    }
  }

  const saveAgreementEdits = async () => {
    if (!selectedAgreement) return
    if (!editWork.trim() || !editPrice.trim() || !editDeadline.trim()) {
      setEditRecordError('Work description, agreed price, and completion deadline are required.')
      return
    }
    const parsedPrice = Number(editPrice)
    const parsedAdvance = editAdvance.trim() ? Number(editAdvance) : null
    const parsedRemaining = editRemaining.trim() ? Number(editRemaining) : null
    const paymentError = validatePaymentConsistency(parsedPrice, parsedAdvance, parsedRemaining)
    if (paymentError) {
      setEditRecordError(paymentError)
      return
    }

    setIsUpdatingRecord(true)
    setEditRecordError('')
    try {
      const updated = await updateAgreementById(selectedAgreement.id, {
        work_description: editWork.trim(),
        price: parsedPrice,
        advance_amount: parsedAdvance,
        remaining_amount: parsedRemaining,
        deadline: editDeadline.trim(),
        payment_terms: editTerms.trim() || null,
        responsibilities: editResponsibilities.trim() || null,
      })
      setSelectedAgreement(updated)
      setAgreements((prev) => prev.map((item) => (item.id === updated.id ? updated : item)))
      setIsEditingRecord(false)
      setSavedMessage(`Agreement VP-${String(updated.id).padStart(4, '0')} updated.`)
    } catch (err) {
      setEditRecordError(err instanceof Error ? err.message : 'Failed to update agreement.')
    } finally {
      setIsUpdatingRecord(false)
    }
  }

  const deleteAgreement = async (id: number) => {
    if (confirmDeleteId !== id) {
      setConfirmDeleteId(id)
      return
    }
    setDeletingId(id)
    setConfirmDeleteId(null)
    setAgreementsError('')
    try {
      await deleteAgreementById(id)
      setAgreements((prev) => prev.filter((item) => item.id !== id))
      if (selectedAgreement?.id === id) {
        setSelectedAgreement(null)
      }
      setSavedMessage(`Agreement VP-${String(id).padStart(4, '0')} deleted.`)
    } catch (err) {
      setAgreementsError(err instanceof Error ? err.message : 'Failed to delete agreement.')
    } finally {
      setDeletingId(null)
    }
  }

  const navigation = [
    { label: 'Create agreement', icon: Plus },
    { label: 'My agreements', icon: History },
  ]

  const currencySymbol = formatCurrencySymbol(currency)

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileMenu ? 'sidebar-open' : ''}`}>
        <div className="brand">
          <div className="brand-mark"><ShieldCheck size={23} /></div>
          <div>
            <div className="brand-name">voxproof<span>.</span></div>
            <div className="brand-caption">AGREEMENTS, MADE CLEAR</div>
          </div>
          <button className="mobile-close" onClick={() => setMobileMenu(false)} aria-label="Close menu"><X /></button>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="sidebar-nav">
          {navigation.map(({ label, icon: Icon }) => (
            <button
              key={label}
              className={`nav-item ${activeTab === label ? 'active' : ''}`}
              onClick={() => {
                setActiveTab(label)
                setShowPreview(false)
                setMobileMenu(false)
                if (label === 'My agreements') void loadAgreements()
              }}
            >
              <Icon size={18} />
              <span>{label}</span>
              {label === 'My agreements' && agreements.length > 0 && (
                <span className="nav-count">{agreements.length}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="privacy-card">
            <ShieldCheck size={19} />
            <strong>Your voice. Your choice.</strong>
            <p>Review every agreement before saving. Your consent matters.</p>
          </div>
          <button
            className={`nav-item muted-nav ${activeTab === 'Help & support' ? 'active' : ''}`}
            onClick={() => {
              setActiveTab('Help & support')
              setShowPreview(false)
              setMobileMenu(false)
            }}
          >
            <CircleHelp size={18} /> Help & support
          </button>
          <button
            className={`nav-item muted-nav ${activeTab === 'Settings' ? 'active' : ''}`}
            onClick={() => {
              setActiveTab('Settings')
              setShowPreview(false)
              setMobileMenu(false)
              void checkBackendHealth()
            }}
          >
            <Settings size={18} /> Settings
          </button>
          <div className="profile">
            <div className="avatar">VP</div>
            <div><strong>My workspace</strong><span>Personal account</span></div>
          </div>
        </div>
      </aside>

      {mobileMenu && <button className="mobile-overlay" onClick={() => setMobileMenu(false)} aria-label="Close navigation" />}

      <main className="main-area">
        <header className="topbar">
          <button className="mobile-menu-button" onClick={() => setMobileMenu(true)} aria-label="Open menu"><Menu /></button>
          <div className="breadcrumb">Workspace <span>/</span> <strong>{activeTab}</strong></div>
          <div className="topbar-right">
            <div className="secure-label"><span className="secure-dot" /> Private workspace</div>
            <div className="top-avatar">VP</div>
          </div>
        </header>

        <div className="page-content">
          {activeTab === 'Create agreement' ? (
            <>
              <section className="welcome-section">
                <div className="eyebrow"><Sparkles size={14} /> SIMPLE. CLEAR. CONFIRMED.</div>
                <h1>Make every agreement <span>count.</span></h1>
                <p className="welcome-copy">Say what you agreed on. We'll help turn your words into a clear record that both sides can review.</p>
              </section>

              <div className="steps">
                <div className={`step ${!showPreview ? 'active-step' : ''}`}><span>1</span><div><strong>Speak</strong><small>Share the agreement</small></div></div>
                <div className="step-line" />
                <div className={`step ${work || amount || deadline ? 'active-step' : ''}`}><span>2</span><div><strong>Review</strong><small>Check the details</small></div></div>
                <div className="step-line" />
                <div className={`step ${showPreview ? 'active-step' : ''}`}><span>3</span><div><strong>Confirm</strong><small>Save your record</small></div></div>
              </div>

              <div className="content-grid">
                <section className="panel voice-panel">
                  <div className="panel-heading">
                    <div>
                      <div className="section-kicker">STEP 01</div>
                      <h2>Tell us what you agreed</h2>
                      <p>Speak naturally. No special words needed.</p>
                    </div>
                    <div className="panel-icon"><Mic2 size={20} /></div>
                  </div>

                  <label className="field-label" htmlFor="language"><Languages size={15} /> LANGUAGE</label>
                  <select id="language" className="language-select" value={language} onChange={(e) => setLanguage(e.target.value)}>
                    {languages.map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
                  </select>
                  {language !== 'en-IN' && (
                    <div className="language-note">
                      Voice dictation uses {languages.find((l) => l.code === language)?.label}. Automatic term extraction works best with English phrasing—please verify extracted fields below.
                    </div>
                  )}

                  <div className={`recording-area ${isRecording ? 'recording-active' : ''}`}>
                    <div className="sound-rings">
                      <div className="sound-ring ring-one" />
                      <div className="sound-ring ring-two" />
                      <button
                        className={`record-button ${isRecording ? 'record-button-active' : ''}`}
                        onClick={isRecording ? stopRecording : startRecording}
                        aria-label={isRecording ? 'Stop recording' : 'Start recording'}
                      >
                        {isRecording ? <Square size={23} fill="currentColor" /> : <Mic size={27} />}
                      </button>
                    </div>
                    <strong>{isRecording ? 'Listening to your agreement…' : 'Tap to start speaking'}</strong>
                    <span>{isRecording ? 'Tap the button when you are finished' : 'Your microphone will be used only after you tap'}</span>
                    {isRecording && <div className="listening-indicator"><i /><i /><i /><i /><i /></div>}
                  </div>

                  {recordingError && <div className="error-message">{recordingError}</div>}

                  <div className="or-divider"><span /> OR TYPE YOUR AGREEMENT <span /></div>
                  <div className="transcript-label-row">
                    <label className="field-label" htmlFor="transcript">AGREEMENT TRANSCRIPT</label>
                    <span className={`char-count ${transcript.length > 10000 ? 'char-count-over' : ''}`}>
                      {transcript.length}/10000
                    </span>
                  </div>
                  <textarea
                    id="transcript"
                    className="transcript-input"
                    placeholder="Example: I will repair the kitchen sink for ₹1,500 by tomorrow evening. Payment will be made after the work is completed…"
                    value={transcript}
                    maxLength={10000}
                    onChange={(e) => setTranscript(e.target.value)}
                    rows={5}
                  />
                  <div className="transcript-actions">
                    <div className="transcript-left-actions">
                      <button type="button" className="sample-button" onClick={loadSample}>
                        <Sparkles size={15} /> Try a sample agreement
                      </button>
                      {(transcript || work || amount || deadline) && (
                        <button type="button" className="clear-button" onClick={clearAgreementForm}>
                          <Trash2 size={14} /> Clear
                        </button>
                      )}
                    </div>
                    <button
                      type="button"
                      className="extract-button"
                      onClick={() => void runExtraction()}
                      disabled={isExtracting}
                    >
                      {isExtracting ? <Loader2 size={15} className="spin" /> : <Sparkles size={15} />}
                      {isExtracting ? 'Extracting…' : 'Extract terms'}
                    </button>
                  </div>
                </section>

                <section className="panel details-panel">
                  <div className="panel-heading">
                    <div>
                      <div className="section-kicker">STEP 02</div>
                      <h2>Agreement details</h2>
                      <p>Review and edit the important information.</p>
                    </div>
                    <div className="panel-icon"><FileText size={20} /></div>
                  </div>

                  {extractionMeta && (extractionMeta.missing_fields.length > 0 || extractionMeta.validation_warnings.length > 0 || extractionMeta.ambiguous_terms.length > 0) && (
                    <div className="extraction-alerts">
                      {extractionMeta.validation_warnings.map((warn) => (
                        <div key={warn} className="alert-item alert-warning">
                          <AlertTriangle size={14} /> <span>{warn}</span>
                        </div>
                      ))}
                      {extractionMeta.ambiguous_terms.map((amb) => (
                        <div key={amb} className="alert-item alert-warning">
                          <AlertTriangle size={14} /> <span>{amb}</span>
                        </div>
                      ))}
                      {extractionMeta.missing_fields.length > 0 && (
                        <div className="alert-item alert-missing">
                          <AlertTriangle size={14} />
                          <span>Missing or unconfirmed: {extractionMeta.missing_fields.join(', ')}</span>
                        </div>
                      )}
                    </div>
                  )}

                  <div className="detail-fields">
                    <div className="form-field">
                      <label htmlFor="work">WORK OR SERVICE</label>
                      <textarea id="work" rows={2} placeholder="What work will be done?" value={work} onChange={(e) => setWork(e.target.value)} />
                    </div>
                    <div className="form-row-two">
                      <div className="form-field">
                        <label htmlFor="amount">AGREED PRICE ({currency || 'INR'})</label>
                        <div className="input-with-prefix"><span>{currencySymbol}</span><input id="amount" type="number" min="0" placeholder="e.g. 2500" value={amount} onChange={(e) => handleAmountChange(e.target.value)} /></div>
                      </div>
                      <div className="form-field">
                        <label htmlFor="deadline">EXPECTED COMPLETION</label>
                        <input id="deadline" type="text" placeholder="e.g. Sunday evening" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
                      </div>
                    </div>
                    <div className="form-row-two">
                      <div className="form-field">
                        <label htmlFor="advance">ADVANCE PAYMENT ({currency || 'INR'})</label>
                        <div className="input-with-prefix"><span>{currencySymbol}</span><input id="advance" type="number" min="0" placeholder="Optional" value={advanceAmount} onChange={(e) => handleAdvanceChange(e.target.value)} /></div>
                      </div>
                      <div className="form-field">
                        <label htmlFor="remaining">REMAINING ({currency || 'INR'})</label>
                        <div className="input-with-prefix"><span>{currencySymbol}</span><input id="remaining" type="number" min="0" placeholder="Optional" value={remainingAmount} onChange={(e) => setRemainingAmount(e.target.value)} /></div>
                      </div>
                    </div>
                    <div className="form-field">
                      <label htmlFor="paymentTerms">PAYMENT TERMS</label>
                      <input id="paymentTerms" type="text" placeholder="e.g. Advance + after completion" value={paymentTerms} onChange={(e) => setPaymentTerms(e.target.value)} />
                    </div>
                    <div className="form-field">
                      <label htmlFor="responsibilities">RESPONSIBILITIES & MATERIALS</label>
                      <textarea id="responsibilities" rows={2} placeholder="Who provides materials, tools, or access?" value={responsibilities} onChange={(e) => setResponsibilities(e.target.value)} />
                    </div>
                  </div>

                  {formError && <div className="error-message">{formError}</div>}

                  <div className="review-note">
                    <ShieldCheck size={18} />
                    <p><strong>You stay in control.</strong> Nothing is saved until you review and confirm the details.</p>
                  </div>

                  <button className="primary-button" onClick={createPreview}>
                    Review agreement <ArrowRight size={17} />
                  </button>
                </section>
              </div>

              <div className="bottom-note"><ShieldCheck size={15} /> VOXPROOF helps document what was agreed. It does not guarantee legal enforceability.</div>
            </>
          ) : activeTab === 'My agreements' ? (
            <section className="agreements-page">
              <div className="agreements-header">
                <div className="welcome-section">
                  <div className="eyebrow"><History size={14} /> YOUR RECORDS</div>
                  <h1>My <span>agreements.</span></h1>
                  <p className="welcome-copy">Your saved agreement records stored in the VOXPROOF database.</p>
                </div>
                <button className="refresh-button" onClick={() => void loadAgreements()} disabled={isLoadingAgreements}>
                  <RefreshCw size={15} className={isLoadingAgreements ? 'spin' : ''} /> Refresh
                </button>
              </div>

              {agreementsError && <div className="error-message">{agreementsError}</div>}

              {isLoadingAgreements && agreements.length === 0 ? (
                <div className="empty-state">
                  <div className="empty-icon"><Loader2 size={28} className="spin" /></div>
                  <h2>Loading agreements…</h2>
                  <p>Fetching your saved records from the database.</p>
                </div>
              ) : agreements.length === 0 ? (
                <div className="empty-state">
                  <div className="empty-icon"><FileText size={30} /></div>
                  <h2>No agreements yet</h2>
                  <p>Your confirmed agreements will appear here.</p>
                  <button className="primary-button" onClick={() => setActiveTab('Create agreement')}><Plus size={17} /> Create your first agreement</button>
                </div>
              ) : (
                <div className="agreement-list">
                  {agreements.map((item) => {
                    const sym = formatCurrencySymbol(item.currency)
                    return (
                      <article className="agreement-card" key={item.id}>
                        <div className="agreement-card-icon"><FileText size={21} /></div>
                        <button
                          type="button"
                          className="agreement-card-main agreement-card-trigger"
                          onClick={() => void openAgreementDetail(item.id)}
                        >
                          <div className="agreement-id">
                            VP-{String(item.id).padStart(4, '0')}
                            {item.status && <span className="status-badge">{item.status}</span>}
                          </div>
                          <h3>{item.work_description}</h3>
                          <div className="agreement-meta">
                            <span><Clock3 size={13} /> {formatTimestamp(item.created_at)}</span>
                            <span>Deadline: {item.deadline || 'Not specified'}</span>
                            {item.payment_terms && <span>Terms: {item.payment_terms}</span>}
                          </div>
                        </button>
                        <div className="agreement-price">
                          {item.price !== null ? `${sym}${item.price}` : 'TBD'}
                        </div>
                        {!item.is_demo && (
                          confirmDeleteId === item.id ? (
                            <div className="delete-confirm-group">
                              <button
                                className="confirm-delete-btn"
                                onClick={() => void deleteAgreement(item.id)}
                                disabled={deletingId === item.id}
                              >
                                Confirm
                              </button>
                              <button
                                className="cancel-delete-btn"
                                onClick={() => setConfirmDeleteId(null)}
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <button
                              className="delete-button"
                              onClick={() => void deleteAgreement(item.id)}
                              disabled={deletingId === item.id}
                              aria-label="Delete agreement"
                            >
                              {deletingId === item.id ? <Loader2 size={17} className="spin" /> : <X size={17} />}
                            </button>
                          )
                        )}
                      </article>
                    )
                  })}
                </div>
              )}
            </section>
          ) : activeTab === 'Help & support' ? (
            <section className="agreements-page">
              <div className="welcome-section">
                <div className="eyebrow"><CircleHelp size={14} /> GUIDE & SUPPORT</div>
                <h1>How VOXPROOF <span>works.</span></h1>
                <p className="welcome-copy">Clear verbal agreements in three straightforward steps.</p>
              </div>
              <div className="info-grid">
                <article className="panel">
                  <div className="section-kicker">STEP 01 — CAPTURE</div>
                  <h2 className="info-title">Speak or type naturally</h2>
                  <p className="info-copy">
                    Tap the microphone in Chrome or Edge to dictate your agreement, or type directly into the transcript box. Mention the work, agreed total price, advance/remaining amounts, deadline, and who provides materials.
                  </p>
                </article>
                <article className="panel">
                  <div className="section-kicker">STEP 02 — EXTRACT & VERIFY</div>
                  <h2 className="info-title">Review missing or conflicting terms</h2>
                  <p className="info-copy">
                    VOXPROOF extracts structured terms and flags missing details, vague phrasing, or payment mismatches. Edit any field directly before confirming.
                  </p>
                </article>
                <article className="panel">
                  <div className="section-kicker">STEP 03 — CONFIRM & SAVE</div>
                  <h2 className="info-title">Read aloud and confirm together</h2>
                  <p className="info-copy">
                    Use "Read agreement aloud" so both parties hear the exact same terms before saving. Confirmed records are stored persistently and can be reviewed anytime under My agreements.
                  </p>
                </article>
                <article className="panel">
                  <div className="section-kicker">IMPORTANT NOTICE</div>
                  <h2 className="info-title">Verification disclaimer</h2>
                  <p className="info-copy">
                    VOXPROOF helps capture and structure what was discussed. Extracted drafts are not signed contracts and do not guarantee legal enforceability.
                  </p>
                </article>
              </div>
            </section>
          ) : (
            <section className="agreements-page">
              <div className="welcome-section">
                <div className="eyebrow"><Settings size={14} /> WORKSPACE PREFERENCES</div>
                <h1>Workspace <span>settings.</span></h1>
                <p className="welcome-copy">Manage voice input preferences and check backend connectivity.</p>
              </div>
              <div className="info-grid">
                <article className="panel">
                  <div className="section-kicker">VOICE & EXTRACTION</div>
                  <h2 className="info-title">Speech preferences</h2>
                  <div className="detail-fields">
                    <div className="form-field">
                      <label htmlFor="settings-language">DEFAULT SPEECH LANGUAGE</label>
                      <select
                        id="settings-language"
                        className="language-select"
                        value={language}
                        onChange={(e) => setLanguage(e.target.value)}
                      >
                        {languages.map((item) => <option key={item.code} value={item.code}>{item.label}</option>)}
                      </select>
                    </div>
                    <label className="toggle-row">
                      <input
                        type="checkbox"
                        checked={autoExtractOnStop}
                        onChange={(e) => setAutoExtractOnStop(e.target.checked)}
                      />
                      <span>Automatically extract agreement terms when voice recording stops</span>
                    </label>
                  </div>
                </article>
                <article className="panel">
                  <div className="section-kicker">API CONNECTION</div>
                  <h2 className="info-title">Backend service status</h2>
                  <p className="info-copy">Endpoint: <code>{API_BASE_URL}</code></p>
                  <div className="health-row">
                    <span className={`health-pill health-${backendStatus}`}>
                      {backendStatus === 'online' ? 'Connected & Healthy' : backendStatus === 'offline' ? 'Unreachable' : 'Checking…'}
                    </span>
                    <button type="button" className="refresh-button" onClick={() => void checkBackendHealth()}>
                      <RefreshCw size={14} /> Test connection
                    </button>
                  </div>
                </article>
              </div>
            </section>
          )}
        </div>
      </main>

      {showPreview && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget && !isSaving) setShowPreview(false) }}>
          <section className="preview-modal" role="dialog" aria-modal="true" aria-labelledby="preview-title">
            <div className="modal-top">
              <div className="modal-icon"><ShieldCheck size={23} /></div>
              <button className="modal-close" onClick={() => setShowPreview(false)} disabled={isSaving} aria-label="Close preview"><X size={20} /></button>
            </div>
            <div className="section-kicker">FINAL REVIEW</div>
            <h2 id="preview-title">Is everything correct?</h2>
            <p className="modal-description">Read through the details with the other person before confirming.</p>
            <div className="preview-details">
              <div><span>WORK OR SERVICE</span><strong>{work}</strong></div>
              <div><span>AGREED PRICE</span><strong className="preview-amount">{currencySymbol}{amount}</strong></div>
              {(advanceAmount || remainingAmount) && (
                <div>
                  <span>PAYMENT BREAKDOWN</span>
                  <strong>
                    {advanceAmount ? `Advance: ${currencySymbol}${advanceAmount}` : ''}
                    {advanceAmount && remainingAmount ? ' · ' : ''}
                    {remainingAmount ? `Remaining: ${currencySymbol}${remainingAmount}` : ''}
                  </strong>
                </div>
              )}
              <div><span>COMPLETION</span><strong>{deadline}</strong></div>
              {paymentTerms && <div><span>PAYMENT TERMS</span><strong>{paymentTerms}</strong></div>}
              {responsibilities && <div><span>RESPONSIBILITIES</span><strong>{responsibilities}</strong></div>}
            </div>
            {transcript && <div className="original-transcript"><span>ORIGINAL WORDS</span><p>{transcript}</p></div>}
            <button className="speak-button" onClick={() => speakAgreement()}><Volume2 size={17} /> Read agreement aloud</button>
            {formError && <div className="error-message">{formError}</div>}
            <div className="consent-note"><Check size={16} /> Both parties should review and confirm before saving. AI-extracted terms are drafts until confirmed by both sides.</div>
            <button className="primary-button confirm-button" onClick={() => void saveAgreement()} disabled={isSaving}>
              {isSaving ? <Loader2 size={18} className="spin" /> : <Check size={18} />}
              {isSaving ? 'Saving agreement…' : 'I confirm and save'}
            </button>
            <button className="edit-button" onClick={() => setShowPreview(false)} disabled={isSaving}>Go back and edit</button>
          </section>
        </div>
      )}

      {selectedAgreement && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(e) => { if (e.target === e.currentTarget && !isUpdatingRecord) setSelectedAgreement(null) }}>
          <section className="preview-modal" role="dialog" aria-modal="true" aria-labelledby="detail-title">
            <div className="modal-top">
              <div className="modal-icon"><FileText size={23} /></div>
              <button className="modal-close" onClick={() => setSelectedAgreement(null)} disabled={isUpdatingRecord} aria-label="Close agreement details"><X size={20} /></button>
            </div>
            <div className="section-kicker">
              VP-{String(selectedAgreement.id).padStart(4, '0')} · {(selectedAgreement.status || 'confirmed').toUpperCase()}
              {selectedAgreement.is_demo ? ' · DEMO SAMPLE' : ''}
            </div>
            <h2 id="detail-title">{isEditingRecord ? 'Edit saved agreement' : 'Saved agreement record'}</h2>
            <p className="modal-description">Recorded on {formatTimestamp(selectedAgreement.created_at)}</p>

            {isEditingRecord ? (
              <div className="detail-fields">
                <div className="form-field">
                  <label htmlFor="edit-work">WORK OR SERVICE</label>
                  <textarea id="edit-work" rows={2} value={editWork} onChange={(e) => setEditWork(e.target.value)} />
                </div>
                <div className="form-row-two">
                  <div className="form-field">
                    <label htmlFor="edit-price">AGREED PRICE</label>
                    <input id="edit-price" type="number" min="0" value={editPrice} onChange={(e) => setEditPrice(e.target.value)} />
                  </div>
                  <div className="form-field">
                    <label htmlFor="edit-deadline">COMPLETION</label>
                    <input id="edit-deadline" type="text" value={editDeadline} onChange={(e) => setEditDeadline(e.target.value)} />
                  </div>
                </div>
                <div className="form-row-two">
                  <div className="form-field">
                    <label htmlFor="edit-advance">ADVANCE</label>
                    <input id="edit-advance" type="number" min="0" value={editAdvance} onChange={(e) => setEditAdvance(e.target.value)} />
                  </div>
                  <div className="form-field">
                    <label htmlFor="edit-remaining">REMAINING</label>
                    <input id="edit-remaining" type="number" min="0" value={editRemaining} onChange={(e) => setEditRemaining(e.target.value)} />
                  </div>
                </div>
                <div className="form-field">
                  <label htmlFor="edit-terms">PAYMENT TERMS</label>
                  <input id="edit-terms" type="text" value={editTerms} onChange={(e) => setEditTerms(e.target.value)} />
                </div>
                <div className="form-field">
                  <label htmlFor="edit-resp">RESPONSIBILITIES</label>
                  <textarea id="edit-resp" rows={2} value={editResponsibilities} onChange={(e) => setEditResponsibilities(e.target.value)} />
                </div>
                {editRecordError && <div className="error-message">{editRecordError}</div>}
                <button className="primary-button confirm-button" onClick={() => void saveAgreementEdits()} disabled={isUpdatingRecord}>
                  {isUpdatingRecord ? <Loader2 size={18} className="spin" /> : <Check size={18} />}
                  {isUpdatingRecord ? 'Saving changes…' : 'Save changes'}
                </button>
                <button className="edit-button" onClick={() => { setIsEditingRecord(false); setEditRecordError('') }} disabled={isUpdatingRecord}>
                  Cancel editing
                </button>
              </div>
            ) : (
              <>
                <div className="preview-details">
                  <div><span>WORK OR SERVICE</span><strong>{selectedAgreement.work_description}</strong></div>
                  <div>
                    <span>AGREED PRICE</span>
                    <strong className="preview-amount">
                      {selectedAgreement.price !== null
                        ? `${formatCurrencySymbol(selectedAgreement.currency)}${selectedAgreement.price}`
                        : 'Not specified'}
                    </strong>
                  </div>
                  {(selectedAgreement.advance_amount !== null || selectedAgreement.remaining_amount !== null) && (
                    <div>
                      <span>PAYMENT BREAKDOWN</span>
                      <strong>
                        {selectedAgreement.advance_amount !== null
                          ? `Advance: ${formatCurrencySymbol(selectedAgreement.currency)}${selectedAgreement.advance_amount}`
                          : ''}
                        {selectedAgreement.advance_amount !== null && selectedAgreement.remaining_amount !== null ? ' · ' : ''}
                        {selectedAgreement.remaining_amount !== null
                          ? `Remaining: ${formatCurrencySymbol(selectedAgreement.currency)}${selectedAgreement.remaining_amount}`
                          : ''}
                      </strong>
                    </div>
                  )}
                  <div><span>COMPLETION</span><strong>{selectedAgreement.deadline || 'Not specified'}</strong></div>
                  <div><span>PAYMENT TERMS</span><strong>{selectedAgreement.payment_terms || 'Not specified'}</strong></div>
                  <div><span>RESPONSIBILITIES</span><strong>{selectedAgreement.responsibilities || 'Not specified'}</strong></div>
                </div>
                <div className="original-transcript"><span>ORIGINAL TRANSCRIPT</span><p>{selectedAgreement.transcript}</p></div>
                <button
                  className="speak-button"
                  onClick={() =>
                    speakAgreement({
                      work: selectedAgreement.work_description,
                      price: selectedAgreement.price,
                      currency: selectedAgreement.currency,
                      advance: selectedAgreement.advance_amount,
                      remaining: selectedAgreement.remaining_amount,
                      deadline: selectedAgreement.deadline,
                      paymentTerms: selectedAgreement.payment_terms,
                      responsibilities: selectedAgreement.responsibilities,
                    })
                  }
                >
                  <Volume2 size={17} /> Read agreement aloud
                </button>
                {!selectedAgreement.is_demo && (
                  <button className="edit-button" onClick={() => setIsEditingRecord(true)}>Edit agreement details</button>
                )}
                <button className="edit-button" onClick={() => setSelectedAgreement(null)}>Close</button>
              </>
            )}
          </section>
        </div>
      )}

      {savedMessage && <div className="saved-toast"><Check size={17} /> {savedMessage}</div>}
    </div>
  )
}

export default App
