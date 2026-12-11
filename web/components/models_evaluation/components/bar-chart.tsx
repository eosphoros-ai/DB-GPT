import { ChatContext } from '@/app/chat-context';
import { GPTVisChart } from '@/new-components/charts/gpt-vis/gpt-vis-chart';
import { useContext, useMemo } from 'react';

interface ChartData {
  name: string;
  label: string;
  value: number;
}

interface BarChartProps {
  data: ChartData[];
  height?: number;
}

export function BarChart({ data, height }: BarChartProps) {
  const { mode } = useContext(ChatContext);
  const config = useMemo(
    () => ({
      type: 'column',
      group: true,
      axisYTitle: '%',
      data: data.map(({ name, label, value }) => ({
        category: label,
        group: name,
        value: value * 100,
      })),
    }),
    [data],
  );
  return <GPTVisChart config={config} height={height} theme={mode} />;
}
