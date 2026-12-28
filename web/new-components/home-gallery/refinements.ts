import type { Copy } from './content';

export const refinements: Record<string, [label: Copy, line: Copy][]> = {
  walmart_sales: [
    [
      ['门店排名', 'Top stores'],
      ['按销售总额列出排名前 5 的门店。', 'List the top five stores by total sales.'],
    ],
    [
      ['标出异常周', 'Outliers'],
      ['在趋势图上标出销售异常的周次。', 'Mark unusual weeks on the trend chart.'],
    ],
  ],
  ecommerce_dashboard: [
    [
      ['按月筛选', 'Monthly filter'],
      ['增加月份筛选器，并联动三张图表。', 'Link a month filter to all three charts.'],
    ],
    [
      ['显示环比', 'Monthly change'],
      ['在月度趋势图中标注环比变化。', 'Annotate month-over-month changes.'],
    ],
  ],
  db_profile_report: [
    [
      ['表关系图', 'Relationships'],
      ['根据已确认的外键绘制表关系图。', 'Diagram confirmed foreign keys.'],
    ],
    [
      ['检查空值', 'Missing data'],
      ['列出空值占比最高的字段。', 'Rank fields by missing values.'],
    ],
  ],
  fin_report: [
    [
      ['标注页码', 'Page numbers'],
      ['为关键数据标注年报原文页码。', 'Cite page numbers for key figures.'],
    ],
    [
      ['同比变化', 'YoY change'],
      ['用表格对比本年与上年主要指标。', 'Compare key metrics with the previous year in a table.'],
    ],
  ],
  create_sql_skill: [
    [
      ['只读查询', 'Read only'],
      ['限制为只读查询。', 'Restrict the skill to read-only queries.'],
    ],
    [
      ['示例用法', 'Usage'],
      ['附两种典型查询的使用示例。', 'Include two typical examples.'],
    ],
  ],
  customers: [
    [
      ['附查询 SQL', 'Show SQL'],
      ['附上生成结果的只读 SQL。', 'Include the generated read-only SQL.'],
    ],
    [
      ['显示占比', 'Shares'],
      ['增加每位客户的 GMV 占比。', 'Include each customer’s share of GMV.'],
    ],
  ],
  ticket: [
    [
      ['对比上期', 'Compare periods'],
      ['对比此前 30 天的客单价。', 'Compare with the previous 30 days.'],
    ],
    [
      ['显示订单量', 'Order counts'],
      ['同时展示各品类的订单量。', 'Show the order count in each category.'],
    ],
  ],
  export: [
    [
      ['脱敏处理', 'Mask fields'],
      ['对姓名、手机号、地址等个人信息脱敏。', 'Redact sensitive fields first.'],
    ],
    [
      ['导出 CSV', 'CSV'],
      ['请以 CSV 格式导出结果。', 'Export the result as CSV.'],
    ],
  ],
  schema: [
    [
      ['列出主键', 'Primary keys'],
      ['列出已定义的主键和外键。', 'List the primary keys.'],
    ],
    [
      ['字段注释', 'Column notes'],
      ['展示各字段的类型和注释。', 'Include column comments.'],
    ],
  ],
  metric: [
    [
      ['对比版本', 'Versions'],
      ['对比当前版本与上一版的口径。', 'Compare with the previous definition.'],
    ],
    [
      ['追溯来源', 'Lineage'],
      ['给出指标来源表及依赖字段。', 'Trace the source tables and fields.'],
    ],
  ],
  walldash: [
    [
      ['按店筛选', 'Store filter'],
      ['增加门店筛选器。', 'Add a store filter.'],
    ],
    [
      ['周环比', 'Weekly change'],
      ['标注各周销售额的环比变化。', 'Show week-over-week sales changes.'],
    ],
  ],
  wallreport: [
    [
      ['按月汇总', 'Monthly totals'],
      ['按月汇总各门店的销售额。', 'Aggregate sales by month.'],
    ],
    [
      ['节假日对比', 'Holidays'],
      ['比较节假日周与普通周的店均销售额。', 'Compare holiday and regular weeks.'],
    ],
  ],
  decline: [
    [
      ['分渠道看', 'By channel'],
      ['按渠道计算对销售下滑的贡献。', 'Break down the decline by channel.'],
    ],
    [
      ['对比去年', 'Last year'],
      ['增加去年同期数据作对照。', 'Compare with the same period last year.'],
    ],
  ],
  regions: [
    [
      ['查看明细', 'Details'],
      ['附各周订单量与订单占比明细。', 'Include a weekly breakdown.'],
    ],
    [
      ['标注拐点', 'Turning points'],
      ['标出两个区域占比发生反转的周次。', 'Mark major turning points.'],
    ],
  ],
  weekly: [
    [
      ['显示占比', 'Shares'],
      ['增加各品类的 GMV 占比。', 'Show each category’s share of GMV.'],
    ],
    [
      ['排名变化', 'Rank changes'],
      ['标注各品类较上期的排名变化。', 'Show changes in rankings.'],
    ],
  ],
  promo: [
    [
      ['对比去年', 'Last year'],
      ['对比去年同一活动周期的表现。', 'Compare with last year’s campaign.'],
    ],
    [
      ['分品类看', 'By category'],
      ['按品类拆解投入和增量收益。', 'Show incremental impact by category.'],
    ],
  ],
  annual: [
    [
      ['标注页码', 'Page numbers'],
      ['为关键结论标注年报原文页码。', 'Cite page numbers for key findings.'],
    ],
    [
      ['列出风险', 'Risks'],
      ['按影响程度列出主要经营风险。', 'List the main risks and evidence.'],
    ],
  ],
  compare: [
    [
      ['对比表格', 'Side by side'],
      ['用并列表格展示可比指标。', 'Compare the main metrics in a table.'],
    ],
    [
      ['标注页码', 'Page numbers'],
      ['注明数据来自哪份年报的哪一页。', 'Cite pages for each report.'],
    ],
  ],
  contract: [
    [
      ['风险分级', 'Risk levels'],
      ['按风险高低排列审查结果。', 'Rank risks by severity.'],
    ],
    [
      ['修改建议', 'Revisions'],
      ['对每条风险给出可替换的条款文本。', 'Suggest revised wording.'],
    ],
  ],
  dispute: [
    [
      ['证据清单', 'Evidence'],
      ['列出各条路径需要准备的证据。', 'List missing evidence.'],
    ],
    [
      ['梳理时间线', 'Timeline'],
      ['按时间梳理关键履约节点。', 'Build a timeline of key events.'],
    ],
  ],
  draft: [
    [
      ['核实金额', 'Verify amount'],
      ['列明欠款明细，未核实的金额标为待确认。', 'Flag amounts to verify.'],
    ],
    [
      ['附件清单', 'Attachments'],
      ['在函件末尾附证据材料清单。', 'List supporting attachments.'],
    ],
  ],
  research: [
    [
      ['引用原文', 'Quotations'],
      ['同时列出相关条文的原文。', 'Quote the relevant provisions.'],
    ],
    [
      ['适用条件', 'Applicability'],
      ['分别说明各条款的适用条件。', 'Explain when they apply.'],
    ],
  ],
  '/sql-diagnose': [
    [
      ['计划证据', 'Plan evidence'],
      ['请指出执行计划中支持判断的具体字段。', 'Reference the relevant plan nodes.'],
    ],
    [
      ['验证步骤', 'Verification'],
      ['请给出复测方法和对照指标。', 'List verification steps.'],
    ],
  ],
  '/sql-rewrite': [
    [
      ['空值处理', 'Nulls'],
      ['检查改写前后的 NULL 处理是否一致。', 'Explain how nulls are handled.'],
    ],
    [
      ['结果校验', 'Validation'],
      ['补充行数和结果集一致性校验。', 'Check the results for equivalence.'],
    ],
  ],
  '/index-advise': [
    [
      ['排查重复', 'Duplicates'],
      ['检查现有索引是否已经覆盖。', 'Check for redundant indexes.'],
    ],
    [
      ['写入成本', 'Write cost'],
      ['说明索引对写入成本的影响。', 'Estimate additional write cost.'],
    ],
  ],
  '/sql-review': [
    [
      ['锁表风险', 'Locks'],
      ['评估锁表和等待风险。', 'Evaluate table lock risks.'],
    ],
    [
      ['回退方案', 'Rollback'],
      ['列出回退条件与验证步骤。', 'Outline rollback steps.'],
    ],
  ],
  '/data-dictionary': [
    [
      ['补充约束', 'Constraints'],
      ['请列出主键、外键和唯一约束。', 'Include key constraints.'],
    ],
    [
      ['标记缺失', 'Gaps'],
      ['标出缺少注释的字段。', 'Mark missing descriptions.'],
    ],
  ],
  '/physical-er': [
    [
      ['标注基数', 'Cardinality'],
      ['标注有证据支持的关系基数。', 'Label relationship cardinalities.'],
    ],
    [
      ['列出孤表', 'Orphan tables'],
      ['列出没有已声明外键关系的表。', 'List unconnected tables.'],
    ],
  ],
  '/schema-doc': [
    [
      ['面向开发者', 'For developers'],
      ['文档读者是刚接手系统的开发人员。', 'Write for application developers.'],
    ],
    [
      ['标注来源', 'Sources'],
      ['为每项说明标注来源。', 'Identify sources of definitions.'],
    ],
  ],
  '/model-review': [
    [
      ['指出冗余', 'Redundancy'],
      ['标记字段冗余和更新异常风险。', 'Identify redundant fields.'],
    ],
    [
      ['兼容迁移', 'Migration'],
      ['给出向后兼容的迁移顺序。', 'Suggest a compatible migration plan.'],
    ],
  ],
  '/实例巡检': [
    [
      ['只读采集', 'Read only'],
      ['仅列出只读采集项。', 'Use read-only collection queries.'],
    ],
    [
      ['分级报告', 'Severity'],
      ['按严重程度列出问题及判断依据。', 'Group findings by severity.'],
    ],
  ],
  '/故障应急': [
    [
      ['保留现场', 'Evidence'],
      ['单列需要保留的现场证据。', 'List evidence to preserve.'],
    ],
    [
      ['回退条件', 'Rollback'],
      ['标出各项措施的回退条件。', 'Specify rollback conditions.'],
    ],
  ],
  '/SQL 体检': [
    [
      ['扫描放大', 'Excess scans'],
      ['根据已知信息计算扫描放大比。', 'Quantify excess scanning.'],
    ],
    [
      ['检查索引', 'Indexes'],
      ['列出索引可能失效的原因。', 'Check the indexes used.'],
    ],
  ],
  '/变更评审': [
    [
      ['空间峰值', 'Peak storage'],
      ['估算执行期间的磁盘空间峰值。', 'Estimate peak disk space.'],
    ],
    [
      ['复制延迟', 'Replica lag'],
      ['评估对复制延迟的影响。', 'Evaluate replication lag.'],
    ],
  ],
  '/备份恢复': [
    [
      ['恢复目标', 'Objectives'],
      ['核对实测 RPO 和 RTO。', 'Verify recovery time and data loss objectives.'],
    ],
    [
      ['演练清单', 'Drill'],
      ['附恢复演练检查表。', 'List recovery drill steps.'],
    ],
  ],
  '/参数调优': [
    [
      ['核算内存', 'Memory'],
      ['按最大连接数估算内存上限。', 'Calculate total memory usage.'],
    ],
    [
      ['保留参数', 'Keep settings'],
      ['列出不建议改动的参数与原因。', 'List settings that should stay unchanged.'],
    ],
  ],
  '/运维报告': [
    [
      ['容量趋势', 'Capacity'],
      ['说明容量趋势和预计触顶日期。', 'Explain growth and when limits may be reached.'],
    ],
    [
      ['跟进事项', 'Follow-up'],
      ['整理需要跟进的事项。', 'List follow-up actions.'],
    ],
  ],
  '/案情梳理': [
    [
      ['标出争点', 'Disputes'],
      ['列出涉及的关键争点。', 'List the main issues in dispute.'],
    ],
    [
      ['证据清单', 'Evidence'],
      ['标出每项事实对应的证据来源。', 'Link each fact to supporting evidence.'],
    ],
  ],
  '/dataset': [
    [
      ['关联路径', 'Join paths'],
      ['说明表的关联路径和粒度。', 'Explain joins and grain.'],
    ],
    [
      ['指标口径', 'Metrics'],
      ['列出采用的指标口径。', 'List the metric definitions used.'],
    ],
  ],
  '/report': [
    [
      ['附数据来源', 'Data sources'],
      ['附上图表使用的数据来源。', 'Include the source for each chart.'],
    ],
    [
      ['摘要', 'Summary'],
      ['在首页补充核心结论。', 'Add key findings to the first page.'],
    ],
  ],
};
