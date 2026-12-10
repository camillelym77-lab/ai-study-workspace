ALTER TABLE agent_recovery ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_recovery FORCE ROW LEVEL SECURITY;
CREATE POLICY agent_recovery_application ON agent_recovery
    USING (current_user = 'studypilot_app')
    WITH CHECK (current_user = 'studypilot_app');
