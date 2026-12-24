import { LoadingOutlined } from '@ant-design/icons';
import type { GPTVis } from '@antv/gpt-vis';
import type { ChartProps } from '@berryv/g2-react';
import dynamic from 'next/dynamic';
import { type CSSProperties, type ReactNode, useEffect, useMemo, useRef, useState } from 'react';
import type { G2RenderObservation } from './g2-chart';
import { parseLegacyVisChartBlock } from './util';

// ─── GPT-Vis rendering ─────────────────────────────────────────────────

const G2Chart = dynamic(() => import('./g2-chart'), { ssr: false });

export function GPTVisChart({
  config,
  g2Options,
  onG2Observation,
  fallback,
  className,
  style,
  height = 400,
  width,
  theme,
}: {
  config: Record<string, unknown> | null;
  g2Options?: ChartProps['options'];
  onG2Observation?: (observation: G2RenderObservation) => void;
  fallback?: ReactNode;
  className?: string;
  style?: CSSProperties;
  height?: number;
  width?: number;
  theme?: 'light' | 'dark';
}) {
  const container = useRef<HTMLDivElement>(null);
  const [failedConfig, setFailedConfig] = useState<Record<string, unknown>>();

  useEffect(() => {
    const element = container.current;
    if (!config || !element) return;
    let active = true;
    let instance: GPTVis | undefined;
    void import('@antv/gpt-vis')
      .then(({ GPTVis }) => {
        if (!active) return;
        instance = new GPTVis({ container: element, width, height, theme });
        instance.render(config);
      })
      .catch(() => {
        if (!active) return;
        instance?.destroy();
        instance = undefined;
        setFailedConfig(config);
      });
    return () => {
      active = false;
      instance?.destroy();
    };
  }, [config, width, height, theme]);

  if (!config) return g2Options ? <G2Chart options={g2Options} onObservation={onG2Observation} /> : fallback;
  if (failedConfig === config) return fallback;
  return <div ref={container} className={className} style={style} />;
}

export default function LegacyVisChartBlock({ source }: { source: string }) {
  const parsed = useMemo(() => parseLegacyVisChartBlock(source), [source]);
  const [showSource, setShowSource] = useState(false);

  useEffect(() => {
    if (parsed !== undefined) return;
    const timer = window.setTimeout(() => setShowSource(true), 5000);
    return () => window.clearTimeout(timer);
  }, [parsed]);

  if (showSource || parsed === null) return <code>{source}</code>;
  if (parsed === undefined) {
    return (
      <div className='gpt-vis-loading flex h-[400px] w-[400px] max-w-full flex-col items-center justify-center rounded-md bg-theme-light dark:bg-theme-dark'>
        <LoadingOutlined className='mb-1.5 text-2xl text-blue-500' />
        <p>数据生成中</p>
      </div>
    );
  }
  if (!parsed.config) return <code>{`Chart type "${parsed.type}" is not supported.`}</code>;

  return (
    <div className='gpt-vis min-w-[600px] max-w-full'>
      <GPTVisChart
        config={parsed.config}
        fallback={<code>{source}</code>}
        className={parsed.className}
        style={parsed.style}
      />
    </div>
  );
}
