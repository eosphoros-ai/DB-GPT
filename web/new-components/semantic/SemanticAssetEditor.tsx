import { apiInterceptors } from '@/client/api';
import {
  getSemanticColumns,
  saveSemanticAsset,
  type SemanticAsset,
  type SemanticAssetKind,
  type SemanticColumn,
  type SemanticMetric,
  type SemanticTable,
} from '@/client/api/semantic';
import {
  ArrowRightOutlined,
  CheckOutlined,
  CodeOutlined,
  DatabaseOutlined,
  FileTextOutlined,
  FunctionOutlined,
  InfoCircleOutlined,
  LinkOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons';
import { Button, Collapse, Form, Input, InputNumber, Modal, Select, Spin, message } from 'antd';
import { useEffect, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import styles from './SemanticAssetEditor.module.css';

const fields: Record<SemanticAssetKind, string[]> = {
  entries: ['entry_type', 'target_id', 'entry_name', 'entry_comment', 'synonyms', 'entry_definition'],
  metrics: [
    'metric_name',
    'metric_type',
    'metric_comment',
    'formula',
    'metric_definition',
    'dimensions',
    'base_metrics',
  ],
  examples: ['example_name', 'question', 'sql_text', 'explanation', 'linked_metrics', 'linked_tables', 'status'],
  relations: ['left_table_id', 'left_column_id', 'right_table_id', 'right_column_id', 'join_condition', 'status'],
  rules: ['rule_name', 'rule_type', 'rule_definition', 'rule_condition', 'rule_action', 'priority', 'status'],
};
const listFields = new Set(['synonyms', 'dimensions', 'base_metrics', 'linked_metrics', 'linked_tables']);
const icons: Record<SemanticAssetKind, ReactNode> = {
  entries: <FileTextOutlined />,
  metrics: <FunctionOutlined />,
  examples: <CodeOutlined />,
  relations: <LinkOutlined />,
  rules: <SafetyCertificateOutlined />,
};

function decodeList(value: unknown): unknown[] {
  if (Array.isArray(value)) return value;
  if (typeof value !== 'string' || !value.trim()) return [];
  try {
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function referenceLabel(item: unknown): string {
  if (typeof item === 'string') return item;
  if (item && typeof item === 'object') {
    const ref = item as Record<string, unknown>;
    const name = ref.metric_name ?? ref.name ?? ref.metric_id ?? ref.id;
    const version = ref.version ?? ref.metric_version;
    if (name != null) return `${String(name)}${version != null ? ` · v${String(version)}` : ''}`;
  }
  return JSON.stringify(item);
}

export default function SemanticAssetEditor({
  dsId,
  kind,
  row,
  tables,
  metrics = [],
  spaceName,
  onClose,
  onSaved,
}: {
  dsId: number;
  kind: SemanticAssetKind;
  row?: SemanticAsset;
  tables: SemanticTable[];
  metrics?: SemanticMetric[];
  spaceName?: string;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const label = (key: string) => String(t(`semantic_center.${key}`));
  const [form] = Form.useForm();
  const [saving, setSaving] = useState(false);
  const [initializing, setInitializing] = useState(true);
  const [dirty, setDirty] = useState(false);
  const [columns, setColumns] = useState<Record<number, SemanticColumn[]>>({});
  const [storedReferences, setStoredReferences] = useState<Record<string, unknown>>({});
  const [referenceOptions, setReferenceOptions] = useState<{ value: string; label: string }[]>([]);
  const [modal, contextHolder] = Modal.useModal();
  const entryType = Form.useWatch('entry_type', form);
  const entryTable = Form.useWatch('entry_table_id', form);
  const leftTable = Form.useWatch('left_table_id', form);
  const rightTable = Form.useWatch('right_table_id', form);
  const leftColumn = Form.useWatch('left_column_id', form);
  const rightColumn = Form.useWatch('right_column_id', form);

  useEffect(() => {
    let cancelled = false;
    setInitializing(true);
    void Promise.all(
      (kind === 'entries' || kind === 'relations' ? tables : []).map(async table => {
        const [error, data] = await apiInterceptors(getSemanticColumns(table.id, dsId));
        return [table.id, error ? [] : (data ?? []).filter(c => c.status === 'active')] as const;
      }),
    )
      .then(items => {
        if (cancelled) return;
        const byTable = Object.fromEntries(items);
        const values: Record<string, unknown> = {
          entry_type: 'table',
          metric_type: 'atomic',
          priority: 100,
          status: kind === 'examples' ? 'draft' : 'active',
        };
        const references: Record<string, unknown> = {};
        const options: { value: string; label: string }[] = [];
        const existing = row as unknown as Record<string, unknown> | undefined;
        for (const field of fields[kind]) {
          if (listFields.has(field)) {
            values[field] = decodeList(existing?.[field]).map(item => {
              if (typeof item === 'string') return item;
              // Preserve structured references and their pinned versions while
              // presenting readable labels instead of asking people for JSON.
              const key = `reference:${JSON.stringify(item)}`;
              references[key] = item;
              options.push({ value: key, label: referenceLabel(item) });
              return key;
            });
          } else if (existing?.[field] != null) values[field] = existing[field];
        }
        if (kind === 'entries' && row && 'target_id' in row) {
          values.entry_table_id =
            row.entry_type === 'column'
              ? tables.find(table => byTable[table.id]?.some(c => c.id === row.target_id))?.id
              : row.target_id;
        }
        setColumns(byTable);
        setStoredReferences(references);
        setReferenceOptions([...new Map(options.map(option => [option.value, option])).values()]);
        form.setFieldsValue(values);
        setInitializing(false);
      })
      .catch(() => {
        if (!cancelled) setInitializing(false);
      });
    return () => {
      cancelled = true;
    };
  }, [dsId, form, kind, row, tables]);

  const tableOptions = tables.map(table => ({ value: table.id, label: table.table_name, detail: table.table_comment }));
  const columnOptions = (id?: number) =>
    (id ? (columns[id] ?? []) : []).map(column => ({
      value: column.id,
      label: column.column_name,
      detail: column.column_type,
    }));
  const metricOptions = [
    ...metrics
      .filter(metric => metric.id !== row?.id || kind !== 'metrics')
      .map(metric => ({ value: metric.metric_name, label: metric.metric_name })),
    ...referenceOptions,
  ];
  const required = [{ required: true, whitespace: true, message: label('required') }];
  const section = (number: string, title: string, children: ReactNode, hint?: string) => (
    <section className={styles.section}>
      <div className={styles.sectionHeading}>
        <span className={styles.sectionNumber}>{number}</span>
        <h3>{label(title)}</h3>
        {hint && <span className={styles.sectionHint}>{label(hint)}</span>}
      </div>
      {children}
    </section>
  );
  const text = (name: string, title: string, mandatory = false, multiline = false, code = false) => (
    <Form.Item name={name} label={label(title)} rules={mandatory ? required : []}>
      {multiline ? (
        <Input.TextArea
          autoSize={{ minRows: code ? 4 : 2, maxRows: code ? 9 : 5 }}
          placeholder={label(`placeholder_${name}`)}
          className={code ? styles.codeInput : undefined}
          spellCheck={!code}
        />
      ) : (
        <Input placeholder={label(`placeholder_${name}`)} maxLength={200} />
      )}
    </Form.Item>
  );
  const select = (
    name: string,
    title: string,
    options: { value: string | number; label: string; detail?: string }[],
    onChange?: () => void,
    disabled = false,
  ) => (
    <Form.Item name={name} label={label(title)} rules={[{ required: true, message: label('required') }]}>
      <Select
        showSearch
        optionFilterProp='label'
        options={options}
        onChange={onChange}
        disabled={disabled || initializing || saving}
        placeholder={label(disabled ? 'select_table_first' : 'select_placeholder')}
        optionRender={option => (
          <span className={styles.option}>
            <span>{option.data.label}</span>
            {option.data.detail && <small>{option.data.detail}</small>}
          </span>
        )}
      />
    </Form.Item>
  );
  const tags = (name: string, title: string, options?: { value: string; label: string }[]) => (
    <Form.Item name={name} label={label(title)} extra={label('tag_input_hint')}>
      <Select
        mode='tags'
        options={options}
        optionFilterProp='label'
        tokenSeparators={[',', '，']}
        placeholder={label('tag_input_placeholder')}
        maxTagTextLength={40}
        allowClear
      />
    </Form.Item>
  );
  const statusOptions = (kind === 'examples' ? ['draft', 'verified'] : ['active', 'inactive']).map(value => ({
    value,
    label: label(`status_labels.${value}`),
  }));
  const joinReady = leftTable && rightTable && leftColumn && rightColumn;
  const fillJoin = () => {
    const lt = tables.find(table => table.id === leftTable)?.table_name;
    const rt = tables.find(table => table.id === rightTable)?.table_name;
    const lc = columns[leftTable]?.find(column => column.id === leftColumn)?.column_name;
    const rc = columns[rightTable]?.find(column => column.id === rightColumn)?.column_name;
    if (lt && rt && lc && rc) {
      form.setFieldValue('join_condition', `${lt}.${lc} = ${rt}.${rc}`);
      setDirty(true);
    }
  };
  const close = () => {
    if (saving) return;
    if (!dirty) {
      onClose();
      return;
    }
    modal.confirm({
      title: label('discard_title'),
      content: label('discard_hint'),
      okText: label('discard'),
      cancelText: label('keep_editing'),
      onOk: onClose,
      centered: true,
    });
  };
  const save = async () => {
    if (saving || initializing) return;
    let values: Record<string, unknown>;
    try {
      values = await form.validateFields();
    } catch {
      return;
    }
    const data: Record<string, unknown> = {};
    for (const field of fields[kind]) {
      const value = values[field];
      data[field] = listFields.has(field)
        ? Array.isArray(value)
          ? value.map(item => storedReferences[item] ?? String(item).trim()).filter(Boolean)
          : []
        : (value ?? null);
    }
    if (kind === 'entries' && entryType === 'table') data.target_id = entryTable;
    setSaving(true);
    try {
      const [error] = await apiInterceptors(saveSemanticAsset(dsId, kind, data, row?.id));
      if (error) return;
      message.success(label('save_done'));
      await onSaved();
      onClose();
    } finally {
      setSaving(false);
    }
  };
  const hintKey =
    kind === 'relations'
      ? 'manual_relation_hint'
      : kind === 'rules'
        ? 'rule_maintenance_hint'
        : kind === 'examples'
          ? 'example_maintenance_hint'
          : 'draft_maintenance_hint';

  return (
    <>
      {contextHolder}
      <Modal
        open
        centered
        className={styles.editor}
        width={820}
        title={
          <div className={styles.heading}>
            <span className={styles.assetIcon}>{icons[kind]}</span>
            <div>
              <h2>{`${label(row ? 'edit' : 'create')} · ${label(kind)}`}</h2>
              <div className={styles.context}>
                <DatabaseOutlined />
                <span title={spaceName}>{spaceName ?? label('title')}</span>
                <span className={styles.contextDot}>·</span>
                <span>{label('source_labels.manual')}</span>
              </div>
            </div>
          </div>
        }
        onCancel={close}
        maskClosable={false}
        keyboard={!saving}
        footer={
          <div className={styles.footer}>
            <span className={styles.footerNote}>
              <InfoCircleOutlined />
              {label(kind === 'entries' || kind === 'metrics' ? 'save_as_draft' : 'save_to_space')}
            </span>
            <div className={styles.footerActions}>
              <Button onClick={close} disabled={saving}>
                {label('cancel')}
              </Button>
              <Button
                type='primary'
                onClick={() => void save()}
                loading={saving}
                disabled={initializing}
                icon={<CheckOutlined />}
              >
                {label('save')}
              </Button>
            </div>
          </div>
        }
      >
        <Spin spinning={initializing}>
          <Form
            form={form}
            layout='vertical'
            disabled={saving || initializing}
            requiredMark='optional'
            className={styles.form}
            scrollToFirstError={{ block: 'center' }}
            onValuesChange={() => setDirty(true)}
          >
            {kind === 'entries' && (
              <>
                {section(
                  '01',
                  'section_target',
                  <>
                    <div className={styles.twoColumns}>
                      {select(
                        'entry_type',
                        'type',
                        ['table', 'column'].map(value => ({ value, label: label(`type_labels.${value}`) })),
                        () => form.setFieldsValue({ target_id: undefined, entry_table_id: undefined }),
                      )}
                      {select('entry_table_id', 'table', tableOptions, () =>
                        form.setFieldValue('target_id', undefined),
                      )}
                    </div>
                    {entryType === 'column' &&
                      select('target_id', 'field', columnOptions(entryTable), undefined, !entryTable)}
                  </>,
                  'section_target_hint',
                )}
                {section(
                  '02',
                  'section_meaning',
                  <>
                    {text('entry_name', 'name', true)}
                    {tags('synonyms', 'aliases')}
                    {text('entry_comment', 'description', false, true)}
                    {text('entry_definition', 'definition', false, true)}
                  </>,
                )}
              </>
            )}
            {kind === 'metrics' && (
              <>
                {section(
                  '01',
                  'section_basics',
                  <div className={styles.nameAndType}>
                    {text('metric_name', 'name', true)}
                    {select(
                      'metric_type',
                      'type',
                      ['atomic', 'derived'].map(value => ({ value, label: label(`type_labels.${value}`) })),
                    )}
                  </div>,
                )}
                {section(
                  '02',
                  'section_calculation',
                  <>
                    {text('formula', 'formula', true, true, true)}
                    {text('metric_definition', 'definition', false, true)}
                    {text('metric_comment', 'description', false, true)}
                  </>,
                  'section_calculation_hint',
                )}
                {section(
                  '03',
                  'section_dependencies',
                  <div className={styles.twoColumns}>
                    {tags('dimensions', 'dimensions_label')}
                    {tags('base_metrics', 'base_metrics_label', metricOptions)}
                  </div>,
                )}
              </>
            )}
            {kind === 'examples' && (
              <>
                {section(
                  '01',
                  'section_question',
                  <>
                    <div className={styles.nameAndType}>
                      {text('example_name', 'name')}
                      {select('status', 'status', statusOptions)}
                    </div>
                    {text('question', 'question', true, true)}
                  </>,
                )}
                {section(
                  '02',
                  'section_solution',
                  <>
                    {text('sql_text', 'sql', true, true, true)}
                    {text('explanation', 'description', false, true)}
                    <Collapse
                      ghost
                      className={styles.advanced}
                      items={[
                        {
                          key: 'links',
                          label: label('section_linked_assets'),
                          children: (
                            <div className={styles.twoColumns}>
                              {tags('linked_metrics', 'linked_metrics_label', metricOptions)}
                              {tags(
                                'linked_tables',
                                'linked_tables_label',
                                tableOptions.map(option => ({ value: option.label, label: option.label })),
                              )}
                            </div>
                          ),
                        },
                      ]}
                    />
                  </>,
                )}
              </>
            )}
            {kind === 'relations' && (
              <>
                {section(
                  '01',
                  'section_relationship',
                  <div className={styles.relationship}>
                    <div className={styles.objectCard}>
                      <div className={styles.objectHeading}>
                        <DatabaseOutlined />
                        {label('source_object')}
                      </div>
                      {select('left_table_id', 'left_table', tableOptions, () =>
                        form.setFieldValue('left_column_id', undefined),
                      )}
                      {select('left_column_id', 'left_field', columnOptions(leftTable), undefined, !leftTable)}
                    </div>
                    <div className={styles.relationshipArrow}>
                      <ArrowRightOutlined />
                    </div>
                    <div className={styles.objectCard}>
                      <div className={styles.objectHeading}>
                        <DatabaseOutlined />
                        {label('target_object')}
                      </div>
                      {select('right_table_id', 'right_table', tableOptions, () =>
                        form.setFieldValue('right_column_id', undefined),
                      )}
                      {select('right_column_id', 'right_field', columnOptions(rightTable), undefined, !rightTable)}
                    </div>
                  </div>,
                  'section_relationship_hint',
                )}
                {section(
                  '02',
                  'section_join',
                  <>
                    <div className={styles.joinToolbar}>
                      <span>{label('join_editor_hint')}</span>
                      <Button size='small' icon={<LinkOutlined />} onClick={fillJoin} disabled={!joinReady || saving}>
                        {label('fill_join')}
                      </Button>
                    </div>
                    {text('join_condition', 'join', true, true, true)}
                    <div className={styles.compactField}>
                      {select('status', 'status', [
                        { value: 'draft', label: label('status_labels.draft') },
                        ...statusOptions,
                      ])}
                    </div>
                  </>,
                )}
              </>
            )}
            {kind === 'rules' && (
              <>
                {section(
                  '01',
                  'section_basics',
                  <>
                    <div className={styles.nameAndType}>
                      {text('rule_name', 'name', true)}
                      {text('rule_type', 'type', true)}
                    </div>
                    <div className={styles.twoColumns}>
                      {select('status', 'status', statusOptions)}
                      <Form.Item
                        name='priority'
                        label={label('priority')}
                        extra={label('priority_hint')}
                        rules={[{ required: true, message: label('required') }]}
                      >
                        <InputNumber min={0} max={10000} precision={0} style={{ width: '100%' }} />
                      </Form.Item>
                    </div>
                  </>,
                )}
                {section(
                  '02',
                  'section_constraints',
                  <>
                    {text('rule_definition', 'definition', true, true)}
                    <div className={styles.twoColumns}>
                      {text('rule_condition', 'rule_condition', false, true)}
                      {text('rule_action', 'rule_action', false, true)}
                    </div>
                  </>,
                )}
              </>
            )}
            <div className={styles.impact}>
              <InfoCircleOutlined />
              <p>{label(hintKey)}</p>
            </div>
          </Form>
        </Spin>
      </Modal>
    </>
  );
}
