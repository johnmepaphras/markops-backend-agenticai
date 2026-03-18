import { Processor, WorkerHost } from '@nestjs/bullmq';
import { Logger } from '@nestjs/common';
import { Job } from 'bullmq';
import { IntegrationResolverService } from '../integrations/integration-resolver.service';
import { PrismaService } from '../prisma/prisma.service'; // Assuming a PrismaService exists

@Processor('sync-queue')
export class SyncProcessor extends WorkerHost {
  private readonly logger = new Logger(SyncProcessor.name);

  constructor(
    private readonly integrationResolver: IntegrationResolverService,
    private readonly prisma: PrismaService,
  ) {
    super();
  }

  async process(job: Job<any, any, string>): Promise<any> {
    const { profileId, platform, startDate, endDate } = job.data;
    this.logger.log(`Processing sync for profile ${profileId} on ${platform}`);

    const profile = await this.prisma.profile.findUnique({
      where: { id: profileId },
    });

    if (!profile) {
      throw new Error(`Profile ${profileId} not found`);
    }

    const strategy = this.integrationResolver.getStrategy(platform);
    
    // 1. Authenticate
    const isAuthenticated = await strategy.authenticate(profile.credentials);
    if (!isAuthenticated) {
      throw new Error(`Authentication failed for ${platform}`);
    }

    // 2. Fetch Data
    const data = await strategy.fetchHistoricalData(
      profile.credentials,
      startDate,
      endDate,
    );

    // 3. Save to Database (Simplified)
    this.logger.log(`Fetched ${data.length} rows from ${platform}`);
    // In a real implementation, we would use a bulk create or upsert here
    
    return { status: 'completed', rowCount: data.length };
  }
}
