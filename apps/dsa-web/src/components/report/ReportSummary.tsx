import React from 'react';
import type { AnalysisResult, AnalysisReport } from '../../types/analysis';
import { ReportOverview } from './ReportOverview';
import { ReportStrategy } from './ReportStrategy';
import { ReportNews } from './ReportNews';
import { ReportDetails } from './ReportDetails';

interface ReportSummaryProps {
  data: AnalysisResult | AnalysisReport;
  isHistory?: boolean;
}

/**
 * Complete report display component
 * Integrates overview, strategy, news, and details sections
 */
export const ReportSummary: React.FC<ReportSummaryProps> = ({
  data,
  isHistory = false,
}) => {
  // Compatible with both AnalysisResult and AnalysisReport data formats
  const report: AnalysisReport = 'report' in data ? data.report : data;
  // Use report id because queryId may be duplicated in batch analysis, and the history detail API requires recordId to fetch associated news and detail data
  const recordId = report.meta.id;

  const { meta, summary, strategy, details } = report;

  return (
    <div className="space-y-3 animate-fade-in">
      {/* Overview section (first screen) */}
      <ReportOverview
        meta={meta}
        summary={summary}
        isHistory={isHistory}
      />

      {/* Strategy points section */}
      <ReportStrategy strategy={strategy} />

      {/* News section */}
      <ReportNews recordId={recordId} />

      {/* Transparency & traceability section */}
      <ReportDetails details={details} recordId={recordId} />
    </div>
  );
};
