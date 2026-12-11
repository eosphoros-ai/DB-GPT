import type { Datum } from '@antv/ava-legacy';
import ChartView from './chart-view';

interface Props {
  data: {
    data: Datum[];
    describe: string;
    title: string;
    type: string;
    sql: string;
  };
}

function VisChart({ data }: Props) {
  if (!data) {
    return null;
  }
  const { type, sql, data: rows = [] } = data;
  return <ChartView data={rows} type={type} sql={sql} />;
}

export default VisChart;
