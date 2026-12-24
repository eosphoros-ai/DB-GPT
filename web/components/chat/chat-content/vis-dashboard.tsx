import { AutoChart, BackEndChartType, getChartType } from '@/components/chart';
import { groupChartsIntoRows } from '@/components/chart/chart-rows';
import { Datum } from '@antv/ava-legacy';
import { useMemo } from 'react';

interface Props {
  data: {
    data: {
      data: Datum[];
      describe: string;
      title: string;
      type: BackEndChartType;
      sql: string;
    }[];
    title: string | null;
    display_strategy: string;
    chart_count: number;
  };
}

function VisDashboard({ data }: Props) {
  const charts = useMemo(() => groupChartsIntoRows(data.data), [data.data]);

  return (
    <div className='flex flex-col gap-3'>
      {charts.map((row, index) => (
        <div key={`row-${index}`} className='flex gap-3'>
          {row.map((chart, subIndex) => (
            <div
              key={`chart-${subIndex}`}
              className='flex flex-1 flex-col justify-between p-4 rounded border border-gray-200 dark:border-gray-500 whitespace-normal'
            >
              <div>
                {chart.title && <div className='mb-2 text-lg'>{chart.title}</div>}
                {chart.describe && <div className='mb-4 text-sm text-gray-500'>{chart.describe}</div>}
              </div>
              <AutoChart data={chart.data} chartType={getChartType(chart.type)} />
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

export default VisDashboard;
