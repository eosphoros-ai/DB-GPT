import { ConfigurableParams } from '@/types/common';
import { DBOption } from '@/types/db';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import DatabaseForm from './database-form';

const api = vi.hoisted(() => ({
  postDbAdd: vi.fn(),
  postDbEdit: vi.fn(),
  postDbTestConnect: vi.fn(),
}));
vi.mock('@/client/api', () => ({ ...api, apiInterceptors: (request: unknown) => request }));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ i18n: { language: 'zh' } }) }));

const parameter = (name: string, required = false, defaultValue: string | boolean | number = '') =>
  ({
    param_name: name,
    param_type: typeof defaultValue === 'boolean' ? 'bool' : 'str',
    default_value: defaultValue,
    required,
    ext_metadata: {},
  }) as ConfigurableParams;
const options: DBOption[] = [
  {
    value: 'sqlite',
    label: 'SQLite',
    icon: '',
    parameters: [
      parameter('path', true),
      parameter('check_same_thread', false, true),
      parameter('driver', false, 'sqlite'),
    ],
  },
  {
    value: 'maxcompute',
    label: 'MaxCompute',
    icon: '',
    parameters: [
      parameter('project', true),
      parameter('access_id'),
      parameter('access_key'),
      parameter('endpoint', false, 'https://service.example/api'),
      parameter('driver', false, 'odps'),
    ],
  },
  {
    value: 'mysql',
    label: 'MySQL',
    icon: '',
    parameters: [
      parameter('host', true),
      parameter('port', true),
      parameter('user', true),
      parameter('password', true),
      parameter('database', true),
    ],
  },
];

beforeEach(() => {
  // jsdom's CSS selector engine does not support Ant Design's :has rules.
  // Geometry is irrelevant to these form/payload tests.
  vi.spyOn(window, 'getComputedStyle').mockReturnValue({
    getPropertyValue: (property: string) => (property === 'box-sizing' ? 'border-box' : '0px'),
    boxSizing: 'border-box',
    paddingTop: '0px',
    paddingBottom: '0px',
    borderTopWidth: '0px',
    borderBottomWidth: '0px',
    fontSize: '14px',
    lineHeight: '20px',
  } as unknown as CSSStyleDeclaration);
  api.postDbTestConnect.mockResolvedValue([null, null]);
  api.postDbAdd.mockResolvedValue([null, null]);
  api.postDbEdit.mockResolvedValue([null, null]);
});

