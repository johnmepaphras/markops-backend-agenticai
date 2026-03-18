import { Injectable, Logger } from '@nestjs/common';
import { Cron, CronExpression } from '@nestjs/schedule';
import { InjectQueue } from '@nestjs/bullmq';
import { Queue } from 'bullmq';
import { PrismaService } from '../prisma/prisma.service';

@Injectable()
export class CronService {
  private readonly logger = new Logger(CronService.name);

  constructor(
    @InjectQueue('sync-queue') private readonly syncQueue: Queue,
    private readonly prisma: PrismaService,
  ) {}

  /**
   * Run every night at midnight.
   */
  @Cron(CronExpression.EVERY_DAY_AT_MIDNIGHT)
  async handleDailySync() {
    this.logger.log('Starting daily sync trigger...');

    const activeProfiles = await (this.prisma as any).profile.findMany({
      where: { isActive: true },
    });

    const yesterday = new Date();
    yesterday.setDate(yesterday.getDate() - 1);
    const dateStr = yesterday.toISOString().split('T')[0];

    for (const profile of activeProfiles) {
      const platforms = [];
      if (profile.credentials?.is_google_active) platforms.push('google_analytics');
      if (profile.credentials?.is_facebook_active) platforms.push('facebook_ads');

      for (const platform of platforms) {
        await this.syncQueue.add('sync-job', {
          profileId: profile.id,
          platform,
          startDate: dateStr,
          endDate: dateStr,
        });
        this.logger.log(`Enqueued sync for profile ${profile.id} on ${platform}`);
      }
    }
  }
}
