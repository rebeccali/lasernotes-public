package dev.lasernotes;
import android.app.job.*;
public class SyncJob extends JobService {
  @Override
  public boolean onStartJob(JobParameters p) {
    Sync.worker.execute(() -> jobFinished(p, !Sync.run(this)));
    return true;
  }
  @Override
  public boolean onStopJob(JobParameters p) {
    return true;
  }
}
