import dynamic from 'next/dynamic';
import type { ComponentProps, ReactElement } from 'react';
import Markdown, { type ExtraProps, type Options } from 'react-markdown';
import rehypeRaw from 'rehype-raw';

const LegacyVisChartBlock = dynamic(() => import('./gpt-vis-chart'), { ssr: false });

type CodeRenderer = (props: ComponentProps<'code'> & ExtraProps) => ReactElement | null;

/** Preserve the 0.0.5 behavior where vis-chart takes priority over custom code renderers. */
export function createGPTVisCodeRenderer({
  languageRenderers = {},
  defaultRenderer: DefaultRenderer,
}: {
  languageRenderers?: Record<string, CodeRenderer>;
  defaultRenderer?: CodeRenderer;
} = {}): CodeRenderer {
  return function CodeBlock(props) {
    const language = props.className?.match(/(?:^|\s)language-([^\s]+)/)?.[1];
    if (language === 'vis-chart') {
      const source = String(props.children).trim();
      return <LegacyVisChartBlock key={source} source={source} />;
    }

    const Renderer =
      language && Object.hasOwn(languageRenderers, language) ? languageRenderers[language] : DefaultRenderer;
    if (Renderer) return <Renderer {...props} />;

    const { node, ...codeProps } = props;
    return <code {...codeProps} />;
  };
}

const CodeBlock = createGPTVisCodeRenderer();

export function GPTVis({ children, components, rehypePlugins, ...options }: Options & { children: string }) {
  return (
    <Markdown
      {...options}
      components={{ code: CodeBlock, ...components }}
      rehypePlugins={[rehypeRaw, ...(rehypePlugins ?? [])]}
    >
      {children}
    </Markdown>
  );
}
