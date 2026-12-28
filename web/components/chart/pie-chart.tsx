import { ChatContext } from '@/app/chat-context';
import { GPTVisChart } from '@/new-components/charts/gpt-vis/gpt-vis-chart';
import { ChartData } from '@/types/chat';
import { useContext, useMemo } from 'react';

export default function PieChart({ chart }: { key: string; chart: ChartData }) {
  const { mode } = useContext(ChatContext);
  const config = useMemo(
    () => ({
      type: 'pie',
      data: (chart.values ?? []).map(({ name, value }) => ({ category: name, value: Number(value) || 0 })),
    }),
    [chart.values],
  );

  if (!config.data.length) return null;

  return (
    <div className='flex-1 min-w-[300px] p-4 bg-white dark:bg-theme-dark-container rounded'>
      <div className='h-full'>
        <div className='mb-2'>{chart.chart_name}</div>
        <div className='opacity-80 text-sm mb-2'>{chart.chart_desc}</div>
        <div className='h-[300px]'>
          <GPTVisChart config={config} height={300} theme={mode} />
        </div>
      </div>
    </div>
  );
}
