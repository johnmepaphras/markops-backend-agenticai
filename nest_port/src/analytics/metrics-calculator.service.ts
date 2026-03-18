import { Injectable } from '@nestjs/common';

export interface StandardMetricRow {
  date: string;
  campaign_id: string;
  campaign_name: string;
  cost: number;
  conversions: number;
  clicks: number;
  impressions: number;
}

@Injectable()
export class MetricsCalculatorService {
  /**
   * Calculate % Change between current and previous periods.
   */
  calculatePeriodComparison(
    currentData: StandardMetricRow[],
    previousData: StandardMetricRow[],
  ) {
    const current = this.aggregateData(currentData);
    const previous = this.aggregateData(previousData);

    const pctChange = (curr: number, prev: number) => {
      if (prev === 0) return curr === 0 ? 0 : 100;
      return ((curr - prev) / prev) * 100;
    };

    const currCpl = current.leads > 0 ? current.spend / current.leads : 0;
    const prevCpl = previous.leads > 0 ? previous.spend / previous.leads : 0;

    const currCtr =
      current.impressions > 0 ? (current.clicks / current.impressions) * 100 : 0;
    const prevCtr =
      previous.impressions > 0
        ? (previous.clicks / previous.impressions) * 100
        : 0;

    const currCr = current.clicks > 0 ? (current.leads / current.clicks) * 100 : 0;
    const prevCr =
      previous.clicks > 0 ? (previous.leads / previous.clicks) * 100 : 0;

    return {
      spend: {
        current: current.spend,
        previous: previous.spend,
        percentChange: pctChange(current.spend, previous.spend),
      },
      leads: {
        current: current.leads,
        previous: previous.leads,
        percentChange: pctChange(current.leads, previous.leads),
      },
      cpl: {
        current: currCpl,
        previous: prevCpl,
        percentChange: pctChange(currCpl, prevCpl),
      },
      ctr: {
        current: currCtr,
        previous: prevCtr,
        percentChange: pctChange(currCtr, prevCtr),
      },
      conversionRate: {
        current: currCr,
        previous: prevCr,
        percentChange: pctChange(currCr, prevCr),
      },
    };
  }

  /**
   * Flag campaigns with Green/Red status based on optimization indicators.
   */
  evaluateCampaignPerformance(
    data: StandardMetricRow[],
    targetCpl?: number,
    minCtr?: number,
  ) {
    const totalSpend = data.reduce((sum, row) => sum + row.cost, 0);
    const totalLeads = data.reduce((sum, row) => sum + row.conversions, 0);

    // Group by campaign
    const campaignMap = new Map<string, any>();

    for (const row of data) {
      if (!campaignMap.has(row.campaign_id)) {
        campaignMap.set(row.campaign_id, {
          id: row.campaign_id,
          name: row.campaign_name,
          spend: 0,
          leads: 0,
          clicks: 0,
          impressions: 0,
        });
      }
      const stats = campaignMap.get(row.campaign_id);
      stats.spend += row.cost;
      stats.leads += row.conversions;
      stats.clicks += row.clicks;
      stats.impressions += row.impressions;
    }

    return Array.from(campaignMap.values()).map((c) => {
      const cpl = c.leads > 0 ? c.spend / c.leads : 0;
      const ctr = c.impressions > 0 ? (c.clicks / c.impressions) * 100 : 0;

      let flag = 'NEUTRAL';
      let isRed = false;
      if (targetCpl && cpl > targetCpl) isRed = true;
      if (minCtr && ctr < minCtr) isRed = true;

      if (isRed) {
        flag = 'RED';
      } else if (targetCpl && cpl < targetCpl) {
        flag = 'GREEN';
      }

      return {
        ...c,
        cpl,
        ctr,
        spendContributionPct: totalSpend > 0 ? (c.spend / totalSpend) * 100 : 0,
        leadSharePct: totalLeads > 0 ? (c.leads / totalLeads) * 100 : 0,
        performanceFlag: flag,
      };
    });
  }

  private aggregateData(data: StandardMetricRow[]) {
    return data.reduce(
      (acc, row) => {
        acc.spend += row.cost;
        acc.leads += row.conversions;
        acc.clicks += row.clicks;
        acc.impressions += row.impressions;
        return acc;
      },
      { spend: 0, leads: 0, clicks: 0, impressions: 0 },
    );
  }
}
