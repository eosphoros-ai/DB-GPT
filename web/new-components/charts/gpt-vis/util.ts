import type { Datum } from '@antv/ava-legacy';
import type { CSSProperties } from 'react';
import type { ChartConfig } from '../AdvancedCharts';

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
export function parseLegacyVisChartBlock(source: string) {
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

// ─── SQL chart compatibility ─────────────────────────────────────────

const chartTypes = new Map([
  ['line_chart', 'line'],
  ['multi_line_chart', 'line'],
  ['multi_measure_line_chart', 'line'],
  ['area_chart', 'area'],
  ['stacked_area_chart', 'area'],
  ['percent_stacked_area_chart', 'area'],
  ['column_chart', 'column'],
  ['multi_measure_column_chart', 'column'],
  ['grouped_column_chart', 'column'],
  ['stacked_column_chart', 'column'],
  ['percent_stacked_column_chart', 'column'],
  ['bar_chart', 'bar'],
  ['grouped_bar_chart', 'bar'],
  ['stacked_bar_chart', 'bar'],
  ['percent_stacked_bar_chart', 'bar'],
  ['pie_chart', 'pie'],
  ['donut_chart', 'pie'],
  ['scatter_plot', 'scatter'],
  ['histogram', 'histogram'],
]);

type Field = string | ((row: Datum) => unknown);
type Mark = { encode?: { x?: Field; y?: Field; color?: Field } };
type ChartSpec = Mark & {
  data: Datum[];
  children?: Mark[];
  coordinate?: { innerRadius?: number };
  transform?: { type: string }[];
};

function readField(row: Datum, field?: Field) {
  return typeof field === 'function' ? field(row) : field === undefined ? undefined : row[field];
}

type SQLPoint = { label: string | number; value: number; group?: string };

/** Match G2's normalizeY default: divide by the maximum stacked endpoint at each X. */
function normalizeSQLStacks(points: SQLPoint[]) {
  const bases = new Map<string | number, number>();
  for (const { label, value } of points) {
    const base = bases.get(label);
    if (value >= 0) bases.set(label, Math.max(base ?? 0, 0) + value);
    else if (base === undefined || base < 0) bases.set(label, value);
  }
  return points.map(point => ({ ...point, value: point.value / (bases.get(point.label) || 1) }));
}

/**
 * Map AVA's encodings to GPT-Vis 1.0.2 field names without dropping SQL rows.
 */
function mapSQLChartConfig(type: string, spec: ChartSpec) {
  if (!Array.isArray(spec.data) || !spec.data.length) return null;

  if (type === 'histogram') {
    const data = spec.data.map(row => readField(row, spec.encode?.x));
    if (!data.every(value => typeof value === 'number' && Number.isFinite(value))) return null;
    return { type, data };
  }

  const points: SQLPoint[] = [];
  const marks = spec.children ?? [spec];
  for (const { encode } of marks) {
    if (!encode) return null;
    for (const row of spec.data) {
      const dimension = readField(row, type === 'pie' ? encode.color : encode.x);
      const value = readField(row, encode.y);
      if (typeof value !== 'number' || !Number.isFinite(value)) return null;
      // AVA turns date-only fields into midnight Date values. Keep those labels at day granularity.
      const label =
        dimension instanceof Date && Number.isFinite(dimension.getTime())
          ? dimension.toISOString().replace(/T00:00:00\.000Z$/, '').replace(/\.000Z$/, 'Z')
          : dimension;
      if (typeof label !== 'string' && typeof label !== 'number') return null;
      if (type === 'scatter' && typeof label !== 'number') return null;

      const color = type === 'pie' ? undefined : readField(row, encode.color);
      const group =
        (marks.length > 1 && color !== encode.y ? [encode.y, color] : [color])
          .filter(value => typeof value === 'string' || typeof value === 'number')
          .join(' · ') || undefined;

      points.push({ label, value, group });
    }
  }
  if (!points.length) return null;

  const stack = spec.transform?.some(transform => transform.type === 'stackY');
  const values = spec.transform?.some(transform => transform.type === 'normalizeY')
    ? normalizeSQLStacks(points)
    : points;
  if (type === 'scatter')
    return { type, data: values.map(({ label, value, group }) => ({ x: label, y: value, group })) };
  if (type === 'line' || type === 'area') {
    return { type, stack, data: values.map(({ label, value, group }) => ({ time: label, value, group })) };
  }
  const data = values.map(({ label, value, group }) => ({ category: String(label), value, group }));
  if (type === 'pie') return { type, data, innerRadius: spec.coordinate?.innerRadius };

  const group = marks.length > 1 || spec.transform?.some(transform => transform.type === 'dodgeX');
  return { type, data, stack, group };
}

/** Pass the original spec to G2 only for chart types GPT-Vis cannot render. */
export function prepareSQLChart<T extends ChartSpec>(chartType: string, spec: T) {
  const type = chartTypes.get(chartType);
  if (!type) return { config: null, g2Options: spec };
  const config = mapSQLChartConfig(type, spec);
  if (!config || type === 'pie') return { config, g2Options: undefined };

  const marks = spec.children ?? [spec];
  const { x, y } = marks[0]?.encode ?? {};
  return {
    config: {
      ...config,
      axisXTitle: typeof x === 'string' ? x : undefined,
      axisYTitle: typeof y === 'string' && marks.every(mark => mark.encode?.y === y) ? y : undefined,
    },
    g2Options: undefined,
  };
}

// ─── Ant Design Plots compatibility ────────────────────────────────────

/** Map existing plot fields and series to GPT-Vis 1.0.2 without changing stored widgets. */
export function mapPlotConfig(config: ChartConfig, palette = config.colors) {
  const { chartType, data, seriesField, colorField } = config;
  const style = { palette, backgroundColor: config.visualTheme?.card };
  const x = config.xField || 'x';
  const y = config.yField || 'y';

  if (chartType === 'dual-axes') {
    const [primary, secondary] = config.yFields ?? [config.yField || 'y1', 'y2'];
    const categories = data.map(row => String(row[x]));
    const series = [primary, secondary].map((field, index) => ({
      type: index === 0 ? 'column' : 'line',
      axisYTitle: config.fieldLabels?.[field] || field,
      data: data.map(row => row[field]),
    }));
    if (!categories.length || new Set(categories).size !== data.length) return null;
    if (series.some(item => !item.data.every(Number.isFinite))) return null;
    return { type: chartType, categories, series, style };
  }

  const pie = chartType === 'pie' || chartType === 'donut';
  const stack = config.stacked || chartType === 'stacked-column';
  const type = pie ? 'pie' : chartType === 'stacked-column' ? 'column' : chartType;
  if (!['line', 'area', 'bar', 'column', 'pie', 'scatter'].includes(type)) return null;
  const mapped = mapSQLChartConfig(type, {
    data,
    encode: {
      x,
      y: pie ? config.angleField || config.yField || 'value' : y,
      color: pie ? colorField || config.xField || 'type' : colorField || seriesField,
    },
    coordinate: pie
      ? { innerRadius: chartType === 'donut' ? Math.min(0.9, Math.max(0, config.innerRadius ?? 0.6)) : 0 }
      : undefined,
    transform: stack ? [{ type: 'stackY' }] : seriesField ? [{ type: 'dodgeX' }] : undefined,
  });
  return mapped && { ...mapped, style };
}
