import axios from 'axios';

// Same-origin "/api" by default (FastAPI serves the built frontend).
// Set VITE_API_BASE at build time if the API is hosted elsewhere.
const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') || '/api';

export type PmiValues = {
  ism_manufacturing: number | null;
  ism_non_manufacturing: number | null;
  chicago_pmi: number | null;
};

export type ManualInputs = {
  pmi: PmiValues;
  previous_pmi: PmiValues;
  expected_values: Record<string, number | null>;
};

export const emptyPmi = (): PmiValues => ({
  ism_manufacturing: null,
  ism_non_manufacturing: null,
  chicago_pmi: null,
});

export const emptyInputs = (): ManualInputs => ({
  pmi: emptyPmi(),
  previous_pmi: emptyPmi(),
  expected_values: {},
});

// v2: values are now automatic and these are only overrides. v1 held hand-typed / synced
// numbers that would mask the automatic ones, so it is dropped rather than migrated.
const STORAGE_KEY = 'macro-dashboard-manual-overrides-v2';
const OLD_STORAGE_KEYS = ['macro-dashboard-manual-inputs-v1'];

export const loadInputs = (): ManualInputs => {
  try {
    OLD_STORAGE_KEYS.forEach((k) => localStorage.removeItem(k));
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return emptyInputs();
    const parsed = JSON.parse(raw);
    return {
      pmi: { ...emptyPmi(), ...parsed.pmi },
      previous_pmi: { ...emptyPmi(), ...parsed.previous_pmi },
      expected_values: { ...parsed.expected_values },
    };
  } catch {
    return emptyInputs();
  }
};

export const saveInputs = (inputs: ManualInputs) => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(inputs));
  } catch {
    // Storage unavailable (private mode etc.): inputs still apply for this session.
  }
};

export const fetchDashboard = async (inputs: ManualInputs) => {
  const response = await axios.post(`${API_BASE}/dashboard`, inputs);
  return response.data;
};

// Re-downloads the automatic sources (ForexFactory feed, ISM reports) on the server.
export const refreshAutoData = async () => {
  const response = await axios.get(`${API_BASE}/auto-data`, { params: { refresh: true } });
  return response.data as { source_errors: string[] };
};
