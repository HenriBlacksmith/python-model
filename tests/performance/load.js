import http from 'k6/http';

// 401 is a valid outcome for anonymous runs; it must not count as a failed request.
http.setResponseCallback(http.expectedStatuses(200, 401));
import { check, sleep } from 'k6';
import {
  BASE_URL,
  authenticate,
  authHeaders,
  availabilityThresholds,
} from './common.js';

export const options = {
  stages: [
    { duration: '30s', target: 10 },
    { duration: '2m', target: 30 },
    { duration: '1m', target: 30 },
    { duration: '30s', target: 0 },
  ],
  thresholds: {
    ...availabilityThresholds,
    'http_req_duration{name:health}': ['p(95)<150'],
    'http_req_duration{name:users_list}': ['p(95)<400'],
  },
};

export function setup() {
  return { token: authenticate() };
}

export default function (data) {
  const health = http.get(`${BASE_URL}/api/v1/health?check_type=liveness`, {
    tags: { name: 'health' },
  });
  check(health, { 'health status is 200': (r) => r.status === 200 });

  const users = http.get(`${BASE_URL}/api/v1/users?page=1&page_size=10`, {
    tags: { name: 'users_list' },
    ...authHeaders(data.token),
  });
  const usersOk = check(users, {
    'users status is 200 with a token or 401 without': (r) =>
      data.token ? r.status === 200 : r.status === 401,
  });
  if (!usersOk) {
    console.error(
      `users_list failed: status=${users.status} body=${users.body}`
    );
  }

  sleep(1);
}
