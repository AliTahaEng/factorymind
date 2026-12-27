import { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import { beforeEach, expect, test, vi } from 'vitest';
import apiClient, { getMe, login, promoteModel } from '@/lib/api';

const sent: InternalAxiosRequestConfig[] = [];

function answer(status: number, data: unknown = {}) {
  apiClient.defaults.adapter = async (config) => {
    sent.push(config);
    const response = { status, data, config, headers: {}, statusText: '' };
    if (status >= 400) throw new AxiosError('refused', undefined, config, null, response);
    return response;
  };
}

beforeEach(() => {
  sent.length = 0;
  localStorage.setItem('factorymind_token', 'saved');
  vi.spyOn(console, 'error').mockImplementation(() => {}); // jsdom cannot navigate
});

test('an expired session is signed out', async () => {
  answer(401);
  await expect(getMe()).rejects.toThrow();
  expect(localStorage.getItem('factorymind_token')).toBeNull();
});

test('a wrong password is the form\'s to report: no sign-out, no reload', async () => {
  answer(401);
  await expect(login('admin', 'wrong')).rejects.toThrow();
  expect(localStorage.getItem('factorymind_token')).toBe('saved');
  expect(console.error).not.toHaveBeenCalled();
});

test('promoting names the version, which the API requires', async () => {
  answer(200);
  await promoteModel('yolov8_defect', '3');
  expect(sent[0].url).toBe('/api/v1/models/yolov8_defect/promote');
  expect(sent[0].params).toEqual({ version: '3' });
});
