import type { I18nKeys } from '@/app/i18n';
import type { UsableModel } from '@/types/model';
import type { TFunction } from 'i18next';

export const SELECTED_MODEL_STORAGE_KEY = 'dbgpt-selected-model';

export type ModelOption = { value: string; label: string; model: string };

export function providerLabel(provider: string, fallback: string, t: TFunction): string {
  if (!provider.startsWith('proxy/')) return fallback;
  const key = `provider_label_${provider.slice('proxy/'.length)}` as I18nKeys;
  return t(key, { defaultValue: fallback });
}

export function modelOption(entry: UsableModel | string, t: TFunction): ModelOption {
  // Older servers only return names. A slash can be part of the model itself.
  if (typeof entry === 'string') return { value: entry, label: entry, model: entry };
  const { id, model, provider, provider_name } = entry;
  const prefix =
    provider === 'proxy/openai' || entry.provider_name_is_custom
      ? provider_name
      : provider && providerLabel(provider, provider_name || provider, t);
  return { value: id, label: prefix ? `${prefix}/${model}` : model, model };
}

export function fallbackModelName(value: string): string {
  return value.replace(/^(?:proxy\/[^/]+|custom\/[^/]+)\//, '');
}

export function resolveModelValue(value: string, options: ModelOption[]): string {
  if (!value || options.some(option => option.value === value)) return value;
  const matches = options.filter(option => {
    if (option.model === value) return true;
    const provider = option.value.match(/^(proxy\/[^/~]+)~[^/]+\//)?.[1];
    return provider && value === `${provider}/${option.model}`;
  });
  return matches.length === 1 ? matches[0].value : value;
}

export const resolvePreferredModel = (currentModel: string, persistedModel: string | null, availableModels: string[]) =>
  currentModel || persistedModel || availableModels[0] || '';

const MODEL_CONNECTION_FAILURE =
  /llmserver generate error|model service (?:is )?unavailable|failed to (?:connect|fetch|reach)|connection (?:error|refused|reset|timed? ?out)|network (?:error|unreachable)|fetch failed|no (?:healthy|available) (?:model )?(?:worker|instance)|模型(?:服务.{0,12}|“[^”]+”)?(?:连接失败|不可用|超时)/i;

export const isModelConnectionFailure = (detail: string) => MODEL_CONNECTION_FAILURE.test(detail);

const compactErrorDetail = (detail: string) => detail.replace(/\s+/g, ' ').trim().slice(0, 500);

export const describeModelConnectionFailure = (modelName: string, detail: string, status?: number) => {
  const selectedModel = modelName.trim() || '未命名模型';
  const statusLabel = status ? `（HTTP ${status}）` : '';
  const compactDetail = compactErrorDetail(detail);
  return `模型“${selectedModel}”连接失败${statusLabel}${compactDetail ? `：${compactDetail}` : '。请检查模型服务配置和网络连接后重试。'}`;
};

export const describeModelRequestFailure = (modelName: string, detail: string, status: number) => {
  if (isModelConnectionFailure(detail) || [502, 503, 504].includes(status)) {
    return describeModelConnectionFailure(modelName, detail, status);
  }
  const selectedModel = modelName.trim() || '未命名模型';
  const compactDetail = compactErrorDetail(detail);
  return `模型“${selectedModel}”请求失败（HTTP ${status}）${compactDetail ? `：${compactDetail}` : ''}`;
};
