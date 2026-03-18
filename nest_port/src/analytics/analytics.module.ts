import { Module } from '@nestjs/common';
import { MetricsCalculatorService } from './metrics-calculator.service';
import { CronService } from './cron.service';
import { BullModule } from '@nestjs/bullmq';

@Module({
  imports: [
    BullModule.registerQueue({
      name: 'sync-queue',
    }),
  ],
  providers: [MetricsCalculatorService, CronService],
  exports: [MetricsCalculatorService],
})
export class AnalyticsModule {}
