import i18n from '@/app/i18n';
import { describe, expect, it } from 'vitest';
import {
  describeModelConnectionFailure,
  describeModelRequestFailure,
  fallbackModelName,
  isModelConnectionFailure,
  modelOption,
  resolveModelValue,
  resolvePreferredModel,
} from './model-runtime';

describe('model runtime selection', () => {
  it('hides provider IDs while a saved deployment is unavailable', () => {
    expect(fallbackModelName('proxy/openai~abc/org/shared')).toBe('org/shared');
    expect(fallbackModelName('custom/abcd/org/shared')).toBe('org/shared');
    expect(fallbackModelName('org/legacy~name')).toBe('org/legacy~name');
  });

  it('only restores unambiguous gateway selections and keeps IDs out of labels', () => {
    const t = i18n.getFixedT('zh');
    const model = 'org/DeepSeek-V4.1-Flash-1214';
    const provider = 'proxy/openai';
    const oldId = `${provider}/${model}`;
    const id = `${provider}~one/${model}`;
    const unnamed = modelOption({ id, model, provider, provider_name: null }, t);
    expect(unnamed.label).toBe(model);
    const options = ['AntChat', 'Poolab 验证网关'].map((provider_name, index) =>
      modelOption({ model, provider, id: index ? `${provider}~two/${model}` : id, provider_name }, t),
    );
    expect(options.map(o => o.label)).toEqual([`AntChat/${model}`, `Poolab 验证网关/${model}`]);
    expect(resolveModelValue(oldId, [unnamed])).toBe(id);
    expect(resolveModelValue(oldId, options)).toBe(oldId);
    expect(resolveModelValue(id, options)).toBe(id);
  });

  it('shows localized and custom provider names while submitting deployment IDs', () => {
    const t = i18n.getFixedT('zh');
    const model = 'org/DeepSeek-V4.1-Flash-1214';
    const options = [
      modelOption({ id: `proxy/xm4/${model}`, model, provider: 'proxy/xm4', provider_name: 'XM4' }, t),
      modelOption({ id: `custom/one/${model}`, model, provider: 'custom/one', provider_name: '内部网关' }, t),
    ];
    expect(options.map(o => o.label)).toEqual([`XM4 网关/${model}`, `内部网关/${model}`]);
    expect(options.map(o => o.value)).toEqual([`proxy/xm4/${model}`, `custom/one/${model}`]);
    expect(resolveModelValue(model, options)).toBe(model);
    expect(resolveModelValue(model, options.slice(1))).toBe(`custom/one/${model}`);
    expect(modelOption('org/legacy', t).label).toBe('org/legacy');
  });

  it('keeps the explicit current model when the available list is reordered', () => {
    expect(resolvePreferredModel('deepseek-chat', 'deepseek-chat', ['qwen-plus', 'deepseek-chat'])).toBe(
      'deepseek-chat',
    );
  });

  it('restores a persisted model even while it is temporarily absent from the usable list', () => {
    expect(resolvePreferredModel('', 'deepseek-chat', ['qwen-plus'])).toBe('deepseek-chat');
  });

  it('falls back to the first available model only when the user has no selection', () => {
    expect(resolvePreferredModel('', null, ['qwen-plus', 'deepseek-chat'])).toBe('qwen-plus');
  });

  it('identifies and labels a connection failure with the requested model', () => {
    expect(isModelConnectionFailure('LLMServer Generate Error: connection refused')).toBe(true);
    const visibleError = describeModelConnectionFailure('deepseek-chat', 'connection refused', 503);
    expect(visibleError).toBe('模型“deepseek-chat”连接失败（HTTP 503）：connection refused');
    expect(isModelConnectionFailure(visibleError)).toBe(true);
  });

  it('does not mislabel a client-side request error as a connection failure', () => {
    expect(describeModelRequestFailure('deepseek-chat', 'invalid temperature', 422)).toBe(
      '模型“deepseek-chat”请求失败（HTTP 422）：invalid temperature',
    );
  });
});
