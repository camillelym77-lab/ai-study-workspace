ALTER TABLE courses ENABLE ROW LEVEL SECURITY;
ALTER TABLE courses FORCE ROW LEVEL SECURITY;
CREATE POLICY course_owner ON courses USING (user_id = current_setting('studypilot.user_id', true))
    WITH CHECK (user_id = current_setting('studypilot.user_id', true));
CREATE POLICY worker_course_read ON courses FOR SELECT USING (current_user = 'studypilot_worker');

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
CREATE POLICY documents_course_owner ON documents
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = documents.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = documents.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages FORCE ROW LEVEL SECURITY;
CREATE POLICY messages_course_owner ON messages
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = messages.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = messages.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE plans FORCE ROW LEVEL SECURITY;
CREATE POLICY plans_course_owner ON plans
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = plans.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = plans.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks FORCE ROW LEVEL SECURITY;
CREATE POLICY tasks_course_owner ON tasks
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = tasks.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = tasks.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE attempts FORCE ROW LEVEL SECURITY;
CREATE POLICY attempts_course_owner ON attempts
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = attempts.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = attempts.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE practice_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE practice_reviews FORCE ROW LEVEL SECURITY;
CREATE POLICY practice_reviews_course_owner ON practice_reviews
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = practice_reviews.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = practice_reviews.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE quizzes ENABLE ROW LEVEL SECURITY;
ALTER TABLE quizzes FORCE ROW LEVEL SECURITY;
CREATE POLICY quizzes_course_owner ON quizzes
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = quizzes.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = quizzes.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE traces ENABLE ROW LEVEL SECURITY;
ALTER TABLE traces FORCE ROW LEVEL SECURITY;
CREATE POLICY traces_course_owner ON traces
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = traces.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = traces.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE benchmarks ENABLE ROW LEVEL SECURITY;
ALTER TABLE benchmarks FORCE ROW LEVEL SECURITY;
CREATE POLICY benchmarks_course_owner ON benchmarks
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = benchmarks.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = benchmarks.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE benchmark_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE benchmark_jobs FORCE ROW LEVEL SECURITY;
CREATE POLICY benchmark_jobs_course_owner ON benchmark_jobs
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = benchmark_jobs.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = benchmark_jobs.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback FORCE ROW LEVEL SECURITY;
CREATE POLICY feedback_course_owner ON feedback
    USING (EXISTS (SELECT 1 FROM courses t WHERE t.id = feedback.course_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM courses t WHERE t.id = feedback.course_id AND t.user_id = current_setting('studypilot.user_id', true)));

CREATE POLICY worker_document_read ON documents FOR SELECT USING (current_user = 'studypilot_worker');
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks FORCE ROW LEVEL SECURITY;
CREATE POLICY chunks_parent_visible ON chunks
    USING (EXISTS (SELECT 1 FROM documents r JOIN courses t ON t.id = r.course_id
            WHERE r.id = chunks.document_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM documents r JOIN courses t ON t.id = r.course_id
            WHERE r.id = chunks.document_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE document_index ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_index FORCE ROW LEVEL SECURITY;
CREATE POLICY document_index_parent_visible ON document_index
    USING (EXISTS (SELECT 1 FROM documents r JOIN courses t ON t.id = r.course_id
            WHERE r.id = document_index.document_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM documents r JOIN courses t ON t.id = r.course_id
            WHERE r.id = document_index.document_id AND t.user_id = current_setting('studypilot.user_id', true)));

ALTER TABLE benchmark_grades ENABLE ROW LEVEL SECURITY;
ALTER TABLE benchmark_grades FORCE ROW LEVEL SECURITY;
CREATE POLICY benchmark_grades_parent_visible ON benchmark_grades
    USING (EXISTS (SELECT 1 FROM benchmarks r JOIN courses t ON t.id = r.course_id
            WHERE r.id = benchmark_grades.benchmark_id AND t.user_id = current_setting('studypilot.user_id', true)))
    WITH CHECK (EXISTS (SELECT 1 FROM benchmarks r JOIN courses t ON t.id = r.course_id
            WHERE r.id = benchmark_grades.benchmark_id AND t.user_id = current_setting('studypilot.user_id', true)));


CREATE POLICY worker_chunks ON chunks USING (current_user = 'studypilot_worker')
    WITH CHECK (current_user = 'studypilot_worker');
CREATE POLICY worker_document_jobs ON document_index USING (current_user = 'studypilot_worker')
    WITH CHECK (current_user = 'studypilot_worker');
