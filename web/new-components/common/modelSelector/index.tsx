import { ChatContext } from '@/app/chat-context';
import { useModelSelectOptions } from '@/components/chat/header/model-selector';
import { CaretDownOutlined } from '@ant-design/icons';
import { Select } from 'antd';
import React, { useContext } from 'react';
import { useTranslation } from 'react-i18next';

import styles from './styles.module.css';

export { renderModelIcon } from '@/components/chat/header/model-selector';

const ModelSelector: React.FC = () => {
  const { t } = useTranslation();
  const { model, setModel } = useContext(ChatContext);

  const options = useModelSelectOptions();
  if (!options.length) {
    return null;
  }

  return (
    <div className={styles['cus-selector']}>
      <Select
        value={options.some(option => option.value === model) ? model : undefined}
        placeholder={t('choose_model')}
        className='w-48 h-8 rounded-3xl'
        suffixIcon={<CaretDownOutlined className='text-sm text-[#000000]' />}
        onChange={setModel}
        options={options}
        popupMatchSelectWidth={false}
      />
    </div>
  );
};

export default ModelSelector;
