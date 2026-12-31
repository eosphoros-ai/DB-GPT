/**
 * multi-models selector
 */

import { ChatContext } from '@/app/chat-context';
import { fallbackModelName, resolveModelValue } from '@/lib/model-runtime';
import { MODEL_ICON_MAP } from '@/utils/constants';
import { Select } from 'antd';
import Image from 'next/image';
import { useContext, useMemo } from 'react';
import { useTranslation } from 'react-i18next';

interface Props {
  onChange?: (model: string) => void;
}

const DEFAULT_ICON_URL = '/models/huggingface.svg';

export function renderModelIcon(model?: string, props?: { width: number; height: number }) {
  const { width, height } = props || {};

  if (!model) return null;

  return (
    <Image
      className='rounded-full border border-gray-200 object-contain bg-white inline-block'
      width={width || 24}
      height={height || 24}
      src={MODEL_ICON_MAP[model]?.icon || DEFAULT_ICON_URL}
      key={MODEL_ICON_MAP[model]?.icon || DEFAULT_ICON_URL}
      alt='llm'
    />
  );
}

export function ModelLabel({ model }: { model: string }) {
  const { modelOptions } = useContext(ChatContext);
  const id = resolveModelValue(model, modelOptions);
  return <>{modelOptions.find(option => option.value === id)?.label ?? fallbackModelName(model)}</>;
}

export function useModelSelectOptions() {
  const { modelOptions } = useContext(ChatContext);
  return useMemo(
    () =>
      (modelOptions ?? []).map(({ value, model, label }) => ({
        value,
        title: label,
        label: (
          <div className='flex min-w-0 items-center' title={label}>
            <span className='flex flex-none'>{renderModelIcon(model)}</span>
            <span className='ml-2 truncate'>{label}</span>
          </div>
        ),
      })),
    [modelOptions],
  );
}

function ModelSelector({ onChange }: Props) {
  const { t } = useTranslation();
  const { model } = useContext(ChatContext);
  const options = useModelSelectOptions();
  if (!options.length) {
    return null;
  }
  return (
    <Select
      value={options.some(option => option.value === model) ? model : undefined}
      placeholder={t('choose_model')}
      className='min-w-[120px] max-w-[min(440px,48vw)]'
      options={options}
      popupMatchSelectWidth={false}
      onChange={onChange}
    />
  );
}

export default ModelSelector;
