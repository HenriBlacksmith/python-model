import http from 'k6/http';
import { check, sleep } from 'k6';
import {
  BASE_URL,
  authenticate,
  authHeaders,
  availabilityThresholds,
} from './common.js';

export const options = {
  vus: 1,
  duration: '30s',
  thresholds: {
    ...availabilityThresholds,
    'http_req_duration{name:health}': ['p(95)<200'],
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
  check(health, {
    'health status is 200': (r) => r.status === 200,
  });

  const users = http.get(`${BASE_URL}/api/v1/users?page_size=10`, {
    tags: { name: 'users_list' },
    ...authHeaders(data.token),
  });
  check(users, {
    'users status is 200 or 401': (r) => r.status === 200 || r.status === 401,
  });

  sleep(1);
}
