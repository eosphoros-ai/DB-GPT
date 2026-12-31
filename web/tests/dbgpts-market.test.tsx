import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { message, notification } from 'antd';
import type { ReactNode } from 'react';
import { describe, expect, it, vi } from 'vitest';

import DbgptsMarket from '../pages/construct/dbgpts';

const hub = vi.hoisted(() => ({ postDbgptsQuery: vi.fn(), postDbgptsInstall: vi.fn(), postDbgptsUninstall: vi.fn() }));
vi.mock('@/client/api', async () => ({ ...hub, ...(await import('../client/api/tools/interceptors')) }));
vi.mock('@/new-components/layout/Construct', () => ({ default: ({ children }: { children: ReactNode }) => children }));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

describe('DBGPTS marketplace', () => {
  it.each([
    { action: 'Install', request: hub.postDbgptsInstall, code: 'E0021' },
    { action: 'Uninstall', request: hub.postDbgptsUninstall, code: 'E0022' },
  ])('shows success and refreshes only when $action succeeds', async ({ action, request, code }) => {
    const success = vi.spyOn(message, 'success');
    const error = vi.spyOn(notification, 'error').mockImplementation(() => {});
    const item = { id: 1, name: 'demo', type: 'agents', installed: action === 'Uninstall' };
    hub.postDbgptsQuery.mockResolvedValue({ data: { success: true, data: { items: [item] } } });
    request
      .mockResolvedValueOnce({ data: { success: false, err_code: code, err_msg: 'Action failed' } })
      .mockResolvedValueOnce({ data: { success: true, data: null } });

    render(<DbgptsMarket />);
    fireEvent.click(await screen.findByText(action));
    await waitFor(() => expect(error).toHaveBeenCalledWith(expect.objectContaining({ description: 'Action failed' })));
    expect(success).not.toHaveBeenCalled();
    expect(hub.postDbgptsQuery).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByText(action));
    await waitFor(() => expect(success).toHaveBeenCalledTimes(1));
    expect(hub.postDbgptsQuery).toHaveBeenCalledTimes(2);
  });
});
