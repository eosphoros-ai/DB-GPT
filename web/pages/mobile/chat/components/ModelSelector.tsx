import { ChatContext } from '@/app/chat-context';
import { fallbackModelName } from '@/lib/model-runtime';
import ModelIcon from '@/new-components/chat/content/ModelIcon';
import { SwapOutlined } from '@ant-design/icons';
import type { MenuProps } from 'antd';
import { Dropdown, Popover } from 'antd';
import React, { useContext, useMemo } from 'react';
import { MobileChatContext } from '../';

const ModelSelector: React.FC = () => {
  const { modelOptions } = useContext(ChatContext);
  const { model, setModel } = useContext(MobileChatContext);
  const selected = modelOptions.find(item => item.value === model);
  const displayName = selected?.label ?? fallbackModelName(model || '');

  const items: MenuProps['items'] = useMemo(() => {
    if (modelOptions.length > 0) {
      return modelOptions.map(item => {
        return {
          label: (
            <div
              className='flex items-center gap-2'
              onClick={() => {
                setModel(item.value);
              }}
            >
              <ModelIcon width={14} height={14} model={item.model} />
              <span className='max-w-[72vw] break-all text-xs'>{item.label}</span>
            </div>
          ),
          key: item.value,
        };
      });
    }
    return [];
  }, [modelOptions, setModel]);

  return (
    <Dropdown
      menu={{
        items,
      }}
      placement='top'
      trigger={['click']}
    >
      <Popover content={displayName}>
        <div className='flex items-center gap-1 border rounded-xl bg-white dark:bg-black p-2 flex-shrink-0'>
          <ModelIcon width={16} height={16} model={selected?.model ?? model} />
          <span
            className='text-xs font-medium line-clamp-1'
            style={{
              maxWidth: 96,
            }}
          >
            {displayName}
          </span>
          <SwapOutlined rotate={90} />
        </div>
      </Popover>
    </Dropdown>
  );
};

export default ModelSelector;
