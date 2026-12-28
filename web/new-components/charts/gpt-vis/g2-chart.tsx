import { Chart, type ChartProps, type ChartRef } from '@berryv/g2-react';
import { useCallback, useRef, useState } from 'react';

export type G2RenderObservation = {
  renderer: 'g2';
  state: 'rendered' | 'failed' | 'not_rendered';
  duration_ms?: number;
  options?: Record<string, unknown>;
  error?: string;
};

/** Report export records the G2 options and the result of the actual render promise. */
function ObservedChart({
  options,
  onObservation,
}: {
  options: ChartProps['options'];
  onObservation: (observation: G2RenderObservation) => void;
}) {
  const chartRef = useRef<ChartRef>();
  const [ready, setReady] = useState(false);
  const callback = useRef(onObservation);
  callback.current = onObservation;
  const onInit = useCallback(() => {
    const chart = chartRef.current;
    if (!chart) return;
    const original = chart.render.bind(chart);
    chart.render = (...args: Parameters<typeof original>) => {
      const started = performance.now();
      const finish = (error?: unknown) => {
        let runtimeOptions: Record<string, unknown> | undefined;
        try {
          runtimeOptions = JSON.parse(JSON.stringify(chart.options()));
        } catch {
          /* Functions cannot be serialized. */
        }
        callback.current({
          renderer: 'g2',
          state: error ? 'failed' : 'rendered',
          duration_ms: Math.max(0, Math.round(performance.now() - started)),
          options: runtimeOptions,
          ...(error ? { error: String(error).slice(0, 2000) } : {}),
        });
      };
      try {
        const result = original(...args);
        void Promise.resolve(result).then(
          () => finish(),
          error => finish(error),
        );
        return result;
      } catch (error) {
        finish(error);
        throw error;
      }
    };
    setReady(true);
  }, []);
  return <Chart ref={chartRef} onInit={onInit} options={ready ? options : null} />;
}

export default function G2Chart({
  options,
  onObservation,
}: {
  options: ChartProps['options'];
  onObservation?: (observation: G2RenderObservation) => void;
}) {
  return onObservation ? (
    <ObservedChart options={options} onObservation={onObservation} />
  ) : (
    <Chart options={options} />
  );
}
