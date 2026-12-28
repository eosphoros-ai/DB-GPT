import { ChatContext } from '@/app/chat-context';
import type { ChartConfig } from '@/new-components/charts/AdvancedCharts';
import { GPTVisChart } from '@/new-components/charts/gpt-vis/gpt-vis-chart';
import { mapPlotConfig } from '@/new-components/charts/gpt-vis/util';
import { Column, Line } from '@ant-design/plots';
import React, { useContext } from 'react';

const FinancialChart: React.FC<{ config: ChartConfig }> = ({ config }) => {
  const { mode } = useContext(ChatContext);
  const dark = mode === 'dark';
  const series = config.seriesField;
  const colors = config.colors || ['#0069fe', '#94a3b8'];
  const palette = dark ? colors.map(color => (color === '#0069fe' ? '#6aa8ff' : color)) : colors;
  // GPT-Vis line auto-scales to its data. Financial line charts require a zero baseline.
  const values = config.data.map(row => row[config.yField ?? 'y']);
  const isColumn = config.chartType === 'column';
  const hasZeroInDomain = values.some(value => value <= 0) && values.some(value => value >= 0);
  const gptVisConfig =
    (isColumn || hasZeroInDomain) && !(series && config.showLegend === false) ? mapPlotConfig(config, palette) : null;
  if (gptVisConfig) return <GPTVisChart config={gptVisConfig} height={config.height || 280} theme={mode} />;
  const options = {
    data: config.data,
    xField: config.xField,
    yField: config.yField,
    colorField: series,
    height: config.height || 280,
    autoFit: true,
    animate: false,
    theme: dark ? 'classicDark' : 'classic',
    scale: {
      color: { range: palette },
      // Amount and expense-rate plots must retain a zero baseline, including
      // negative operating cash flow. No smoothing of annual observations.
      y: { zero: true, nice: true },
    },
    axis: {
      x: { title: false, grid: false, tick: false, labelFontSize: 12, labelFill: dark ? '#9ba5b4' : '#697586' },
      y: { title: false, grid: false, tickCount: 4, labelFontSize: 12, labelFill: dark ? '#9ba5b4' : '#697586' },
    },
    legend: {
      color:
        series && config.showLegend !== false ? { position: 'top' as const, itemLabelFontSize: 12 } : (false as const),
    },
    interaction: { tooltip: { shared: true } },
  };
  const legacyChart = isColumn ? (
    <Column
      {...options}
      group={Boolean(series)}
      style={{ maxWidth: 36, ...(series ? {} : { fill: dark ? '#6aa8ff' : '#0069fe' }) }}
    />
  ) : (
    <Line {...options} style={{ lineWidth: 2 }} point={{ shapeField: 'point', sizeField: 3 }} />
  );
  return <GPTVisChart config={null} fallback={legacyChart} />;
};

export default FinancialChart;
