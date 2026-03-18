import { Module } from '@nestjs/common';
import { GoogleAdsService } from './google-ads.service';
import { FacebookAdsService } from './facebook-ads.service';
import { IntegrationResolverService } from './integration-resolver.service';

@Module({
  providers: [GoogleAdsService, FacebookAdsService, IntegrationResolverService],
  exports: [IntegrationResolverService],
})
export class IntegrationsModule {}
