// Sample API answers shared by the unit tests. They are shaped like the
// real Django answers (see src/app/core/api/models.ts).
import {
  ApiKey,
  Delivery,
  Destination,
  Job,
  JobDetail,
  Script,
  User,
  Worker,
} from '../app/core/api/models';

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

export const JOB: Job = {
  id: 'j1',
  task_type: 'quiz',
  status: 'succeeded',
  source: 'web',
  reply_chat_title: null,
  script_version: 1,
  worker_name: 'Test laptop',
  question_count: 2,
  error_message: '',
  queued_at: '2026-11-27T09:43:41Z',
  started_at: '2026-11-27T09:43:41Z',
  finished_at: '2026-11-27T09:43:46Z',
};

export const DELIVERY: Delivery = {
  id: 'dl1',
  label: 'My Quiz Bot',
  chat_title: 'Week 1 study group',
  status: 'sent',
  attempts: 1,
  sent_count: 2,
  last_error: '',
  sent_at: '2026-11-27T09:43:46Z',
};

export const JOB_DETAIL: JobDetail = {
  ...JOB,
  events: [
    {
      level: 'info',
      message: 'Queued with 2 questions.',
      progress_pct: null,
      created_at: '2026-11-27T09:43:41Z',
    },
    {
      level: 'info',
      message: 'Question 2 of 2',
      progress_pct: 50,
      created_at: '2026-11-27T09:43:44Z',
    },
    {
      level: 'info',
      message: 'Done: 2 polls ready.',
      progress_pct: 100,
      created_at: '2026-11-27T09:43:46Z',
    },
  ],
  attachments: [{ kind: 'questions', original_name: 'pasted.txt', size_bytes: 120 }],
  polls: [
    {
      question: 'What is the capital of Egypt?',
      options: ['Alexandria', 'Cairo', 'Giza'],
      correct_option_id: 1,
    },
    {
      question: 'Which planet is known as the Red Planet?',
      options: ['Venus', 'Mars'],
      correct_option_id: 1,
      explanation: 'Iron oxide on its surface makes it look red.',
    },
  ],
  deliveries: [DELIVERY],
};

export const DESTINATION: Destination = {
  id: 'd1',
  kind: 'telegram',
  label: 'My Quiz Bot',
  bot_username: 'my_quiz_bot',
  chat_title: 'Week 1 study group',
  chat_type: 'group',
  is_active: true,
  created_at: '2026-11-27T09:00:00Z',
};

export const SCRIPT: Script = {
  id: 's1',
  task_type: 'quiz',
  version: 1,
  sha256: 'abc123',
  notes: 'first try',
  is_active: true,
  created_at: '2026-11-27T09:00:00Z',
};

export const API_KEY: ApiKey = {
  id: 'k1',
  name: 'my study app',
  prefix: 'aip_SJcW',
  created_at: '2026-12-02T06:35:18Z',
  last_used_at: null,
  revoked_at: null,
};
