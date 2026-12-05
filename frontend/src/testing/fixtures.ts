// Sample API answers shared by the unit tests. They are shaped like the
// real Django answers (see src/app/core/api/models.ts).
import { User, Worker } from '../app/core/api/models';

export const USER: User = {
  id: 1,
  email: 'sara@example.com',
  username: 'sara',
  date_joined: '2026-11-27T10:00:00Z',
  is_demo: false,
};

export const DEMO_USER: User = { ...USER, id: 2, email: 'demo@example.com', is_demo: true };

export const WORKER: Worker = {
  id: 'w1',
  name: 'Test laptop',
  os: 'windows',
  app_version: '0.3.0',
  status: 'online',
  last_seen_at: '2026-11-27T10:00:00Z',
  created_at: '2026-11-27T09:00:00Z',
  models: [
    { name: 'Qwen2.5 3B Instruct', runtime: 'llama.cpp', is_available: true },
    { name: 'Old model', runtime: 'llama.cpp', is_available: false },
  ],
};
