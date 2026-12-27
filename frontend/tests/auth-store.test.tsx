import { act, render, screen } from '@testing-library/react';
import { hydrateRoot } from 'react-dom/client';
import { renderToString } from 'react-dom/server';
import { beforeEach, expect, test, vi } from 'vitest';

vi.mock('next/navigation', () => ({
  useRouter: () => router,
  usePathname: () => '/dashboard',
}));
const router = { replace: vi.fn(), push: vi.fn() };

beforeEach(() => {
  vi.resetModules();
  vi.clearAllMocks();
  localStorage.clear();
});

async function loadLayout() {
  const { default: AppLayout } = await import('@/app/(app)/layout');
  const { useAuthStore } = await import('@/store/auth');
  useAuthStore.setState({ fetchMe: vi.fn() });
  return <AppLayout>the page</AppLayout>;
}

test('a signed-in visitor gets the same first render as the server', async () => {
  const html = renderToString(await loadLayout()); // no token yet: as on the server
  vi.resetModules();

  localStorage.setItem('factorymind_token', 'a-token');
  const container = document.createElement('div');
  container.innerHTML = html;
  const onRecoverableError = vi.fn();
  const layout = await loadLayout();
  await act(async () => {
    hydrateRoot(container, layout, { onRecoverableError });
  });

  expect(onRecoverableError).not.toHaveBeenCalled();
  expect(container.textContent).toContain('the page');
  expect(router.replace).not.toHaveBeenCalled();
});

test('a visitor without a token is sent to the sign-in page', async () => {
  render(await loadLayout());
  expect(router.replace).toHaveBeenCalledWith('/login');
});

test.each([
  ['admin', true],
  ['operator', true],
  ['viewer', false],
] as const)('the menu of the role %s offers the models: %s', async (role, isOffered) => {
  localStorage.setItem('factorymind_token', 'a-token');
  const layout = await loadLayout();
  const { useAuthStore } = await import('@/store/auth');
  useAuthStore.setState({ user: { id: '1', username: role, email: null, role, is_active: true } });
  render(layout);
  expect(screen.getByRole('link', { name: 'Dashboard' })).toBeTruthy();
  expect(!!screen.queryByRole('link', { name: 'Models' })).toBe(isOffered);
});
