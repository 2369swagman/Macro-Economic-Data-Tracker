import axios from 'axios';

const API_BASE = 'http://localhost:8000/api';

export const fetchDashboard = async () => {
  const response = await axios.get(`${API_BASE}/dashboard`);
  return response.data;
};

export const updateOverrides = async (payload: any) => {
  const response = await axios.post(`${API_BASE}/overrides`, payload);
  return response.data;
};

export const rollPeriod = async () => {
  const response = await axios.post(`${API_BASE}/roll-period`);
  return response.data;
};

export const fetchConsensus = async () => {
  const response = await axios.get(`${API_BASE}/fetch-consensus`);
  return response.data;
};
