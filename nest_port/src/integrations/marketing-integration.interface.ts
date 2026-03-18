export interface IMarketingIntegration {
  getPlatformName(): string;
  validateCredentials(credentials: any): { isValid: boolean; error?: string };
  authenticate(credentials: any): Promise<boolean>;
  fetchHistoricalData(
    credentials: any,
    startDate: string,
    endDate: string,
  ): Promise<any[]>;
}
