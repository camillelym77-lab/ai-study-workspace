ALTER TABLE provider_budget ENABLE ROW LEVEL SECURITY;
ALTER TABLE provider_budget FORCE ROW LEVEL SECURITY;
CREATE POLICY provider_budget_runtime ON provider_budget
    USING (current_user IN ('studypilot_app','studypilot_worker'))
    WITH CHECK (current_user IN ('studypilot_app','studypilot_worker'));