describe('data source connection form', () => {
  it('does not save when an HTTP 200 response reports a connection failure', async () => {
    api.postDbTestConnect.mockResolvedValue([null, null, { success: false, err_msg: '认证失败' }]);
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='sqlite'
        initialParams={{ path: '/data/orders.db' }}
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: '添加数据源' }));
    await screen.findByText('认证失败');
    expect(api.postDbAdd).not.toHaveBeenCalled();
  });

  it('keeps the form open when saving reports a business error', async () => {
    const success = vi.fn();
    api.postDbAdd.mockResolvedValue([null, null, { success: false, err_msg: '连接已存在' }]);
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='sqlite'
        initialParams={{ path: '/data/orders.db' }}
        onCancel={vi.fn()}
        onSuccess={success}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: '添加数据源' }));
    await screen.findByText('连接已存在');
    expect(success).not.toHaveBeenCalled();
  });

  it('loads a preselected connector and includes collapsed defaults when saving', async () => {
    const success = vi.fn();
    render(<DatabaseForm dbTypeList={options} choiceDBType='sqlite' onCancel={vi.fn()} onSuccess={success} />);
    fireEvent.change(screen.getByLabelText('数据库文件路径'), { target: { value: '/data/orders.db' } });
    fireEvent.click(screen.getByRole('button', { name: '添加数据源' }));
    await waitFor(() => expect(success).toHaveBeenCalledOnce());
    expect(api.postDbTestConnect).toHaveBeenCalledWith(
      expect.objectContaining({
        type: 'sqlite',
        params: { path: '/data/orders.db', check_same_thread: true, driver: 'sqlite' },
      }),
    );
    expect(api.postDbAdd).toHaveBeenCalledWith(api.postDbTestConnect.mock.calls[0][0]);
  });

  it('disables the database name field when editing and keeps its value in the payload', async () => {
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='mysql'
        editValue='7'
        initialParams={{
          host: 'db.local',
          port: 3306,
          user: 'reader',
          password: '******',
          database: 'sales',
        }}
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    const input = screen.getByLabelText('数据库名称') as HTMLInputElement;
    expect(input.disabled).toBe(true);
    expect(input.value).toBe('sales');
    expect(screen.queryByText('数据库名称创建后不可修改。')).not.toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '保存修改' }));
    await waitFor(() => expect(api.postDbEdit).toHaveBeenCalledOnce());
    expect(api.postDbEdit.mock.calls[0][0]).toMatchObject({
      id: '7',
      params: { database: 'sales' },
    });
  });

  it('disables the MaxCompute project field when editing and keeps its value in the payload', async () => {
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='maxcompute'
        editValue='9'
        initialParams={{
          project: 'sales',
          access_id: 'user',
          access_key: '******',
          endpoint: 'https://service.example/api',
        }}
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    const input = screen.getByLabelText('项目名称') as HTMLInputElement;
    expect(input.disabled).toBe(true);
    expect(input.value).toBe('sales');
    expect(screen.queryByText('项目名称创建后不可修改。')).not.toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '保存修改' }));
    await waitFor(() => expect(api.postDbEdit).toHaveBeenCalledOnce());
    expect(api.postDbEdit.mock.calls[0][0]).toMatchObject({
      id: '9',
      params: { project: 'sales' },
    });
  });

  it('keeps the file path editable but warns that the file name must stay unchanged when editing', async () => {
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='sqlite'
        editValue='existing'
        initialParams={{ path: '/data/sales.db', check_same_thread: false }}
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    const input = screen.getByLabelText('数据库文件路径') as HTMLInputElement;
    expect(input.disabled).toBe(false);
    expect(input.value).toBe('/data/sales.db');
    expect(
      screen.queryByText(
        '填写 DB-GPT 服务所在机器可访问的文件路径。文件型数据源的数据源名称由文件名生成，编辑时请保持文件名不变。',
      ),
    ).not.toBeNull();
  });

  it('preserves false edit values and never changes the shared connector schema', async () => {
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='sqlite'
        editValue='existing'
        initialParams={{ path: '/data/edited.db', check_same_thread: false }}
        description='Existing connection'
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: '保存修改' }));
    await waitFor(() => expect(api.postDbEdit).toHaveBeenCalledOnce());
    expect(api.postDbEdit.mock.calls[0][0]).toMatchObject({
      id: 'existing',
      description: 'Existing connection',
      params: { path: '/data/edited.db', check_same_thread: false },
    });
    expect(options[0].parameters?.[1].default_value).toBe(true);
    expect(api.postDbAdd).not.toHaveBeenCalled();
  });

  it.each([
    ['unchanged', undefined],
    ['replaced', 'replacement'],
    ['cleared', ''],
    ['literal mask', '******'],
  ])('tests and saves the same credential when %s', async (_, value) => {
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='maxcompute'
        editValue='42'
        initialParams={{ project: 'sales', access_key: '******' }}
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    if (value !== undefined) {
      const input = screen.getByLabelText('访问密钥 Secret');
      fireEvent.change(input, { target: { value: '' } });
      fireEvent.change(input, { target: { value } });
    }
    fireEvent.click(screen.getByRole('button', { name: '保存修改' }));
    await waitFor(() => expect(api.postDbEdit).toHaveBeenCalledOnce());
    const data = api.postDbTestConnect.mock.calls[0][0];
    expect(data).toMatchObject({ id: '42', params: { access_key: value ?? '******' } });
    expect(!!data.password_changed).toBe(value === '******');
    expect(api.postDbEdit).toHaveBeenCalledWith(data);
  });

  it('blocks saving after a failed connection test and clears stale feedback after editing', async () => {
    api.postDbTestConnect.mockResolvedValue([{ message: '连接被拒绝' }]);
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='sqlite'
        initialParams={{ path: '/data/orders.db' }}
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: '添加数据源' }));
    await screen.findByText('连接被拒绝');
    expect(api.postDbAdd).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText('数据库文件路径'), { target: { value: '/data/fixed.db' } });
    expect(screen.queryByText('连接被拒绝')).toBeNull();
  });

  it('clears parameters when switching connectors while preserving the description', async () => {
    render(
      <DatabaseForm
        dbTypeList={options}
        choiceDBType='sqlite'
        initialParams={{ path: '/data/orders.db' }}
        description='Business analytics'
        onCancel={vi.fn()}
        onSuccess={vi.fn()}
      />,
    );
    fireEvent.mouseDown(screen.getByRole('combobox'));
    fireEvent.click(await screen.findByText('MaxCompute'));
    fireEvent.change(await screen.findByLabelText('项目名称'), { target: { value: 'analytics' } });
    fireEvent.click(screen.getByRole('button', { name: '添加数据源' }));
    await waitFor(() => expect(api.postDbAdd).toHaveBeenCalledOnce());
    expect(api.postDbAdd.mock.calls[0][0]).toMatchObject({
      type: 'maxcompute',
      description: 'Business analytics',
      params: { project: 'analytics', driver: 'odps', endpoint: 'https://service.example/api' },
    });
    expect(api.postDbAdd.mock.calls[0][0].params).not.toHaveProperty('path');
    expect(api.postDbAdd.mock.calls[0][0].params).not.toHaveProperty('check_same_thread');
  });
});
