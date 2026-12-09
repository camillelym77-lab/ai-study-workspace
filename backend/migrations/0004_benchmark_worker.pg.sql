CREATE POLICY worker_benchmark_jobs ON benchmark_jobs USING (current_user = 'studypilot_worker')
    WITH CHECK (current_user = 'studypilot_worker');
