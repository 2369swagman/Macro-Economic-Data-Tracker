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

const STORAGE_KEY = 'macro-dashboard-manual-inputs-v1';

export const loadInputs = (): ManualInputs => {
  try {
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

export const fetchConsensus = async () => {
  const response = await axios.get(`${API_BASE}/fetch-consensus`);
  return response.data as { message: string; updates_found: Record<string, number> };
};
