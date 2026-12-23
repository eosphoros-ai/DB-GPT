import type { ResponseType as Result } from '@/client/api';
import type { LegacyServerFile } from '@/modules/session-files';
import axios from '@/utils/ctx-axios';
import type { Example } from './catalog';
import type { Translate } from './content';

export interface ExampleKnowledge {
  id: number;
  name: string;
  vector_type: string;
}

export const bundledFiles: Record<string, Omit<LegacyServerFile, 'file_path'>> = {
  walmart_sales: { name: 'Walmart_Sales.csv', size: 357297, media_type: 'text/csv' },
  fin_report: {
    name: '2020-01-23__浙江海翔药业股份有限公司__002099__海翔药业__2019年__年度报告.pdf',
    size: 1458208,
    media_type: 'application/pdf',
  },
};

export async function loadExampleFile(id: string, signal: AbortSignal, tr: Translate): Promise<LegacyServerFile> {
  const file = bundledFiles[id];
  const result = await axios.post<unknown, Result<string>>('/api/v1/examples/use', { example_id: id }, { signal });
  if (!file || !result.success || typeof result.data !== 'string' || !result.data.trim()) {
    throw new Error(
      result.err_msg || tr('无法加载内置文件，请稍后重试', 'Could not load the bundled file. Try again.'),
    );
  }
  return { ...file, file_path: result.data };
}

// Preparation also checks indexing status. A matching space name alone is
// insufficient when the demo has been created but has not finished indexing.
export async function prepareKnowledge(
  example: Example,
  signal: AbortSignal,
  tr: Translate,
): Promise<ExampleKnowledge> {
  const result = await axios.post<unknown, Result<{ id: number; name: string }>>(
    '/api/v1/examples/prepare',
    { example_id: example.id },
    { signal, timeout: 150000 },
  );
  if (!result.success || !result.data?.id || result.data.name !== example.knowledge) {
    throw new Error(
      result.err_msg || tr('示例知识库尚未就绪，请稍后重试', 'The demo knowledge base is not ready. Try again.'),
    );
  }
  return { ...result.data, vector_type: 'VectorStore' };
}

export async function openExampleFile(id: string, signal: AbortSignal, tr: Translate) {
  const pdf = id === 'fin_report';
  const tab = pdf ? window.open('about:blank', '_blank') : null;
  if (tab) tab.opener = null;
  try {
    const file = await loadExampleFile(id, signal, tr);
    const data = await axios.get<unknown, Blob>('/api/v1/agent/files/download', {
      params: { file_path: file.file_path },
      responseType: 'blob',
      signal,
    });
    if (signal.aborted || !data.size) throw new Error(tr('文件读取失败', 'Could not read the file.'));
    const url = URL.createObjectURL(new Blob([data], { type: file.media_type }));
    if (tab) tab.location.replace(url + '#page=7');
    else {
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = file.name;
      anchor.click();
    }
    window.setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (error) {
    tab?.close();
    throw error;
  }
}
