// Sample API answers shared by the unit tests. They are shaped like the
// real Django answers (see src/app/core/api/models.ts).
import { User } from '../app/core/api/models';

export const USER: User = {
  id: 1,
  email: 'sara@example.com',
  username: 'sara',
  date_joined: '2026-11-27T10:00:00Z',
  is_demo: false,
};

export const DEMO_USER: User = { ...USER, id: 2, email: 'demo@example.com', is_demo: true };
