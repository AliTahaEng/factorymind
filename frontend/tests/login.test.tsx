import { fireEvent, render, screen } from '@testing-library/react';
import { AxiosError } from 'axios';
import { expect, test, vi } from 'vitest';
import LoginPage from '@/app/(auth)/login/page';
import apiClient from '@/lib/api';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }));

test.each([
  [401, /Invalid username or password/],
  [403, /account is disabled/],
  [429, /Too many attempts/],
  [500, /server could not sign you in/],
  [null, /cannot be reached/],
])('a sign-in that ends in %s says why', async (status, words) => {
  apiClient.defaults.adapter = async (config) => {
    const response = status ? { status, data: {}, statusText: '', headers: {}, config } : undefined;
    throw new AxiosError('refused', undefined, config, null, response);
  };
  render(<LoginPage />);
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'admin' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'admin' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  expect(await screen.findByText(words)).toBeTruthy();
});
