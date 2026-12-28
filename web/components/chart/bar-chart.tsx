import { ChatContext } from '@/app/chat-context';
import { GPTVisChart } from '@/new-components/charts/gpt-vis/gpt-vis-chart';
import { ChartData } from '@/types/chat';
import { useContext, useMemo } from 'react';

export default function BarChart({ chart }: { key: string; chart: ChartData }) {
  const { mode } = useContext(ChatContext);
  const config = useMemo(
    () => ({
      type: 'column',
      data: chart.values
        .map(({ name, type, value }) => ({
          category: name,
          group: type,
          value: typeof value === 'string' ? parseFloat(value) || 0 : value,
        }))
        .sort((a, b) => b.value - a.value),
    }),
    [chart.values],
  );

  return (
    <div className='flex-1 min-w-0 p-4 bg-white dark:bg-theme-dark-container rounded'>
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
