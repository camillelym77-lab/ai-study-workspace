ALTER TABLE agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_runs FORCE ROW LEVEL SECURITY;
CREATE POLICY agent_runs_course_owner ON agent_runs
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = agent_runs.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = agent_runs.course_id AND t.user_id = current_setting('studypilot.user_id', true)));
