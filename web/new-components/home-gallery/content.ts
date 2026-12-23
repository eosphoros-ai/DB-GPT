import type { IconName } from './Icons';
export type Copy = readonly [zh: string, en: string];
export type Translate = (zh: string, en: string) => string;
export const translator = (locale: string): Translate =>
  locale.toLowerCase().startsWith('en') ? (_, en) => en : zh => zh;

interface Cover {
  id: string;
  title: Copy;
  hint: Copy;
  tint: string;
  back: string;
}

export interface ExampleSpec extends Cover {
  suite?: string;
  command?: string;
  db?: string;
  knowledge?: string;
  skill?: string;
  homePrompt?: boolean;
  prompt?: Copy;
  template?: Copy;
}

export interface TaskSpec {
  label: Copy;
  icon: IconName;
  tip: Copy;
  examples?: string[];
  need?: Copy;
  prompt?: Copy;
}
export interface SuiteSpec extends Cover {
  icon: IconName;
  cover: string;
  guide: Copy;
  tasks: Record<string, TaskSpec>;
}

// Editorial order is independent of the installed suite and command order.
export const shelves = {
  all: [
    'walmart_sales',
    'ecommerce_dashboard',
    'customers',
    'sem2',
    'olist_ecommerce_report',
    'create_sql_skill',
    'db_profile_report',
    'fin_report',
  ],
  query: ['customers', 'schema', 'metric', 'export', 'ticket'],
  semantic: ['sem0', 'sem1', 'sem2', 'sem3'],
  analysis: [
    'walmart_sales',
    'decline',
    'db_profile_report',
    'walldash',
    'wallreport',
    'promo',
    'olist_ecommerce_report',
    'create_sql_skill',
  ],
  dashboard: ['walldash', 'ecommerce_dashboard', 'regions', 'weekly', 'wallreport'],
  finance: ['fin_report', 'annual', 'compare'],
  templates: ['sales', 'mix', 'heat', 'ranking', 'delivery', 'trend', 'states', 'flow', 'targets'],
};
export const examples: ExampleSpec[] = [
  {
    id: 'walmart_sales',
    title: ['沃尔玛销售数据分析', 'Walmart sales analysis'],
    hint: ['用 CSV 比较门店趋势和假日销售', 'Compare store trends and holiday sales in a CSV'],
    tint: 'blue',
    back: 'db_profile_report',
    skill: 'csv-data-analysis',
  },
  {
    id: 'ecommerce_dashboard',
    title: ['电商经营分析看板', 'E-commerce dashboard'],
    hint: ['用 Olist 订单创建可筛选的看板', 'Build a filterable dashboard from Olist orders'],
    tint: 'iris',
    back: 'olist_ecommerce_report',
    db: 'Olist_Ecommerce',
    skill: 'dashboard-builder',
  },
  {
    id: 'db_profile_report',
    title: ['数据库画像与分析报告', 'Database profile'],
    hint: ['梳理表结构与字段，生成 HTML 画像', 'Explore tables and fields in an HTML report'],
    tint: 'mint',
    back: 'walmart_sales',
    db: 'Walmart_Sales',
    suite: 'db-analysis',
    command: '/report',
    homePrompt: true,
  },
  {
    id: 'fin_report',
    title: ['金融财报深度分析', 'Annual report analysis'],
    hint: ['解读海翔药业 2019 年报，核对原文', 'Check Haixiang’s 2019 results against the PDF'],
    tint: 'teal',
    back: 'annual',
    suite: 'financial-analysis',
    command: '/读年报',
    homePrompt: true,
  },
  {
    id: 'create_sql_skill',
    title: ['创建SQL分析技能', 'Create a SQL analysis skill'],
    hint: ['将连接、查询和可视化做成技能', 'Package connection, query and chart steps'],
    tint: 'amber',
    back: 'schema',
    skill: 'skill-creator',
  },
  {
    id: 'olist_ecommerce_report',
    title: ['Olist 巴西电商经营诊断', 'Olist business review'],
    hint: ['结合知识库核对销售、配送与评分', 'Check sales, delivery and ratings against definitions'],
    tint: 'navy',
    back: 'ecommerce_dashboard',
    db: 'Olist_Ecommerce',
    knowledge: 'Olist_Analytics_Governance_Demo_v2',
  },
  {
    id: 'sem0',
    title: ['净实收取数', 'Net receipts'],
    hint: ['按获客来源拆分，核对收支归属', 'Break down receipts by acquisition channel'],
    tint: 'blue',
    back: 'sem1',
    suite: 'db-query',
    command: '/nl2sql',
    db: 'Semantic_Commerce_Case',
  },
  {
    id: 'sem1',
    title: ['口径与血缘对照', 'Metric definitions and lineage'],
    hint: ['对照三个指标的定义和来源字段', 'Trace three metrics to their source fields'],
    tint: 'teal',
    back: 'sem2',
    suite: 'db-query',
    command: '/nl2sql',
    db: 'Semantic_Commerce_Case',
  },
  {
    id: 'sem2',
    title: ['订单汇总防放大', 'Avoid double counting'],
    hint: ['净实收 95 元，为什么算出 380 元？', 'Why does ¥95 in receipts become ¥380?'],
    tint: 'amber',
    back: 'sem0',
    suite: 'db-query',
    command: '/nl2sql',
    db: 'Semantic_Commerce_Case',
  },
  {
    id: 'sem3',
    title: ['跨月收支归属', 'Cross-month reconciliation'],
    hint: ['核对下单、到账和退款的归属月', 'Assign orders, receipts and refunds to months'],
    tint: 'iris',
    back: 'sem2',
    suite: 'db-query',
    command: '/nl2sql',
    db: 'Semantic_Commerce_Case',
  },
  {
    id: 'customers',
    title: ['自然语言取数', 'Ask in plain language'],
    hint: ['查看前十名客户的 GMV 及环比变化', 'Rank the top ten customers by GMV and growth'],
    tint: 'blue',
    back: 'metric',
    suite: 'db-query',
    command: '/nl2sql',
  },
  {
    id: 'ticket',
    title: ['品类客单价', 'Order value by category'],
    hint: ['按品类统计近 30 天的平均订单额', 'Compare average orders over the last 30 days'],
    tint: 'navy',
    back: 'metric',
    suite: 'db-query',
    command: '/nl2sql',
  },
  {
    id: 'export',
    title: ['导出订单明细', 'Export order details'],
    hint: ['导出上月华东区订单，检查敏感字段', 'Check sensitive fields before exporting orders'],
    tint: 'mint',
    back: 'ticket',
    suite: 'db-query',
    command: '/export',
  },
  {
    id: 'schema',
    title: ['查询表结构', 'Explore a table'],
    hint: ['看 orders 表有哪些字段和关联', 'Check columns and relationships in orders'],
    tint: 'teal',
    back: 'customers',
    suite: 'db-query',
    command: '/schema',
    prompt: ['orders 表结构', 'Show the orders table schema'],
  },
  {
    id: 'metric',
    title: ['核对指标口径', 'Verify a metric'],
    hint: ['查有效 GMV 的定义、版本和过滤条件', 'Check valid GMV, versions and exclusions'],
    tint: 'iris',
    back: 'ticket',
    suite: 'db-query',
    command: '/metric',
    prompt: ['valid_gmv 的定义与版本', 'Definition and version of valid_gmv'],
  },
  {
    id: 'walldash',
    title: ['构建经营仪表板', 'Operations dashboard'],
    hint: ['按周追踪销售趋势和门店表现', 'Track weekly sales and store performance'],
    tint: 'blue',
    back: 'ranking',
    suite: 'db-analysis',
    command: '/dashboard',
    db: 'Walmart_Sales',
  },
  {
    id: 'wallreport',
    title: ['销售分析报告', 'Sales analysis report'],
    hint: ['从门店数据到图表和结论', 'Turn store data into charts and findings'],
    tint: 'teal',
    back: 'walldash',
    suite: 'db-analysis',
    command: '/analyze',
    db: 'Walmart_Sales',
  },
  {
    id: 'decline',
    title: ['华东销售下滑归因', 'East China sales decline'],
    hint: ['拆解渠道和品类对销售变化的影响', 'Measure channel and category contributions'],
    tint: 'navy',
    back: 'promo',
    suite: 'db-analysis',
    command: '/analyze',
  },
  {
    id: 'regions',
    title: ['区域订单趋势对比', 'Regional order trends'],
    hint: ['比较华东、华南近 12 周订单占比', 'Compare regional shares over 12 weeks'],
    tint: 'mint',
    back: 'weekly',
    suite: 'db-analysis',
    command: '/chart',
  },
  {
    id: 'weekly',
    title: ['品类 GMV 周报', 'Weekly category report'],
    hint: ['看近 30 天的前十品类和环比变化', 'See the top ten categories by GMV and change'],
    tint: 'amber',
    back: 'regions',
    suite: 'db-analysis',
    command: '/analyze',
  },
  {
    id: 'promo',
    title: ['618 大促 ROI 归因', 'June 18 campaign ROI'],
    hint: ['找出带来增量的渠道和品类', 'Identify channels that drove incremental sales'],
    tint: 'iris',
    back: 'decline',
    suite: 'db-analysis',
    command: '/attribute',
  },
  {
    id: 'annual',
    title: ['解读一份年报', 'Read an annual report'],
    hint: ['上传 1 份 PDF，核对经营变化与风险', 'Upload a PDF to explore changes and risks'],
    tint: 'blue',
    back: 'fin_report',
    suite: 'financial-analysis',
    command: '/读年报',
  },
  {
    id: 'compare',
    title: ['比较多份财报', 'Compare reports'],
    hint: ['上传 2–5 份 PDF，跨年或跨公司比较', 'Compare 2–5 PDFs across years or companies'],
    tint: 'iris',
    back: 'annual',
    suite: 'financial-analysis',
    command: '/财报对比',
  },
  {
    id: 'contract',
    title: ['采购合同审查', 'Purchase contract review'],
    hint: ['从买方角度核对付款、违约和解除条款', 'Check payment, breach and termination clauses'],
    tint: 'blue',
    back: 'draft',
    suite: 'legal-expert-suite',
    prompt: [
      '审查这份采购合同的付款、违约与解除条款，我方是买方',
      'Review payment, breach and termination terms in this purchase contract. We are the buyer.',
    ],
    command: '/合同审查',
  },
  {
    id: 'dispute',
    title: ['货款纠纷处理', 'Overdue payments'],
    hint: ['比较协商、仲裁和诉讼三条路径', 'Compare negotiation, arbitration and litigation'],
    tint: 'teal',
    back: 'research',
    suite: 'legal-expert-suite',
    prompt: [
      '对方拖欠货款 8 个月，评估协商、仲裁、起诉三条路径的优劣',
      'Payment is eight months overdue. Compare negotiation, arbitration and litigation.',
    ],
    command: '/争议评估',
  },
  {
    id: 'draft',
    title: ['起草催款律师函', 'Draft a demand letter'],
    hint: ['用聊天记录和送货单整理函件草稿', 'Use correspondence and delivery notes'],
    tint: 'amber',
    back: 'contract',
    suite: 'legal-expert-suite',
    prompt: [
      '根据这些聊天记录和送货单，起草一封催款律师函',
      'Draft a demand letter from this correspondence and these delivery slips.',
    ],
    command: '/文书起草',
  },
  {
    id: 'research',
    title: ['法规检索', 'Look up legislation'],
    hint: ['查找违约金调整的规定和条文来源', 'Find provisions and citations on penalty clauses'],
    tint: 'iris',
    back: 'dispute',
    suite: 'legal-expert-suite',
    prompt: [
      '检索《民法典》关于违约金调整的现行规定并给出条文来源',
      'Find the current Chinese Civil Code provisions on adjustment of contractual penalties and cite the sources.',
    ],
    command: '/法规检索',
  },
  {
    id: 'sales',
    title: ['经营趋势看板', 'Sales overview'],
    hint: ['对照每周销售额和达标门店数', 'Compare weekly sales with stores on target'],
    tint: 'blue',
    back: 'ranking',
    suite: 'db-analysis',
    command: '/dashboard',
    db: 'Walmart_Sales',
    template: [
      '用 Walmart PERIOD的门店数据生成经营看板。用柱形图展示每周销售额，用折线标出当周销售额至少 100 万美元的门店数，并标注销售峰值。',
      'Build a Walmart operations dashboard for PERIOD. Use bars for weekly sales, a line for stores selling at least $1M that week, and mark the peak.',
    ],
  },
  {
    id: 'mix',
    title: ['品类成交分析', 'Category sales mix'],
    hint: ['比较四类商品的成交额与份额', 'Compare sales and share across four categories'],
    tint: 'teal',
    back: 'delivery',
    suite: 'db-analysis',
    command: '/report',
    db: 'Olist_Ecommerce',
    template: [
      '按商品品类汇总 Olist 在 PERIOD的成交额，不含运费。绘制占比环图，列出各品类金额与份额，说明主要贡献来自哪些品类。',
      'Group Olist sales in PERIOD by product category excluding freight. Show amounts and shares in a donut chart and identify the main contributors.',
    ],
  },
  {
    id: 'heat',
    title: ['订单签收热力图', 'Delivery heatmap'],
    hint: ['按月份查看订单多久能送达', 'See time to delivery by order month'],
    tint: 'iris',
    back: 'delivery',
    suite: 'db-analysis',
    command: '/chart',
    db: 'Olist_Ecommerce',
    template: [
      '把 Olist PERIOD的订单按购买月份分组，统计 7 天以内、8–10 天、11–14 天和 15 天及以上签收的订单量，用热力图比较配送时效。',
      'Group Olist orders in PERIOD by purchase month. Compare delivery times in a heatmap with bins of up to 7, 8–10, 11–14 and 15+ days.',
    ],
  },
  {
    id: 'ranking',
    title: ['门店贡献排行', 'Store contribution'],
    hint: ['查看销售前五的门店贡献了多少', 'Compare the top five stores by sales share'],
    tint: 'amber',
    back: 'sales',
    suite: 'db-analysis',
    command: '/report',
    db: 'Walmart_Sales',
    template: [
      '汇总 Walmart PERIOD各门店的销售额，列出前五名的销售额、占比及合计贡献，生成经营简报。',
      'Summarize Walmart sales in PERIOD by store. Report amounts, shares and the combined contribution of the top five.',
    ],
  },
  {
    id: 'delivery',
    title: ['物流履约看板', 'Delivery performance'],
    hint: ['逐月比较准时与延迟送达的订单', 'Track on-time and late orders each month'],
    tint: 'mint',
    back: 'heat',
    suite: 'db-analysis',
    command: '/dashboard',
    db: 'Olist_Ecommerce',
    template: [
      '统计 Olist PERIOD按购买月份汇总的准时和延迟订单数、准时送达率，做成物流履约看板。',
      'Build an Olist dashboard for PERIOD showing on-time and late orders and the on-time rate by purchase month.',
    ],
  },
  {
    id: 'trend',
    title: ['周销售额走势', 'Weekly sales trend'],
    hint: ['找到季度内的销售峰值和低点', 'Locate peaks and lows within a quarter'],
    tint: 'navy',
    back: 'sales',
    suite: 'db-analysis',
    command: '/chart',
    db: 'Walmart_Sales',
    template: [
      '按周汇总 Walmart PERIOD全部门店的销售额，绘制趋势图，标注最高点、最低点及波动最大的一周。',
      'Chart weekly sales across all Walmart stores in PERIOD. Label the maximum, minimum and largest weekly swing.',
    ],
  },
  {
    id: 'states',
    title: ['各州成交对比', 'Sales by state'],
    hint: ['对比买家所在州的订单量与成交额', 'Compare orders and sales by buyer location'],
    tint: 'blue',
    back: 'mix',
    suite: 'db-analysis',
    command: '/chart',
    db: 'Olist_Ecommerce',
    template: [
      '按买家所在州汇总 Olist PERIOD的订单量和商品成交额。排除运费，按成交额降序绘制横向条形图，并标出各州订单量。',
      'Group Olist orders and product sales in PERIOD by buyer state. Exclude freight, sort horizontal bars by sales and label order counts.',
    ],
  },
  {
    id: 'flow',
    title: ['品类增长看板', 'Category growth'],
    hint: ['追踪各类商品的月度成交变化', 'Follow monthly sales by category'],
    tint: 'teal',
    back: 'states',
    suite: 'db-analysis',
    command: '/dashboard',
    db: 'Olist_Ecommerce',
    template: [
      '为 Olist PERIOD的商品交易制作月度看板，用堆叠柱形图对比各品类成交额，说明交易额变化的主要来源。',
      'Build a monthly Olist dashboard for PERIOD. Compare category sales in stacked columns and explain the main drivers of change.',
    ],
  },
  {
    id: 'targets',
    title: ['门店达标周报', 'Weekly store targets'],
    hint: ['看每周有多少门店销售额过百万', 'Count stores with weekly sales of $1M or more'],
    tint: 'amber',
    back: 'trend',
    suite: 'db-analysis',
    command: '/report',
    db: 'Walmart_Sales',
    template: [
      '统计 Walmart PERIOD每周销售额至少 100 万美元的门店数及其占比，生成门店达标周报。',
      'Report the number and share of Walmart stores with at least $1M in weekly sales for each week of PERIOD.',
    ],
  },
];
// Keys are the public skill references in the suite registry. Only installed
// commands are rendered. The manifest owns their wire names and file rules.
export const collections: SuiteSpec[] = [
  {
    id: 'sql-optimization-expert',
    icon: 'speed',
    tint: 'blue',
    cover: 'plan',
    back: 'schema',
    title: ['SQL 优化专家', 'SQL optimization'],
    hint: ['定位慢查询，评估改写和索引方案', 'Diagnose slow queries, rewrites and indexes'],
    guide: [
      '连接数据库，贴入 SQL 或执行计划。默认只读，优化收益需实测。',
      'Connect a database and paste SQL or an execution plan. Read-only by default. Test any performance gains.',
    ],
    tasks: {
      'sql-diagnosis': {
        label: ['慢查询诊断', 'Query diagnosis'],
        icon: 'pulse',
        tip: [
          '结合表结构、索引和执行计划定位瓶颈，列出验证方法。',
          'Use the schema, indexes and query plan to find bottlenecks and suggest checks.',
        ],
        need: ['待诊断的 SQL，可附上慢查询现象', 'SQL to diagnose, optionally with observed slowdowns'],
      },
      'sql-rewrite': {
        label: ['SQL 改写', 'Rewrite SQL'],
        icon: 'code',
        tip: [
          '保留原查询的语义，给出候选写法和等价性检查。',
          'Compare rewrites and verify that they return the same results.',
        ],
        need: ['原始 SQL 和需要保持的业务口径', 'Original SQL and business rules to preserve'],
      },
      'index-candidates': {
        label: ['索引建议', 'Index advice'],
        icon: 'index',
        tip: ['对照现有索引评估候选方案，比较读写开销。', 'Compare new and existing indexes for read and write costs.'],
        need: ['目标表、常用 SQL 和现有索引', 'Target tables, common queries and existing indexes'],
      },
      'sql-change-review': {
        label: ['变更评审', 'Change review'],
        icon: 'shield',
        tip: [
          '检查变更脚本中的上线风险，列出验证和回退步骤。',
          'Review deployment risks and list steps to verify or roll back the changes.',
        ],
        need: ['变更脚本、数据库版本和上线约束', 'Changes, database version and release constraints'],
      },
    },
  },
  {
    id: 'metadata-architecture-expert',
    icon: 'nodes',
    tint: 'iris',
    cover: 'er',
    back: 'metric',
    title: ['元数据与架构专家', 'Metadata & architecture'],
    hint: ['梳理表关系，生成数据字典与 ER 图', 'Map relationships, dictionaries and ER diagrams'],
    guide: [
      '选择数据库和目标表。已声明的外键和推断关系会分别标注。',
      'Choose a database and tables. Declared and inferred relationships are marked separately.',
    ],
    tasks: {
      'data-dictionary': {
        label: ['数据字典', 'Data dictionary'],
        icon: 'book',
        tip: [
          '整理表、字段、类型与注释，按需导出 CSV。',
          'List tables, columns, types and comments, with an optional CSV export.',
        ],
        need: ['目标库和表名，不指定时先列出表清单', 'Database and table names, or start with a list'],
      },
      'physical-er': {
        label: ['物理 ER 图', 'Physical ER diagram'],
        icon: 'nodes',
        tip: [
          '按实际外键绘制表关系，单列尚未证实的关联。',
          'Map foreign keys and list unverified relationships separately.',
        ],
        need: ['要展示关系的表或 schema', 'Tables or schema to diagram'],
      },
      'schema-documentation': {
        label: ['结构文档', 'Schema documentation'],
        icon: 'file',
        tip: [
          '面向指定读者说明数据库结构，标注来源和缺失信息。',
          'Describe the schema for your audience and flag missing information and sources.',
        ],
        need: ['文档的覆盖范围与目标读者', 'Scope and intended audience'],
      },
      'modeling-review': {
        label: ['建模评审', 'Model review'],
        icon: 'layers',
        tip: [
          '结合业务访问模式评估当前表设计，给出兼容性建议。',
          'Review the table design against access patterns and suggest compatible changes.',
        ],
        need: ['业务需求、目标表和查询方式', 'Business requirements, tables and query patterns'],
      },
    },
  },
  {
    id: 'mysql-ops-expert',
    icon: 'server',
    tint: 'mint',
    cover: 'ops',
    back: 'weekly',
    title: ['MySQL 运维专家', 'MySQL operations'],
    hint: ['巡检实例，排查故障与评审变更', 'Inspect instances, incidents and changes'],
    guide: [
      '可以直接粘贴脱敏的 MySQL 输出。巡检示意数据不代表实际实例状态。',
      'Paste sanitized MySQL output. This diagram illustrates a check and does not show live metrics.',
    ],
    tasks: {
      'mysql-instance-patrol': {
        label: ['实例巡检', 'Instance health'],
        icon: 'pulse',
        tip: [
          '先获取采集脚本，再根据两次采样生成分级报告。',
          'Get the collection script, then compare two samples and rank findings by severity.',
        ],
        need: ['MySQL 版本及部署方式，可先获取采集脚本', 'MySQL version and deployment'],
        prompt: [
          '帮我巡检这台 MySQL 实例。请先给我只读采集脚本，并说明需要回传哪些结果。',
          'Check this MySQL instance. Start with a read-only collection script and explain which results to return.',
        ],
      },
      'mysql-incident-triage': {
        label: ['故障应急', 'Incident triage'],
        icon: 'alert',
        tip: [
          '确定故障等级，安排现场记录、缓解措施和回退检查。',
          'Assess severity, record evidence and plan mitigation and rollback checks.',
        ],
        need: ['现象、发生时间、影响范围和近期变更', 'Symptoms, start time, impact and recent changes'],
        prompt: [
          '主库 CPU 100%，大量请求超时。请列出先要保留的现场信息，以及后续排查顺序。',
          'Primary CPU is at 100% and requests time out. List evidence to preserve and the order of investigation.',
        ],
      },
      'mysql-sql-doctor': {
        label: ['SQL 体检', 'SQL health'],
        icon: 'speed',
        tip: [
          '检查扫描行数与实际返回量，结合执行计划和索引分析原因。',
          'Compare rows scanned and returned, then check the query plan and indexes.',
        ],
        need: ['SQL、EXPLAIN，可附建表语句和慢日志', 'SQL, EXPLAIN and optionally schema and slow logs'],
        prompt: [
          '请结合这条 SQL 和 EXPLAIN，排查扫描放大和索引失效，给出可验证的改写方案。',
          'Check this SQL and EXPLAIN for excess scans and unused indexes. Propose a rewrite with validation steps.',
        ],
      },
      'mysql-change-review': {
        label: ['变更评审', 'Change review'],
        icon: 'shield',
        tip: [
          '检查变更方式、磁盘空间、锁表风险和回滚条件。',
          'Review the change method, disk space, locking risks and rollback criteria.',
        ],
        need: ['变更语句、MySQL 版本和目标表大小', 'SQL changes, version and table size'],
        prompt: [
          '请评审这份 ALTER 语句，判断能否在线执行，估算额外空间，列出上线检查和回滚方案。',
          'Review this ALTER for online execution, space, preflight checks and rollback.',
        ],
      },
      'mysql-backup-restore': {
        label: ['备份恢复', 'Backup & restore'],
        icon: 'undo',
        tip: [
          '检查备份链和恢复演练证据，评估可恢复时间点。',
          'Check the backup chain and restore drills to estimate the recovery point.',
        ],
        need: ['备份频率、binlog 保留期和恢复目标', 'Backup interval, log retention and recovery targets'],
        prompt: [
          '帮我评估当前备份策略能否满足恢复目标，列出需要核对的备份记录、日志和演练证据。',
          'Check whether backups meet recovery objectives. List backup records, logs and recovery drills to verify.',
        ],
      },
      'mysql-tuning-advisor': {
        label: ['参数调优', 'Tuning'],
        icon: 'sliders',
        tip: [
          '按机器规格校验内存预算，再按调优目标评估参数。',
          'Check the memory budget against hardware limits and tune settings for your goals.',
        ],
        need: ['机器规格、VARIABLES 和两次 STATUS 采样', 'Hardware, VARIABLES and two STATUS samples'],
        prompt: [
          '请根据机器规格、VARIABLES 和两次 STATUS 采样，核对内存预算，给出分组调优建议。',
          'Review memory limits from hardware, VARIABLES and two STATUS samples. Group recommendations by area.',
        ],
      },
      'mysql-ops-report': {
        label: ['运维报告', 'Ops report'],
        icon: 'report',
        tip: [
          '根据目标读者整理变化、趋势与待跟进项。',
          'Summarize changes, trends and follow-up items for your audience.',
        ],
        need: ['报告周期、读者和脱敏的巡检结果', 'Dates, audience and redacted inspection results'],
        prompt: [
          '请把本周巡检结果整理成运维周报，突出关键变化、容量趋势和上周问题的处理进度。',
          'Summarize this week’s checks, changes, capacity trends and progress on last week’s issues.',
        ],
      },
    },
  },
  {
    id: 'legal-expert-suite',
    icon: 'scales',
    tint: 'amber',
    cover: 'contract',
    back: 'draft',
    title: ['法律专家', 'Legal expert'],
    hint: ['审查合同，梳理争议与起草文书', 'Review contracts, disputes and drafts'],
    guide: [
      '说明你的立场，并提供脱敏材料。重要条款与法律结论需由专业人士核实。',
      'Describe your role and provide redacted documents. Seek professional review of key clauses and conclusions.',
    ],
    tasks: {
      'contract-review': {
        label: ['合同审查', 'Contract review'],
        icon: 'shield',
        tip: [
          '结合我方立场，标出条款风险与可替换文本。',
          'Flag risks from your side of the contract and suggest alternative wording.',
        ],
        examples: ['contract'],
      },
      'dispute-strategy': {
        label: ['争议评估', 'Dispute strategy'],
        icon: 'scales',
        tip: [
          '围绕现有证据，对比不同争议处理路径。',
          'Compare ways to resolve the dispute based on the available evidence.',
        ],
        examples: ['dispute'],
      },
      'legal-drafting': {
        label: ['文书起草', 'Legal drafting'],
        icon: 'pen',
        tip: ['根据已确认事实起草文书，明确待补信息。', 'Draft from confirmed facts and flag missing details.'],
        examples: ['draft'],
      },
      'legal-research': {
        label: ['法规检索', 'Legal research'],
        icon: 'book',
        tip: [
          '核对条文出处、现行效力与适用条件。',
          'Check the source, current legal status and scope of each provision.',
        ],
        examples: ['research'],
      },
      'legal-intake': {
        label: ['案情梳理', 'Case intake'],
        icon: 'layers',
        tip: [
          '整理主体、事实与争点，标注证据缺口。',
          'Identify the parties, facts and disputed issues, then flag gaps in evidence.',
        ],
        need: ['当事人信息、履约时间线与往来凭证', 'Parties, timeline and supporting evidence'],
        prompt: [
          '请按时间线梳理这笔货款纠纷，区分已确认事实和待核实事项，列出需要补充的证据。',
          'Build a timeline for the overdue payment dispute. Separate facts from open questions and list missing evidence.',
        ],
      },
    },
  },
  {
    id: 'db-analysis',
    icon: 'chart',
    tint: 'blue',
    cover: 'walldash',
    back: 'wallreport',
    title: ['智能数据分析', 'Data analysis'],
    hint: ['从数据集出发，分析归因并生成看板', 'Analyze drivers and build dashboards'],
    guide: [
      '说明要分析的指标、时间范围和读者。创建经营看板前会先确认计划。',
      'Specify metrics, time range and audience. Review the plan before creating a dashboard.',
    ],
    tasks: {
      'multi-step-analysis': {
        label: ['多步分析', 'Multi-step analysis'],
        icon: 'chart',
        tip: [
          '按一致口径完成多步取数、拆解与图文分析。',
          'Use consistent metrics to query data, break down results and explain charts.',
        ],
        examples: ['wallreport', 'decline', 'weekly'],
      },
      'dataset-scoping': {
        label: ['圈定数据集', 'Scope a dataset'],
        icon: 'db',
        tip: ['确认可用的表、关联路径和统计口径。', 'Confirm available tables, join paths and metric definitions.'],
        need: ['业务领域、筛选条件与时间范围', 'Domain, filters and time range'],
        prompt: ['交易域，华东区，近 90 天', 'Transactions in East China over the last 90 days'],
      },
      'chart-advisor': {
        label: ['图表生成', 'Chart data'],
        icon: 'pulse',
        tip: ['为当前结果集选择合适的图表。', 'Choose a chart that fits the current results.'],
        examples: ['regions'],
      },
      'report-generation': {
        label: ['导出报告', 'Publish a report'],
        icon: 'report',
        tip: [
          '将已有图表与结论整理成 HTML 或 PDF 报告。',
          'Turn existing charts and findings into an HTML or PDF report.',
        ],
        need: ['已有分析结果、报告格式和分享方式', 'Analysis results, format and sharing options'],
        prompt: ['html 分享链接', 'Share a link to the HTML report'],
      },
      'attribution-analysis': {
        label: ['异动归因', 'Attribution'],
        icon: 'nodes',
        tip: [
          '按维度拆解指标变化，定位主要贡献项。',
          'Break down a metric by dimension to identify what drove the change.',
        ],
        examples: ['promo'],
      },
      'build-dashboard': {
        label: ['构建看板', 'Build a dashboard'],
        icon: 'grid',
        tip: [
          '先规划指标与布局，确认后再创建经营看板。',
          'Plan metrics and layout, then confirm the plan before building the dashboard.',
        ],
        examples: ['walldash'],
      },
    },
  },
  {
    id: 'db-query',
    icon: 'searchDb',
    tint: 'teal',
    cover: 'customers',
    back: 'schema',
    title: ['智能取数', 'Data query'],
    hint: ['查数据、看表结构、核对指标并导出', 'Query data, inspect schemas and export'],
    guide: [
      '连接业务数据库，用自然语言提问。语义中心示例需要先导入对应案例库。',
      'Connect a database and ask a question. Import the demo database first for Semantic Center examples.',
    ],
    tasks: {
      'nl2sql-precision': {
        label: ['自然语言取数', 'Natural language query'],
        icon: 'searchDb',
        tip: [
          '把业务问题转成只读查询，也可试用 4 个语义中心案例。',
          'Turn a question into a read-only query or try four Semantic Center examples.',
        ],
        examples: ['customers', 'ticket', 'sem0', 'sem1', 'sem2', 'sem3'],
      },
      'semantic-linking': {
        label: ['表结构查询', 'Inspect schema'],
        icon: 'table',
        tip: ['查找表、字段、数据类型及关联关系。', 'Find tables, columns, data types and relationships.'],
        examples: ['schema'],
      },
      'metric-definition': {
        label: ['指标口径', 'Metric definition'],
        icon: 'book',
        tip: ['确认指标定义、版本和依赖字段。', 'Check the metric definition, version and source columns.'],
        examples: ['metric'],
      },
      'result-export': {
        label: ['明细导出', 'Export results'],
        icon: 'download',
        tip: ['将符合条件的查询结果导出为 CSV 等文件。', 'Export matching rows to CSV or another file format.'],
        examples: ['export'],
      },
    },
  },
  {
    id: 'financial-analysis',
    icon: 'report',
    tint: 'amber',
    cover: 'compare',
    back: 'annual',
    title: ['财报分析', 'Financial reports'],
    hint: ['读懂一份年报，或对比多份财报', 'Read one annual report or compare several'],
    guide: [
      '选择 1 份 PDF 年报进行解读，或上传 2–5 份做对比。使用示例时才会上传文件。',
      'Choose one PDF for analysis or 2–5 for comparison. Files upload when you use the example.',
    ],
    tasks: {
      'annual-report': {
        label: ['读年报', 'Read annual report'],
        icon: 'file',
        tip: [
          '提取经营变化、利润质量与值得关注的风险。',
          'Highlight changes in operations, earnings quality and key risks.',
        ],
        examples: ['annual'],
      },
      'compare-reports': {
        label: ['财报对比', 'Compare reports'],
        icon: 'layers',
        tip: [
          '从经营表现、现金流和风险等维度对比多份年报。',
          'Compare operations, cash flow and risks across annual reports.',
        ],
        examples: ['compare'],
      },
    },
  },
];
