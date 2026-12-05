// Shapes of the JSON that the Django REST API returns. They mirror the
// serializers in backend/, so a field renamed there must be renamed here.

export interface User {
  id: number;
  email: string;
  username: string;
  date_joined: string;
  is_demo: boolean;
}

export interface LocalModel {
  name: string;
  runtime: string;
  is_available: boolean;
}

export interface Worker {
  id: string;
  name: string;
  os: 'windows' | 'macos' | 'linux';
  app_version: string;
  status: 'online' | 'offline' | 'revoked';
  last_seen_at: string | null;
  created_at: string;
  models: LocalModel[];
}

// server is the address to pair with when it is not localhost (the live site).
export interface PairingCode {
  code: string;
  expires_at: string;
  server: string | null;
}

export interface Script {
  id: string;
  task_type: string;
  version: number;
  sha256: string;
  notes: string;
  is_active: boolean;
  created_at: string;
  code?: string;
}

export type JobStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface Job {
  id: string;
  task_type: string;
  status: JobStatus;
  source: 'web' | 'api' | 'telegram';
  reply_chat_title: string | null;
  script_version: number | null;
  worker_name: string | null;
  question_count: number | null;
  error_message: string;
  queued_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface JobEvent {
  level: 'info' | 'warning' | 'error';
  message: string;
  progress_pct: number | null;
  created_at: string;
}

export interface Poll {
  question: string;
  options: string[];
  correct_option_id: number;
  explanation?: string;
}

export type DeliveryStatus = 'pending' | 'sending' | 'sent' | 'failed';

export interface Delivery {
  id: string;
  label: string;
  chat_title: string;
  status: DeliveryStatus;
  attempts: number;
  sent_count: number;
  last_error: string;
  sent_at: string | null;
}

export interface JobDetail extends Job {
  events: JobEvent[];
  attachments: { kind: string; original_name: string; size_bytes: number }[];
  polls: Poll[] | null; // set when the job succeeded
  deliveries: Delivery[];
}

export interface Destination {
  id: string;
  kind: 'telegram' | 'webhook';
  label: string;
  bot_username: string;
  chat_title: string;
  chat_type: string;
  is_active: boolean;
  created_at: string;
}

export interface TelegramChat {
  id: number;
  type: string;
  title: string;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
  key?: string; // only in the answer to create, shown once
}
