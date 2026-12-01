import { LoadingOutlined } from '@ant-design/icons';
import { GPTVis } from '@antv/gpt-vis';
import { type CSSProperties, useEffect, useMemo, useRef, useState } from 'react';

// ─── Legacy vis-chart compatibility ────────────────────────────────────

type LegacyVisChart = {
  type: string;
  data?: Record<string, unknown>[];
  xField?: string;
  yField?: string;
  stackField?: string;
  className?: string;
  style?: CSSProperties;
};

/**
 * Read a legacy Markdown chart block. The stream may still be supplying JSON,
 * so an incomplete block stays pending until its content changes or times out.
 */
function parseLegacyVisChartBlock(source: string) {
  let chart: LegacyVisChart | null;
  try {
    chart = JSON.parse(source);
  } catch {
    return undefined;
  }
  if (!chart || typeof chart.type !== 'string' || (chart.data != null && !Array.isArray(chart.data))) return null;

  return {
    type: chart.type,
    config: mapLegacyVisChartConfig(chart),
    className: typeof chart.className === 'string' ? chart.className : undefined,
    style: chart.style && typeof chart.style === 'object' && !Array.isArray(chart.style) ? chart.style : undefined,
  };
}

/**
 * Translate @antv/gpt-vis 0.0.5 field names to the 1.0.2 config schema.
 * In 0.0.5, stackField groups area series and stacks column series.
 * Preserve the original row values. SQL response_* payloads use separate handlers.
 */
function mapLegacyVisChartConfig({ type, data, xField = 'x', yField = 'y', stackField }: LegacyVisChart) {
  const rows = data ?? [];
  switch (type) {
    case 'line':
    case 'area':
      return {
        type,
        data: rows.map(row => ({
          time: row?.[xField],
          value: row?.[yField],
          group: stackField ? row?.[stackField] : undefined,
        })),
      };
    case 'column':
      return {
        type,
        stack: Boolean(stackField),
        data: rows.map(row => ({
          category: row?.[xField],
          value: row?.[yField],
          group: stackField ? row?.[stackField] : undefined,
        })),
      };
    case 'pie':
      return { type, data: rows.map(row => ({ category: row?.name, value: row?.value })) };
    case 'word-cloud':
      return { type, data: rows };
    default:
      return null;
  }
}

// ─── GPT-Vis rendering ─────────────────────────────────────────────────

export default function LegacyVisChartBlock({ source }: { source: string }) {
  const container = useRef<HTMLDivElement>(null);
  const parsed = useMemo(() => parseLegacyVisChartBlock(source), [source]);
  const config = parsed?.config;
  const [showSource, setShowSource] = useState(false);

  useEffect(() => {
    if (parsed !== undefined) return;
    const timer = window.setTimeout(() => setShowSource(true), 5000);
    return () => window.clearTimeout(timer);
  }, [parsed]);

  useEffect(() => {
    if (!container.current || !config) return;
    let instance: GPTVis | undefined;
    try {
      instance = new GPTVis({ container: container.current, height: 400 });
      instance.render(config);
    } catch {
      setShowSource(true);
    }
    return () => instance?.destroy();
  }, [config]);

  if (showSource || parsed === null) return <code>{source}</code>;
  if (parsed === undefined) {
    return (
      <div className='gpt-vis-loading flex h-[400px] w-[400px] max-w-full flex-col items-center justify-center rounded-md bg-theme-light dark:bg-theme-dark'>
        <LoadingOutlined className='mb-1.5 text-2xl text-blue-500' />
        <p>数据生成中</p>
      </div>
    );
  }
  if (!config) return <code>{`Chart type "${parsed.type}" is not supported.`}</code>;

  return (
    <div className='gpt-vis min-w-[600px] max-w-full'>
      <div ref={container} className={parsed.className} style={parsed.style} />
    </div>
  );
}
