import { Injectable } from '@nestjs/common';
import { IMarketingIntegration } from './marketing-integration.interface';
import { GoogleAdsService } from './google-ads.service';
import { FacebookAdsService } from './facebook-ads.service';

@Injectable()
export class IntegrationResolverService {
  private readonly strategies: Map<string, IMarketingIntegration>;

  constructor(
    private readonly googleAds: GoogleAdsService,
    private readonly facebookAds: FacebookAdsService,
  ) {
    this.strategies = new Map<string, IMarketingIntegration>([
      [googleAds.getPlatformName(), googleAds],
      [facebookAds.getPlatformName(), facebookAds],
    ]);
  }

  getStrategy(sourceType: string): IMarketingIntegration {
    const strategy = this.strategies.get(sourceType);
    if (!strategy) {
      throw new Error(`Unsupported integration source type: ${sourceType}`);
    }
    return strategy;
  }
}
