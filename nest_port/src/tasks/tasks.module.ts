import { Module } from '@nestjs/common';
import { SyncProcessor } from './sync.processor';
import { IntegrationsModule } from '../integrations/integrations.module';

@Module({
  imports: [IntegrationsModule],
  providers: [SyncProcessor],
})
export class TasksModule {}
